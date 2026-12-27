"""One decision per day. No model files, broker access or wall clock here."""
from dataclasses import dataclass
from statistics import median
import numpy as np

from .market import clock

WINDOW = 20
WARM = 120
LOOKBACK = 360
EDGE = 0.12
METHODS = ('Opening range', 'Continuation', 'Reversal', 'Ridge', 'Guarded', 'Gap fade')
FEATURES = ('gap', 'move', 'range', 'distance', 'efficiency', 'time',
            'prior trend','unusual move','volatility','direction','relative volume')


@dataclass(frozen=True)
class Setup:
    i: int
    sign: int
    distance: float
    x: tuple
    anchor: str


def setup(history, today, basic=False):
    if len(history)<WINDOW or len(today)<6:
        return None
    past = history[-WINDOW:]
    day_open = today[0].o
    prev = past[-1][-1].c
    typical = median((max(b.h for b in a)-min(b.l for b in a))/a[0].o for a in past)
    scale = day_open*max(typical, .003)
    high = max(b.h for b in today[:3])
    low = min(b.l for b in today[:3])
    for i in range(5, min(len(today),51)):
        c = today[i].c
        side = 1 if c>high else -1 if c<low else 0
        if not side:
            continue
        segment = today[:i+1]
        vol = sum(b.v for b in segment)
        weighted = all(b.v>0 for b in segment)
        anchor = sum((b.h+b.l+b.c)/3*(b.v if weighted else 1) for b in segment)
        anchor /= vol if weighted else len(segment)
        noise = max(.0005, median(abs(a[i].c/a[0].o-1) for a in past))
        move = side*(c-day_open)
        unusual = move/(day_open*noise)
        if not basic and (unusual<1.25 or side*(c-anchor)<=0):
            continue
        travel = sum(abs(b.c-b.o) for b in segment)
        usual_vol = median(sum(b.v for b in a[:i+1]) for a in past) if weighted else 0
        x = (side*(day_open-prev)/scale, move/scale, (high-low)/scale,
             side*(c-anchor)/scale, move/max(travel,scale*.01), i/50,
             side*(prev-past[-6][-1].c)/scale, unusual, typical*100, side,
             vol/usual_vol-1 if usual_vol else 0.)
        return Setup(i,side,.35*scale,x,'VWAP' if weighted else 'time average')
    return None


def gap_fade(history, bars):
    """Trade a large opening gap only after a 15-minute counter-move."""
    if len(history)<WINDOW or len(bars)<3:
        return None
    o = bars[0].o
    gap = o-history[-1][-1].c
    typical = median((max(b.h for b in a)-min(b.l for b in a))/a[0].o for a in history[-WINDOW:])
    scale = o*max(typical,.003)
    if abs(gap)<.5*scale or gap*(bars[2].c-o)>=0 or abs(bars[2].c-o)>=abs(gap):
        return None
    return Setup(2, -1 if gap>0 else 1, .35*scale, (), 'gap')


def simulate(day, bars, signal, direction, cost, risk):
    """cost in basis points per side. risk is budget in bp of virtual equity."""
    s = signal
    side = s.sign*direction
    k = s.i+2  # a full bar for data arrival and decision
    row = dict(day=day, signal=clock(s.i+1), entry_time=clock(k),
               side='LONG' if side==1 else 'SHORT', state='PENDING',
               distance=s.distance, anchor=s.anchor)
    if k>=len(bars):
        return row
    price = bars[k].o
    unit = s.distance
    stop = price-side*unit
    target = price+side*2*unit
    exposure = min(1., risk/(unit/price*10000+2*cost))
    row.update(state='OPEN', entry=price, initial_stop=stop, stop=stop,
               target=target, exposure=exposure)
    for i in range(k,min(len(bars),73)):
        b = bars[i]
        adverse, favorable = (b.l,b.h) if side==1 else (b.h,b.l)
        if side*(b.o-stop)<=0:
            out, reason = b.o,'gap stop'
        elif side*(b.o-target)>=0:
            out, reason = target,'target'
        elif i==72:  # 15:15 IST open
            out, reason = b.o,'time'
        elif side*(adverse-stop)<=0:
            out, reason = stop,'stop' if stop==row['initial_stop'] else 'trailing stop'
        elif side*(favorable-target)>=0:
            out, reason = target,'target'
        else:
            # Trail only after a completed close, effective NEXT bar.
            if side*(b.c-price)>=unit:
                stop = side*max(side*stop,side*b.c-unit)
                row['stop'] = stop
            continue
        points = side*(out-price)
        net = points-(price+out)*cost/10000
        row.update(state='CLOSED',exit_bar=clock(i),exit=out,reason=reason,
                   points=points, net_points=net, r=net/unit, bp=net/price*10000*exposure)
        break
    return row


def predict(samples, x):
    """Multi-output regularized linear regression on net stop multiples."""
    if len(samples)<WARM:
        return None
    a = np.asarray(samples[-LOOKBACK:],dtype=float)
    X,Y = a[:,:-2],a[:,-2:]
    mu,std = X.mean(axis=0), X.std(axis=0).clip(.05)
    X = ((X-mu)/std).clip(-3,3)
    q = ((np.asarray(x)-mu)/std).clip(-3,3)
    center = X.mean(axis=0)
    X -= center
    beta = np.linalg.solve(X.T@X + 80*np.eye(X.shape[1]), X.T@(Y-Y.mean(axis=0)))
    return (Y.mean(axis=0)+(q-center)@beta).tolist()


def decide(history, day, bars, samples, track, cost, risk):
    """track contains only prior hypothetical Ridge trades, including skipped ones."""
    result = {}
    note = dict(day=day,state='WAIT',reason='No qualifying break')
    fade = gap_fade(history,bars)
    if fade:
        result['Gap fade'] = simulate(day,bars,fade,1,cost,risk)
    plain = setup(history,bars,True)
    if plain:
        result[METHODS[0]] = simulate(day,bars,plain,1,cost,risk)
    s = setup(history,bars)
    if not s:
        return result,note,None
    estimates = predict(samples,s.x)
    note.update(signal=clock(s.i+1), anchor=s.anchor, scores=estimates,
                reason='Training' if estimates is None else 'Low estimated edge')
    both = [simulate(day,bars,s,sign,cost,risk) for sign in (1,-1)]
    result.update(zip(METHODS[1:3],both))
    if estimates and max(estimates)>=EDGE:
        j = int(estimates[1]>estimates[0])
        pick = dict(both[j],style=METHODS[j+1],score=estimates[j])
        result['Ridge'] = pick
        # Require positive rolling evidence, not just a high point estimate.
        recent = np.asarray(track[-80:])
        if len(recent)>=40 and recent.mean()>recent.std(ddof=1)/np.sqrt(len(recent)):
            result['Guarded'] = pick
            note.update(pick)
            if pick['state']!='CLOSED':
                note['reason']='Passed model and historical checks'
        else:
            note['reason']='Insufficient recent net performance'
    label = (*s.x,both[0]['r'],both[1]['r']) if all(t['state']=='CLOSED' for t in both) else None
    return result,note,label


class Journal:
    def __init__(self,cost=3.,risk=25.):
        if not (0<=cost<=100 and 0<risk<=100):
            raise ValueError('Expected cost 0–100 bp and risk >0 to 100 bp')
        self.cost,self.risk = cost,risk
        self.history,self.samples,self.track = [],[],[]
        self.last = ''

    def step(self, day, bars, commit=True):
        if day<=self.last or (commit and len(bars)!=75):
            raise ValueError('Sessions must be complete, unique and increasing')
        trades,note,label = decide(self.history,day,bars,self.samples,self.track,self.cost,self.risk)
        if commit:
            if 'Ridge' in trades:
                self.track.append(trades['Ridge']['bp'])
            if label:
                self.samples.append(label)
            self.history = self.history[-19:]+[bars]
            self.last = day
        return trades,note
