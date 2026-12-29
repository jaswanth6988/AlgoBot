"""Paced end-to-end self-test on localhost. No credentials or external requests."""
import argparse
import json
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect
from websockets.sync.server import serve
from algo.market import IST
from .book import subscription
from .engine import Engine,Limits,Halt
from .feed import Recorder,session
from .replay import fixture,header,replay,percentile


def soak(seconds=60,hz=1000,stop=None,publish=None):
    if not 1<=seconds<=600 or not 1<=hz<=5000:
        raise ValueError('Choose 1 to 600 seconds and 1 to 5000 messages/s')
    code='NSE:2885'
    # Anchor the experiment to a fictional weekday morning and pace on monotonic time.
    anchor=int(datetime(2026,12,29,10,tzinfo=IST).timestamp()*1000)
    n=seconds*hz
    ages=[]
    stop=stop or threading.Event()
    def show(snapshot):
        if publish:
            publish(snapshot|dict(mode='SYNTHETIC LOCALHOST',code='TEST ONLY'))
    source=[fixture(i).replace(str(1700000000000+2*i),'STAMP') for i in range(4096)]
    clock=[]
    def emit(ws):
        if json.loads(ws.recv(timeout=5))!=json.loads(subscription(code)):
            return
        start=time.monotonic_ns()
        clock.append(start)
        for i in range(n):
            if stop.is_set():
                break
            due=start+i*1000000000//hz
            wait=due-time.monotonic_ns()
            if wait>0:
                time.sleep(wait/1e9)
            try:
                ws.send(source[i%4096].replace('STAMP',str(anchor+i*1000//hz)))
            except ConnectionClosed:
                return
        stop.wait(timeout=8)
    def receive_time():
        elapsed=time.monotonic_ns()-clock[0]
        ages.append(elapsed-len(ages)*1000000000//hz)
        if len(ages)==n:
            stop.set()
        return anchor*1000000+elapsed
    e=Engine(Limits())
    with tempfile.TemporaryDirectory() as folder:
        path=Path(folder)/'synthetic.ndjson'
        with serve(emit,'127.0.0.1',0,compression=None) as server:
            port=server.socket.getsockname()[1]
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            with connect(f'ws://127.0.0.1:{port}',proxy=None,compression=None,max_queue=64) as ws:
                with Recorder(path,header(code,e.cfg)) as rec:
                    local=session(ws,code,e,rec,stop,show,receive_time)
            duration=(time.monotonic_ns()-clock[0])/1e9
        thread.join(timeout=3)
        e.finish()
        if e.count<n and stop.is_set():
            raise Halt('Local feed test stopped')
        show(e.snapshot()|dict(state='Checking replay…',p99=local))
        r=replay(path,native=False)
        if (e.count!=n or r['quotes']!=n or r['trades']!=e.trades or
                r['open_position']!=e.position or r['net']!=e.net or r['accuracy']!=e.snapshot()['accuracy']):
            raise RuntimeError('Frame count or replay mismatch')
        report=dict(mode='SYNTHETIC LOCALHOST',engine=e.model.backend,seconds=seconds,
                    target_hz=hz,elapsed_with_close=duration,frames=e.count,
                    bytes_recorded=path.stat().st_size,replay_matched=True,
                    send_schedule_to_recv_p50_us=percentile(ages,.50),
                    send_schedule_to_recv_p99_us=percentile(ages,.99),
                    send_schedule_to_recv_max_us=round(max(ages)/1000,3),
                    recent_decode_decide_enqueue_p99_us=local,late_quotes=e.late,completed_paper=len(e.trades))
        if publish:
            return e.snapshot()|report|dict(code='TEST ONLY',state='REPLAY MATCHED',p99=local)
        return report


if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('--seconds',type=int,default=60)
    cli.add_argument('--hz',type=int,default=1000)
    print(json.dumps(soak(**vars(cli.parse_args())),indent=2))
