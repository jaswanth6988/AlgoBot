"""INDstocks market data only. No order, account, holdings or funds endpoints."""
import csv
import getpass
import io
import json
import os
import re
import time
from datetime import datetime,timedelta
from urllib.parse import urlencode
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from .market import IST, parse

NAMES = {'NIFTY50':('NSE',{'NIFTY50'}),
         'BANKNIFTY':('NSE',{'NIFTYBANK','BANKNIFTY'}),
         'SENSEX':('BSE',{'SENSEX','BSESENSEX','SENSEX30','BSESENSEX30','SPBSESENSEX'})}
PATHS = {'instruments','historical/5minute','historical/expired/5minute','option-chain'}


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kw):
        raise ValueError('INDstocks redirected. Stopped.')


class Market:
    def __init__(self,token=None):
        self.token = token if token is not None else (os.getenv('INDSTOCKS_TOKEN') or getpass.getpass('INDstocks access token (hidden): '))
        if not self.token.strip() or not self.token.isprintable():
            raise ValueError('Missing or invalid access token.')
        self.opener = build_opener(NoRedirect())
        self.last = 0

    def get(self,path,params):
        if path not in PATHS:
            raise ValueError('Only approved data paths are supported')
        url = 'https://api.indstocks.com/market/'+path+'?'+urlencode(params)
        req = Request(url,headers={'Authorization':self.token},method='GET')
        for attempt in range(4):
            time.sleep(max(0,.27-(time.monotonic()-self.last)))
            self.last = time.monotonic()
            try:
                with self.opener.open(req,timeout=12) as response:
                    raw = response.read().decode('utf-8-sig')
                return raw if path=='instruments' else json.loads(raw)
            except HTTPError as err:
                if err.code not in (429,500,502,503,504) or attempt==3:
                    raise RuntimeError(f'INDstocks HTTP {err.code}. Check token, code and expiry.') from None
            except (URLError,TimeoutError):
                if attempt==3:
                    raise RuntimeError('INDstocks connection failed') from None
            time.sleep(2**attempt)

    def index(self,symbol):
        exch,names = NAMES[symbol]
        data = self.get('instruments',{'source':'index'})
        rows = csv.reader(io.StringIO(data))
        ids = {r[2].strip() for r in rows if len(r)>=3 and r[0].strip().upper()==exch
               and re.sub('[^A-Z0-9]','',r[1].upper()) in names and r[2].strip().isdigit()}
        if len(ids)!=1:
            raise ValueError(f'Cannot uniquely identify {symbol} in index master. No guessing.')
        return ('NIDX_' if exch=='NSE' else 'BIDX_')+ids.pop()

    def history(self,code,start,end,expired=None):
        """[start, end), max 6 days per page because exact 7-day windows can truncate."""
        if end<=start:
            raise ValueError('Empty date range')
        if expired:
            if expired not in ('NFO','BFO') or not re.fullmatch('[A-Z0-9&.-]+',code):
                raise ValueError('Expected expired contract symbol and segment')
        elif not re.fullmatch(r'(NSE|BSE|NIDX|BIDX|NFO|BFO)_\d+',code):
            raise ValueError('Invalid scrip code')
        rows = []
        while start<end:
            stop = min(end,start+timedelta(days=6))
            params = dict(start_time=int(start.timestamp()*1000),end_time=int(stop.timestamp()*1000))
            if expired:
                params.update({'trading-symbols':code,'segment':expired})
                path = 'historical/expired/5minute'
            else:
                params['scrip-codes'] = code
                path = 'historical/5minute'
            payload = self.get(path,params)
            if payload.get('success') is not True or code not in (payload.get('data') or {}):
                raise ValueError(f'{code} missing from historical response, check the instrument master')
            block = payload['data'][code]
            for b in block['candles'] or []:
                t = datetime.fromtimestamp(b['ts'],IST)
                if not start<=t<stop:
                    raise ValueError('Candle outside requested interval')
                if t+timedelta(minutes=5)<=end:
                    rows.append([t.isoformat(), b['o'],b['h'],b['l'],b['c'],b.get('v') or 0])
            start = stop
        return sorted(rows)

    def chain(self,code,expiry):
        if not re.fullmatch(r'(NIDX|BIDX)_\d+',code):
            raise ValueError('Index code required for option chain')
        resp = self.get('option-chain',{'exchange':'NSE' if code.startswith('N') else 'BSE',
            'segment':'INDEX','underlying-scrip':code.split('_')[1],
            'expiry':expiry,'strike_count':10})
        data = resp.get('data') or {}
        if resp.get('status')!='success' or data.get('expiry')!=expiry or not data.get('strikes'):
            raise ValueError('Missing or mismatched option chain')
        return data


def full_days(rows):
    """Exclude partial sessions explicitly. Bad OHLCV and duplicates still abort."""
    groups = {}
    for r in rows:
        groups.setdefault(r[0][:10],[]).append(r)
    skipped = [d for d,a in groups.items() if len(a)<75]
    good = parse(row for day,group in groups.items() if day not in skipped for row in group)
    if skipped:
        print('Excluded short sessions:',', '.join(skipped))
    if not good:
        raise ValueError('No complete trading days')
    return good
