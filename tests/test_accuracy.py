import json
from pathlib import Path
import unittest

import numpy as np

from fno import accuracy as a


def record(day, net, p=.5, premium=5000):
    return dict(day=day, action='Call', base=.42, p=[p], fills=[
        [premium, net, net-65.], [premium, net-50., net-115.]])


class AccuracyTrials(unittest.TestCase):
    def test_training_and_selection_are_before_the_scoring_date(self):
        with self.assertRaisesRegex(ValueError, 'Training crosses'):
            a.training([dict(day=a.HOLDOUT)], 'Put', 'All weekdays', a.HOLDOUT)
        with self.assertRaisesRegex(ValueError, 'Selection crossed'):
            a.select([record(a.HOLDOUT, 1.)])
        with self.assertRaisesRegex(ValueError, 'Period overlap'):
            a.predict_period([dict(day=a.HOLDOUT)], [dict(day=a.HOLDOUT)])
        with self.assertRaisesRegex(ValueError, 'chronological'):
            a.experiment([dict(day='2025-02-05'),dict(day='2025-02-05')])

    def test_action_specific_history_omits_unknown_or_unaffordable_outcomes(self):
        examples = [dict(day='2024-01-01',x=[i]*20,
                         labels={'Put':[120,(-1)**i,0],'Call':None}) for i in range(61)]
        examples.append(dict(day='2024-01-02',x=[8]*20,labels={'Put':'UNRESOLVED','Call':None}))
        x, y = a.training(examples, 'Put','All weekdays',a.HOLDOUT)
        self.assertEqual(x.shape,(61,20))
        self.assertEqual(y.sum(),31)
        with self.assertRaisesRegex(ValueError,'Insufficient'):
            a.training(examples, 'Call','All weekdays',a.HOLDOUT)
        with self.assertRaisesRegex(ValueError,'Unresolved'):
            a.replay([dict(action='Put',p=[1.],base=.4,fills=['UNRESOLVED',None])])

    def test_threshold_only_skips_and_cash_checks_follow_each_replay(self):
        rows=[record('2025-07-01',-16000,.4,20000),record('2025-07-02',2000,.39,24000)]
        self.assertEqual(a.replay(rows)[0].tolist(), [-16000,0])
        self.assertEqual(a.replay(rows,0,.4)[1].tolist(), [True, False])
        self.assertEqual(a.replay(rows,0,.41)[0].tolist(), [0,0])
        self.assertEqual(a.replay(rows,0,.4,late=True,stress=True)[0].tolist(), [-16115,0])
        self.assertEqual(a.replay([record('2025-07-01',100,.5,24990)],stress=True)[1].tolist(),[False])
        with self.assertRaisesRegex(ValueError,'sufficiently active'):
            a.select([record('2024-01-01',20,.98)])

    def test_forecast_accuracy_is_not_win_rate_or_probability_error(self):
        d=a.diagnostic(np.array([1.,0.,0.,0.]),np.array([.5,.3,.5,.1]))
        self.assertEqual(d['accuracy'],.75)
        self.assertEqual(d['wins'],1)
        self.assertEqual(d['called_win'],2)
        self.assertEqual(d['true_wins'],1)
        self.assertAlmostEqual(d['brier'],.15)

    def test_reproducible_full_scorecard_and_stress_checks(self):
        result=json.loads((Path(a.BASE)/'accuracy.json').read_text())
        self.assertEqual(result['models'],len(a.GRID))
        self.assertEqual(result['trials'],len(a.CUTS)*len(a.GRID))
        self.assertEqual(len(result['selection']['grid']),96)
        self.assertTrue(all(f['through']<f['start']<=f['end']<a.HOLDOUT for f in result['selection']['folds']))
        self.assertTrue(all(f['ranked_through']<f['start'] and f['through']<f['start'] for f in result['periods']))
        self.assertEqual(len(result['periods']),5)
        original, fixed, *others = result['evaluated']
        rows=result['journal']
        self.assertEqual(len(set(r['day'] for r in rows)),90)
        for col,model in [('original',original),('fixed',fixed)]:
            self.assertEqual(model['forecast']['correct'],sum((r[col]>=.5)==(r['net']>0) for r in rows))
            chosen=rows if col=='original' else [r for r in rows if r['kept']]
            self.assertAlmostEqual(sum(r['net'] for r in chosen),model['fills']['normal']['net'])
            self.assertAlmostEqual(sum(r['stress'] for r in chosen),model['fills']['stress']['net'])
        self.assertEqual(original['fills']['normal']['net'],6276.83)
        self.assertEqual(fixed['forecast']['true_wins'],2)
        self.assertTrue(all(r['fills']['normal']['net']<0 for r in [fixed,*others]))
        self.assertLess(result['paired']['accuracy'][0],0)
        self.assertGreater(result['paired']['accuracy'][1],0)
