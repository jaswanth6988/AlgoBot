"""Separate tests using earlier data and the final three archive dates. Never refit production."""
from collections import Counter
from datetime import date
from pathlib import Path
import argparse
import json
from .checks import entry_cap
from .learn import HOLDOUT, fit, simulate
from .prepare import compress_day
from .source import BASE, END, OPT, locked, option_paths
from .paper import label


def extended(extra, primary, report):
    late = [r for r in extra if r['day']>END]
    early = [r for r in extra if r['day']<'2023']
    other = [r for r in extra if '2023'<=r['day']<=END]
    def primary_day(r):
        return date.fromisoformat(r['day']).weekday() in (0,2)
    if len(primary) != report['inputs']['primary']:
        raise ValueError('Primary dates incomplete')
    early_primary=[r for r in early if primary_day(r)]
    all_primary=sorted(early_primary+primary,key=lambda r:r['day'])
    train=[label(r,'options') for r in all_primary if r['day']<HOLDOUT]
    test=[r for r in primary if r['day']>=HOLDOUT]
    model=fit(train,'options')
    old=report['options']['model']
    output={}
    for name,learner in [('original',old),('earlier_training',model)]:
        decisions=simulate([label(r,'options') for r in test],learner,'ML profit')
        output[name]=entry_cap(test,decisions)['stats']
    if output['original']!=report['options']['capped']['stats']:
        raise ValueError('Frozen decisions changed')
    later=sorted([r for r in late if primary_day(r)],key=lambda r:r['day'])
    forward=simulate([label(r,'options') for r in later],old,'ML profit')
    special=entry_cap(later,forward)['journal']
    from .robustness import delay, describe
    additional_checks={}
    for name,dates in [('complete',test+later),('late',[delay(r) for r in test+later])]:
        predictions=simulate([label(r,'options') for r in dates],model,'ML profit')
        entries=entry_cap(dates,predictions)['journal']
        additional_checks[name]=describe(entries)
    return dict(earlier_model=model,additional_checks=additional_checks,extra_sessions=len(extra),extra_rows=sum(r['source_rows'] for r in extra),
        earliest=min(r['day'] for r in extra),latest=max(r['day'] for r in extra),
        early=len(early),early_primary=len(early_primary),early_rejected=dict(Counter(
            r['skip'] for r in early_primary if 'skip' in r)),other=len(other),later=len(late),
        train_count=model['n'],training_start=model['first'],training_end=model['last'],
        comparisons=output,subsequent_primary=special)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache',type=Path,default=Path('out/fno/data'))
    p.add_argument('--download',action='store_true')
    p.add_argument('--output',type=Path,default=Path('out/fno/extended.json'))
    args=p.parse_args()
    lock=json.loads((BASE/'additional.lock.json').read_text())
    rows=[]
    for d,h in lock.items():
        if date.fromisoformat(d).isoformat()!=d:
            raise ValueError('Invalid date')
        file=d+'.json.gz'
        path=locked(args.cache,file,OPT+file,h,args.download)
        rows.append(compress_day(d,path))
    prim=[compress_day(d,path) for d,path in option_paths(args.cache,args.download)]
    data=extended(rows,prim,json.loads((BASE/'report.json').read_text()))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(data,indent=2,allow_nan=False)+'\n')
    print(data)
