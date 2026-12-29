"""Rebuild the NIFTY report locally from the pinned sources."""
import argparse
import json
from pathlib import Path
from .prepare import prepare
from .learn import evaluate
from .checks import uncertainty,sensitivity,subperiods,entry_cap
from .paper import BASKETS, SIZE, TAKE, STOP


def report(data):
    opt=data['options']
    primary=[r for r in opt if not r.get('secondary')]
    other=[r for r in opt if r.get('secondary')]
    out=dict(version=1,market='NSE NIFTY',route='paper only',
        protocol=dict(size=SIZE,take=TAKE,stop=STOP,baskets=BASKETS),
        inputs=dict(futures=data['future_meta'],option_days=len(opt),primary=len(primary),
        secondary=len(other),option_rows=sum(r['source_rows'] for r in opt),
        option_start=min(r['day'] for r in opt),option_end=max(r['day'] for r in opt)),
        futures=evaluate(data['futures'],'futures'),options=evaluate(primary,'options',other))


    for kind in ('futures','options'):
        result=out[kind]
        result['block_interval']=uncertainty(result['ml_journal'])
        result['quarters']=subperiods(result['ml_journal'])
    out['options']['capped']=entry_cap(primary,out['options']['ml_journal'])
    if other:
        out['sensitivity']=sensitivity(opt)
    return out


def write(data,target):
    output=report(data)
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(json.dumps(output,separators=(',',':'),allow_nan=False)+'\n')
    print(output['inputs'])
    for k in ['futures','options']:
        v=output[k]
        print(k,v['pick'],v['ml_pick'],v['skips'])
        for policy,m in v['holdout'].items():
            print(policy,m['closed'],m['unresolved'],round(100*(m['win_rate'] or 0),2),
                  m['net'],m['stress'],m['drawdown'])
    return output


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache',type=Path,default=Path('out/fno/data'))
    p.add_argument('--download',action='store_true',help='fetch missing files from pinned GitHub revisions')
    p.add_argument('--output',type=Path,default=Path('out/fno/report.json'))
    args=p.parse_args()
    write(prepare(args.cache,args.download),args.output)


if __name__=='__main__':
    main()
