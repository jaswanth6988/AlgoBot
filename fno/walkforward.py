"""Expanding-window experiments on verified NIFTY mornings. No broker or order code."""
import argparse
from collections import Counter
from datetime import date
import json
from pathlib import Path
import subprocess

import numpy as np

from .paper import SIZE, option_trade
from .patterns import path_bp
from .prepare import compress_groups
from .robustness import delay
from .source import BASE, OPT, locked, observations

START = '2024-01-01'
SIDES = ('Call', 'Put')
WINDOW = 5
DRAWS = 5000


def settle(row, side):
    # 10:10 in the regular row and 10:15 in the shifted copy.
    p = row['prices']['610'][SIDES.index(side)]
    if p <= 0 or SIZE * (p + .5) > 25000:
        return None
    trade = option_trade(row, side)
    if trade['status'] != 'CLOSED':
        # Keep unknown exits separate from an entry that never filled.
        return 'UNRESOLVED'
    return [trade['net'], trade['stress']]


def collect(cache, download=False):
    files = {}
    for name in ('options', 'other', 'additional'):
        days = json.loads((BASE / (name + '.lock.json')).read_text())
        if days.keys() & files.keys():
            raise ValueError('Repeated archive date')
        files.update(days)
    rows = []
    for day, digest in sorted(files.items()):
        if date.fromisoformat(day).weekday() >= 5:
            raise ValueError('Unexpected non-weekday session')
        name = day + '.json.gz'
        path = locked(cache, name, OPT + name, digest, download)
        groups, count = observations(path, full_path=True)
        base = compress_groups(day, groups, count)
        moves = path_bp(groups)
        item = dict(day=day, count=count)
        if 'skip' in base or moves is None:
            item['skip'] = base.get('skip', 'incomplete morning path')
        else:
            item.update(x=base['x'], moves=moves,
                        fills=[[settle(r, side) for side in SIDES] for r in (base, delay(base))])
        rows.append(item)
    report = json.loads((BASE/'report.json').read_text())['inputs']
    extra = json.loads((BASE/'extended.json').read_text())
    if (len(rows) != report['option_days']+extra['extra_sessions'] or
            sum(r['count'] for r in rows) != report['option_rows']+extra['extra_rows']):
        raise ValueError('Incomplete NIFTY archive')
    return rows


MODELS = ('Ridge · base', 'Ridge · patterns', 'Nearest 40', 'Random forest', 'Extra trees', 'Four votes')
CONTROLS = ('Always call', 'Always put')


def classify(rows):
    batch = BASE.parent / 'paper' / 'classify.mjs'
    scores = subprocess.run(['node', str(batch)], check=True, capture_output=True, text=True,
                            input=json.dumps([r.get('moves') for r in rows], allow_nan=False))
    data = json.loads(scores.stdout)
    return data['names'], np.array(data['signals'], dtype=np.int8)


def inputs(rows, signals):
    x = np.array([r.get('x', [0.] * 14) for r in rows], dtype=float)
    path = np.array([r.get('moves', [0.] * 9) for r in rows], dtype=float)
    if x.shape != (len(rows), 14) or path.shape != (len(rows), 9) or np.any(path[:, 0] != 0):
        raise ValueError('Incomplete features')
    steps = np.diff(path, axis=1)
    move = path[:, -1]
    travel = abs(steps).sum(axis=1)
    features = np.column_stack([x, steps, signals, np.ptp(path, axis=1),
                                steps.std(axis=1), move / np.maximum(travel, .01)])
    if not np.isfinite(features).all():
        raise ValueError('Non-finite feature')
    return features


def choose(predictions):
    """A positive estimated after-stress profit is required. A tie is a skip."""
    call, put = predictions.T
    return ((call > np.maximum(put, 0)).astype(np.int8) -
            (put > np.maximum(call, 0)).astype(np.int8))


def predict_fold(train, target, future):
    from sklearn.ensemble import ExtraTreesRegressor, RandomForestRegressor
    from sklearn.linear_model import Ridge
    from sklearn.neighbors import KNeighborsRegressor

    if len(train) < 100 or not np.isfinite(target).all():
        raise ValueError('Insufficient paired history')
    center, scale = train.mean(axis=0), train.std(axis=0)
    scale[scale < 1e-10] = 1
    a, b = (np.clip((data-center)/scale, -3, 3) for data in (train, future))
    trees = dict(n_estimators=128, max_depth=5, min_samples_leaf=25, max_features=.6,
                 random_state=237, n_jobs=1)
    models = [(Ridge(alpha=.2*len(a)), 14), (Ridge(alpha=.2*len(a)), None),
              (KNeighborsRegressor(n_neighbors=40, algorithm='brute'), None),
              (RandomForestRegressor(**trees), None), (ExtraTreesRegressor(**trees), None)]
    forecasts = [model.fit(a[:, :width], target).predict(b[:, :width]) for model, width in models]
    votes = np.column_stack([choose(p) for p in forecasts])
    agreement = ((votes == 1).sum(axis=1) >= 4).astype(np.int8) - ((votes == -1).sum(axis=1) >= 4)
    return np.column_stack([votes, agreement])


def quarter(day):
    return day[:4] + ' Q' + str(1+(int(day[5:7])-1)//3)


def runs(rows, predict=predict_fold):
    """Model inputs stop at 10:00. Only prior-quarter paired fills may reach training."""
    dates = [r['day'] for r in rows]
    if dates != sorted(set(dates)):
        raise ValueError('Dates must be unique and ordered')
    names, directions = classify(rows)
    features = inputs(rows, directions)
    valid = np.array(['skip' not in r for r in rows])
    test = np.array([d >= START for d in dates])
    if not test.any():
        raise ValueError('No evaluation dates')
    labels = np.full((len(rows), 2, 2, 2), np.nan)  # date × delay × side × friction
    for i, r in enumerate(rows):
        if valid[i]:
            for t, outcomes in enumerate(r['fills']):
                for side, fill in enumerate(outcomes):
                    if fill == 'UNRESOLVED':
                        if test[i]:
                            raise ValueError('Cannot score unresolved evaluation outcome on '+r['day'])
                        continue
                    if fill is not None:
                        if len(fill) != 2 or not np.isfinite(fill).all():
                            raise ValueError('Invalid fill')
                        labels[i, t, side] = fill
    paired = valid & np.isfinite(labels[:, 0, :, 1]).all(axis=1)
    periods = np.array([quarter(day) for day in dates])
    decisions = np.zeros((len(rows), len(MODELS)), dtype=np.int8)
    folds = []
    for period in sorted(set(periods[test])):
        later = periods == period
        prior = paired & (periods < period)
        if not prior.any() or dates[np.where(prior)[0][-1]] >= dates[np.where(later)[0][0]]:
            raise ValueError('Missing prior history')
        mask = later & valid
        if mask.any():
            decisions[mask] = predict(features[prior], labels[prior, 0, :, 1], features[mask])
        folds.append(dict(quarter=str(period), through=dates[np.where(prior)[0][-1]],
                          paired=int(prior.sum()), start=dates[np.where(later)[0][0]],
                          end=dates[np.where(later)[0][-1]], dates=int(later.sum())))
    signals = np.column_stack([decisions, directions, -directions, valid, -valid.astype(np.int8)])
    signals[~valid] = 0
    strategies = [*MODELS, *names, *['Fade · '+n for n in names], *CONTROLS]
    return strategies, folds, signals[test], labels[test], np.array(dates)[test]


def execute(signals, labels):
    # Each decision looks up one independent replay. An unfilled side is never replaced.
    if not np.isin(signals, [-1, 0, 1]).all():
        raise ValueError('Unknown direction')
    labels = np.asarray(labels, dtype=float)
    trades = labels[np.arange(len(labels))[:, None], :, (signals < 0).astype(int), :]
    trades[signals == 0] = np.nan
    filled = np.isfinite(trades[:, :, :, 0])
    return np.nan_to_num(trades), filled


def resample(net):
    """Shared circular blocks preserve day-level overlap between candidate strategies."""
    n = len(net)
    rng = np.random.default_rng(1871)
    blocks = rng.integers(0, n, (DRAWS, (n+WINDOW-1)//WINDOW))
    indices = ((blocks[:, :, None]+np.arange(WINDOW)) % n).reshape(DRAWS, -1)[:, :n]
    # Histograms avoid a large draws × dates × strategies allocation.
    counts = np.stack([np.bincount(row, minlength=n) for row in indices])
    totals = counts @ net
    lo, hi = np.quantile(totals, [.025, .975], axis=0)
    # One-sided max-t across this comparison only. Sparse strategies may be very noisy.
    observed = net.sum(axis=0)
    se = totals.std(axis=0, ddof=1)
    active = se > 1e-8
    p = np.ones(len(observed))
    if active.any():
        null = np.max((totals[:, active]-observed[active])/se[active], axis=1)
        p[active] = (1 + (null[:, None] >= observed[active]/se[active]).sum(axis=0))/(DRAWS+1)
    return lo, hi, p


def rounded(x):
    return round(float(x), 2)


def stats(values, filled):
    net, stress, late, late_stress = values.reshape(len(values), 4).T
    curve = np.r_[0., np.cumsum(net)]
    return dict(closed=int(filled[:, 0].sum()), wins=int((net > 0).sum()),
                net=rounded(net.sum()), stress=rounded(stress.sum()),
                late_closed=int(filled[:, 1].sum()), late=rounded(late.sum()), late_stress=rounded(late_stress.sum()),
                drawdown=rounded(np.max(np.maximum.accumulate(curve)-curve)),
                trim=rounded(net.sum()-sum(sorted(net[net > 0])[-3:])))


def reversal_checks(rows, signals, labels, dates, names):
    """Post-hoc perturbations around the displayed V rule. Do not optimize on this table."""
    eligible = [r for r in rows if r['day'] >= START]
    paths = np.array([r.get('moves', [0.] * 9) for r in eligible])
    if [r['day'] for r in eligible] != list(dates):
        raise ValueError('Mismatched evaluation dates')
    tests = []
    choices = []
    for cutoff in (6, 8, 10, 12, 14):
        for midpoint in (3, 4, 5):
            early = paths[:, midpoint]
            late = paths[:, -1]-early
            call = (early <= -cutoff) & (late >= cutoff)
            put = (early >= cutoff) & (late <= -cutoff)
            direction = call.astype(np.int8)-put.astype(np.int8)
            if cutoff == 10 and midpoint == 4:
                if not np.array_equal(signals[:, names.index('V turn')], direction):
                    raise ValueError('V rule differs from scanner')
            tests.append(dict(cutoff=cutoff, minute=560+5*midpoint))
            choices.append(direction)
    trades, filled = execute(np.column_stack(choices), labels)
    for i, item in enumerate(tests):
        item.update(stats(trades[:, i], filled[:, i]))
    return tests


def study(rows):
    names, folds, signals, labels, dates = runs(rows)
    values, filled = execute(signals, labels)
    lo, hi, adjusted = resample(values[:, :, 0, 0])
    periods = np.array([quarter(day) for day in dates])
    primary = np.array([date.fromisoformat(d).weekday() in (0, 2) for d in dates])
    results = []
    for i, name in enumerate(names):
        v, f = values[:, i], filled[:, i]
        quarterly = []
        for fold in folds:
            mask = periods == fold['quarter']
            q = stats(v[mask], f[mask])
            quarterly.append({k:q[k] for k in ('closed', 'net', 'stress')})
        results.append(dict(name=name, group='Model' if name in MODELS else
                            'Control' if name in CONTROLS else 'Pattern',
                            signals=int((signals[:, i] != 0).sum()),
                            full=stats(v, f), primary=stats(v[primary], f[primary]),
                            interval=[rounded(lo[i]), rounded(hi[i])], adjusted_p=round(float(adjusted[i]), 5),
                            quarterly=quarterly))
    incomplete = [r['day'] for r in rows if any('UNRESOLVED' in pair for pair in r.get('fills', []))]
    return dict(unresolved_dates=incomplete, source_days=len(rows), source_rows=sum(r['count'] for r in rows),
                reversal=reversal_checks(rows, signals, labels, dates, names),
                first=rows[0]['day'], start=str(dates[0]), end=str(dates[-1]), days=len(dates),
                skipped=dict(Counter(r['skip'] for r in rows if r['day'] >= START and 'skip' in r)),
                primary_days=int(primary.sum()), folds=folds, results=results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, default=Path('out/fno/data'))
    parser.add_argument('--download', action='store_true')
    parser.add_argument('--output', type=Path, default=Path('out/fno/walkforward.json'))
    args = parser.parse_args()
    result = study(collect(args.cache, args.download))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(result, allow_nan=False, indent=2)+'\n')
    print(result['days'], 'dates,', len(result['folds']), 'quarters')
    for r in result['results']:
        print(r['name'], r['full']['closed'], r['full']['net'], r['full']['stress'], r['adjusted_p'])
