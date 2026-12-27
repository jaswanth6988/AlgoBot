"""Shadow a single long call or put from recorded quotes. Never route a trade."""
import csv
import json
import math
from datetime import datetime
from itertools import groupby

from .market import IST


def number(x):
    v = float(x or 0)
    if not math.isfinite(v) or v<0:
        raise ValueError('Invalid chain value')
    return v


def choose(chain,side,lot,budget,fee):
    kind = 'ce' if side=='LONG' else 'pe'
    spot = number(chain['underlying_ltp'])
    if not spot:
        return None
    picks = []
    for strike,pair in chain['strikes'].items():
        leg = pair.get(kind) or {}
        ask,bid = number(leg.get('top_ask_price')),number(leg.get('top_bid_price'))
        if not (leg.get('security_id') and 0<bid<=ask and (ask-bid)/ask<=.015
                and min(number(leg.get('top_ask_quantity')),number(leg.get('top_bid_quantity')))>=lot
                and abs(float(strike)/spot-1)<=.01):
            continue
        picks.append((abs(float(strike)-spot),strike,leg))
    if not picks:
        return None
    _,strike,leg = min(picks,key=lambda r:r[:2])
    if number(leg['top_ask_price'])*lot+2*fee>budget:
        return None
    return dict(contract=str(leg['security_id']),kind=kind,strike=strike,
                ask=number(leg['top_ask_price']),expiry=chain['expiry'])


def session(ticks,method,lot,budget,fee):
    out = dict(status='NO SIGNAL')
    pending = None
    for stamp,event in ticks:
        t = event.get('comparisons',{}).get(method)
        if not t:
            if pending:
                out['status']='UNRESOLVED signal changed'
                return out
            continue
        order = (t['signal'],t['entry_time'],t['side'])
        if pending is None:
            if t['state']!='PENDING' or stamp.strftime('%H:%M')>=t['entry_time']:
                return dict(status='SKIP no advance signal')
            pending = order
            out['status']='WAITING for entry'
        if pending!=order:
            out['status']='UNRESOLVED signal changed'
            return out
        due = datetime.fromisoformat(str(stamp.date())+'T'+t['entry_time']).replace(tzinfo=IST)
        if stamp<due:
            continue
        chain = event['chain']
        if 'contract' not in out:
            if (stamp-due).total_seconds()>90 or t['state']=='CLOSED':
                return dict(status='SKIP late snapshot')
            leg = choose(chain,t['side'],lot,budget,fee)
            if not leg:
                return dict(status='SKIP liquidity or budget')
            out.update(leg,status='OPEN no confirmed exit',entered=stamp.isoformat(),lot=lot)
        elif t['state']=='CLOSED' and chain['expiry']==out['expiry']:
            leg = (chain['strikes'].get(out['strike']) or {}).get(out['kind']) or {}
            bid = number(leg.get('top_bid_price'))
            if (str(leg.get('security_id'))==out['contract'] and bid>0 and
                    bid<=number(leg.get('top_ask_price')) and number(leg.get('top_bid_quantity'))>=lot):
                out.update(status='CLOSED',exited=stamp.isoformat(),bid=bid,
                           net_inr=round((bid-out['ask'])*lot-2*fee,2))
                return out
    return out


def replay_quotes(path,folder,method,lot,budget,fee):
    if lot<=0 or not number(budget) or number(fee)<0:
        raise ValueError('Check lot, premium budget and fee')
    rows = []
    with path.open(encoding='utf8') as f:
        for line in f:
            e = json.loads(line)
            if 'comparisons' not in e:
                raise ValueError('Expected chain records with contemporaneous signal state')
            ts = datetime.fromisoformat(e['received']).astimezone(IST)
            if str(ts.date())>e['chain']['expiry']:
                raise ValueError('Expired quote')
            rows.append((ts,e))
    def key(row):
        return row[1]['code'], str(row[0].date()), row[1]['chain']['expiry']
    if len({(key(row)[0],key(row)[2]) for row in rows})!=1:
        raise ValueError('Use a file with one underlying and expiry for a single lot size')
    results = []
    for (code,d,expiry),ticks in groupby(sorted(rows,key=lambda x:x[0]),key):
        trade = session(ticks,method,lot,budget,fee)
        results.append(dict(code=code,day=d,method=method,**trade))
    dest = folder/'options.csv'
    with dest.open('w',newline='',encoding='utf8') as f:
        w = csv.DictWriter(f,fieldnames='code day method status contract kind strike expiry entered ask lot exited bid net_inr'.split())
        w.writeheader()
        w.writerows(results)
    print('Quote replay only. Inspect unresolved positions before interpreting any P&L.')
    print(dest)
