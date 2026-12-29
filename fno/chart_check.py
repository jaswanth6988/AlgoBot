"""Compare combined strategies and a frozen, outcome-masked chart review. Paper only."""
import argparse
from datetime import date
import hashlib
import json
from pathlib import Path

import numpy as np

from . import walkforward as wf
from .learn import HOLDOUT, wilson
from .paper import SIZE, option_trade
from .prepare import compress_groups, spot_at
from .robustness import delay
from .source import BASE, OPT, locked, observations

TRIO = ('V turn', 'Fade · Squeeze break', 'Ridge · base')
KEEP = ('drive', 'turn', 'retest')
SKIP = ('adverse', 'chop', 'fading', 'spike', 'missing')
SCENARIOS = ('standard', 'double', 'late', 'both')
CASH = 40000
RESERVE = 250


def archive_day(cache, day, locks, download):
    name = day+'.json.gz'
    path = locked(cache, name, OPT+name, locks[day], download)
    return observations(path, full_path=True)[0]


def combine(votes, minimum=1):
    """One trade at most. A disagreement always vetoes a trade."""
    votes = np.asarray(votes)
    if votes.ndim != 2 or not np.isin(votes, [-1, 0, 1]).all() or minimum < 1:
        raise ValueError('Invalid strategy votes')
    count = np.count_nonzero(votes, axis=1)
    total = votes.sum(axis=1)
    return np.where((count >= minimum) & (abs(total) == count), np.sign(total), 0).astype(np.int8)


def card(day, votes, groups):
    """Direction-adjusted spot and premium movements, ending at the signal time."""
    side = int(combine([votes])[0])
    if not side:
        raise ValueError('No unambiguous proposal')
    spots = [spot_at(groups[t]) for t in range(560, 601, 5)]
    strike = int(spots[-1]/50+.5)*50
    today = int(day.replace('-', ''))
    expiry = min(ex for ex, _ in groups[600] if ex > today)
    dte = (date.fromisoformat(str(expiry))-date.fromisoformat(day)).days
    premiums = [groups[t].get((expiry, strike), (0, 0))[int(side < 0)] for t in range(560, 601, 5)]
    scale = 10000/spots[0]
    return dict(side='Call' if side > 0 else 'Put', sources=[i for i,v in enumerate(votes) if v],
                days=dte, spot=[round(side*(v-spots[0])*scale, 2) for v in spots],
                premium=[round(2*(p-premiums[0])*scale, 2) for p in premiums] if min(premiums)>0 else None)


def fingerprint(cards):
    return hashlib.sha256(json.dumps(list(cards.values()),sort_keys=True).encode()).hexdigest()


def decisions(cards, review):
    codes = review['decisions']
    if review['deck'] != fingerprint(cards) or len(codes) != len(cards):
        raise ValueError('Review does not match the morning charts')
    if any(k not in KEEP + SKIP or (k=='missing') != (c['premium'] is None)
           for k, c in zip(codes,cards.values())):
        raise ValueError('Invalid review decision')
    return dict(zip(cards,codes))


def prepare(rows, cache, download=False):
    names, folds, signals, labels, dates = wf.runs(rows)
    dates = dates.tolist()
    later = [d for d in dates if d >= HOLDOUT]
    locks = {}
    for src in ('options','other','additional'):
        locks.update(json.loads((BASE/(src+'.lock.json')).read_text()))
    votes = signals[-len(later):, [names.index(n) for n in TRIO]]
    proposals = combine(votes)
    cards, quotes, expiry = {}, {}, []
    for d, vote, side in zip(later, votes, proposals, strict=True):
        groups = archive_day(cache, d, locks, download)
        if side:
            cards[d] = card(d, vote, groups)
        expiry.append(any(ex==int(d.replace('-','')) for ex,_ in groups.get(600, {})))
        quotes[d] = compress_groups(d, groups, 0)
    order = sorted(cards, key=lambda d:hashlib.sha256(('review-v1/'+d).encode()).digest())
    return {d:cards[d] for d in order}, quotes, expiry, names, signals, labels, dates


def leaders(names, earlier, outcomes, filled):
    """Use only completed prior quarters. Do not rank the always-call or always-put controls."""
    if not earlier or len(earlier) != len(outcomes) or len(earlier) != len(filled):
        raise ValueError('Missing ranking history')
    net = outcomes[:, :, 0, :].sum(axis=0)
    counts = filled[:, :, 0].sum(axis=0)
    qualified = [i for i, name in enumerate(names) if name not in wf.CONTROLS
                 and counts[i] >= 20 and min(net[i]) > 0]
    return sorted(qualified, key=lambda i:-round(net[i, 1],2))[:3]


def prior_selection(dates, names, signals, labels):
    history, filled = wf.execute(signals, labels)
    out, picks = [], []
    for q in sorted({wf.quarter(d) for d in dates if d >= HOLDOUT}):
        current = [i for i,d in enumerate(dates) if wf.quarter(d)==q]
        first = current[0]
        if dates[first] < HOLDOUT or any(d>=dates[first] for d in dates[:first]):
            raise ValueError('Selection overlap')
        chosen = leaders(names, dates[:first], history[:first], filled[:first])
        picks.append(dict(period=q, through=dates[first-1], names=[names[j] for j in chosen]))
        out.extend(combine(signals[current][:,chosen]))
    return np.array(out), picks


def replay(dates, signals, quotes, late=False, double=False):
    """Net is None on an idle day. Capital and premium limits apply separately in each replay."""
    if len(dates) != len(signals) or dates != sorted(set(dates)) or not np.isin(signals, [-1,0,1]).all():
        raise ValueError('Invalid decision sequence')
    peak = cash = CASH
    dd = 0.
    daily = []
    for day, side in zip(dates,signals):
        net = None
        if side:
            row = delay(quotes[day]) if late else quotes[day]
            premium = row['prices']['610'][int(side<0)]
            debit = round((premium+(1. if double else .5))*SIZE,2)
            if premium > 0 and debit <= 25000 and debit+RESERVE <= cash:
                trade = option_trade(row,'Call' if side>0 else 'Put')
                if trade['status'] != 'CLOSED':
                    raise ValueError('Unknown exit '+day)
                net = trade['stress' if double else 'net']
                cash = round(cash+net,2)
                peak = max(cash,peak)
                dd = max(dd,(peak-cash)/peak)
        daily.append(net)
    realized = [n for n in daily if n is not None]
    wins = sum(n>0 for n in realized)
    return dict(closed=len(realized), wins=wins, losses=sum(n<0 for n in realized),
                net=round(cash-CASH,2), drawdown=round(dd,6), worst=min(realized,default=None),
                interval=[round(v,6) if v is not None else None for v in wilson(wins,len(realized))],
                trimmed=round(cash-CASH-sum(sorted(v for v in realized if v>0)[-3:]),2)), daily


def compare(base, reviewed):
    """Paired block intervals for net and trade win-rate differences, including idle dates."""
    rng = np.random.default_rng(953)
    n = len(base)
    first = rng.integers(0,n,(10000,(n+4)//5))
    ids = ((first[:,:,None]+np.arange(5))%n).reshape(10000,-1)[:,:n]

    def sample(daily):
        values = np.asarray(daily,dtype=float)[ids]
        counts = np.isfinite(values).sum(axis=1)
        if np.any(counts==0):
            raise ValueError('Too few active days')
        return np.nansum(values,axis=1), (values>0).sum(axis=1)/counts

    def interval(a, decimals):
        return [round(float(x),decimals) for x in np.quantile(a,[.025,.975])]

    before, a = sample(base)
    after, b = sample(reviewed)
    return dict(net=interval(after-before,2), rate=interval(b-a,6))


def thinning(base, reviewed):
    """Diagnostic only. Sample equally sized subsets of the original closed trades."""
    if any(v is not None and v != b for b,v in zip(base, reviewed, strict=True)):
        raise ValueError('Reviews must retain a subset with identical standard fills')
    x = np.array([v for v in base if v is not None])
    keep = np.array([v for v in reviewed if v is not None])
    if not 0 < len(keep) <= len(x):
        raise ValueError('Invalid comparison size')
    rng = np.random.default_rng(104)
    ids = np.sort(rng.random((10000,len(x))).argsort(axis=1)[:,:len(keep)],axis=1)

    def drawdown(net):
        balances = np.column_stack([np.full(len(net),CASH),CASH+np.cumsum(net,axis=1)])
        peaks = np.maximum.accumulate(balances,axis=1)
        return np.max((peaks-balances)/peaks,axis=1)

    values = x[ids]
    return dict(draws=len(ids), median_net=round(float(np.median(values.sum(axis=1))),2),
                median_dd=round(float(np.median(drawdown(values))),6),
                as_profitable=round(float(np.mean(values.sum(axis=1)>=keep.sum()-.001)),6),
                as_many_wins=round(float(np.mean((values>0).sum(axis=1)>=(keep>0).sum())),6),
                as_small_dd=round(float(np.mean(drawdown(values)<=drawdown(keep[None,:])[0]+1e-10)),6))


def desk_scores():
    sessions = json.loads((BASE/'patterns.json').read_text())['replay']
    scores = [v['p'] for r in sessions.values() for name,v in r['baskets'].items()
              if name in wf.SIDES and v['ev']>0]
    return dict(days=len(sessions), max_score=max(scores), at_80=sum(p>=.8 for p in scores))


def study(cards, quotes, expiry, names, signals, labels, dates, review):
    codes = decisions(cards,review)
    later = [d for d in dates if d >= HOLDOUT]
    votes = signals[-len(later):,[names.index(n) for n in TRIO]]
    base = combine(votes)
    if set(cards) != {day for day,side in zip(later,base) if side}:
        raise ValueError('Chart coverage mismatch')
    reviewed = base*np.array([codes.get(d) in KEEP for d in later])
    previous, picks = prior_selection(dates,names,signals,labels)
    choices = {'Combined':base, 'Chart review':reviewed, 'Two agree':combine(votes,2),
               'Skip expiry':base*~np.asarray(expiry,dtype=bool), 'Prior profits':previous,
               **dict(zip(TRIO,votes.T))}
    # Secondary check on the paper desk schedule. This does not replay the desk's ranking.
    primary = np.array([date.fromisoformat(d).weekday() in (0,2) for d in later])
    choices['Combined · Mon/Wed'] = base*primary
    choices['Review · Mon/Wed'] = reviewed*primary
    results, daily = {}, {}
    for name, choice in choices.items():
        scenarios = {}
        for j, label in enumerate(SCENARIOS):
            scenarios[label], pnl = replay(later,choice,quotes,late=j>=2,double=j%2==1)
            if j == 0:
                daily[name] = pnl
        results[name] = scenarios
    positions = {d:i for i,d in enumerate(later)}
    charts = [dict(**c,day=d,reason=codes[d],keep=codes[d] in KEEP,
                   net=daily['Combined'][positions[d]],reviewed=daily['Chart review'][positions[d]])
              for d,c in cards.items()]
    return dict(start=later[0], end=later[-1], days=len(later), cash=CASH, picks=picks,
                conflicts=int(((votes!=0).any(axis=1)&(base==0)).sum()),results=results,
                thinning=thinning(daily['Combined'],daily['Chart review']), desk=desk_scores(),
                delta=compare(daily['Combined'],daily['Chart review']),charts=charts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache',type=Path,default=Path('out/fno/data'))
    parser.add_argument('--download',action='store_true')
    parser.add_argument('--output',type=Path,default=Path('out/fno/chart_check.json'))
    parser.add_argument('--cards',action='store_true',help='Export shuffled charts only, omitting dates and outcomes')
    args = parser.parse_args()
    data = prepare(wf.collect(args.cache,args.download), args.cache, args.download)
    if args.cards:
        output = dict(deck=fingerprint(data[0]), charts=list(data[0].values()))
    else:
        output = study(*data,json.loads((BASE/'chart_votes.json').read_text()))
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(output,separators=(',',':'),allow_nan=False)+'\n')


if __name__ == '__main__':
    main()
