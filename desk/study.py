"""Causal session features, two supervised forecasts and executable paper timelines."""
from dataclasses import dataclass
from statistics import median
import numpy as np
from algo.market import clock

METHODS = ('Strength','All nights','Forecast','Filtered','Morning','Late')
REASONS = {
    'Strength':'15:05 gain above 0.40% since open',
    'All nights':'Unconditional overnight control',
    'Forecast':'Net win estimate ≥55% and positive expected gain',
    'Filtered':'Strength and both forecast checks',
    'Morning':'Follow the first 30 minutes if the move exceeds 0.30%',
    'Late':'Follow the move to 09:45 from the prior 15:05 if above 0.50% in magnitude',
}
FEATURES = ('session','opening gap','first half hour','last hour','location',
            'range','five-day move','twenty-day move','volatility','weekday end')
WARM = 160


@dataclass(frozen=True)
class Observation:
    x: tuple
    size_bp: float


def vector(history, bars, weekday):
    """At 15:05, 70 five-minute candles have finished. Do not read later bars."""
    if len(history)<20 or len(bars)<70:
        return None
    region = bars[:70]
    start,mark = region[0].o,region[-1].c
    hi,lo = max(b.h for b in region),min(b.l for b in region)
    past = history[-20:]
    width = median((max(b.h for b in d[:70])-min(b.l for b in d[:70]))/d[0].o for d in past)
    x = (mark/start-1,start/past[-1][69].c-1,region[5].c/start-1,
         mark/region[57].c-1,(mark-lo)/max(hi-lo,.0001),(hi-lo)/start,
         mark/past[-5][69].c-1,mark/past[0][69].c-1,width,float(weekday==4))
    return Observation(x,max(50.,width*1e4))


def sigmoid(z):
    return 1/(1+np.exp(-np.clip(z,-28,28)))


def estimate(samples, x, cost):
    """Fit only on the last 500 completed nights. Columns are features, entry and exit."""
    if len(samples)<WARM:
        return None
    a = np.asarray(samples[-500:],dtype=float)
    raw,entry,out = a[:,:-2],a[:,-2],a[:,-1]
    target = (out/entry-1)*10000 - cost*(1+out/entry)
    win = (target>0).astype(float)
    mean,std = raw.mean(0),np.maximum(raw.std(0),1e-5)
    z = np.column_stack([np.ones(len(raw)),np.clip((raw-mean)/std,-3,3)])
    q = np.r_[1.,np.clip((np.asarray(x)-mean)/std,-3,3)]
    reg = np.diag([.001]+[45.]*len(x))
    beta = np.zeros(len(q))
    for _ in range(7):
        p = sigmoid(z@beta)
        hessian = z.T@(z*(p*(1-p))[:,None])+reg
        beta += np.linalg.solve(hessian,z.T@(win-p)-reg@beta)
    coef = np.linalg.solve(z.T@z+3*reg,z.T@target.clip(-300,300))
    contrib = beta[1:]*q[1:]
    return dict(prob=float(sigmoid(q@beta)),edge=float(q@coef),base=float(win.mean()),
                train=len(raw),drivers={FEATURES[j]:float(contrib[j]) for j in np.argsort(-abs(contrib))[:3]})


def qualifies(obs,model,method):
    strong = obs.x[0]>.004
    passed = bool(model and model['prob']>=.55 and model['edge']>0)
    return {'All nights':True, 'Strength':strong, 'Filtered':strong and passed,
            'Forecast':passed}[method]


def scale(obs,cost,risk):
    return min(1.,risk/(2*obs.size_bp+2*cost))


def training(days,cost):
    """Get per-day features and forecasts. Outcomes for day i are appended at i+1."""
    from datetime import date
    dates = list(days)
    bars = list(days.values())
    samples,rows = [],[]
    for i,(d,today) in enumerate(days.items()):
        if i<20:
            rows.append((None,None))
            continue
        if i>20:
            samples.append((*rows[-1][0].x,bars[i-1][71].o,today[2].o))
        obs = vector(bars[i-20:i],today,date.fromisoformat(d).weekday())
        rows.append((obs,estimate(samples,obs.x,cost) if obs else None))
    return rows


def pnl(side,entry,out,cost,exposure):
    gross = side*(out/entry-1)*1e4
    return (gross-cost*(1+out/entry))*exposure


def evaluate(days,begin,end,cost=3.,risk=25.,trained=None):
    """Independent sleeves. No overlapping positions in a sleeve."""
    if not (0<=cost<=100 and 0<risk<=100):
        raise ValueError('Use 0–100 bp of cost and 1–100 bp of risk.')
    dates = list(days)
    if dates!=sorted(dates) or any(len(v)!=75 for v in days.values()):
        raise ValueError('Expected sorted, complete sessions')
    ix = [i for i,d in enumerate(dates) if begin<=d<=end and i>=20]
    if len(ix)<2:
        raise ValueError('Need at least 20 earlier sessions and two dates inside the window.')
    rows = trained if trained is not None else training(days,cost)
    series = list(days.values())
    events = {name:[] for name in METHODS}
    forecasts,explain = [],{}
    for i in ix:
        d = dates[i]
        today = series[i]
        obs,model = rows[i]
        exposure = scale(obs,cost,risk)
        move = today[5].c/today[0].o-1
        gapmove = today[5].c/series[i-1][69].c-1
        explain[d] = dict(change=obs.x[0],width=obs.size_bp,forecast=model,exposure=exposure)
        if i<ix[-1] and model:
            outcome = pnl(1,today[71].o,series[i+1][2].o,cost,1)>0
            forecasts.append((model['prob'],model['base'],int(outcome)))
        for method in METHODS:
            if method=='Morning':
                if abs(move)<=.003:
                    continue
                k,j,exit_i,side,signal = 7,71,i,1 if move>0 else -1,6
            elif method=='Late':
                if abs(gapmove)<=.005:
                    continue
                k,j,exit_i,side,signal = 65,71,i,1 if gapmove>0 else -1,6
            else:
                if i==ix[-1] or not qualifies(obs,model,method):
                    continue
                k,j,exit_i,side,signal = 71,2,i+1,1,70
            price,out = today[k].o,series[exit_i][j].o
            delayed = series[exit_i][j+1].o if exit_i!=i else out
            event = dict(day=d,exit_day=dates[exit_i],side='LONG' if side>0 else 'SHORT',
                         signal=clock(signal),entered=clock(k),exited=clock(j),
                         entry=price,exit=out,exposure=exposure,
                         points=side*(out-price),bp=pnl(side,price,out,cost,exposure),
                         gross=pnl(side,price,out,0,exposure),
                         double=pnl(side,price,out,cost*2,exposure),
                         delay=pnl(side,price,delayed,cost,exposure))
            events[method].append(event)
    sessions=[dates[i] for i in ix]
    return dict(days=sessions,events=events,explain=explain,
                accuracy=score(forecasts),cost=cost,risk=risk,
                metrics=analyze(sessions,events))


def score(pairs):
    if not pairs:
        return None
    p,b,y=np.array(pairs).T
    return dict(n=len(pairs),accuracy=float(np.mean((p>=.5)==y)),
                baseline=float(np.mean((b>=.5)==y)),
                brier=float(np.mean((p-y)**2)),base_brier=float(np.mean((b-y)**2)),
                buckets=[dict(from_pct=i,n=int(mask.sum()),
                      predicted=float(p[mask].mean()),actual=float(y[mask].mean()))
                    for i in range(0,100,10)
                    if (mask:=((p>=i/100)&(p<(i+10)/100))).any()])


def band(values):
    if len(values)<40:
        return None
    # Circular blocks give every day equal inclusion probability.
    rng=np.random.default_rng(72)
    x=np.asarray(values)
    block=np.convolve(np.r_[x,x[:9]],np.ones(10)/10,mode='valid')
    means=rng.choice(block,(4000,len(x)//10)).mean(axis=1)
    return np.quantile(means,[.025,.975]).tolist()


def cumulative(bp):
    return np.cumprod(1+np.asarray(bp)/1e4)


def analyze(sessions,events):
    def daily(name):
        data={t['exit_day']:t['bp'] for t in events[name]}
        return np.array([data.get(d,0.) for d in sessions])
    ref=daily('All nights')
    metrics={}
    for key,items in events.items():
        daily_bp=daily(key)
        a=np.array([t['bp'] for t in items])
        curve=cumulative(daily_bp)
        peak=np.maximum.accumulate(np.r_[1.,curve])[1:]
        loss=a[a<0]
        wins=a[a>0]
        def ret(field):
            return float(np.prod([1+t[field]/10000 for t in items])-1)
        metrics[key]=dict(n=len(a),wins=len(wins),net=ret('bp'),gross=ret('gross'),
            double=ret('double'),delay=ret('delay'),avg=float(a.mean()) if len(a) else None,
            worst=float(min(a)) if len(a) else None,
            win=len(wins)/len(a) if len(a) else None,
            pf=float(wins.sum()/-loss.sum()) if len(loss) else None,
            drawdown=float((curve/peak-1).min()),curve=(curve-1).tolist(),
            daily=daily_bp.tolist(),ci=band(daily_bp) if len(a) else None,
            paired=band(daily_bp-ref) if len(a) else None)
    return metrics


def verdict(m):
    return (m['n']>=40 and m['double']>0 and m['delay']>0 and m['ci'] is not None
            and m['ci'][0]>0 and m['paired'][0]>0)
