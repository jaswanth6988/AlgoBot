"""Extract only the observations used by the frozen NIFTY paper protocol."""
from datetime import date
import json
import math
from statistics import median
from .source import option_paths,observations,futures

# (option type, strike relative to selected ATM, signed lots)
BASKETS={
 'Call': [('CE',0,1)],
 'Put': [('PE',0,1)],
 'Bull put': [('PE',-100,-1),('PE',-200,1)],
 'Bear call': [('CE',100,-1),('CE',200,1)],
 'Straddle': [('CE',0,1),('PE',0,1)],
 'Condor': [('CE',100,-1),('CE',200,1),('PE',-100,-1),('PE',-200,1)]
}
LEGS=list(dict.fromkeys((k,o) for legs in BASKETS.values() for k,o,_ in legs))
OFEATURES=['Monday','Days to expiry','Spot vs strike','Early trend','Late trend','Morning trend',
           'Absolute move','Straddle / spot','Put-call skew','Wing curvature','Parity residual',
           'Premium change','Trend acceleration','Trend × near expiry']
FFEATURES=['One day','Three day','Ten day','Twenty day','Range','Body','Close in range',
           'Overnight gap','Five-day volatility','Twenty-day volatility','Open interest change',
           'Relative volume','Days to expiry','Calendar spread','Range expansion','Price × OI']


def spot_at(g):
    vals=[s for c,p,s in g.values() if s>0]
    if not vals or max(vals)-min(vals)>1:
        raise ValueError('inconsistent spot')
    return median(vals)


def feature_snapshot(day,groups):
    # Never inspect any data later than 10:00 to select contracts or features.
    first,mid,signals=[groups[t] for t in (560,580,600)]
    s0,s1,s=map(spot_at,(first,mid,signals))
    ex=min(e for e,k in signals if e>int(day.replace('-','')))
    expiry=date.fromisoformat(f'{str(ex)[:4]}-{str(ex)[4:6]}-{str(ex)[6:]}')
    dt=date.fromisoformat(day)
    dte=(expiry-dt).days
    if not 1<=dte<=7:
        raise ValueError('no weekly expiry')
    atm=math.floor(s/50+.5)*50
    c,p,_=signals[ex,atm]
    c0,p0,_=first[ex,atm]
    up=signals[ex,atm+100][0]
    down=signals[ex,atm-100][1]
    wings=signals[ex,atm+200][0]+signals[ex,atm-200][1]
    if min(c,p,c0,p0,up,down,signals[ex,atm+200][0],signals[ex,atm-200][1])<=0:
        raise ValueError('missing feature premiums')
    total=c+p
    a=s1/s0-1
    b=s/s1-1
    move=s/s0-1
    x=[int(dt.weekday()==0),dte,(s-atm)/50,a,b,move,abs(move),total/s,
       (down-up)/total,wings/total,(c-p+atm-s)/s,total/(c0+p0)-1,b-a,move/dte]
    return ex,atm,x


def compress_day(day,path):
    return compress_groups(day,*observations(path))


def compress_groups(day,groups,count):
    try:
        ex,atm,x=feature_snapshot(day,groups)
    except (KeyError,ValueError) as exc:
        return dict(day=day,source_rows=count,skip='missing signal quote' if isinstance(exc,KeyError) else str(exc))
    prices={}
    for t in range(610,906,5):
        g=groups.get(t,{})
        prices[str(t)]=[max(0,g.get((ex,atm+o),(0,0))[int(kind=='PE')]) for kind,o in LEGS]
    return dict(day=day,expiry=str(ex),strike=atm,x=x,prices=prices,source_rows=count)


def future_samples(daily):
    calendar=sorted(daily)
    bars=[daily[d][min(daily[d])] for d in calendar]
    # Measure changes within the same contract to suppress artificial roll returns.
    returns=[0.]
    for prev,b in zip(bars,bars[1:]):
        old=daily[prev.day].get(b.expiry)
        returns.append(b.close/old.close-1 if old else None)
    import statistics as st
    out=[]
    for i in range(20,len(bars)-1):
        b=bars[i]
        d=b.day
        next_day=calendar[i+1]
        # Always choose the nearest *unexpired after today's close* contract.
        ex=min(e for e in daily[d] if e>d)
        target=daily[next_day].get(ex)
        if not target or None in returns[i-19:i+1]:
            continue
        previous=daily[bars[i-1].day][b.expiry]
        fwd=daily[d][sorted(daily[d])[1]]
        past=bars[i-19:i+1]
        spread=b.high-b.low
        if spread<=0:
            continue
        ret=returns[i-19:i+1]
        oi=b.oi_change/max(b.oi-b.oi_change,1)
        features=[ret[-1],sum(ret[-3:]),sum(ret[-10:]),sum(ret),spread/b.close,
                  (b.close-b.open)/b.open,(b.close-b.low)/spread,b.open/previous.close-1,
                  st.pstdev(ret[-5:]),st.pstdev(ret),oi,b.volume/median([c.volume for c in past]),
                  (date.fromisoformat(b.expiry)-date.fromisoformat(d)).days,fwd.close/b.close-1,
                  spread/median([c.high-c.low for c in past]),ret[-1]*oi]
        out.append(dict(day=next_day,decision=d,expiry=ex,x=features,entry=target.open,exit=target.close))
    return out


def prepare(folder,download=False,progress=print):
    daily,meta=futures(folder,download)
    fs=future_samples(daily)
    opts=[]
    for i,(day,path) in enumerate(option_paths(folder,download)):
        if i%25==0:
            progress(f'Checking option session {i+1} · {day}')
        opts.append(compress_day(day,path))
    for i,(day,path) in enumerate(option_paths(folder,download,other=True)):
        if i%25==0:
            progress(f'Checking other weekdays {i+1} · {day}')
        opts.append(compress_day(day,path)|dict(secondary=True))
    return dict(futures=fs,options=opts,future_meta=meta)


if __name__=='__main__':
    from pathlib import Path
    import sys
    data=prepare(Path(sys.argv[1]))
    Path(sys.argv[2]).write_text(json.dumps(data,separators=(',',':'),allow_nan=False))
