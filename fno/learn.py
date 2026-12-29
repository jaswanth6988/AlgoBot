"""Fit regularised win and profit models, select on early 2025, test once on later days."""
import math
from collections import Counter
from statistics import stdev
import numpy as np

from .prepare import BASKETS,OFEATURES,FFEATURES
from .paper import label

VALIDATION='2025-01-01'
HOLDOUT='2025-07-01'
RULES={'options':['Call','Put','Bull put','Bear call','Straddle','Condor','Momentum',
                  'Reversal','Trend spread','Fade spread'],
       'futures':['Long','Short','Momentum','Reversal','Trend 10','Fade 10','OI trend']}
LEARNED=['ML profit','ML selective','ML 60','ML 80']


def fit(rows,kind):
    return fit_before(rows,kind,HOLDOUT)


def fit_before(rows,kind,cutoff):
    # A later cutoff is used only by the separate expanding-window experiment.
    rows=[r for r in rows if 'skip' not in r]
    if not rows or any(r['day']>=cutoff for r in rows):
        raise ValueError('Training must end before the reserved period')
    actions=list(BASKETS) if kind=='options' else ['Long','Short']
    models={}
    for action in actions:
        use=[r for r in rows if r['outcomes'][action]['status']=='CLOSED']
        if len(use)<60:
            raise ValueError('At least 60 completed training labels required per action')
        x=np.array([r['x'] for r in use],dtype=float)
        y=np.array([r['outcomes'][action]['net'] for r in use],dtype=float)
        center=x.mean(axis=0)
        scale=x.std(axis=0)
        scale[scale<1e-10]=1
        a=np.column_stack([np.ones(len(use)),np.clip((x-center)/scale,-3.,3.)])
        penalty=np.eye(a.shape[1])*len(use)*.15
        penalty[0,0]=1e-6
        coeff=np.linalg.solve(a.T@a+penalty,a.T@y)
        beta=np.zeros(a.shape[1])
        for _ in range(15):
            p=1/(1+np.exp(-np.clip(a@beta,-25,25)))
            hess=a.T@(a*(p*(1-p))[:,None])+penalty
            step=np.linalg.solve(hess,a.T@(p-(y>0))+penalty@beta)
            beta-=step
            if np.linalg.norm(step)<1e-9:
                break
        models[action]=dict(n=len(use),center=center.tolist(),scale=scale.tolist(),
                            win=beta.tolist(),profit=coeff.tolist())
    return dict(kind=kind,models=models,features=OFEATURES if kind=='options' else FFEATURES,
                first=rows[0]['day'],last=rows[-1]['day'],n=len(rows))


def predict(model,x):
    out={}
    for action,m in model['models'].items():
        if len(x)!=len(m['center']) or not all(map(math.isfinite,x)):
            raise ValueError('Incomplete model input')
        a=[1]+[min(3,max(-3,(v-u)/s)) for v,u,s in zip(x,m['center'],m['scale'])]
        z=sum(w*b for w,b in zip(m['win'],a))
        ev=sum(w*b for w,b in zip(m['profit'],a))
        out[action]=dict(p=1/(1+math.exp(-min(25,max(-25,z)))),ev=ev)
    return out


def decide(rule,kind,x,scores):
    if rule in LEARNED:
        cutoff={'ML profit':0,'ML selective':.50,'ML 60':.60,'ML 80':.80}[rule]
        choices=[a for a,s in scores.items() if s['p']>=cutoff and s['ev']>0]
        return max(choices,key=lambda a:scores[a]['ev']) if choices else None
    if rule in scores:
        return rule
    if rule not in RULES[kind]:
        raise ValueError('Unknown policy')
    trend=x[5] if kind=='options' else x[0]
    if rule in ('Trend 10','Fade 10'):
        trend=x[2]
    if rule=='OI trend' and x[10]<=0:
        return None
    if rule in ('Reversal','Fade spread','Fade 10'):
        trend=-trend
    if not trend:
        return None
    if kind=='futures':
        return 'Long' if trend>0 else 'Short'
    if rule in ('Trend spread','Fade spread'):
        return 'Bull put' if trend>0 else 'Bear call'
    return 'Call' if trend>0 else 'Put'


def simulate(rows,model,rule):
    runs=[]
    for row in rows:
        item={'day':row['day']}
        if 'skip' in row:
            runs.append(item|dict(status='SKIP',reason=row['skip']))
            continue
        scores=predict(model,row['x'])
        action=decide(rule,model['kind'],row['x'],scores)
        if not action:
            runs.append(item|dict(status='SKIP',reason='Filter'))
            continue
        runs.append(item|dict(action=action,expiry=row['expiry'],strike=row.get('strike'),
                  p=round(scores[action]['p'],5),ev=round(scores[action]['ev'],2))|row['outcomes'][action])
    return runs


def wilson(k,n):
    if not n:
        return [None,None]
    z=1.96
    q=k/n
    mid=q+z*z/(2*n)
    dev=z*math.sqrt((q*(1-q)+z*z/(4*n))/n)
    return [(mid-dev)/(1+z*z/n),(mid+dev)/(1+z*z/n)]


def summarize(runs):
    closed=[r for r in runs if r['status']=='CLOSED']
    vals=[r['net'] for r in closed]
    sample=[r.get('net',0.) for r in runs]
    n=len(vals)
    wins=sum(x>0 for x in vals)
    gross_wins=sum(x for x in vals if x>0)
    gross_losses=-sum(x for x in vals if x<0)
    total=peak=drawdown=0.
    for x in vals:
        total+=x
        peak=max(peak,total)
        drawdown=max(drawdown,peak-total)
    unresolved=sum(r['status']=='UNRESOLVED' for r in runs)
    stress=round(sum(r['stress'] for r in closed),2)
    return dict(days=len(runs),closed=n,wins=wins,missed=len(runs)-n-unresolved,
        unresolved=unresolved,win_rate=wins/n if n else None,interval=wilson(wins,n),
        profit_factor=round(gross_wins/gross_losses,3) if gross_losses else None,
        net=round(total,2),stress=stress,drawdown=round(drawdown,2),
        avg=round(total/n,2) if n else None,worst=min(vals,default=None),
        fees=round(sum(r['fees'] for r in closed),2),slippage=round(sum(r['slippage'] for r in closed),2),
        gross=round(sum(r['gross'] for r in closed),2),
        score=round((total/len(sample)-stdev(sample)/math.sqrt(len(sample))),4)
              if len(sample)>1 and not unresolved else None,
        reasons=dict(Counter(r.get('reason',r['status']) for r in runs)))


def evaluate(rows,kind,extra=()):
    labelled=[label(r,kind) for r in rows]
    train=[r for r in labelled if r['day']<VALIDATION]
    val=[r for r in labelled if VALIDATION<=r['day']<HOLDOUT]
    test=[r for r in labelled if r['day']>=HOLDOUT]
    if not val or not test:
        raise ValueError('Incomplete chronological split')
    original=fit(train,kind)
    rules=RULES[kind]+LEARNED
    vs={rule:summarize(simulate(val,original,rule)) for rule in rules}
    candidates=[r for r in rules if vs[r]['closed']>=20 and vs[r]['score'] is not None]
    if not candidates:
        raise ValueError('Insufficient eligible validation records')
    chosen=max(candidates,key=lambda r:vs[r]['score'])
    learned=[r for r in LEARNED if r in candidates]
    ml=max(learned,key=lambda r:vs[r]['score']) if learned else 'ML profit'
    model=fit(train+val,kind)
    detail={r:simulate(test,model,r) for r in rules}
    result={r:summarize(items) for r,items in detail.items()}
    summary=dict(kind=kind,train_sessions=len(train),valid_sessions=len(val),test_sessions=len(test),
          train_through=train[-1]['day'],test_start=test[0]['day'],test_end=test[-1]['day'],
          pick=chosen,ml_pick=ml,validation=vs,holdout=result,journal=detail[chosen],
          ml_journal=detail[ml],skips=dict(Counter(r['skip'] for r in rows if 'skip' in r)),
          model=model)
    if extra:
        observations=[label(r,kind) for r in extra if r['day']>=HOLDOUT]
        summary['other_weekdays']={r:summarize(simulate(observations,model,r)) for r in rules}
    return summary
