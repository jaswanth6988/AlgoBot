"""Stress the same method on different days. Never choose parameters on these checks."""
import numpy as np
from .learn import HOLDOUT,VALIDATION,fit,summarize,simulate
from .paper import BASKETS,option_trade


def sensitivity(all_rows):
    # New outcome definitions use all early dates and ONLY the separate Tue/Thu/Fri check.
    profiles=[]
    rows=sorted([r for r in all_rows if r['day']<HOLDOUT or r.get('secondary')],key=lambda r:r['day'])
    for take,stop in [(600,-1500),(1200,-1200),(1500,-1250)]:
        labelled=[r if 'skip' in r else dict(day=r['day'],expiry=r['expiry'],strike=r['strike'],x=r['x'],
            outcomes={k:option_trade(r,k,take,stop) for k in BASKETS}) for r in rows]
        train=[r for r in labelled if r['day']<HOLDOUT]
        test=[r for r in labelled if r['day']>=HOLDOUT]
        model=fit(train,'options')
        scores={r:summarize(simulate(test,model,r)) for r in ['ML profit','ML selective','ML 60','ML 80']}
        profiles.append(dict(take=take,stop=stop,training_days=len(train),test_days=len(test),scores=scores))
    return profiles


def uncertainty(entries):
    # Five consecutive decision dates per block, including zero-return no-trade dates.
    if any(e['status']=='UNRESOLVED' for e in entries):
        return None
    amounts=np.array([e.get('net',0.) for e in entries])
    rng=np.random.default_rng(7294)
    positions=rng.integers(0,len(entries),size=(5000,(len(entries)+4)//5))
    blocks=((positions[:,:,None]+np.arange(5))%len(entries)).reshape((5000,-1))[:,:len(entries)]
    total=amounts[blocks].sum(axis=1)
    return [round(float(x),2) for x in np.quantile(total,[.025,.975])]


def subperiods(entries):
    out={}
    for row in entries:
        d=row['day']
        k=d[:4]+' Q'+str((int(d[5:7])-1)//3+1)
        out.setdefault(k,[]).append(row)
    return {k:summarize(r) for k,r in out.items()}


def entry_cap(rows,primary):
    """Preserve the original model and result. Overlay only the forward debit cap."""
    from .paper import INDEX,SIZE
    index={r['day']:r for r in rows}
    capped=[]
    for r in primary:
        if r.get('action') and r['status']!='NO ENTRY':
            prices=index[r['day']]['prices']['610']
            amount=sum(SIZE*(prices[j]+.5) for j,sign in INDEX[r['action']] if sign>0)
            if amount>25000:
                capped.append(dict(day=r['day'],status='SKIP',reason='Premium cap'))
                continue
        capped.append(r)
    return dict(stats=summarize(capped),journal=capped,block_interval=uncertainty(capped),
                quarters=subperiods(capped))
