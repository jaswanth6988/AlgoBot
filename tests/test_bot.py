import csv
import io
import tempfile
import unittest
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock
from contextlib import redirect_stdout

from algo.market import Bar,IST,parse,read,save,demo
from algo.signals import Journal,Setup,simulate,predict,setup
from algo.ind import Market
from algo.source import resample
from algo.watch import prefix,observe
from algo.research import replay,summarize
from algo.report import write

STAMP = datetime(2025,1,2,9,15,tzinfo=IST)
FLAT = Bar(100,100,100,100)
S = Setup(2,1,1.,(),'test')


def sim(bars,d=1,cost=0):
    return simulate('2025-01-02',[FLAT]*4+bars,S,d,cost,25.)


class Fills(unittest.TestCase):
    def test_delay(self):
        self.assertEqual(sim([])['state'],'PENDING')
        self.assertEqual(sim([FLAT])['entry_time'],'09:35')
        self.assertEqual(sim([FLAT])['state'],'OPEN')

    def test_ambiguous_stop_first(self):
        for d in [-1,1]:
            r = sim([Bar(100,104,95,102)],d)
            self.assertEqual(r['points'],-1.)
            self.assertEqual(r['reason'],'stop')

    def test_gaps(self):
        r = sim([FLAT,Bar(97,103,96,101)])
        self.assertEqual(r['points'],-3.)
        self.assertEqual(r['reason'],'gap stop')
        self.assertEqual(sim([FLAT,Bar(97,103,96,101)],-1)['points'],2.)

    def test_trail_next_bar(self):
        r = sim([Bar(100,101.7,99.5,101.5),Bar(101,101,100,100.2)])
        self.assertEqual(r['reason'],'trailing stop')
        self.assertEqual(r['exit_bar'],'09:40')
        self.assertEqual(r['exit'],100.5)

    def test_exit_before_close(self):
        r = sim([FLAT]*71)
        self.assertEqual((r['reason'],r['exit_bar']),('time','15:15'))

    def test_cost_and_budget(self):
        r = sim([Bar(100,100,98,99)],cost=3)
        self.assertAlmostEqual(r['net_points'],-1-199*.0003)
        self.assertAlmostEqual(r['exposure'],25/106)
        with self.assertRaises(ValueError):
            Journal(float('nan'),25)


class Candles(unittest.TestCase):
    def test_timezone_and_forming_bar(self):
        rows = [[STAMP.isoformat(),*FLAT],[(STAMP+timedelta(minutes=5)).isoformat(),*FLAT]]
        self.assertEqual(prefix(rows,STAMP+timedelta(minutes=6)),[FLAT])
        with self.assertRaises(ValueError):
            prefix(rows,STAMP+timedelta(minutes=16))

    def test_bad_data(self):
        r = [STAMP.isoformat(),*FLAT]
        for rows in [[r,r],[r],[r,[(STAMP+timedelta(minutes=10)).isoformat(),*FLAT]]]:
            with self.assertRaises(ValueError):
                parse(rows)
        for bad in [float('nan'),float('inf'),0,-3,105]:
            with self.assertRaises(ValueError):
                parse([[r[0],bad,101,99,100,1]],partial='2025-01-02')

    def test_csv(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'bars.csv'
            days=demo(4)
            save(path,days)
            self.assertEqual(read(path),days)

    def test_aggregation_and_missing_minute(self):
        data = 'Timestamp,Open,High,Low,Close\n'+''.join(
            f'{(STAMP+timedelta(minutes=i)).isoformat()},100,{110+i},90,101\n' for i in range(375))
        days,bad = resample(data.encode())
        self.assertFalse(bad)
        self.assertEqual(days['2025-01-02'][0],Bar(100,114,90,101))
        self.assertFalse(resample(data.rsplit('\n',2)[0].encode())[0])


class Feed(unittest.TestCase):
    def setUp(self):
        self.api = Market.__new__(Market)
        self.api.get = Mock()

    def test_paging(self):
        self.api.get.return_value={'success':True,'data':{'NSE_3045':{'candles':None}}}
        self.assertEqual(self.api.history('NSE_3045',STAMP,STAMP+timedelta(days=13)),[])
        calls = self.api.get.call_args_list
        self.assertEqual(len(calls),3)
        self.assertEqual(calls[0].args[1]['end_time'],calls[1].args[1]['start_time'])
        self.assertEqual(calls[0].args[1]['start_time'],int(STAMP.timestamp()*1000))

    def test_expired(self):
        self.api.get.return_value={'success':True,'data':{'ABC':{'candles':[
            dict(ts=int(STAMP.timestamp()),o=100,h=100,l=100,c=100,v=0)]}}}
        row=self.api.history('ABC',STAMP,STAMP+timedelta(minutes=5),'NFO')[0]
        self.assertEqual(row[0],STAMP.isoformat())
        self.assertEqual(self.api.get.call_args.args[1]['trading-symbols'],'ABC')

    def test_instrument_resolution(self):
        self.api.get.return_value='EXCH,SEGMENT,SECURITY_ID\nNSE,NIFTY BANK,17\nBSE,BSE SENSEX,99'
        self.assertEqual(self.api.index('BANKNIFTY'),'NIDX_17')
        self.assertEqual(self.api.index('SENSEX'),'BIDX_99')
        with self.assertRaises(ValueError):
            self.api.index('NIFTY50')

    def test_no_order_path(self):
        api=Market.__new__(Market)
        with self.assertRaises(ValueError):
            api.get('orders',{})

    def test_missing_instrument(self):
        self.api.get.return_value={'success':True,'data':{}}
        with self.assertRaises(ValueError):
            self.api.history('NSE_1',STAMP,STAMP+timedelta(days=1))

    def test_snapshot(self):
        self.api.get.return_value={'status':'success','data':{'expiry':'2025-01-09','strikes':{'100':{}}}}
        with self.assertRaises(ValueError):
            self.api.chain('NIDX_2','2025-01-08')
        self.api.history=Mock(return_value=[[STAMP.isoformat(),*FLAT]])
        with tempfile.TemporaryDirectory() as path, redirect_stdout(io.StringIO()):
            folder=Path(path)
            e=observe(self.api,'NIDX_2',Journal(),STAMP+timedelta(minutes=6),folder,'2025-01-09')
            self.assertTrue((folder/'NIDX_2-2025-01-09-chains.jsonl').exists())
            self.assertEqual(e['paper']['state'],'WAIT')


class WalkForward(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.days=demo(300)

    def test_future_cannot_change_signal(self):
        j = Journal()
        seen = 0
        for day,bars in self.days.items():
            trades,note = j.step(day,bars,False)
            if 'Guarded' in trades:
                s=setup(j.history,bars)
                partial,p = j.step(day,bars[:s.i+1],False)
                self.assertEqual(p['state'],'PENDING')
                self.assertEqual(p['scores'],note['scores'])
                self.assertEqual(p['side'],note['side'])
                for n in range(s.i+1,76):
                    _,current = j.step(day,bars[:n],False)
                    if current['state']=='CLOSED':
                        self.assertEqual(current,note)
                        break
                seen+=1
            j.step(day,bars)
            if seen>=4:
                break
        self.assertEqual(seen,4)

    def test_no_feedback_from_same_day(self):
        j = Journal()
        d,b = next(iter(self.days.items()))
        j.step(d,b)
        with self.assertRaises(ValueError):
            j.step(d,b)
        with self.assertRaises(ValueError):
            j.step('2030-01-01',b[:-1])
        self.assertIsNone(predict([],[]))

    def test_drawdown_includes_initial_loss(self):
        m = summarize(['a','b'],[dict(day='a',bp=-20,reason='stop')])
        self.assertAlmostEqual(m['dd'],-.2)
        self.assertEqual(m['win'],0)

    def test_report(self):
        r = replay(self.days)
        self.assertTrue(r['metrics']['Ridge']['n'])
        with tempfile.TemporaryDirectory() as directory, redirect_stdout(io.StringIO()):
            path=write({'SYNTHETIC':r},Path(directory))
            self.assertNotIn('/*DATA*/',path.read_text(encoding='utf8'))
            with (path.parent/'trades.csv').open() as f:
                self.assertEqual(len(list(csv.DictReader(f))),sum(x['n'] for x in r['metrics'].values()))


if __name__=='__main__':
    unittest.main()
