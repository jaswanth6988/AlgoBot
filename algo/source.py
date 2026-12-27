"""Reproduce the index benchmark using third-party historical snapshots."""
import csv
import hashlib
import io
from datetime import datetime
from itertools import groupby
from urllib.request import urlopen

from .market import Bar, OPEN

# Git blob IDs of the one-minute CSVs, in year order ending in 2025.
BLOBS = {
    'NIFTY50': [
        '8e19f481dfb4500e4aefc59af8842ac6725bd3e3',
        '1e16cc55ec0408459e4e8615367756b023bf01d6',
        '25b940ad8e91c4b43e036402b6f7d3547fa41e3f',
        '69dc0ecf3e5fee23c6ba078a2026ba602940eafc',
        '4f05c9804c956b8662dabb7d106b1e4702f3a77e',
        'eec7d0efbfab465e9c686c8e9479c875fc60c2bd',
        '35e0c5727c29b50e54c91ca756126c1697adb557',
        '718e4dae9170d8e623f04b27086e84e85c2e5230'],
    'BANKNIFTY': [
        '7a0938be3149ac1420b210ddd0979c7422ad03bc',
        'dc6cdda636b4dace1a36f82aef08f29622736e54',
        '1981665a06d9c84eabd345fd071d018f4f69431c',
        '3b1710f98b060894cf97af9abb5571894911998e',
        '7f7fb71e59198b658f79805a4dd8b55e6cffe211'],
    'SENSEX': [
        '1de58fab0f608fbd1aeaa3ab5122edd685ddcaed',
        '9ad3170b45c18829a6f03754078aba52a6f9c020',
        'eb0fb9ce069bb6e11e848cdb61e8b85294d93992']
}


def resample(raw):
    stream = csv.DictReader(io.StringIO(raw.decode('utf-8-sig')))
    days = {}
    rejected = []
    for day,rows in groupby(stream,key=lambda r:r['Timestamp'][:10]):
        bars = []
        for i,r in enumerate(rows):
            t = datetime.fromisoformat(r['Timestamp'])
            b = Bar(*(float(r[k]) for k in ('Open','High','Low','Close')))
            if (t.hour*60+t.minute!=OPEN+i or t.second or
                not 0<b.l<=min(b.o,b.c)<=max(b.o,b.c)<=b.h<float('inf')):
                break
            bars.append(b)
        else:
            if len(bars)==375 and day not in days:
                days[day] = [Bar(a[0].o,max(x.h for x in a),min(x.l for x in a),a[-1].c)
                             for a in (bars[j:j+5] for j in range(0,375,5))]
                continue
        rejected.append(day)
    return days,rejected


def download(symbol,folder):
    files = BLOBS[symbol]
    days = {}
    for year,sha in enumerate(files,2026-len(files)):
        filename = f'{symbol}_1min_{year}.csv'
        dest = folder / filename
        url = f'https://raw.githubusercontent.com/technovusin/{symbol.lower()}-historical-data/main/1min/{year}/{filename}'
        if dest.exists():
            raw = dest.read_bytes()
        else:
            with urlopen(url,timeout=60) as response:
                raw = response.read()
        if hashlib.sha1(f'blob {len(raw)}\0'.encode()+raw).hexdigest()!=sha:
            raise ValueError(f'{filename} differs from the benchmark. Check source before using it.')
        year_days,discard = resample(raw)
        print(symbol,year,len(year_days),'sessions. Excluded',len(discard))
        if not dest.exists():
            dest.write_bytes(raw)
        days.update(year_days)
    return dict(sorted(days.items()))
