"""Read pinned third-party contract histories without executing external code."""
import csv
from datetime import date
import gzip
import hashlib
import json
import math
from pathlib import Path
import time
from typing import NamedTuple
from urllib.request import urlopen
from zipfile import ZipFile

BASE=Path(__file__).parent
FUT='https://raw.githubusercontent.com/yashrajzzz/nifty50-FnO-eda/df1f5108b03334e54a32a11e5212b9421475b5ee/data/raw/Futures.zip'
OPT='https://raw.githubusercontent.com/ArunAed7/nifty-orb-options/4ca4cc3a123049a79dfce34cc0cdeb59b5e2b083/site/options-data/'
ZIP_SHA='f32b334ea6b9e67c045b256d7027e96aa78794c9'
MONTHS='Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()
END='2026-09-25'


def parse_day(s):
    d,m,y=s.strip().split('-')
    return date(int(y),MONTHS.index(m.title())+1,int(d)).isoformat()


def number(s):
    n=float(s.replace(',',''))
    if not math.isfinite(n):
        raise ValueError('Invalid numeric value')
    return n


def verify(data,expected):
    if len(expected)==40:
        digest=hashlib.sha1(f'blob {len(data)}\0'.encode()+data).hexdigest()
    else:
        digest=hashlib.sha256(data).hexdigest()
    if digest!=expected:
        raise ValueError('Input checksum mismatch. Archive rejected.')


def locked(folder,name,url,expected,download=False):
    p=Path(folder)/name
    if not p.exists() and download:
        for attempt in range(3):
            try:
                with urlopen(url,timeout=25) as res:
                    data=res.read(4_000_000)
                break
            except OSError:
                if attempt==2:
                    raise
                time.sleep(1+attempt)
        verify(data,expected)
        p.parent.mkdir(parents=True,exist_ok=True)
        tmp=p.with_suffix('.part')
        tmp.write_bytes(data)
        tmp.replace(p)
    verify(p.read_bytes(),expected)
    return p


class Future(NamedTuple):
    day:str
    expiry:str
    open:float
    high:float
    low:float
    close:float
    volume:float
    oi:float
    oi_change:float


def futures(folder,download=False):
    filename=locked(folder,'Futures.zip',FUT,ZIP_SHA,download)
    data={}
    seen={}
    raw=duplicates=blank=0
    with ZipFile(filename) as z:
        for name in sorted(z.namelist()):
            if not name.lower().endswith('.csv'):
                continue
            reader=csv.reader(z.read(name).decode('utf-8-sig').splitlines())
            head=next(reader)
            if [x.strip() for x in head[:7]]!=['Symbol','Date','Expiry','Open','High','Low','Close']:
                raise ValueError('Unexpected futures schema')
            for r in reader:
                raw+=1
                if len(r)!=14 or r[0]!='NIFTY':
                    raise ValueError('Unexpected contract')
                d,e=map(parse_day,r[1:3])
                if (d,e) in seen:
                    if seen[d,e]!=r:
                        raise ValueError('Conflicting observation')
                    duplicates+=1
                    continue
                seen[d,e]=r
                fields=r[3:7]+[r[9],r[11],r[12]]
                if '-' in fields:
                    blank+=1
                    continue
                b=Future(d,e,*map(number,fields))
                if not (d<=e and 0<b.low<=min(b.open,b.close)<=max(b.open,b.close)<=b.high
                        and b.volume>0 and b.oi>=0):
                    raise ValueError(f'Bad futures bar {d} {e}')
                data.setdefault(d,{})[e]=b
    days=sorted(data)
    return data,dict(start=days[0],end=days[-1],sessions=len(data),raw=raw,duplicates=duplicates,
                     incomplete=blank,usable=sum(map(len,data.values())),blob=ZIP_SHA)


def option_paths(folder,download=False,other=False):
    days=json.loads((BASE/('other.lock.json' if other else 'options.lock.json')).read_text())
    for d,h in sorted(days.items()):
        day=date.fromisoformat(d)
        if not ('2023-01-01'<=d<=END and day.weekday() in ((1,3,4) if other else (0,2))):
            raise ValueError('Date outside options protocol')
        name=d+'.json.gz'
        yield d,locked(folder,name,OPT+name,h,download)


def observations(path, *, morning=False, full_path=False):
    with gzip.open(path) as f:
        data=f.read(10_000_001)
    if len(data)>10_000_000:
        raise ValueError('Oversized options file')
    rows=json.loads(data)
    # Only use synchronous timestamps. Last traded prices may be stale.
    groups={}
    times=set(range(560,601,5)) if morning or full_path else {560,580,600}
    if not morning:
        times.update(range(610,906,5))
    for t,ex,k,call,put,spot in rows:
        if t not in times:
            continue
        if not all(type(x) in (float,int) and math.isfinite(x) for x in (ex,k,call,put,spot)):
            raise ValueError('Invalid options row')
        if k<=0 or not float(k).is_integer():
            raise ValueError('Invalid strike')
        key=(int(ex),int(k))
        group=groups.setdefault(t,{})
        if key in group:
            raise ValueError('Conflicting option prices')
        group[key]=(call,put,spot)
    return groups,len(rows)
