"""Reproduce the 22-session US L1 check with an external CVX file."""
import argparse
import csv
import itertools
import hashlib
import io
from pathlib import Path
import json
from .book import checked
from .engine import Engine,Limits

BLOB='3e26c1c562903c3387456e86c24a86f0b1dce41d'
DAYS=(40603,40604,40605,40606,40609,40610,40611,40612,40613,40616,40617,
      40618,40619,40620,40623,40624,40625,40626,40627,40630,40631,40632)


def verified(path):
    # The upstream blob uses CR between rows, with no final newline.
    data=Path(path).read_text(encoding='ascii').rstrip('\n')
    raw=data.replace('\n','\r').encode('ascii')
    if hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()!=BLOB:
        raise ValueError('CVX data does not match the pinned source')
    return io.StringIO(data)


def sessions(stream):
    groups=itertools.groupby(csv.reader(stream),key=lambda row:int(row[0]))
    for want in DAYS:
        day,rows=next(groups,(None,()))
        if day!=want:
            raise ValueError(f'Expected CVX session {want}')
        books=[]
        for row in rows:
            _,sec,bid,bq,ask,aq=row
            t=int(sec)
            if 34200<=t<57600:
                if books and t*1000!=books[-1].sent+1000:
                    raise ValueError(f'Non-consecutive quotes on {day}')
                books.append(checked(t*1000,t*1000,[(round(float(bid)*100),int(bq))],
                                     [(round(float(ask)*100),int(aq))]))
        if not books or books[-1].sent!=57599000:
            raise ValueError(f'Incomplete session {day}')
        yield day,books


def study(stream):
    results=[]
    for day,books in sessions(stream):
        for fee in (0,3):
            e=Engine(Limits(fee_bp=fee))
            for b in books:
                e.ingest(b,closing=b.received>=57590000)
            e.finish()
            s=e.snapshot()
            row={k:s[k] for k in ('quotes','labelled','completed','wins','net','mid_move',
                                  'spread_cost','fees','unresolved','brier','base_brier')}
            results.append(dict(day=day,cost_per_side_bp=fee,correct=int(e.model.stats.right),
                                baseline_correct=int(e.model.stats.naive),**row))
    return dict(source='CVX March 2011, sampled US L1',currency='USD',blob=BLOB,
                first_six=aggregate(results[:12]),later_sixteen=aggregate(results[12:]),
                totals=aggregate(results),sessions=results)


def aggregate(results):
    totals=[]
    for fee in (0,3):
        part=[r for r in results if r['cost_per_side_bp']==fee]
        sums={k:sum(r[k] for r in part) for k in ('quotes','labelled','correct','baseline_correct',
             'completed','wins','mid_move','spread_cost','fees','net','unresolved')}
        for k in ('brier','base_brier'):
            sums[k]=sum(r[k]*r['labelled'] for r in part)/sums['labelled']
        totals.append(dict(cost_per_side_bp=fee,accuracy=sums['correct']/sums['labelled'],
                           baseline=sums['baseline_correct']/sums['labelled'],**sums))
    return totals


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('csv_path')
    with verified(parser.parse_args().csv_path) as stream:
        print(json.dumps(study(stream),indent=2,allow_nan=False))
