import argparse
import sys
import webbrowser
from datetime import datetime,date
from pathlib import Path

from .market import IST,demo,read,save
from .research import replay
from .report import write
from .ind import Market,full_days,NAMES
from .watch import watch
from .source import download
from .options import replay_quotes


def main():
    p = argparse.ArgumentParser(description='AlgoBot | Intraday paper research. No order routing.')
    commands = p.add_subparsers(dest='task',required=True)
    for name in ['demo','benchmark','replay','fetch','watch']:
        a = commands.add_parser(name)
        a.add_argument('--out',type=Path,default=Path('out')/name)
        if name!='fetch':
            a.add_argument('--cost',type=float,default=3.,help='Cost per side in basis points')
            a.add_argument('--risk',type=float,default=25.,help='Paper loss budget in basis points')
        if name in ['demo','benchmark','replay']:
            a.add_argument('--open',action='store_true',help='Open the local HTML report')
        if name=='replay':
            a.add_argument('csv',type=Path)
            a.add_argument('--start',type=date.fromisoformat)
        if name=='fetch':
            a.add_argument('symbol',help='Index name or broker code or expired trading symbol')
            a.add_argument('--start',required=True,type=date.fromisoformat)
            a.add_argument('--end',required=True,type=date.fromisoformat,help='Exclusive IST date')
            a.add_argument('--expired',choices=['NFO','BFO'])
        if name=='watch':
            a.add_argument('symbol',choices=NAMES)
            a.add_argument('--expiry',type=date.fromisoformat,help='Optional option-chain capture')
            a.add_argument('--once',action='store_true')
        if name=='benchmark':
            a.add_argument('--symbol',choices=NAMES)
    a = commands.add_parser('options')
    a.add_argument('jsonl',type=Path)
    a.add_argument('--method',choices=['Ridge','Guarded'],default='Guarded')
    a.add_argument('--lot',type=int,required=True)
    a.add_argument('--budget',type=float,required=True,help='Maximum premium plus fees in INR')
    a.add_argument('--fee',type=float,required=True,help='Assumed all-in INR cost per order')
    a.add_argument('--out',type=Path,default=Path('out')/'options')
    args = p.parse_args()
    out = args.out
    out.mkdir(exist_ok=True,parents=True)
    if args.task=='options':
        return replay_quotes(args.jsonl,out,args.method,args.lot,args.budget,args.fee)
    if args.task=='watch':
        return watch(args.symbol,args.cost,args.risk,str(args.expiry) if args.expiry else None,out,args.once)
    if args.task=='fetch':
        api = Market()
        code = api.index(args.symbol) if args.symbol in NAMES else args.symbol
        start,end = [datetime.combine(d,datetime.min.time(),IST) for d in (args.start,args.end)]
        if end>datetime.now(IST):
            p.error('--end must be today or earlier, exclusive')
        days = full_days(api.history(code,start,end,args.expired))
        path = out/f'{code}-{args.start}-{args.end}.csv'
        save(path,days)
        print(code,len(days),'sessions saved to',path)
        return
    def run(days,start=None):
        return replay(days,args.cost,args.risk,start)
    if args.task=='benchmark':
        symbols = [args.symbol] if args.symbol else list(NAMES)
        reports = {s:run(download(s,out),'2024-01-01') for s in symbols}
        title = 'Indian indices / 2024–25 walk-forward test'
    elif args.task=='replay':
        reports = {'CSV':run(read(args.csv),str(args.start) if args.start else None)}
        title = 'User data / Historical simulation'
    else:
        reports = {'SYNTHETIC':run(demo())}
        title = 'Synthetic demo / No market data'
    path = write(reports,out,title)
    if args.open:
        webbrowser.open(path.resolve().as_uri())


if __name__=='__main__':
    try:
        main()
    except (ValueError,RuntimeError,KeyError,OSError,EOFError) as err:
        sys.exit('Stopped: '+str(err))
    except KeyboardInterrupt:
        sys.exit('Stopped by user.')
