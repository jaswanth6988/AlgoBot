"""Single-writer paper execution state machine. No broker order interface."""
from collections import deque
from dataclasses import dataclass
from .model import Model


@dataclass(frozen=True)
class Limits:
    units: int = 1
    fee_bp: float = 3.
    latency_ms: int = 50
    max_notional: float = 10000.
    loss_limit: float = 100.
    max_trades: int = 50
    warm: int = 200
    max_entry_lag_ms: int = 50
    age_ms: int = 1500
    gap_ms: int = 3000
    max_spread_bp: float = 4.
    max_hold_ms: int = 3000
    cooldown_ms: int = 1000

    def __post_init__(self):
        if not all(type(x) is int and x>0 for x in (self.units,self.latency_ms,
                self.max_trades,self.warm,self.max_entry_lag_ms,self.age_ms,self.gap_ms,self.max_hold_ms,self.cooldown_ms)):
            raise ValueError('Expected positive integer sizes and time limits')
        if not (0<=self.fee_bp<=1000 and 0<self.max_notional<=1e7 and
                0<self.loss_limit<=1e5 and 0<self.max_spread_bp<=100):
            raise ValueError('Invalid paper risk settings')


class Halt(Exception):
    pass


class Engine:
    def __init__(self,limits=Limits(),native=True):
        self.cfg=limits
        self.model=Model(native)
        self.book=None
        self.count=self.duplicates=self.cancelled=self.rejected=self.late=0
        self.ages=deque(maxlen=8192)
        self.reason=''
        self.pending=None
        self.position=None
        self.next_entry=0
        self.net=0.
        self.trades=[]
        self.notices=deque(maxlen=10)
        self.lock=''

    def halt(self,reason):
        self.reason=self.reason or reason
        if self.pending:
            self.cancelled+=1
        self.pending=None
        raise Halt(self.reason)

    def finish(self):
        if self.pending:
            self.cancelled+=1
        self.pending=None
        if self.position:
            self.reason=self.reason or 'Unresolved position at end of observations'

    def _cross(self,side,book):
        levels=book.asks if side>0 else book.bids
        # All or none at the best displayed level. Never assume a deeper quote fill.
        price,qty=levels[0]
        return price if qty>=self.cfg.units else None

    def _pnl(self,price):
        pos=self.position
        gross=pos['side']*(price-pos['entry'])*self.cfg.units/100
        fees=(price+pos['entry'])*self.cfg.units*self.cfg.fee_bp/1e6
        return gross,fees,gross-fees

    def _request(self,side,b,why):
        self.pending=(b.received+self.cfg.latency_ms,side,why,b.received)
        self.notices.append((b.received,'PLAN',why))

    def _execute(self,b,blocked,closing):
        cfg=self.cfg
        due,side,why,decision=self.pending
        if b.received<due or b.sent<due:
            return
        crossing=self._cross(side,b)
        if self.position:
            if crossing is None:
                return
            gross,fees,net=self._pnl(crossing)
            self.net+=net
            spread_cost=(b.ask-b.bid+self.position['entry_spread'])*cfg.units/200
            self.trades.append(dict(**self.position,exit=crossing,exit_ms=b.received,
                                    exit_signal=decision,why=why,gross=gross,fees=fees,net=net,
                                    mid_move=gross+spread_cost,spread_cost=spread_cost))
            self.notices.append((b.received,'EXIT',f'{why} | net {net:+.3f}'))
            self.position=None
            self.next_entry=b.received+cfg.cooldown_ms
            if self.net<=-cfg.loss_limit:
                self.lock='Loss limit'
            if len(self.trades)>=cfg.max_trades:
                self.lock='Trade cap'
        elif (closing or self.lock or blocked or crossing is None or
              crossing*cfg.units>100*cfg.max_notional or b.received-due>cfg.age_ms):
            self.rejected+=1
            self.notices.append((b.received,'CANCEL','Risk, liquidity or timing check'))
            self.next_entry=b.received+cfg.cooldown_ms
        else:
            self.position=dict(entry=crossing,entry_ms=b.received,entry_signal=decision,
                               side=side,entry_spread=b.ask-b.bid)
            self.notices.append((b.received,'LONG' if side>0 else 'SHORT',f'Paper fill {crossing/100:.2f}'))
        self.pending=None

    def ingest(self,b,closing=False):
        if self.reason:
            raise Halt(self.reason)
        cfg=self.cfg
        prev=self.book
        if not -250<=b.received-b.sent<=cfg.age_ms:
            self.halt('Stale tick or clock skew')
        if prev:
            if b.sent<prev.sent or b.received<prev.received:
                self.halt('Time moved backwards')
            if max(b.received-prev.received,b.sent-prev.sent)>cfg.gap_ms:
                self.halt('Quote gap')
            if b.sent==prev.sent and b.bids==prev.bids and b.asks==prev.asks:
                self.duplicates+=1
                return
        self.book=b
        self.count+=1
        wide=20000*(b.ask-b.bid)>cfg.max_spread_bp*(b.ask+b.bid)
        age_ms=b.received-b.sent
        self.ages.append(age_ms)
        late=abs(age_ms)>cfg.max_entry_lag_ms
        self.late+=late
        s=self.model.observe(b)
        if self.pending:
            self._execute(b,wide or late,closing)
        if self.position:
            side=self.position['side']
            mark=b.bid if side>0 else b.ask
            net=self._pnl(mark)[2]
            if self.net+net<=-cfg.loss_limit:
                self.lock='Loss limit'
            if self.pending:
                return
            age=b.received-self.position['entry_ms']
            edge=side*(s.prob-.5)
            why=(self.lock or ('Session end' if closing else 'Time exit' if age>=cfg.max_hold_ms
                    else 'Adverse move' if side*(mark/self.position['entry']-1)<=-.001
                    else 'Signal reversal' if edge<-.05 else ''))
            if why:
                self._request(-side,b,why)
            return
        if self.pending or self.lock or closing or wide or late or s.count<cfg.warm or b.received<self.next_entry:
            return
        side=1 if s.prob>=.68 else -1 if s.prob<=.32 else 0
        if side and side*s.pressure>=.25 and side*s.flow>0:
            price=self._cross(side,b)
            if price and price*cfg.units<=cfg.max_notional*100:
                self._request(side,b,'Buy' if side>0 else 'Sell short')
            else:
                self.rejected+=1

    def snapshot(self):
        s=self.model.stats
        b=self.book
        state=self.lock or ('WARMING UP' if s.count<self.cfg.warm else 'FLAT')
        if self.position:
            state='EXIT PENDING' if self.pending else 'OPEN'
        elif self.pending:
            state='ENTRY PENDING'
        if b and not self.position and not self.pending and not self.lock and abs(self.ages[-1])>self.cfg.max_entry_lag_ms:
            state='ENTRY BLOCKED BY FEED LAG'
        state=self.reason or state
        return dict(engine=self.model.backend,quotes=self.count,duplicates=self.duplicates,
            cancelled=self.cancelled,rejected=self.rejected,state=state,
            labelled=int(s.count),p_up=s.prob,accuracy=s.right/s.count if s.count else None,
            baseline=s.naive/s.count if s.count else None,brier=s.brier/s.count if s.count else None,
            base_brier=s.prior_brier/s.count if s.count else None,
            pressure=s.pressure,depth=s.depth,flow=s.flow,micro=s.micro/100,
            bids=b.bids if b else [],asks=b.asks if b else [],spread=(b.ask-b.bid)/100 if b else None,
            server_age_ms=b.received-b.sent if b else None,net=self.net,
            late_quotes=self.late,age_p99_ms=sorted(self.ages)[int(.99*len(self.ages))] if b else None,
            mid_move=sum(t['mid_move'] for t in self.trades),
            spread_cost=sum(t['spread_cost'] for t in self.trades),
            fees=sum(t['fees'] for t in self.trades),
            completed=len(self.trades),wins=sum(t['net']>0 for t in self.trades),
            unresolved=bool(self.position),open_position=self.position,events=list(self.notices))
