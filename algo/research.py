"""Walk forward on whole sessions, including zero-return days."""
import numpy as np
from .signals import Journal, METHODS, WARM


def summarize(days,trades):
    returns = {r['day']:r['bp']/10000 for r in trades}
    arr = np.array([returns.get(d,0.) for d in days])
    curve = np.cumprod(np.r_[1.,1+arr])
    dd = curve / np.maximum.accumulate(curve) - 1
    # 10-session moving block bootstrap. Descriptive only, no multiple-testing correction.
    ci = None
    if len(arr)>=40 and trades:
        rng = np.random.default_rng(121)
        means = np.convolve(arr,np.ones(10)/10,mode='valid')
        boot = rng.choice(means,size=(2000,len(days)//10)).mean(axis=1)
        ci = (10000*np.quantile(boot,[.025,.975])).tolist()
    n = len(trades)
    return dict(n=n, win=100*sum(arr>0).item()/n if n else None,
                net=100*(curve[-1]-1),dd=100*dd.min(), avg=arr.sum()*10000/n if n else None,
                ci=ci,curve=((curve[1:]-1)*100).tolist(),
                reasons={k:sum(t['reason']==k for t in trades) for k in sorted({t['reason'] for t in trades})})


def replay(days,cost=3.,risk=25.,start=None):
    bot = Journal(cost,risk)
    logs = {k:[] for k in METHODS}
    sessions,notes = [],[]
    for d,bars in days.items():
        ready = len(bot.samples)>=WARM
        trades,note = bot.step(d,bars)
        if (start and d>=start) or (not start and ready):
            sessions.append(d)
            notes.append(note)
            for k,t in trades.items():
                logs[k].append(t)
    if not sessions:
        raise ValueError('No evaluation sessions. Supply more history or set --start.')
    metrics = {k:summarize(sessions,v) for k,v in logs.items()}
    return dict(days=sessions,cost=cost,risk=risk,metrics=metrics,trades=logs,notes=notes,
                training=len(days)-len(sessions),first=next(iter(days)))
