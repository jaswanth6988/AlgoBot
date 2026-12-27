"""Regular-session IST data. A bar is named by its OPEN time."""
import csv
import math
import random
from datetime import date, datetime, timedelta, timezone
from typing import NamedTuple

IST = timezone(timedelta(hours=5, minutes=30))
OPEN = 9 * 60 + 15
N = 75
FIELDS = ('time', 'open', 'high', 'low', 'close', 'volume')


def clock(i):
    h, m = divmod(OPEN + 5*i, 60)
    return f'{h:02d}:{m:02d}'


class Bar(NamedTuple):
    o: float
    h: float
    l: float
    c: float
    v: float = 0


def parse(rows, *, partial=None, now=None):
    """Reject defective data instead of splicing a gap or leaking a forming bar."""
    days = {}
    for row in rows:
        stamp = datetime.fromisoformat(row[0])
        if stamp.tzinfo:
            stamp = stamp.astimezone(IST).replace(tzinfo=None)
        if now and stamp + timedelta(minutes=5) > now.astimezone(IST).replace(tzinfo=None):
            continue
        day = stamp.date().isoformat()
        bars = days.setdefault(day, [])
        if len(bars) >= N or stamp.time().isoformat() != clock(len(bars))+':00':
            raise ValueError(f'Gap, duplicate or off-session candle {stamp}, expected {clock(len(bars))}')
        b = Bar(*map(float, row[1:]))
        if not (all(map(math.isfinite, b)) and 0 < b.l <= min(b.o,b.c)
                and max(b.o,b.c) <= b.h and b.v >= 0):
            raise ValueError(f'Invalid OHLCV at {stamp}')
        bars.append(b)
    for day, bars in days.items():
        if len(bars) != N and day != partial:
            raise ValueError(f'{day} has {len(bars)} bars. Expected {N}.')
    return dict(sorted(days.items()))


def read(path):
    with open(path, encoding='utf-8-sig', newline='') as f:
        rows = csv.reader(f)
        if tuple(next(rows, [])) != FIELDS:
            raise ValueError('CSV header must be '+','.join(FIELDS))
        return parse(rows)


def save(path, days):
    temp = path.with_suffix('.tmp')
    with temp.open('w', newline='', encoding='utf8') as f:
        w = csv.writer(f)
        w.writerow(FIELDS)
        for d, bars in days.items():
            for i, b in enumerate(bars):
                w.writerow([d+'T'+clock(i)+':00', *b])
    temp.replace(path)


def demo(count=480):
    rng = random.Random(7351)
    d = date(2023,1,1)
    days = {}
    close = 21000
    while len(days) < count:
        d += timedelta(days=1)
        if d.weekday() > 4:
            continue
        close *= 1+rng.gauss(0,.004)
        drift = rng.gauss(0,.00010)
        bars = []
        for i in range(N):
            o = close
            scale = o*(.0014 if i<6 else .00075)
            close = o+o*drift+rng.gauss(0,scale)
            bars.append(Bar(o,max(o,close)+rng.random()*scale*.6,
                            min(o,close)-rng.random()*scale*.6,close,0))
        days[str(d)] = bars
    return days
