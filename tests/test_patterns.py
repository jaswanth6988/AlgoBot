import unittest

from fno.patterns import outcome, path_bp


class Patterns(unittest.TestCase):
    def test_morning_ignores_later_prices_and_rejects_gaps_and_conflicts(self):
        groups = {t: {(20260707, 25000): (1., 1., 25000 + (t-560)*5)}
                  for t in range(560, 611, 5)}
        self.assertEqual(path_bp(groups), list(range(0, 81, 10)))
        groups[610].clear()
        self.assertEqual(path_bp(groups)[-1], 80)
        groups[585][20260707, 25100] = (1., 1., 11111)
        self.assertIsNone(path_bp(groups))
        del groups[585]
        self.assertIsNone(path_bp(groups))

    def test_each_alternative_uses_the_cap_and_a_complete_round_trip(self):
        row = dict(day='2026-01-05', prices={str(t): [200.]*6 for t in range(610, 906, 5)})
        self.assertEqual(outcome(row, 'Straddle')['status'], 'Premium cap')
        self.assertEqual(outcome(row, 'Call')['status'], 'CLOSED')
        row['prices']['905'][0] = 0
        with self.assertRaisesRegex(ValueError, 'Unresolved'):
            outcome(row, 'Call')
