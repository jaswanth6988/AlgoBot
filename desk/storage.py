"""Reproducible public archives, local SQLite history and private CSV imports."""
import csv
import hashlib
import json
import sqlite3
import zlib
from datetime import date,datetime
from pathlib import Path
from urllib.request import urlopen

from algo.market import IST,parse,FIELDS
from algo.source import BLOBS,resample
from .study import evaluate, METHODS

HERE=Path(__file__).parent
MONTHS=json.loads((HERE/'months.json').read_text())
SYMBOLS=tuple(BLOBS)
PERIODS={'2026 holdout':('2026-01-01','2026-11-30'),
         '2024–25 selection':('2024-01-01','2025-12-31')}


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def specs(symbol):
    years=BLOBS[symbol]
    return {**{str(y):s for y,s in enumerate(years,2026-len(years))},**MONTHS[symbol]}


def archive(symbol,folder,progress):
    """Cache only verified originals. Recheck every source file before each rebuild."""
    folder.mkdir(parents=True,exist_ok=True)
    refs=specs(symbol)
    merged={}
    exclusions=[]
    for i,(period,expected) in enumerate(refs.items(),1):
        file=f'{symbol}_1min_{period}.csv'
        path=folder/file
        progress(f'Checking {period}   ·   {i} of {len(refs)}')
        if path.exists():
            raw=path.read_bytes()
        else:
            url=(f'https://raw.githubusercontent.com/technovusin/{symbol.lower()}-historical-data/'
                 f'main/1min/{period[:4]}/{file}')
            with urlopen(url,timeout=40) as f:
                raw=f.read(12000000)
        if hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()!=expected:
            raise ValueError(f'{file} has changed. No unverified data loaded.')
        batch,bad=resample(raw)
        if not batch or set(batch)&set(merged) or any(not d.startswith(period) for d in batch):
            raise ValueError(f'Invalid dates in {file}')
        if not path.exists():
            temp=path.with_suffix('.part')
            temp.write_bytes(raw)
            temp.replace(path)
        merged.update(batch)
        exclusions.extend(bad)
    return dict(sorted(merged.items())),exclusions


def to_json(obj):
    return json.dumps(obj,allow_nan=False,separators=(',',':'))


def pack(run):
    """Offline public summary. Only derived portfolio metrics and daily returns."""
    def rounded(v):
        if isinstance(v,list):
            return [rounded(x) for x in v]
        if isinstance(v,float):
            return round(v,8)
        if isinstance(v,dict):
            return {k:rounded(x) for k,x in v.items() if k!='curve'}
        return v
    return rounded({k:run[k] for k in ('metrics','accuracy','cost','risk','days')})


def seed(symbol,period):
    snapshot=json.loads((HERE/'snapshots'/f'{symbol}-{period[:4]}.json').read_text())
    snapshot.update(source='Bundled research summary',symbol=symbol,period=period,
                    events={},explain={},excluded=[],run_id=None)
    for m in snapshot['metrics'].values():
        nav=1.
        m['curve']=[]
        for v in m['daily']:
            nav*=1+v/10000
            m['curve'].append(nav-1)
    return snapshot


class Library:
    def __init__(self,root):
        self.root=Path(root)
        self.root.mkdir(parents=True,exist_ok=True)
        self.db=self.root/'desk.sqlite3'
        with sqlite3.connect(self.db) as con:
            con.execute('CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, created TEXT, symbol TEXT, period TEXT, source TEXT, dataset TEXT, payload BLOB)')
            con.execute('CREATE TABLE IF NOT EXISTS observations(id INTEGER PRIMARY KEY, created TEXT, symbol TEXT, payload TEXT)')

    def record(self,symbol,status):
        with sqlite3.connect(self.db) as con:
            con.execute('INSERT INTO observations(created,symbol,payload) VALUES (?,?,?)',
                        (datetime.now(IST).isoformat(),symbol,to_json(status)))

    def observations(self,symbol):
        with sqlite3.connect(self.db) as con:
            result=con.execute('SELECT created,payload FROM observations WHERE symbol=? ORDER BY id DESC LIMIT 50',(symbol,)).fetchall()
        return [(d,json.loads(row)) for d,row in result]

    def history(self):
        with sqlite3.connect(self.db) as con:
            return con.execute('SELECT id,created,symbol,period,source FROM runs ORDER BY id DESC LIMIT 50').fetchall()

    def load(self,idx):
        with sqlite3.connect(self.db) as con:
            row=con.execute('SELECT payload FROM runs WHERE id=?',(idx,)).fetchone()
        if not row:
            raise ValueError('Run unavailable')
        return dict(json.loads(zlib.decompress(row[0])),run_id=idx)

    def study(self,symbol,period,cost,risk,progress,path=None,window=None):
        if symbol not in SYMBOLS:
            raise ValueError('Unknown index')
        if path:
            progress('Validating local CSV')
            p=Path(path)
            raw=p.read_bytes()
            import io
            rows=csv.reader(io.StringIO(raw.decode('utf-8-sig')))
            if tuple(next(rows,[]))!=FIELDS:
                raise ValueError('Expected columns '+','.join(FIELDS))
            days=parse(rows)
            dataset=digest(raw)
            excluded=[]
            source='Local CSV'
            if not window:
                raise ValueError('Choose a date window for the local file')
            begin,end=map(lambda x:date.fromisoformat(x).isoformat(),window)
            period=f'{begin} to {end}'
            symbol='CSV'
        else:
            days,excluded=archive(symbol,self.root/'raw',progress)
            source='Technovus archive'
            dataset=digest(to_json(specs(symbol)).encode())
            begin,end=PERIODS[period]
        if len(days)<22 or begin>end:
            raise ValueError('Insufficient complete history or invalid dates')
        if max(days)>=str(datetime.now(IST).date()) and path:
            raise ValueError('Use only prior completed dates in a CSV replay')
        progress(f'Fitting on earlier observations   ·   {len(days):,} sessions')
        days={d:v for d,v in days.items() if d<=end}
        run=evaluate(days,begin,end,cost,risk)
        run.update(symbol=symbol,period=period,source=source,dataset=dataset,
                   excluded=excluded,first=next(iter(days)),total=len(days))
        data=zlib.compress(to_json(run).encode())
        with sqlite3.connect(self.db) as con:
            row=con.execute('INSERT INTO runs(created,symbol,period,source,dataset,payload) VALUES(?,?,?,?,?,?)',
                         (datetime.now(IST).isoformat(),symbol,period,source,dataset,data))
            run['run_id']=row.lastrowid
        return run


def export(path,r):
    with Path(path).open('w',newline='',encoding='utf-8-sig') as f:
        w=csv.writer(f)
        if not r['events']:
            w.writerow(['Exit session IST']+[m+' net bp' for m in METHODS])
            for i,d in enumerate(r['days']):
                w.writerow([d]+[r['metrics'][m]['daily'][i] for m in METHODS])
        else:
            columns='day signal side entered entry exit_day exited exit exposure points bp gross double delay'.split()
            w.writerow(['instrument','method','cost_bp','risk_bp']+columns)
            for method,events in r['events'].items():
                for t in events:
                    w.writerow([r['symbol'],method,r['cost'],r['risk']]+[t[k] for k in columns])
