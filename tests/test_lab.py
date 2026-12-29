import contextlib
import io
import json
from pathlib import Path
from statistics import stdev
import unittest

import numpy as np

from fno.lab import calibrate, entries, ENTRY, EXITS, FAMILIES, MISSING, paths, rank
from fno.paper import option_trade
from fno.robustness import delay
from paper.run import parse_mode

ROOT = Path(__file__).resolve().parents[1]


class ResearchLab(unittest.TestCase):
    def test_calibration_cannot_use_selection_or_test_period(self):
        with self.assertRaisesRegex(ValueError, 'precede'):
            calibrate([{'day': '2024-01-01'}])
        with self.assertRaisesRegex(ValueError, 'precede'):
            calibrate([{'day': '2026-01-01'}])

    def test_exit_engine_matches_reference_for_both_sides_and_late_entries(self):
        row = dict(prices={str(t): [100., 120.] for t in range(610, 906, 5)})
        row['prices']['615'] = [84., 145.]
        row['prices']['620'] = [0., 0.]
        row['prices']['625'] = [127., 85.]
        for side, action in enumerate(['Call', 'Put']):
            for start, data in [(610, row), (615, delay(row))]:
                computed = paths(row, side, start)
                for i, (take, stop, end) in enumerate(EXITS):
                    if end == 905:
                        trade = option_trade(data, action, take, -stop)
                        self.assertEqual(list(computed[i]), [trade['net'], trade['stress'], 1])
        row['prices']['610'][0] = 500
        self.assertFalse(paths(row, 0, 610).any())

    def test_gaps_do_not_become_zero_returns(self):
        row = dict(prices={str(t): [100., 120.] for t in range(610, 906, 5)})
        row['prices']['810'][0] = 0.
        result = paths(row, 0, 610)
        for i, (_, _, end) in enumerate(EXITS):
            self.assertEqual(result[i, 2], MISSING if end == 810 else 1)

    def test_selection_score_is_worst_case_with_skips_and_coverage_rules(self):
        n = 90
        choices = np.array([[0, 1, -1]*30, [0, 0, 1]*30])
        data = np.ones((n, 2, len(EXITS), 3))
        data[:, 0, :, :2] = [100., 75.]
        data[:, 1, :, :2] = [-25., -50.]
        late = data.copy()
        late[:, :, :, :2] -= 10.
        late[1, 0, 0, 2] = MISSING
        blocks = [np.arange(n)//30 == i for i in range(3)]
        scores = rank(choices, [data, late], blocks)
        expected = [0., 65., -60.]*30
        self.assertAlmostEqual(scores[0, 1], sum(expected)/n - stdev(expected)/np.sqrt(n))
        self.assertTrue(np.isneginf(scores[1]).all())
        self.assertTrue(np.isneginf(scores[0, 0]))

    def test_entry_signs_filters_and_skips(self):
        x = np.array([[1.], [-1.], [0.], [1.]])
        filters = [np.ones((4, 4), dtype=bool) for _ in range(4)]
        valid = np.array([True, True, True, False])
        configs = [(1, 0, 0, 0, 0, 0), (-1, 0, 0, 0, 0, 0)]
        result = entries((x, filters, valid), 0, np.ones(7), configs)
        self.assertEqual(result.tolist(), [[1,-1,0,0], [-1,1,0,0]])

    def test_report_shows_negative_results_and_earlier_selection(self):
        report = json.loads((ROOT/'fno/lab.json').read_text())
        self.assertEqual(report['configurations'], len(ENTRY)*len(EXITS)*len(FAMILIES))
        self.assertLess(report['distinct_entry_paths'], report['configurations'])
        self.assertEqual(report['calibration']+report['validation']+report['test'], 911)
        selected = max(report['families'], key=lambda r: r['score'])
        self.assertEqual(selected['family'], report['selected'])
        self.assertEqual(selected['test']['net'], -50557.26)
        self.assertTrue(all(r['test']['without_three_best'] < 0 for r in report['families']))


    def test_walk_forward_uses_only_earlier_history(self):
        report = json.loads((ROOT/'fno/lab.json').read_text())
        study = report['quarterly']
        periods = study['periods']
        self.assertEqual(len(periods), 5)
        self.assertEqual(periods[0]['family'], report['selected'])
        self.assertEqual(periods[-1]['end'], report['end'])
        self.assertTrue(all(p['last_used'] < p['start'] <= p['end'] for p in periods))
        self.assertTrue(all(p['end'] < q['start'] for p, q in zip(periods, periods[1:])))
        for key in ['closed', 'net', 'stress']:
            self.assertAlmostEqual(sum(p[key] for p in periods), study['total'][key])


class ExecutionMode(unittest.TestCase):
    def test_default_is_paper_no_abbreviations_or_conflicting_modes(self):
        for args in [[], ['--paper']]:
            self.assertEqual(parse_mode(args), 'paper')
        for mode in ['live', 'status', 'check']:
            self.assertEqual(parse_mode(['--'+mode]), mode)
        for args in [['--l'], ['--paper', '--live'], ['--live', '--status']]:
            with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                parse_mode(args)

    def test_worker_contains_no_live_order_code(self):
        from paper.bundle import build
        worker = build()
        for fragment in ('/smart/order', "call('smart/order'", 'live.sqlite', 'function runLive('):
            self.assertNotIn(fragment, worker)
