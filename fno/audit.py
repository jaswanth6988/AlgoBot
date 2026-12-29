"""Compare a small, fixed sample to separately archived NSE daily FO price ranges."""
import argparse
import csv
from io import TextIOWrapper
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile

from .source import futures, observations, verify
from .prepare import spot_at

BLOBS = {
    '2024-11-18': '10b7c212a60db9751134016360c2ee77ca556b1c',
    '2025-06-02': 'a3aa5592b92558aa92215e6c48c88ed9d8d750a3',
    '2025-10-13': '2131559f5fa5bd356312a63d089e496352bf597a',
    '2026-04-13': '82ef87fef9d5eca56d85cc4090f9c005f4137013',
    '2026-08-24': 'aa42c23a78c57a4c01528089b7e139caf7db669f',
}
MIRROR = 'https://api.github.com/repos/SantoshSrinivas79/NSE-FNO-Data-bank/git/blobs/'


def audit(folder, download=False):
    daily, _ = futures(folder)
    for day, digest in BLOBS.items():
        ymd = day.replace('-', '')
        path = folder / f'bh{ymd}.zip'
        if not path.exists() and download:
            request = Request(MIRROR + digest, headers={'Accept': 'application/vnd.github.raw+json'})
            with urlopen(request, timeout=30) as res:
                buf = res.read(4_000_000)
            verify(buf, digest)
            path.write_bytes(buf)
        verify(path.read_bytes(), digest)
        name = f'BhavCopy_NSE_FO_0_0_0_{ymd}_F_0000.csv'
        with ZipFile(path) as archive, archive.open(name) as f:
            rows = [r for r in csv.DictReader(TextIOWrapper(f, encoding='utf-8-sig'))
                    if r['TckrSymb'] == 'NIFTY']
        ex = min(daily[day])
        future = next(r for r in rows if r['FinInstrmTp'] == 'IDF' and r['XpryDt'] == ex)
        ohlc = tuple(float(future[x]) for x in ('OpnPric','HghPric','LwPric','ClsPric'))
        if ohlc != daily[day][ex][2:6]:
            raise ValueError(f'{day} futures OHLC mismatch')
        groups, _ = observations(folder / (day + '.json.gz'))
        # Audit the nearest listed series even on expiry days skipped by the model.
        expiry = min(e for e, k in groups[600])
        atm = int(spot_at(groups[600]) / 50 + 0.5) * 50
        options = {(r['OptnTp'], float(r['StrkPric'])): r for r in rows
                   if r['FinInstrmTp'] == 'IDO' and int(r['XpryDt'].replace('-', '')) == expiry}
        checks = 0
        for strike in range(atm-200, atm+201, 100):
            for i, side in enumerate(('CE','PE')):
                ref = options[side, strike]
                for minute in (610, 905):
                    value = groups[minute][expiry, strike][i]
                    if value <= 0 or not float(ref['LwPric']) <= value <= float(ref['HghPric']):
                        raise ValueError(f'{day} {strike} {side} at minute {minute} outside range')
                    checks += 1
        print(day, 'futures OHLC matched,', checks, 'option observations within daily ranges')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=Path('out/fno/data'))
    parser.add_argument('--download', action='store_true')
    args = parser.parse_args()
    audit(args.cache, args.download)
