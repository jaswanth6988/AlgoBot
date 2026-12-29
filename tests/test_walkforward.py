import json
from pathlib import Path
import unittest

import numpy as np

from fno import walkforward as wf
from fno.paper import option_trade
from fno.robustness import delay


def sample(day):
    return dict(day=day, count=12, x=[.05]*14, moves=[0,2,4,6,8,10,12,14,20],
                fills=[[[11, 10], [-9, -10]], [[14, 13], [-3, -4]]])


class QuarterlyComparison(unittest.TestCase):
    def test_current_outcomes_never_enter_their_own_fit(self):
        rows = list(map(sample, ['2023-12-29', '2024-01-03', '2024-03-01', '2024-04-01']))
        rows[1]['fills'][0][0][1] = -5000.
        rows[2]['fills'][0][1] = None
        seen = []

        def fit(train, y, future):
            self.assertEqual(train.shape[1], 35)
            seen.append(y.tolist())
            return np.ones((len(future), len(wf.MODELS)), dtype=np.int8)

        names, folds, action, labels, dates = wf.runs(rows, fit)
        self.assertEqual(seen, [[[10,-10]], [[10,-10],[-5000,-10]]])
        self.assertTrue(all(f['through'] < f['start'] for f in folds))
        self.assertEqual(action[:, names.index('Staircase')].tolist(), [1,1,1])
        self.assertEqual(action[:, names.index('Fade · Staircase')].tolist(), [-1,-1,-1])
        self.assertEqual(labels[0,0,0,1], -5000.)
        self.assertEqual(dates[0], '2024-01-03')
        with self.assertRaises(ValueError):
            wf.runs(rows + rows[:1], fit)

    def test_invalid_dates_and_missing_fills_cannot_become_labeled_trades(self):
        rows = list(map(sample, ['2023-12-27','2023-12-28','2024-01-03']))
        rows[0]['fills'][0][0] = 'UNRESOLVED'
        def predict(x,y,future):
            self.assertEqual(len(x), 1)
            return np.zeros((len(future), len(wf.MODELS)), dtype=np.int8)
        wf.runs(rows, predict)
        rows[2]['fills'][0][0] = 'UNRESOLVED'
        with self.assertRaisesRegex(ValueError, 'unresolved'):
            wf.runs(rows, predict)
        rows[2] = dict(day='2024-01-03', skip='Missing quotes')
        _, _, signals, *_ = wf.runs(rows, predict)
        self.assertFalse(signals.any())

    def test_lookups_keep_direction_timings_costs_and_skips_separate(self):
        fills = np.array([sample('2024-01-01')['fills']], dtype=float)
        fills[0,0,1] = np.nan
        values, filled = wf.execute(np.array([[1,-1,0]]), fills)
        self.assertEqual(values[0].tolist(), [[[11,10],[14,13]], [[0,0],[-3,-4]], [[0,0],[0,0]]])
        self.assertEqual(filled[0].tolist(), [[True,True],[False,True],[False,False]])
        self.assertEqual(wf.choose(np.array([[10,0], [5,7], [0,-1], [4,4]])).tolist(), [1,-1,0,0])

    def test_entry_cap_triggers_and_late_replay(self):
        row = dict(day='2025-07-01', prices={str(t):[100.,200.] for t in range(610,906,5)})
        row['prices']['615'][0] = 150.
        row['prices']['620'][0] = 140.
        for r in (row, delay(row)):
            for side in wf.SIDES:
                ref = option_trade(r, side)
                self.assertEqual(wf.settle(r,side), [ref['net'],ref['stress']])
        row['prices']['610'][0] = 400.
        self.assertIsNone(wf.settle(row, 'Call'))
        row['prices']['905'][1] = 0.
        self.assertEqual(wf.settle(row, 'Put'), 'UNRESOLVED')

    def test_stats_include_idle_dates_and_real_drawdown(self):
        values = np.tile(np.array([10.,-20.,0.,-5.,20.,35.,5.])[:,None,None], (1,2,2))
        metrics = wf.stats(values, values[:,:,0]!=0)
        self.assertEqual(metrics['drawdown'],25.)
        self.assertEqual(metrics['net'],45.)
        self.assertEqual(metrics['trim'],-20.)
        self.assertEqual(metrics['closed'],6)
        self.assertEqual(metrics['wins'],4)
        net = np.column_stack([values[:,0,0], values[:,0,0], np.zeros(len(values))])
        lo, hi, p = wf.resample(net)
        self.assertEqual(p[0], p[1])
        self.assertLess(lo[0], hi[0])
        self.assertEqual(p[2], 1.)

    def test_report_keeps_every_quarter_and_strategy(self):
        report = json.loads((Path(__file__).resolve().parents[1]/'fno/walkforward.json').read_text())
        self.assertEqual(report['source_days'], 1407)
        self.assertEqual(report['days'], sum(q['dates'] for q in report['folds']))
        self.assertEqual(report['unresolved_dates'], ['2023-05-02'])
        self.assertEqual(len(report['folds']), 11)
        self.assertEqual(len(report['results']), 28)
        self.assertTrue(all(f['through']<f['start']<=f['end'] for f in report['folds']))
        self.assertTrue(all(r['adjusted_p']>.05 for r in report['results']))
        for row in report['results']:
            self.assertEqual(len(row['quarterly']), len(report['folds']))
            for k in ('net', 'stress', 'closed'):
                self.assertAlmostEqual(sum(q[k] for q in row['quarterly']), row['full'][k])
            self.assertLessEqual(row['full']['closed'], row['signals'])
            self.assertLessEqual(row['primary']['closed'], row['full']['closed'])
        v = next(r for r in report['results'] if r['name']=='V turn')
        self.assertEqual(v['full']['net'], 29141.2)
        variants = [r for r in report['reversal'] if r['cutoff']==10]
        self.assertEqual([r['net'] for r in variants], [-11290.3, 29141.2, -324.04])
        for k in v['full']:
            self.assertEqual(v['full'][k], variants[1][k])

    def test_signal_cross_check_with_original_javascript_classifier(self):
        rows = [dict(day='2024-01-03',moves=[0,-3,-5,-7,-10,-8,-5,-2,0])]
        names, actions = wf.classify(rows)
        labels = np.array([sample('2024-01-03')['fills']])
        check = wf.reversal_checks(rows, actions, labels, ['2024-01-03'], names)
        self.assertEqual(len(check), 15)
        self.assertEqual(check[7]['net'], 11)
        with self.assertRaisesRegex(ValueError, 'differs'):
            wf.reversal_checks(rows, -actions, labels, ['2024-01-03'], names)
