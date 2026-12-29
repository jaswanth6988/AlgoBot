"""One paper basket per session. No exchange connection or fill guarantees."""
from .prepare import BASKETS, LEGS

SIZE=65
TAKE=1500
STOP=-1250
BROKER=20
INDEX={k:[(LEGS.index((kind,off)),sign) for kind,off,sign in legs] for k,legs in BASKETS.items()}


def charge(buy,sell,options=True):
    turnover=buy+sell
    taxable=2*BROKER+turnover*((.0003553 if options else .0000183)+.000001+.000000001)
    return 1.18*taxable+sell*(.0015 if options else .0005)+buy*(.00003 if options else .00002)


def accounting(pairs,options=True,slip=None,units=SIZE):
    if slip is None:
        slip=.5 if options else 1.
    gross=fees=impact=0
    for a,b,side in pairs:
        if min(a,b)<=0:
            raise ValueError('Missing price')
        buy,sell=(a,b) if side==1 else (b,a)
        gross+=(sell-buy)*units
        paid=(buy+slip)*units
        got=max(.05,sell-slip)*units
        fees+=charge(paid,got,options)
        impact+=(sell-buy)*units-(got-paid)
    return dict(gross=round(gross,2),fees=round(fees,2),slippage=round(impact,2),
                net=round(gross-impact-fees,2))


def result(pairs,options,reason,exited):
    return dict(**accounting(pairs,options),stress=accounting(pairs,options,1 if options else 2)['net'],
                reason=reason,exit_minute=exited)


def option_trade(row,action,take=TAKE,stop=STOP):
    legs=INDEX[action]
    prices=row['prices']
    start=prices['610']
    if any(start[j]<=0 for j,_ in legs):
        return dict(status='NO ENTRY')
    pending=''
    for t in range(615,906,5):
        mark=prices[str(t)]
        if any(mark[j]<=0 for j,_ in legs):
            continue
        pairs=[(start[j],mark[j],side) for j,side in legs]
        if pending or t==905:
            return dict(status='CLOSED',**result(pairs,True,pending or 'Time',t))
        pnl=accounting(pairs)['net']
        if pnl>=take or pnl<=stop:
            pending='Target' if pnl>=take else 'Stop'
    return dict(status='UNRESOLVED')


def label(row,kind):
    if 'skip' in row:
        return row
    if kind=='options':
        outcomes={k:option_trade(row,k) for k in BASKETS}
    else:
        outcomes={name:dict(status='CLOSED',**result([(row['entry'],row['exit'],side)],
                    False,'Day close',None)) for name,side in (('Long',1),('Short',-1))}
    return {k:v for k,v in row.items() if k not in ('prices','entry','exit')}|dict(outcomes=outcomes)
