import json
import unittest
from unittest.mock import patch

import numpy as np

from fno import chart_check as cc


class ChartReview(unittest.TestCase):
    def test_disagreement_vetoes_even_a_majority(self):
        votes = [[0,0,0],[1,0,0],[0,-1,-1],[1,1,-1],[1,-1,0],[1,1,1]]
        self.assertEqual(cc.combine(votes).tolist(), [0,1,-1,0,0,1])
        self.assertEqual(cc.combine(votes,2).tolist(), [0,0,-1,0,0,1])
        self.assertEqual(cc.combine(np.empty((2,0))).tolist(), [0,0])
        with self.assertRaises(ValueError):
            cc.combine([[2,1,1]])

    def test_charts_end_at_ten_and_face_the_trade(self):
        quotes = {t:{(20250703,25000):(100,100+(t-560)/4,25000-(t-560)/2)}
                  for t in range(560,601,5)}
        example = cc.card('2025-07-01',[-1,0,0],quotes)
        self.assertEqual(set(example),{'spot','premium','days','sources','side'})
        self.assertEqual(example['days'],2)
        self.assertEqual(example['spot'],example['premium'])
        self.assertEqual(example['spot'][-1],8.)
        quotes[610] = {(20250703,25000):(1,2,25000)}
        self.assertEqual(cc.card('2025-07-01',[-1,0,0],quotes),example)
        with self.assertRaises(ValueError):
            cc.card('2025-07-01',[1,-1,0],quotes)

    def test_each_review_belongs_to_one_ordered_deck(self):
        cards = {'a':{'premium':[0,1]},'b':{'premium':None}}
        votes = dict(deck=cc.fingerprint(cards),decisions=['drive','missing'])
        self.assertEqual(cc.decisions(cards,votes), {'a':'drive','b':'missing'})
        with self.assertRaises(ValueError):
            cc.decisions(dict(reversed(list(cards.items()))),votes)
        for bad in (['turn'], ['turn','drive'], ['invalid','missing']):
            with self.assertRaises(ValueError):
                cc.decisions(cards,dict(votes,decisions=bad))

    def test_previous_profits_exclude_controls_and_current_quarter(self):
        dates = ['2025-06-'+str(i).zfill(2) for i in range(1,21)] + ['2025-07-01']
        names = ['first','second','Always call']
        signal = np.tile([1,-1,-1],(21,1))
        labels = np.ones((21,2,2,2))
        labels[:-1,0,1,1] = -1
        labels[-1,0,1,1] = 5000
        picked, audit = cc.prior_selection(dates,names,signal,labels)
        self.assertEqual(picked.tolist(),[1])
        self.assertEqual(audit[0]['names'],['first'])
        self.assertEqual(audit[0]['through'],'2025-06-20')
        no_picks, _ = cc.prior_selection(dates[1:],names,signal[1:],labels[1:])
        self.assertEqual(no_picks.tolist(),[0])

    def test_cash_and_premium_checked_before_each_fill(self):
        quotes = {'a':{'prices':{'610':[384,384]}}, 'b':{'prices':{'610':[380,380]}}}
        result = dict(status='CLOSED',net=-16000,stress=-16065)
        with patch.object(cc,'option_trade',return_value=result):
            self.assertEqual(cc.replay(['a','b'],[1,-1],quotes)[1],[-16000,None])
            self.assertEqual(cc.replay(['a','b'],[1,-1],quotes,double=True)[1],[None,-16065])
        with patch.object(cc,'option_trade',return_value={'status':'UNRESOLVED'}):
            with self.assertRaises(ValueError):
                cc.replay(['a','b'],[1,-1],quotes)

    def test_checked_in_charts_match_the_recorded_review_and_account(self):
        review = json.loads((cc.BASE/'chart_votes.json').read_text())
        report = json.loads((cc.BASE/'chart_check.json').read_text())
        cards = {c['day']:{k:c[k] for k in ('side','sources','days','spot','premium')}
                 for c in report['charts']}
        reasons = cc.decisions(cards,review)
        self.assertEqual(len(cards),112)
        self.assertEqual(sum(r in cc.KEEP for r in reasons.values()),51)
        for c in report['charts']:
            self.assertEqual(c['reason'],reasons[c['day']])
            self.assertEqual(c['keep'],c['reason'] in cc.KEEP)
            self.assertEqual(c['reviewed'],c['net'] if c['keep'] else None)
        for field, method in [('net','Combined'),('reviewed','Chart review')]:
            fills = [c[field] for c in report['charts'] if c[field] is not None]
            totals = report['results'][method]['standard']
            self.assertEqual(len(fills),totals['closed'])
            self.assertEqual(sum(p>0 for p in fills),totals['wins'])
            self.assertAlmostEqual(sum(fills),totals['net'])

    def test_subset_diagnostic_rejects_changed_or_new_trades(self):
        for altered in ([1, 4, None],[None, None, 3]):
            with self.assertRaises(ValueError):
                cc.thinning([1,2,None],altered)
        s = cc.thinning([1,-3,None],[1,-3,None])
        self.assertEqual(s['as_profitable'],1.)
        self.assertEqual(s['as_many_wins'],1.)
        self.assertEqual(s['as_small_dd'],1.)

    def test_original_single_option_scores_do_not_reach_target(self):
        self.assertEqual(cc.desk_scores(),{'days':126,'max_score':.59466,'at_80':0})
