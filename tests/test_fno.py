"""Checks for the NIFTY training and paper replay. Fixtures are isolated from research."""
import json
from pathlib import Path
import unittest

from fno.checks import entry_cap, uncertainty
from fno.learn import fit, decide, predict, summarize
from fno.paper import accounting, option_trade
from fno.prepare import feature_snapshot
from fno.source import verify, number

BASE = Path(__file__).resolve().parents[1] / 'fno'


def row():
    return {'day':'2026-01-05', 'prices':{str(t):[100.]*6 for t in range(610,906,5)}}


class Accounting(unittest.TestCase):
    def test_costs_and_sides(self):
        self.assertEqual(accounting([(78,68,-1)]), accounting([(68,78,1)]))
        v=accounting([(100,120,1)])
        self.assertEqual(v['gross'],1300)
        self.assertEqual(v['slippage'],65)
        self.assertAlmostEqual(v['net'],1300-65-v['fees'],places=2)
        self.assertLess(accounting([(100,120,1)],slip=1)['net'],v['net'])
        self.assertLess(accounting([(25000,25010,1)],False)['net'],0)
        with self.assertRaises(ValueError):
            accounting([(0,10,1)])

    def test_target_can_close_at_loss(self):
        day=row()
        day['prices']['615'][0]=150
        day['prices']['620'][0]=70
        out=option_trade(day,'Call')
        self.assertEqual((out['reason'],out['exit_minute']),('Target',620))
        self.assertLess(out['net'],0)

    def test_gaps_missing_marks_and_basket_atomicity(self):
        day=row()
        day['prices']['610'][1]=0
        self.assertEqual(option_trade(day,'Straddle')['status'],'NO ENTRY')
        day['prices']['615'][0]=50
        day['prices']['620'][0]=0
        day['prices']['625'][0]=10
        out=option_trade(day,'Call')
        self.assertEqual((out['reason'],out['exit_minute']),('Stop',625))
        self.assertLess(out['net'],-1250)

    def test_open_trade_is_never_a_win(self):
        day=row()
        day['prices']['905'][0]=0
        out=option_trade(day,'Call')
        self.assertEqual(out['status'],'UNRESOLVED')
        self.assertIsNone(uncertainty([out]))
        stats=summarize([out,dict(status='SKIP')])
        self.assertEqual(stats['unresolved'],1)
        self.assertIsNone(stats['win_rate'])
        self.assertIsNone(stats['score'])

    def test_cap_sums_long_legs(self):
        day=row()
        day['prices']['610'][:2]=[200.,200.]
        items=[dict(day=day['day'],status='CLOSED',action='Straddle')]
        checked=entry_cap([day],items)
        self.assertEqual(checked['journal'][0]['reason'],'Premium cap')
        self.assertEqual(items[0]['status'],'CLOSED')


class Research(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data=json.loads((BASE/'report.json').read_text())

    def test_signal_never_uses_future_or_expiring_contract(self):
        groups={t:{(ex,k):(120.,110.,25005.) for ex in (20260105,20260106)
                   for k in range(24800,25201,100)} for t in (560,580,600,610)}
        snap=feature_snapshot('2026-01-05',groups)
        self.assertEqual(snap[:2],(20260106,25000))
        groups[610].clear()
        self.assertEqual(feature_snapshot('2026-01-05',groups),snap)
        del groups[600][20260106,25000]
        with self.assertRaises(KeyError):
            feature_snapshot('2026-01-05',groups)

    def test_training_window(self):
        with self.assertRaisesRegex(ValueError,'Training'):
            fit([{'day':'2025-07-01'}],'futures')
        for k in ('options','futures'):
            d=self.data[k]
            self.assertLess(d['model']['last'],d['test_start'])
            self.assertLess(d['model']['last'],'2025-07-01')
            self.assertTrue(all(x['day']>=d['test_start'] for x in d['ml_journal']))

    def test_no_trading_on_high_win_score_with_negative_net(self):
        self.assertIsNone(decide('ML profit','options',[],{'Call':{'ev':-1,'p':.99}}))
        self.assertIsNone(decide('ML 80','options',[],{'Put':{'ev':200,'p':.79}}))
        with self.assertRaises(ValueError):
            predict(self.data['options']['model'],[float('nan')]*14)

    def test_cost_stress_and_journal_reconciliation(self):
        opt=self.data['options']
        self.assertEqual(opt['holdout']['ML 80']['closed'],0)
        for x in [opt,self.data['futures']]:
            self.assertEqual(summarize(x['ml_journal']),x['holdout'][x['ml_pick']])
        cap=opt['capped']
        self.assertEqual(summarize(cap['journal']),cap['stats'])
        self.assertEqual(uncertainty(cap['journal']),cap['block_interval'])
        self.assertEqual(cap['stats']['closed'],94)
        self.assertEqual(cap['stats']['wins'],43)
        self.assertEqual(cap['stats']['net'],5069.18)
        self.assertLess(cap['stats']['stress'],0)
        self.assertEqual(cap['stats']['unresolved'],0)

    def test_untrusted_inputs(self):
        with self.assertRaises(ValueError):
            verify(b'bad','a'*64)
        with self.assertRaises(ValueError):
            number('NaN')

    def test_date_partitions(self):
        locked=[set(json.loads((BASE/f).read_text())) for f in ['options.lock.json','other.lock.json']]
        self.assertFalse(locked[0]&locked[1])
        self.assertEqual(len(locked[0]|locked[1]),self.data['inputs']['option_days'])
        self.assertEqual(self.data['inputs']['option_rows'],34948281)
        self.assertEqual(self.data['inputs']['futures']['usable'],4262)

    def test_later_sessions_preserve_original_track(self):
        later=json.loads((BASE/'latest.json').read_text())
        original=self.data['options']['capped']['journal']
        self.assertGreater(later['extra'][0]['day'],original[-1]['day'])
        self.assertEqual(later['stats'],summarize(original+later['extra']))
        self.assertEqual(later['stats']['closed'],96)
        self.assertEqual(later['stats']['net'],2460.78)
        self.assertLess(later['stats']['stress'],0)

    def test_expanding_dates_are_strictly_in_the_past(self):
        from fno.learn import fit_before
        with self.assertRaisesRegex(ValueError,'Training'):
            fit_before([dict(day='2026-01-01')],'options','2026-01-01')
        checks=json.loads((BASE/'robustness.json').read_text())
        self.assertEqual(len(checks['fits']),15)
        for m in checks['fits']:
            self.assertLess(m['last'],m['month']+'-01')
        self.assertEqual(checks['comparisons']['frozen']['stats'],self.data['options']['capped']['stats'])

    def test_delay_cannot_take_profit_before_entry(self):
        from fno.robustness import delay
        d=row()
        d['prices']['615'][0]=150.
        late=delay(d)
        self.assertEqual(d['prices']['610'][0],100.)
        self.assertEqual(late['prices']['610'][0],150.)
        self.assertEqual(option_trade(late,'Call')['exit_minute'],625)

    def test_extended_archive_stays_separate(self):
        hashes=json.loads((BASE/'additional.lock.json').read_text())
        primary=json.loads((BASE/'options.lock.json').read_text())
        others=json.loads((BASE/'other.lock.json').read_text())
        extra=json.loads((BASE/'extended.json').read_text())
        latest=json.loads((BASE/'latest.json').read_text())
        self.assertEqual(len(set(hashes)|set(primary)|set(others)),1407)
        self.assertFalse(set(hashes)&(set(primary)|set(others)))
        self.assertEqual(extra['extra_rows']+self.data['inputs']['option_rows'],46113755)
        self.assertEqual(extra['subsequent_primary'],latest['extra'])
        self.assertLess(extra['training_end'],'2025-07-01')
        self.assertEqual(extra['comparisons']['original'],self.data['options']['capped']['stats'])

    def test_examined_fill_costs_match_frozen_results(self):
        from fno.friction import stress
        data=json.loads((BASE/'friction.json').read_text())
        latest=json.loads((BASE/'latest.json').read_text())
        self.assertEqual(sum(data['baskets'].values()),96)
        self.assertEqual(data['scenarios']['0.5']['net'],latest['stats']['net'])
        self.assertEqual(data['scenarios']['1.0']['net'],latest['stats']['stress'])
        self.assertLess(data['cushion'],.2)
        test=stress([[(100.,104.,1)]])
        self.assertTrue(1<test['break_even_per_fill']<2)
        extra=json.loads((BASE/'extended.json').read_text())
        self.assertLess(extra['earlier_model']['last'],'2025-07-01')
        self.assertEqual(extra['earlier_model']['n'],317)
        self.assertEqual(extra['additional_checks']['complete']['stats']['net'],9227.24)
        self.assertEqual(extra['additional_checks']['late']['stats']['net'],-15375.33)
