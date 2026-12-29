import json
import tempfile
import threading
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from websockets.sync.client import connect
from websockets.sync.server import serve
from algo.market import IST
from ticks.book import URL,checked,decode,instrument,subscription
from ticks.engine import Engine,Halt,Limits
from ticks.feed import Recorder,run,schedule,session
from ticks.model import Model
from ticks.replay import fixture,header,replay

CODE='NSE:2885'
START=int(datetime(2026,12,29,10,0,tzinfo=IST).timestamp()*1000)


def book(t=0,p=10000,q=10,lag=0,spread=1):
    return checked(START+t-lag,START+t,[(p,q)],[(p+spread,q)])


class Depth(unittest.TestCase):
    def test_protocol(self):
        self.assertEqual(json.loads(subscription(CODE)),dict(mode='depth',level=5,
                         instruments=[CODE],action='subscribe'))
        for code in ('NSE:0','NIDX:26000','NFO:-123','NSE:1,NSE:2','BSE:4\n'):
            with self.assertRaises(ValueError):
                instrument(code)
        b=decode(fixture(0),CODE,1700000000000)
        self.assertEqual((b.bid,b.ask,len(b.asks)),(100000,100001,5))
        with self.assertRaises(ValueError):
            decode(fixture(0),'NSE:123',START)
        raw=json.loads(fixture(0))
        raw['data']['asks'][0]['price']=1000.001
        with self.assertRaises(ValueError):
            decode(json.dumps(raw),CODE,START)

    def test_bad_levels(self):
        for bids in ([],[(99,0)],[(99,1),(99,2)],[(99,1),(100,5)],[(101,1)],[(99,True)]):
            with self.assertRaises(ValueError):
                checked(1,1,bids,[(101,1)])

    def test_limits(self):
        for args in (dict(units=0),dict(fee_bp=float('nan')),dict(fee_bp=-1),dict(latency_ms=0)):
            with self.assertRaises(ValueError):
                Limits(**args)

    def test_ist_boundary(self):
        def dt(h,m,day=29):
            return datetime(2026,12,day,h,m,tzinfo=IST)
        self.assertFalse(schedule(dt(9,15)))
        self.assertTrue(schedule(dt(15,9)))
        for t in (dt(9,14),dt(15,10),dt(11,0,27)):
            with self.assertRaises(Halt):
                schedule(t)

    def test_duplicate_does_not_train(self):
        e=Engine()
        for t in [0,0,1,1]:
            e.ingest(book(t))
        self.assertEqual((e.duplicates,e.count,e.model.stats.count),(2,2,0))
        e.ingest(book(2,p=9999))
        self.assertEqual(e.model.stats.count,1)
        self.assertEqual(e.model.stats.right,0)
        self.assertEqual(e.model.stats.brier,.25)

    def test_clocks_latch_halt(self):
        for invalid in (book(-1),book(3001),book(2200,lag=1501),book(1,lag=-251)):
            e=Engine()
            e.ingest(book())
            with self.assertRaises(Halt):
                e.ingest(invalid)
            with self.assertRaises(Halt):
                e.ingest(book(3))

    def test_model_parity(self):
        a,b=Model(),Model(False)
        if a.backend=='Python':
            self.skipTest('Build the optional C++ library to run parity')
        for i in range(4000):
            quote=decode(fixture(i),CODE,1700000000000+i*2)
            a.observe(quote)
            b.observe(quote)
        for key,_ in a.stats._fields_:
            self.assertAlmostEqual(getattr(a.stats,key),getattr(b.stats,key),places=9,msg=key)

    def test_later_fill_and_pnl_attribution(self):
        for direction in [1,-1]:
            e=Engine(Limits(units=2,fee_bp=3))
            e.ingest(book())
            e._request(direction,e.book,'test')
            e.ingest(book(49))
            e.ingest(book(60,lag=11))
            self.assertIsNone(e.position)
            e.ingest(book(61))
            self.assertEqual(e.position['entry'],10001 if direction==1 else 10000)
            e.ingest(book(62),closing=True)
            e.ingest(book(111),closing=True)
            self.assertIsNotNone(e.position)
            e.ingest(book(112,p=10000+direction*3),closing=True)
            t=e.trades[0]
            self.assertAlmostEqual(t['mid_move'],.06)
            self.assertAlmostEqual(t['spread_cost'],.02)
            self.assertAlmostEqual(t['gross'],.04)
            self.assertAlmostEqual(t['fees'],(t['entry']+t['exit'])*6/1e6)
            self.assertAlmostEqual(e.net,.04-t['fees'])

    def test_no_unsafe_entry(self):
        for b,closing in ((book(50,q=1),False),(book(50,spread=7),False),
                          (book(50),True),(book(50,p=600000),False),(book(1600),False)):
            e=Engine(Limits(units=2))
            e.ingest(book())
            e._request(1,e.book,'test')
            e.ingest(b,closing)
            self.assertEqual(e.rejected,1)
            self.assertIsNone(e.position)

    def test_lag_guard_blocks_entry_but_allows_exit(self):
        e=Engine()
        e.ingest(book())
        e._request(1,e.book,'test')
        e.ingest(book(120,lag=70))
        self.assertEqual(e.snapshot()['state'],'ENTRY BLOCKED BY FEED LAG')
        self.assertEqual((e.late,e.rejected,e.position),(1,1,None))
        e.ingest(book(1200))
        e._request(1,e.book,'test')
        e.ingest(book(1250))
        e.ingest(book(1251),closing=True)
        e.ingest(book(1400,lag=80))
        self.assertEqual((e.late,len(e.trades),e.position),(2,1,None))

    def test_no_phantom_liquidation(self):
        e=Engine(Limits(units=2,max_hold_ms=100))
        e.ingest(book())
        e._request(-1,e.book,'test')
        e.ingest(book(50))
        e.ingest(book(150))
        e.ingest(book(200,q=1))
        self.assertEqual(e.snapshot()['state'],'EXIT PENDING')
        e.finish()
        self.assertTrue(e.snapshot()['unresolved'])
        self.assertEqual((e.net,e.cancelled,len(e.trades)),(0,1,0))

    def test_loss_lock_and_cap(self):
        for settings,expected in [(dict(loss_limit=.01),'Loss limit'),(dict(max_trades=1),'Trade cap')]:
            e=Engine(Limits(**settings))
            e.ingest(book())
            e._request(1,e.book,'test')
            e.ingest(book(50))
            e.ingest(book(51),True)
            e.ingest(book(101),True)
            self.assertEqual(e.snapshot()['state'],expected)
            self.assertLess(e.net,0)

    def test_signal_waits_for_warmup(self):
        e=Engine(Limits(warm=10))
        for i in range(11):
            price=10000+i
            e.ingest(checked(START+i,START+i,[(price,1000)],[(price+1,1)]))
            if i<10:
                self.assertIsNone(e.pending)
        self.assertEqual(e.pending[1],1)


class Capture(unittest.TestCase):
    def test_local_socket_record_replay(self):
        n=3000
        sent=[]
        def server_session(ws):
            sent.append(json.loads(ws.recv(timeout=5)))
            for i in range(n):
                raw=json.loads(fixture(i))
                raw['timestamp']=START+2*i
                ws.send(json.dumps(raw))
            stop.wait(timeout=8)
        stop=threading.Event()
        clock=iter(range(n))
        def wall():
            i=next(clock)
            if i==n-1:
                stop.set()
            return (START+2*i+1)*1000000
        e=Engine(Limits(warm=10))
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'data.ndjson'
            with serve(server_session,'127.0.0.1',0,compression=None) as server:
                port=server.socket.getsockname()[1]
                thread=threading.Thread(target=server.serve_forever,daemon=True)
                thread.start()
                with connect(f'ws://127.0.0.1:{port}',proxy=None,compression=None) as ws:
                    with Recorder(path,header(CODE,e.cfg)) as recorder:
                        p99=session(ws,CODE,e,recorder,stop,lambda _:None,wall)
            thread.join(timeout=3)
            self.assertGreater(p99,0)
            self.assertEqual(sent,[json.loads(subscription(CODE))])
            self.assertEqual(e.count,n)
            e.finish()
            result=replay(path,native=False)
            self.assertEqual(result['trades'],e.trades)
            for k in ('labelled','accuracy','baseline','quotes','fees','net','completed','unresolved'):
                self.assertEqual(result[k],e.snapshot()[k],k)

    def test_halted_session_reports_open_position(self):
        class MockSocket:
            def __init__(self):
                self.i=0
            def send(self,subscription):
                pass
            def recv(self,timeout):
                if self.i==14:
                    raise OSError('lost connection')
                i=self.i
                self.i+=1
                raw=json.loads(fixture(i))
                raw['timestamp']=START+100*i
                raw['data']={'bids':[dict(price=(10000+i)/100,quantity=1000)],
                             'asks':[dict(price=(10001+i)/100,quantity=1)]}
                return json.dumps(raw)
            def __enter__(self):
                return self
            def __exit__(self,*args):
                pass
        ws=MockSocket()
        def timed_session(*args):
            return session(*args,wall=lambda:(START+(ws.i-1)*100)*1000000)
        with tempfile.TemporaryDirectory() as folder,patch('ticks.feed.schedule',return_value=False),\
             patch('websockets.sync.client.connect',return_value=ws),patch('ticks.feed.session',timed_session):
            r=run(CODE,'fake',folder,Limits(warm=10),threading.Event(),lambda _:None)
            self.assertEqual(r['mode'],'HALTED')
            self.assertTrue(r['unresolved'])
            self.assertEqual(r['completed'],0)
            self.assertEqual(r['open_position'],replay(Path(folder)/r['capture'])['open_position'])

    def test_token_not_in_error_or_disk(self):
        secret='FAKE_TEST_SECRET'
        with tempfile.TemporaryDirectory() as folder,patch('ticks.feed.schedule',return_value=False),\
             patch('websockets.sync.client.connect',side_effect=ValueError(secret)) as ws:
            r=run(CODE,secret,folder,Limits(),threading.Event(),lambda _:None)
            self.assertEqual(ws.call_args.args,(URL,))
            self.assertEqual(ws.call_args.kwargs['additional_headers'],{'Authorization':secret})
            self.assertEqual(r['mode'],'HALTED')
            self.assertNotIn(secret,str(r))
            for f in Path(folder).iterdir():
                self.assertNotIn(secret,f.read_text())

    def test_recorder_never_overwrites(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'capture.ndjson'
            path.write_text('original')
            with self.assertRaises(Halt):
                with Recorder(path,header(CODE,Limits())):
                    pass
            self.assertEqual(path.read_text(),'original')

    def test_corrupt_replay(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'data.ndjson'
            for body in ('','[1,1,[[20,10]],[[21,10]],0]\n',' '*17000):
                path.write_text(json.dumps(header(CODE,Limits()))+'\n'+body)
                with self.assertRaises(ValueError):
                    replay(path)
