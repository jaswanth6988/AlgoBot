import unittest
from datetime import datetime
from algo.market import IST
from algo.options import session


def tick(t,state,bid,ask,token='ABC'):
    stamp = datetime.fromisoformat('2025-01-07T'+t).replace(tzinfo=IST)
    leg = dict(security_id=token,top_bid_price=bid,top_ask_price=ask,
               top_bid_quantity=100,top_ask_quantity=100)
    chain = dict(strikes={'20000':{'ce':leg}},underlying_ltp=20000,expiry='2025-01-09')
    plan = dict(signal='09:45',entry_time='09:50',state=state,side='LONG')
    return stamp,dict(chain=chain,comparisons={'Ridge':plan})


class Options(unittest.TestCase):
    def setUp(self):
        self.ticks = [tick('09:45','PENDING',98,99),tick('09:50','PENDING',99,100),
                      tick('09:55','OPEN',103,104),tick('10:00','CLOSED',102,103)]

    def test_pay_offer_exit_bid(self):
        out = session(self.ticks,'Ridge',50,6000,20)
        self.assertEqual(out['net_inr'],60)
        self.assertEqual(out['status'],'CLOSED')

    def test_skip(self):
        for ticks,lot,budget in [(self.ticks,50,5000),(self.ticks[1:],50,6000),
                                  (self.ticks,150,20000),(self.ticks[::2],50,6000)]:
            out = session(ticks,'Ridge',lot,budget,20)
            self.assertTrue(out['status'].startswith('SKIP'))
            self.assertNotIn('net_inr',out)

    def test_unresolved(self):
        self.ticks[-1]=tick('10:00','CLOSED',200,201,'OTHER')
        out=session(self.ticks,'Ridge',50,6000,20)
        self.assertTrue(out['status'].startswith('OPEN'))
        self.assertNotIn('net_inr',out)

    def test_does_not_confuse_guarded_and_ridge(self):
        self.assertEqual(session(self.ticks,'Guarded',50,6000,20)['status'],'NO SIGNAL')
