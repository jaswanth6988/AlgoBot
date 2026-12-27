"""Read-only tracker. Replay today's completed prefix each tick, never send orders."""
from datetime import datetime,timedelta
import json
import time

from .market import IST, OPEN, parse, read, save
from .ind import Market,full_days
from .signals import Journal,WARM


def prefix(rows,now):
    day = now.date().isoformat()
    days = parse(rows,partial=day,now=now)
    bars = days.get(day,[])
    expected = min(75,(now.hour*60+now.minute-OPEN)//5)
    if not bars or len(bars)!=expected or len(days)!=1:
        raise ValueError(f'Stale feed, expected {expected} completed bars, got {len(bars)}')
    return bars


def append(path, obj):
    with path.open('a',encoding='utf8') as f:
        f.write(json.dumps(obj,allow_nan=False)+'\n')


def observe(api,code,bot,now,folder,expiry=None):
    start = now.replace(hour=9,minute=15,second=0,microsecond=0)
    day = start.date().isoformat()
    bars = prefix(api.history(code,start,now),now)
    trades,note = bot.step(day,bars,commit=False)
    event = dict(asof=now.isoformat(),code=code,closed_bars=len(bars),paper=note,
                 comparisons=trades, cost=bot.cost,risk=bot.risk)
    append(folder/'watch.jsonl',event)
    print(now.strftime('%H:%M'),code,'PAPER',json.dumps(note),flush=True)
    if expiry:
        chain = api.chain(code,expiry)
        append(folder/f'{code}-{expiry}-chains.jsonl',
               dict(received=datetime.now(IST).isoformat(),chain=chain,**event))
    return event


def watch(symbol,cost,risk,expiry,folder,once=False):
    api = Market()
    code = api.index(symbol)
    now = datetime.now(IST)
    midnight = now.replace(hour=0,minute=0,second=0,microsecond=0)
    cache = folder / f'{code}-{now.date()}.csv'
    if not cache.exists():
        rows = api.history(code,midnight-timedelta(days=730),midnight)
        save(cache,full_days(rows))
    days = read(cache)
    if not days or not 0<(now.date()-datetime.fromisoformat(max(days)).date()).days<=5:
        raise ValueError('Stale training history')
    bot = Journal(cost,risk)
    for d,bars in days.items():
        bot.step(d,bars)
    print(f'{len(days)} sessions, {len(bot.samples)} labelled breaks. Requires {WARM}.')
    while True:
        now = datetime.now(IST)
        if now.date()!=midnight.date() or now.hour*60+now.minute>=15*60+35:
            print('Session over. Restart next trading day.')
            return
        if now.hour*60+now.minute>=OPEN+5:
            try:
                observe(api,code,bot,now,folder,expiry)
            except (KeyError,RuntimeError,ValueError,OSError) as err:
                print('HALT / no new decision or snapshot on failed data:',err,flush=True)
                if once:
                    raise
                time.sleep(30)
                continue
            if once or now.hour*60+now.minute>=15*60+30:
                return
        elif once:
            print('Waiting for the first candle to close at 09:20 IST.')
            return
        next_tick = now.replace(second=12,microsecond=0)+timedelta(minutes=5-now.minute%5)
        time.sleep(max(1,(next_tick-datetime.now(IST)).total_seconds()))
