"""python -m ticks bench | capture | replay"""
import argparse
import getpass
import json
import os
import signal
from pathlib import Path
from threading import Event
from .engine import Halt,Limits
from .feed import run
from .replay import bench,replay


def main():
    p=argparse.ArgumentParser(description='Order book paper research. No exchange order connection.')
    commands=p.add_subparsers(dest='action',required=True)
    a=commands.add_parser('bench')
    a.add_argument('--frames',type=int,default=100000)
    a.add_argument('--python',action='store_true')
    a=commands.add_parser('replay')
    a.add_argument('file',type=Path)
    a.add_argument('--python',action='store_true')
    a=commands.add_parser('capture')
    a.add_argument('symbol')
    a.add_argument('--units',type=int,required=True)
    a.add_argument('--cost',type=float,default=3.)
    a.add_argument('--delay',type=int,default=50)
    args=p.parse_args()
    stop=Event()
    signal.signal(signal.SIGINT,lambda *_:stop.set())
    if args.action=='bench':
        summary=bench(args.frames,not args.python,stop=stop)
    elif args.action=='replay':
        summary=replay(args.file,stop=stop,native=not args.python)
    else:
        token=os.environ.get('INDSTOCKS_TOKEN') or getpass.getpass('INDstocks access token: ')
        limits=Limits(units=args.units,fee_bp=args.cost,latency_ms=args.delay)
        def display(s):
            print(f"{s['code']} · {s['state']} · {s['quotes']} snapshots · net {s['net']:.2f}",flush=True)
        summary=run(args.symbol,token,Path('out/depth'),limits,stop,display)
    print(json.dumps(summary,indent=2,allow_nan=False))
    if summary['mode']=='HALTED':
        raise SystemExit(2)


if __name__=='__main__':
    try:
        main()
    except (OSError,ValueError,KeyError,TypeError,Halt) as e:
        raise SystemExit(f'Stopped: {e}') from None
