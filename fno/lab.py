"""Chronological NIFTY long-option research. No output here feeds an order."""
import argparse
from itertools import product
import json
import math
from pathlib import Path

import numpy as np

from .checks import uncertainty
from .learn import HOLDOUT
from .paper import SIZE, accounting
from .prepare import prepare
from .source import BASE

CALIBRATION_END = '2024-01-01'
FAMILIES = ('Early move', 'Late move', 'Morning move', 'Acceleration',
            'Wing skew', 'Parity gap', 'Premium confirmation', 'Ridge with interactions')
FILTERS = ('Any', 'Below median', 'At or above median', 'Middle half')
ENTRY = list(product((1, -1), range(8), *([range(4)] * 4)))
EXITS = list(product((750, 1250, 1500, 2250), (750, 1000, 1250, 1750), (810, 905)))
MISSING = -1


def paths(row, side, start):
    """Price a single ATM long at the next available checkpoint after each trigger."""
    results = np.zeros((len(EXITS), 3))  # base net, repriced net, filled (or unresolved)
    if 'skip' in row:
        return results
    px = row['prices']
    buy = px[str(start)][side]
    if buy <= 0 or SIZE * (buy + .5) > 25000:
        return results
    marks = {}
    for t in range(start+5, 906, 5):
        sell = px[str(t)][side]
        if sell > 0:
            pair = [(buy, sell, 1)]
            marks[t] = (accounting(pair)['net'], accounting(pair, slip=1)['net'])
    for i, (take, stop, end) in enumerate(EXITS):
        pending = False
        results[i, 2] = MISSING
        for t, (net, stress) in marks.items():
            if t > end:
                break
            if pending or t == end:
                results[i] = (net, stress, 1)
                break
            pending = net >= take or net <= -stop
    return results


def interactions(x):
    return np.column_stack([x, x[:, 3]*x[:, 4], x[:, 5]*x[:, 11], x[:, 5]*x[:, 7],
                            x[:, 8]*x[:, 6], x[:, 8]*x[:, 11]])


def signals(x, ridge):
    return np.column_stack([x[:, 3], x[:, 4], x[:, 5], x[:, 12], x[:, 8], x[:, 10],
                            np.sign(x[:, 5])*x[:, 11], ridge])


def calibrate(rows):
    if not rows or any(r['day'] >= CALIBRATION_END for r in rows):
        raise ValueError('Calibration must precede selection')
    data = [r for r in rows if 'skip' not in r]
    x = np.array([r['x'] for r in data])
    standard = EXITS.index((1500, 1250, 905))
    y = np.array([[paths(r, s, 610)[standard] for s in (0, 1)] for r in data])
    eligible = (y[:, :, 2] == 1).all(axis=1)
    if eligible.sum() < 60:
        raise ValueError('Insufficient paired outcomes')
    z = interactions(x)[eligible]
    mean, scale = z.mean(axis=0), z.std(axis=0)
    scale[scale < 1e-10] = 1
    def design(a):
        return np.column_stack([np.ones(len(a)), np.clip((interactions(a)-mean)/scale, -3, 3)])
    matrix = design(x[eligible])
    target = y[eligible, 0, 0]-y[eligible, 1, 0]
    penalty = np.eye(matrix.shape[1])*len(target)*.2
    penalty[0, 0] = 0
    beta = np.linalg.solve(matrix.T@matrix+penalty, matrix.T@target)
    def evaluate(a):
        return signals(a, design(a)@beta)
    strengths = np.quantile(abs(evaluate(x)), np.arange(1, 8)/10, axis=0).T
    bands = np.quantile(x[:, [1, 7, 11, 6]], [.25, .5, .75], axis=0).T
    return evaluate, strengths, bands, len(target)


def features(rows, model):
    evaluate, _, bands, _ = model
    x = np.array([r.get('x', [0.]*14) for r in rows])
    filters = []
    for v, (lo, med, hi) in zip(x[:, [1, 7, 11, 6]].T, bands):
        filters.append(np.array([np.ones(len(rows), bool), v < med, v >= med, (v >= lo) & (v <= hi)]))
    usable = np.array(['skip' not in r for r in rows])
    return evaluate(x), filters, usable


def entries(features, family, thresholds, configs):
    scores, filters, usable = features
    direction, threshold, *groups = np.array(configs).T
    value = scores[:, family]
    cutoffs = np.r_[0., thresholds]
    mask = usable & (np.abs(value) > cutoffs[threshold, None])
    for f, index in zip(filters, groups):
        mask &= f[index]
    # One positive signal buys a call, one negative signal buys a put, zero sits out.
    return np.sign(value).astype(np.int8)*direction[:, None].astype(np.int8)*mask


def prices(rows):
    # Axes are date, call/put, exit configuration, (normal net, stressed net, fill state).
    return [np.array([[paths(r, s, start) for s in (0, 1)] for r in rows]) for start in (610, 615)]


def rank(choices, scenarios, blocks):
    """Worst mean daily net less one standard error over four execution assumptions."""
    n = choices.shape[1]
    selector = np.stack([choices == 1, choices == -1], axis=-1).reshape(len(choices), -1).astype(float)
    score = np.full((len(choices), len(EXITS)), np.inf)
    for scenario in scenarios:
        values = scenario.reshape(2*n, len(EXITS), 3)
        filled = (values[:, :, 2] == 1).astype(float)
        eligible = (selector@filled >= 60) & (selector@(values[:, :, 2] == MISSING) == 0)
        for mask in blocks:
            eligible &= selector@(filled*np.repeat(mask, 2)[:, None]) >= 10
        for v in (values[:, :, 0], values[:, :, 1]):
            total, squares = selector@v, selector@(v*v)
            se = np.sqrt(np.maximum(0, squares-total*total/n)/(n*(n-1)))
            score = np.minimum(score, total/n-se)
        score[~eligible] = -np.inf
    return score


def summarize(rows, choices, scenarios, exit_index):
    out = {}
    for prefix, data in zip(('', 'late_'), scenarios):
        vals = data[np.arange(len(rows)), (choices < 0).astype(int), exit_index].copy()
        vals[choices == 0] = 0.
        if (vals[:, 2] == MISSING).any():
            raise ValueError('Unresolved selected position')
        net = vals[:, 0]
        curve = np.r_[0., np.cumsum(net)]
        closed = int(vals[:, 2].sum())
        out.update({prefix+k: v for k, v in dict(
            closed=closed, wins=int((net > 0).sum()), net=round(float(net.sum()), 2),
            stress=round(float(vals[:, 1].sum()), 2),
            drawdown=round(float(np.max(np.maximum.accumulate(curve)-curve)), 2),
            without_three_best=round(float(net.sum()-sum(sorted(net[net>0])[-3:])), 2),
            block_interval=uncertainty([dict(status='CLOSED' if fill else 'SKIP', net=float(v))
                                        for v, _, fill in vals])).items()})
    return out


def quarterly(valid, test, model, first, past_prices, replay):
    """Refit the choice, not the model. Use only the prior 18 months at each quarter."""
    def month(r):
        return int(r['day'][:4])*12+int(r['day'][5:7])-1

    timeline = valid+test
    months = np.array([month(r) for r in timeline])
    outcomes = [np.concatenate((p, q)) for p, q in zip(past_prices, replay)]
    trades = np.zeros(len(test), dtype=np.int8)
    exits = np.zeros(len(test), dtype=int)
    periods = []
    for start in sorted({month(r)//3*3 for r in test}):
        earlier = (months >= start-18) & (months < start)
        history = [row for row, include in zip(timeline, earlier) if include]
        selected = (months[len(valid):]//3*3 == start)
        future = [row for row, include in zip(test, selected) if include]
        if not history or history[-1]['day'] >= future[0]['day']:
            raise ValueError('Invalid quarterly boundary')
        if periods:
            scores = features(history, model)
            prices_before = [p[earlier] for p in outcomes]
            blocks = [(months[earlier]-start+18)//6 == b for b in range(3)]
            best = (-np.inf, None, None, None)
            for i in range(len(FAMILIES)):
                grid = rank(entries(scores, i, model[1][i], ENTRY), prices_before, blocks)
                a, b = map(int, np.unravel_index(grid.argmax(), grid.shape))
                if grid[a, b] > best[0]:
                    best = (grid[a, b], i, a, b)
            score, i, a, b = best
        else:
            score = first['score']
            i, a, b = FAMILIES.index(first['family']), first['entry_index'], first['exit_index']
        if score > 0:
            trades[selected] = entries(features(future, model), i, model[1][i], [ENTRY[a]])[0]
            exits[selected] = b
        result = summarize(future, trades[selected], [p[selected] for p in replay], exits[selected])
        periods.append(dict(last_used=history[-1]['day'], start=future[0]['day'], end=future[-1]['day'],
                         family=FAMILIES[i] if score > 0 else 'Skip', entry_index=a, exit_index=b,
                         closed=result['closed'], net=result['net'], stress=result['stress']))
    return dict(periods=periods, total=summarize(test, trades, replay, exits))


def experiment(rows):
    rows = sorted(rows, key=lambda r: r['day'])
    if len({r['day'] for r in rows}) != len(rows):
        raise ValueError('Repeated date')
    train = [r for r in rows if r['day'] < CALIBRATION_END]
    valid = [r for r in rows if CALIBRATION_END <= r['day'] < HOLDOUT]
    test = [r for r in rows if r['day'] >= HOLDOUT]
    if not valid or not test:
        raise ValueError('Missing chronological partition')
    model = calibrate(train)
    blocks = [np.array([lo <= r['day'] < hi for r in valid])
              for lo, hi in [('2024-01', '2024-07'), ('2024-07', '2025-01'), ('2025-01', '2025-07')]]
    v = features(valid, model)
    scenarios = prices(valid)
    distinct, eligible, positive, winners = set(), 0, 0, []
    for i, name in enumerate(FAMILIES):
        choices = entries(v, i, model[1][i], ENTRY)
        distinct.update(row.tobytes() for row in choices)
        grid = rank(choices, scenarios, blocks)
        eligible += int(np.isfinite(grid).sum())
        positive += int((grid > 0).sum())
        a, b = map(int, np.unravel_index(np.argmax(grid), grid.shape))
        if not math.isfinite(grid[a, b]):
            raise ValueError('No eligible configuration in '+name)
        direction, strength, *groups = ENTRY[a]
        take, stop, end = EXITS[b]
        winners.append(dict(family=name, entry_index=a, exit_index=b,
            orientation='Follow' if direction == 1 else 'Fade', strength_percentile=strength*10,
            bands=[FILTERS[j] for j in groups], take=take, stop=stop, end=end,
            score=round(float(grid[a, b]), 4),
            validation=summarize(valid, choices[a], scenarios, b)))
    # Freeze the selection before computing any test-period outcomes.
    selection = max(winners, key=lambda r: r['score'])
    later = features(test, model)
    replay = prices(test)
    for i, winner in enumerate(winners):
        pick = entries(later, i, model[1][i], [ENTRY[winner['entry_index']]])[0]
        winner['test'] = summarize(test, pick, replay, winner['exit_index'])
    return dict(calibration=len(train), paired=model[-1], validation=len(valid), test=len(test),
                start=test[0]['day'], end=test[-1]['day'], distinct_entry_paths=len(distinct),
                configurations=len(FAMILIES)*len(ENTRY)*len(EXITS), eligible=eligible,
                positive_scores=positive, selected=selection['family'], families=winners,
                quarterly=quarterly(valid, test, model, selection, scenarios, replay))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--prepared', type=Path)
    p.add_argument('--cache', type=Path, default=Path('out/fno/data'))
    p.add_argument('--download', action='store_true')
    p.add_argument('--output', type=Path, default=Path('out/fno/lab.json'))
    args = p.parse_args()
    data = json.loads(args.prepared.read_text()) if args.prepared else prepare(args.cache, args.download)
    baseline = json.loads((BASE/'report.json').read_text())['inputs']
    if len(data['options']) != baseline['option_days'] or sum(r['source_rows'] for r in data['options']) != baseline['option_rows']:
        raise ValueError('Expected the complete original options archive')
    study = experiment(data['options'])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(study, indent=2, allow_nan=False)+'\n')
    print({k:v for k, v in study.items() if k != 'families'})
    for f in study['families']:
        print(f['family'], f['score'], f['test'])
