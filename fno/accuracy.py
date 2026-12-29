"""Test win forecasts on unchanged NIFTY call and put decisions. Research only."""
import argparse
from datetime import date
import json
from pathlib import Path

import numpy as np

from .latest import HASHES
from .learn import HOLDOUT, fit_before, predict, decide, wilson
from .paper import label, option_trade, SIZE
from .prepare import compress_day
from .robustness import delay
from .source import BASE, OPT, locked
from .walkforward import quarter

START = '2024-01-01'
SIDES = ('Call', 'Put')
FEATURES = {
    'Movement': [0, 1, 3, 4, 5, 6, 12, 13],
    'Option chain': [0, 1, 2, 7, 8, 9, 10, 11],
    'Combined': list(range(14)),
    'Interactions': list(range(20)),
}
HISTORY = ('All weekdays', 'Last 240 sessions', 'Mon and Wed')
ALGORITHMS = ('Logistic', 'Strong shrinkage', 'Linear discriminant', 'Gaussian Bayes',
              'Nearest 40', 'Random forest', 'Extra trees', 'Gradient boost')
CUTS = (.35, .40, .45, .50, .55, .60)
GRID = [(method, features, history) for history in HISTORY for features in FEATURES for method in ALGORITHMS]
CASH, RESERVE = 40000, 250


def collect(folder, download=False):
    files = json.loads((BASE/'options.lock.json').read_text()) | json.loads((BASE/'other.lock.json').read_text()) | HASHES
    rows = []
    for day, digest in sorted(files.items()):
        name = day+'.json.gz'
        rows.append(compress_day(day, locked(folder, name, OPT+name, digest, download)))
    return rows


def primary(row):
    return date.fromisoformat(row['day']).weekday() in (0, 2)


def expand(x):
    if len(x) != 14 or not np.isfinite(x).all():
        raise ValueError('Incomplete decision features')
    return list(x) + [x[i]*x[j] for i, j in [(3,4),(5,7),(5,8),(5,11),(6,11),(1,7)]]


def outcome(row, side, late=False):
    if side not in SIDES:
        raise ValueError('Long options only')
    r = delay(row) if late else row
    quote = r['prices']['610'][SIDES.index(side)]
    if quote <= 0 or (quote+.5)*SIZE > 25000:
        return None
    trade = option_trade(r, side)
    if trade['status'] != 'CLOSED':
        return 'UNRESOLVED'
    return [round((quote+.5)*SIZE, 2), trade['net'], trade['stress']]


def history_examples(rows):
    """Only already completed trades serve as labels. Each side is fitted separately."""
    return [dict(day=r['day'], x=expand(r['x']), labels={s:outcome(r,s) for s in SIDES})
            for r in rows if 'skip' not in r]


def training(examples, side, history, cutoff):
    if not examples or any(r['day'] >= cutoff for r in examples):
        raise ValueError('Training crosses the prediction date')
    if history == 'Last 240 sessions':
        examples = examples[-240:]
    elif history == 'Mon and Wed':
        examples = [r for r in examples if primary(r)]
    data = [r for r in examples if isinstance(r['labels'][side], list)]
    x = np.array([r['x'] for r in data])
    y = np.array([int(r['labels'][side][1] > 0) for r in data])
    if len(y) < 60 or len(np.unique(y)) < 2:
        raise ValueError('Insufficient training data')
    return x, y


def classifiers(n):
    from sklearn.discriminant_analysis import LinearDiscriminantAnalysis
    from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier, GradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.naive_bayes import GaussianNB
    from sklearn.neighbors import KNeighborsClassifier
    trees = dict(n_estimators=64, max_depth=4, min_samples_leaf=15, max_features=.65,
                 random_state=291, n_jobs=1)
    return [LogisticRegression(C=1/(.05*n)), LogisticRegression(C=1/(.5*n)),
            LinearDiscriminantAnalysis(solver='lsqr', shrinkage=.6),
            GaussianNB(var_smoothing=.01), KNeighborsClassifier(n_neighbors=40,algorithm='brute'),
            RandomForestClassifier(**trees), ExtraTreesClassifier(**trees),
            GradientBoostingClassifier(n_estimators=40, max_depth=2, learning_rate=.04,
                                       min_samples_leaf=15, random_state=291)]


def forecasts(past, candidates, cutoff):
    """The forecast API accepts only the chosen side and decision-time features."""
    result = np.full((len(candidates), len(GRID)), np.nan)
    for side in SIDES:
        positions = [i for i, (action, x) in enumerate(candidates) if action == side]
        if not positions:
            continue
        future = np.array([expand(candidates[i][1]) for i in positions])
        j = 0
        for history in HISTORY:
            x, y = training(past, side, history, cutoff)
            center, scale = x.mean(axis=0), x.std(axis=0)
            scale[scale < 1e-10] = 1
            a, b = (np.clip((v-center)/scale, -3., 3.) for v in (x, future))
            for columns in FEATURES.values():
                for model in classifiers(len(y)):
                    model.fit(a[:, columns], y)
                    result[positions, j] = model.predict_proba(b[:, columns])[:, 1]
                    j += 1
        if j != len(GRID):
            raise ValueError('Classifier list and grid disagree')
    if not np.isfinite(result).all() or np.any((result < 0) | (result > 1)):
        raise ValueError('Invalid probabilities')
    return result


def predict_period(past, future, fixed=None):
    cutoff = future[0]['day']
    if not past or past[-1]['day'] >= cutoff or any(r['day'] >= cutoff for r in past):
        raise ValueError('Period overlap')
    base = fixed or fit_before([label(r, 'options') for r in past if primary(r)], 'options', cutoff)
    if base['last'] >= cutoff:
        raise ValueError('Invalid decision model cutoff')
    inputs, records = [], []
    for row in future:
        record = dict(day=row['day'], action=None)
        records.append(record)
        if 'skip' in row:
            continue
        scores = predict(base, row['x'])
        action = decide('ML profit', 'options', row['x'], scores)
        if action in SIDES:
            inputs.append((action, row['x']))
            record.update(action=action, base=scores[action]['p'])
    predictions = iter(forecasts(history_examples(past), inputs, cutoff))
    for record, row in zip(records, future):
        if record['action']:
            record['p'] = next(predictions).tolist()
            record['fills'] = [outcome(row,record['action'],late) for late in (False,True)]
            if 'UNRESOLVED' in record['fills']:
                raise ValueError('Cannot evaluate an unresolved trade')
    return records


def validation(rows):
    if any(r['day'] >= HOLDOUT for r in rows):
        raise ValueError('Selection may only use pre-test dates')
    eligible = [r for r in rows if r['day'] >= START and primary(r)]
    results, folds = [], []
    for q in sorted({quarter(r['day']) for r in eligible}):
        future = [r for r in eligible if quarter(r['day']) == q]
        past = [r for r in rows if quarter(r['day']) < q]
        fold = predict_period(past, future)
        folds.append(dict(quarter=q, through=past[-1]['day'], start=future[0]['day'],
                          end=future[-1]['day'], dates=len(future)))
        results.extend(fold)
    return results, folds


def replay(records, index=None, cutoff=0., late=False, stress=False):
    """Keep the original candidate or skip it. Recheck available cash every day."""
    cash = CASH
    pnl, filled, probabilities = [], [], []
    for r in records:
        fill = r['fills'][int(late)] if r['action'] else None
        p = (r['base'] if index is None else r['p'][index]) if r['action'] else None
        if fill == 'UNRESOLVED':
            raise ValueError('Unresolved fill')
        debit = fill[0]+(.5*SIZE if stress else 0) if fill else 0
        threshold = r.get('gate', 0.) if cutoff is None else cutoff
        trade = bool(fill and p >= threshold and debit <= 25000 and debit+RESERVE <= cash)
        net = fill[1+int(stress)] if trade else 0.
        cash = round(cash+net, 2)
        pnl.append(net)
        filled.append(trade)
        probabilities.append(p if trade else None)
    return np.array(pnl), np.array(filled), probabilities


def performance(pnl, filled):
    curve = np.r_[CASH, CASH+pnl.cumsum()]
    peak = np.maximum.accumulate(curve)
    n, wins = int(filled.sum()), int((pnl > 0).sum())
    return dict(closed=n, wins=wins, rate=round(wins/n,6) if n else None, net=round(float(pnl.sum()),2),
                dd=round(float(max(peak-curve)),2), dd_rate=round(float(max((peak-curve)/peak)),6),
                worst=round(float(min(pnl)),2), trimmed=round(float(pnl.sum()-sum(sorted(pnl[pnl>0])[-3:])),2))


SCENARIOS = ('normal', 'stress', 'late', 'both')


def scenarios(records, index=None, cutoff=0.):
    return {name:performance(*replay(records,index,cutoff,i>=2,i%2==1)[:2])
            for i,name in enumerate(SCENARIOS)}


def probabilities(records):
    net, filled, _ = replay(records)
    actual = (net[filled]>0).astype(float)
    p = np.array([[r['base'], *r['p']] for r,use in zip(records,filled) if use])
    return actual, p


def select(records, cutoff_day=HOLDOUT):
    """Choose the best probability model and the best screening rule independently."""
    if not records or any(r['day'] >= cutoff_day for r in records):
        raise ValueError('Selection crossed evaluation boundary')
    y, p = probabilities(records)
    brier = np.mean((p-y[:,None])**2, axis=0)
    forecast_index = int(np.argmin(brier[1:]))
    baseline = scenarios(records)
    trials = []
    distinct = set()
    for j in range(p.shape[1]-1):
        for cut in CUTS:
            stats = scenarios(records,j,cut)
            passes = all(s['closed'] >= max(30, baseline[k]['closed']/2) for k,s in stats.items())
            if not passes:
                continue
            distinct.add(replay(records,j,cut)[1].tobytes())
            score = min(wilson(s['wins'],s['closed'])[0] for s in stats.values())
            trials.append((score, min(s['net'] for s in stats.values()), -j, -cut))
    if not trials:
        raise ValueError('No sufficiently active screen')
    score, floor, negj, negcut = max(trials)
    return dict(forecast=forecast_index, screen=-negj, threshold=-negcut,
                score=round(score,6), worst_net=floor, eligible=len(trials), distinct=len(distinct))


def combine(records):
    """An equal-weight forecast, computed separately for each signal date."""
    return [dict(r,p=[float(np.mean(r['p']))]) if r['action'] else r for r in records]


def rolling(rows, valid, fixed):
    """Refresh the fitting and ranking quarterly. Keep the underlying decisions fixed."""
    history = list(valid)
    timeline, periods = [], []
    relevant = [r for r in rows if primary(r) and r['day'] >= HOLDOUT]
    for period in sorted({quarter(r['day']) for r in relevant}):
        future = [r for r in relevant if quarter(r['day']) == period]
        past = [r for r in rows if quarter(r['day']) < period]
        choice = select(history, cutoff_day=future[0]['day'])
        current = predict_period(past, future, fixed)
        periods.append(dict(quarter=period, through=past[-1]['day'], ranked_through=history[-1]['day'],
                            start=future[0]['day'], end=future[-1]['day'], choice=choice))
        for r in current:
            timeline.append(dict(r,p=[r['p'][choice['forecast']],r['p'][choice['screen']]],
                                 gate=choice['threshold']) if r['action'] else r)
        history.extend(current)
    return timeline, periods


def diagnostic(y, p):
    predicted = p >= .5
    positive = y > 0
    tp = int((predicted & positive).sum())
    correct = int((predicted == positive).sum())
    return dict(n=len(y), wins=int(y.sum()), correct=correct, accuracy=round(correct/len(y),6),
                called_win=int(predicted.sum()), true_wins=tp, missed_wins=int(y.sum())-tp,
                brier=round(float(np.mean((p-y)**2)),6), mean=round(float(p.mean()),6))


def intervals(test, index, screen, threshold):
    """Paired circular bootstrap, sampling five adjacent decision dates as one block."""
    n = len(test)
    pnl, use, _ = replay(test)
    kept, _, _ = replay(test,screen,threshold)
    base = np.array([r.get('base',0) for r in test])
    trial = np.array([r['p'][index] if r['action'] else 0 for r in test])
    win = pnl>0
    change = ((trial>=.5)==win).astype(int)-((base>=.5)==win)
    rng = np.random.default_rng(541)
    first = rng.integers(0,n,(10000,(n+4)//5))
    blocks = ((first[:,:,None]+np.arange(5)) % n).reshape(10000,-1)[:,:n]

    def total(a):
        return a[blocks].sum(axis=1)

    def bounds(a,places=6):
        return [round(float(v),places) for v in np.quantile(a,[.025,.975])]

    count = total(use)
    if not count.all():
        raise ValueError('Insufficient data for paired comparison')
    return dict(accuracy=bounds(total(change*use)/count),
                brier=bounds(total(((trial-win)**2-(base-win)**2)*use)/count),
                net=bounds(total(kept-pnl),2))


def verify_reference(test):
    """Insist on exactly the same single-option actions and returns as the frozen journal."""
    desk = json.loads((BASE/'report.json').read_text())['options']['capped']['journal']
    desk += json.loads((BASE/'latest.json').read_text())['extra']
    if [r['day'] for r in test] != [r['day'] for r in desk]:
        raise ValueError('Reference calendar changed')
    pnl, filled, _ = replay(test)
    for item, ref, value, took in zip(test, desk, pnl, filled):
        expected = ref['status']=='CLOSED' and ref['action'] in SIDES
        if expected != took or (expected and (ref['net'] != value or ref['action'] != item['action']
                or ref['p'] != round(item['base'],5) or ref['stress'] != item['fills'][0][2])):
            raise ValueError('Single-option reference changed on '+ref['day'])


def report(valid, folds, test, timeline, periods):
    verify_reference(test)
    verify_reference(timeline)
    choice = select(valid)
    f, s, cut = choice['forecast'], choice['screen'], choice['threshold']
    mean_cut = select(combine(valid))['threshold']
    evaluated = []
    for name, records, prob, screen, threshold in [
        ('Original',test,None,None,0.), ('Fixed',test,f,s,cut),
        ('Average',combine(test),0,0,mean_cut), ('Quarterly',timeline,0,1,None)
    ]:
        y, matrix = probabilities(records)
        p = matrix[:,0 if prob is None else prob+1]
        evaluated.append(dict(name=name,forecast=diagnostic(y,p),threshold=threshold,
                              fills=scenarios(records,screen,threshold)))
    dev_y, dev_p = probabilities(valid)
    stats = [diagnostic(dev_y,dev_p[:,i+1]) for i in range(len(GRID))]
    ranking = sorted(range(len(GRID)),key=lambda i:stats[i]['brier'])
    grid = [dict(method=GRID[i][0],features=GRID[i][1],history=GRID[i][2],
                 **stats[i]) for i in ranking]
    selection = dict(choice=choice,forecast_model=GRID[f],screen_model=GRID[s],
                     original=scenarios(valid),filtered=scenarios(valid,s,cut),
                     folds=folds,days=len(valid),grid=grid)
    # Store research outcomes for inspection. No recorded sessions enter this file.
    journal = []
    _, original_fills, _ = replay(test)
    _, screened_fills, _ = replay(test, s, cut)
    for row, filled, kept in zip(test, original_fills, screened_fills):
        if filled:
            journal.append(dict(day=row['day'], side=row['action'], original=round(row['base'],8),
                                fixed=round(row['p'][f],8), kept=bool(kept),
                                net=row['fills'][0][1], stress=row['fills'][0][2]))
    return dict(start=test[0]['day'],end=test[-1]['day'],days=len(test),models=len(GRID),
                trials=len(GRID)*len(CUTS),cuts=CUTS,cash=CASH,selection=selection,
                evaluated=evaluated,paired=intervals(test,f,s,cut),periods=periods,journal=journal)


def serialize_tree(tree, node=0):
    if tree.children_left[node] == -1:
        return float(tree.value[node,0,0])
    return [int(tree.feature[node]),float(tree.threshold[node]),
            serialize_tree(tree,tree.children_left[node]),serialize_tree(tree,tree.children_right[node])]


def observer(past, choice, end):
    """Export only the fixed, training-only probability model for paper observation."""
    method, pack, history = GRID[choice['forecast']]
    if (method, pack, history) != ('Gradient boost','Option chain','All weekdays'):
        raise ValueError('Selected estimator changed. Review before exporting.')
    columns = FEATURES[pack]
    examples = history_examples(past)
    side_models = {}
    for side in SIDES:
        raw, y = training(examples,side,history,HOLDOUT)
        center, scale = raw.mean(axis=0), raw.std(axis=0)
        scale[scale < 1e-10] = 1
        train = np.clip((raw-center)/scale,-3,3)[:,columns]
        model = classifiers(len(y))[ALGORITHMS.index(method)].fit(train,y)
        a, b = model.init_.class_prior_
        side_models[side] = dict(n=len(y),center=center[columns].tolist(),scale=scale[columns].tolist(),
                    intercept=float(np.log(b/a)),rate=model.learning_rate,
                    trees=[serialize_tree(est[0].tree_) for est in model.estimators_])
    return dict(version='chain-boost-v1',trained_through=past[-1]['day'],observe_after=end,
                columns=columns,sides=side_models)


def experiment(rows):
    if [r['day'] for r in rows] != sorted({r['day'] for r in rows}):
        raise ValueError('Archive must be chronological and unique')
    past = [r for r in rows if r['day'] < HOLDOUT]
    future = [r for r in rows if r['day'] >= HOLDOUT and primary(r)]
    valid, folds = validation(past)
    choice = select(valid)
    model = observer(past,choice,future[-1]['day'])
    fixed = json.loads((BASE/'report.json').read_text())['options']['model']
    test = predict_period(past,future,fixed)
    timeline, periods = rolling(rows,valid,fixed)
    return report(valid,folds,test,timeline,periods), model


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache',type=Path,default=Path('out/fno/data'))
    parser.add_argument('--download',action='store_true')
    parser.add_argument('--output',type=Path,default=Path('out/fno'))
    args = parser.parse_args()
    results, model = experiment(collect(args.cache,args.download))
    args.output.mkdir(parents=True,exist_ok=True)
    for name, content in [('accuracy',results),('observer',model)]:
        (args.output/(name+'.json')).write_text(json.dumps(content,allow_nan=False,separators=(',',':'))+'\n')
    for r in results['evaluated']:
        print(r['name'],r['forecast'],r['fills']['normal'])
