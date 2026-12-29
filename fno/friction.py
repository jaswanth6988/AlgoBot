"""Reprice the frozen decisions at different costs without changing their exit times."""
import argparse
from collections import Counter
import json
from pathlib import Path

from .paper import INDEX, accounting, SIZE
from .source import BASE, observations, verify


def price_pairs(path, record):
    series,_=observations(path)
    expiry=int(record['expiry'])
    from .prepare import LEGS
    pairs=[]
    for j,sign in INDEX[record['action']]:
        kind,offset=LEGS[j]
        key=expiry,record['strike']+offset
        side=int(kind=='PE')
        pairs.append((series[610][key][side],series[record['exit_minute']][key][side],sign))
    return pairs


def stress(trades):
    def net(slip):
        marks=[accounting(pairs,slip=slip)['net'] for pairs in trades]
        return dict(net=round(sum(marks),2),wins=sum(v>0 for v in marks))
    low,high=0.,3.
    if net(low)['net']<=0 or net(high)['net']>=0:
        raise ValueError('No break-even in the tested range')
    for _ in range(32):
        trial=(low+high)/2
        if net(trial)['net']>0:
            low=trial
        else:
            high=trial
    return dict(round_trips=sum(len(t) for t in trades),units=SIZE,
                break_even_per_fill=round(high,4),cushion=round(high-.5,4),
                scenarios={str(s):net(s) for s in [0,.5,.60,.70,.75,1.,1.5]})


def run(cache):
    report=json.loads((BASE/'report.json').read_text())
    latest=json.loads((BASE/'latest.json').read_text())
    ledger=report['options']['capped']['journal']+latest['extra']
    from .latest import HASHES
    hashes=json.loads((BASE/'options.lock.json').read_text())|HASHES
    trades=[]
    counts=Counter()
    for r in ledger:
        if r['status']!='CLOSED':
            continue
        path=cache/(r['day']+'.json.gz')
        verify(path.read_bytes(),hashes[r['day']])
        pairs=price_pairs(path,r)
        if accounting(pairs)['net']!=r['net']:
            raise ValueError('Original fill mismatch on '+r['day'])
        trades.append(pairs)
        counts[r['action']]+=1
    result=stress(trades)
    if result['scenarios']['1.0']['net']!=latest['stats']['stress']:
        raise ValueError('Stress mismatch')
    return dict(baskets=dict(counts),**result)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache',type=Path,default=Path('out/fno/data'))
    p.add_argument('--output',type=Path,default=Path('out/fno/friction.json'))
    args=p.parse_args()
    data=run(args.cache)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(data,indent=2,allow_nan=False)+'\n')
    print(data)
