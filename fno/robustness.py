"""Exploratory checks. Results never modify the frozen model or forward session."""
import argparse
import json
from pathlib import Path

from .checks import entry_cap, uncertainty
from .learn import HOLDOUT, fit_before, simulate, summarize
from .paper import label
from .prepare import compress_day
from .source import option_paths


def delay(row):
    """Hold signal and strike fixed. Shift entry by 5 min and first trigger check to 10:20."""
    if 'skip' in row:
        return row
    prices = row['prices']
    return dict(row, prices=prices | {'610': prices['615'], '615': [0.] * len(prices['615'])})


def describe(ledger):
    valid = [r for r in ledger if r['status']=='CLOSED']
    top = sorted([r['net'] for r in valid],reverse=True)
    brier = sum((r['p']-int(r['net']>0))**2 for r in valid)/len(valid)
    expected = sum(r['p'] for r in valid)/len(valid)
    return dict(stats=summarize(ledger), interval=uncertainty(ledger),
                average_win_score=round(expected,5),brier=round(brier,6),
                net_without_top_three=round(sum(top[3:]),2))


def study(rows, report):
    primary = sorted([r for r in rows if not r.get('secondary')],key=lambda r:r['day'])
    if len(primary)!=report['inputs']['primary']:
        raise ValueError('Expected full primary archive')
    records = [label(r,'options') for r in primary]
    later = [r for r in primary if r['day']>=HOLDOUT]
    targets = sorted({r['day'][:7] for r in later})
    model = report['options']['model']
    base = [r for r in records if r['day']>=HOLDOUT]
    shifted = [delay(r) for r in later]
    shifted_base = [label(r,'options') for r in shifted]
    monthly, shifted_monthly, fits = [], [], []
    for month in targets:
        start = month+'-01'
        train = [r for r in records if r['day']<start]
        rolling = fit_before(train,'options',start)
        fits.append(dict(month=month,last=rolling['last'],n=rolling['n']))
        for result, data in [(monthly,base),(shifted_monthly,shifted_base)]:
            dates = [r for r in data if r['day'].startswith(month)]
            result.extend(simulate(dates,rolling,'ML profit'))
    runs = {
        'frozen': (later,simulate(base,model,'ML profit')),
        'frozen_late': (shifted,simulate(shifted_base,model,'ML profit')),
        'monthly': (later,monthly),
        'monthly_late': (shifted,shifted_monthly),
    }
    comparisons = {}
    for name,(raw,ledger) in runs.items():
        capped = entry_cap(raw,ledger)['journal']
        if name=='frozen' and capped!=report['options']['capped']['journal']:
            raise ValueError('Baseline mismatch')
        comparisons[name] = describe(capped)
    return dict(fits=fits,comparisons=comparisons)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--cache',type=Path,default=Path('out/fno/data'))
    p.add_argument('--output',type=Path,default=Path('out/fno/robustness.json'))
    p.add_argument('--prepared',type=Path,help='Use local output from python -m fno.prepare')
    args=p.parse_args()
    if args.prepared:
        rows=json.loads(args.prepared.read_text())['options']
    else:
        rows=[compress_day(d,path) for d,path in option_paths(args.cache)]
    report=json.loads((Path(__file__).parent/'report.json').read_text())
    data=study(rows,report)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(data,indent=2,allow_nan=False)+'\n')
    for name,check in data['comparisons'].items():
        s=check['stats']
        print(name, s['closed'],s['wins'],s['net'],s['stress'],s['drawdown'],check['net_without_top_three'],check['brier'])
