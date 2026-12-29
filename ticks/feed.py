"""Read-only WebSocket session. No REST calls, account lookup or order routes."""
from collections import deque
from datetime import datetime
from pathlib import Path
from queue import Queue,Full,Empty
from threading import Event,Thread
import time

from algo.market import IST
from .book import URL,decode,subscription,instrument
from .engine import Engine,Halt
from .replay import compact,header,percentile


class Recorder:
    """Only normalized market data is retained. A slow or failed disk halts ingestion."""
    def __init__(self,path,meta):
        self.path=Path(path)
        self.meta=meta
        self.error=Event()
        self.closed=Event()
        self.q=Queue(maxsize=8192)
        self.thread=Thread(target=self.write,daemon=True)

    def write(self):
        try:
            with self.path.open('x',encoding='ascii',buffering=65536) as f:
                f.write(compact(self.meta)+'\n')
                last=time.monotonic()
                while not self.closed.is_set() or not self.q.empty():
                    try:
                        record=self.q.get(timeout=.1)
                        f.write(compact(record)+'\n')
                    except Empty:
                        pass
                    if time.monotonic()-last>.5:
                        f.flush()
                        last=time.monotonic()
        except Exception:
            self.error.set()

    def push(self,book,closing):
        if self.error.is_set():
            raise Halt('Capture write failed')
        try:
            self.q.put_nowait((*book,closing))
        except Full:
            raise Halt('Capture backlog exceeded') from None

    def __enter__(self):
        self.thread.start()
        return self

    def __exit__(self,*_):
        self.closed.set()
        self.thread.join(timeout=4)
        if self.error.is_set() or self.thread.is_alive():
            raise Halt('Capture incomplete. Check local storage.')


def schedule(now):
    # Cash and equity derivatives only. End before the closing auction window.
    mins=now.hour*60+now.minute
    if now.weekday()>=5 or not 555<=mins<910:
        raise Halt('Outside the 09:15–15:10 IST weekday research window')
    return mins>=909


def session(ws,code,engine,recorder,stop,publish,wall=time.time_ns):
    ws.send(subscription(code))
    latencies=deque(maxlen=8192)
    first=last_seen=last_ui=time.monotonic()
    while not stop.is_set():
        try:
            raw=ws.recv(timeout=.25)
        except TimeoutError:
            if (time.monotonic()-last_seen)*1000>engine.cfg.gap_ms:
                engine.halt('No fresh depth within deadline')
            continue
        if stop.is_set():
            break
        receipt=wall()//1000000
        started=time.perf_counter_ns()
        closing=schedule(datetime.fromtimestamp(receipt/1000,IST))
        book=decode(raw,code,receipt)
        engine.ingest(book,closing)
        recorder.push(book,closing)
        latencies.append(time.perf_counter_ns()-started)
        last_seen=time.monotonic()
        if last_seen-last_ui>=.25:
            publish(engine.snapshot()|dict(code=code,mode='INDSTOCKS PAPER',p99=percentile(latencies,.99),
                    rate=round(engine.count/max(last_seen-first,.001))))
            last_ui=last_seen
    return percentile(latencies,.99)


def run(code,token,folder,limits,stop,publish):
    """One file and one model per connection. No unsafe automatic continuation."""
    from websockets.sync.client import connect
    instrument(code)
    if not token or not token.isascii() or not token.isprintable() or token.strip()!=token:
        raise ValueError('Invalid access token')
    schedule(datetime.now(IST))
    stamp=datetime.now(IST).strftime('%Y%m%d-%H%M%S-%f')
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    path=folder/(code.replace(':','_')+'-'+stamp+'.ndjson')
    engine=Engine(limits)
    p99=None
    status='STOPPED'
    try:
        with connect(URL,additional_headers={'Authorization':token},proxy=None,compression=None,
                     ping_interval=15,ping_timeout=5,open_timeout=8,close_timeout=2,
                     max_size=65536,max_queue=64) as ws:
            with Recorder(path,header(code,limits)) as rec:
                p99=session(ws,code,engine,rec,stop,publish)
    except Halt as exc:
        status='HALTED'
        engine.reason=str(exc)
    except Exception as exc:
        # Do not surface frames, headers or exception text containing user credentials.
        status='HALTED'
        engine.reason=f'Connection or depth validation failed ({type(exc).__name__})'
    engine.finish()
    result=engine.snapshot()|dict(code=code,mode=status,p99=p99,
        config=header(code,limits)['limits'],trades=engine.trades,
        capture=path.name if path.exists() else None)
    path.with_suffix('.json').write_text(compact(result),encoding='utf-8')
    return result
