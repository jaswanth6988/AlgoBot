"""Append two subsequent eligible dates to the frozen paper track record."""
import argparse
import json
from pathlib import Path

from .checks import entry_cap, subperiods, uncertainty
from .learn import simulate, summarize
from .paper import label
from .prepare import compress_day
from .source import BASE, OPT, locked

HASHES = {
    '2026-09-28': '06a5cdb831dbc7694039717a04e1730f15f10827bc85137cea153dd42889d0a6',
    '2026-09-30': '07dc0875339d7b2f7d76b0f4cc5c4b0973d01d1f22037c02fae02846f403d0cf',
}


def latest(folder, download=False):
    rows=[]
    for day,h in HASHES.items():
        name=day+'.json.gz'
        path=locked(folder,name,OPT+name,h,download)
        rows.append(compress_day(day,path))
    opt=json.loads((BASE/'report.json').read_text())['options']
    if min(HASHES)<=opt['test_end']:
        raise ValueError('Subsequent dates must follow the initial holdout')
    extra=entry_cap(rows,simulate([label(r,'options') for r in rows],opt['model'],'ML profit'))['journal']
    journal=opt['capped']['journal']+extra
    return dict(stats=summarize(journal),extra=extra,quarters=subperiods(journal),
                block_interval=uncertainty(journal),end=extra[-1]['day'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache',type=Path,default=Path('out/fno/data'))
    parser.add_argument('--download',action='store_true')
    parser.add_argument('--output',type=Path,default=Path('out/fno/latest.json'))
    args=parser.parse_args()
    data=latest(args.cache,args.download)
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(data,indent=2,allow_nan=False)+'\n')
    print(data['stats'])
