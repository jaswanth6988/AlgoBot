"""Reproducible capture format and benchmarks. Replay never invents depth."""
import json
import time
from collections import deque
from dataclasses import asdict
from .book import decode,checked,instrument
from .engine import Engine,Limits,Halt

VERSION='algobot-depth/1'


def header(code,limits):
    return dict(schema=VERSION,symbol=instrument(code),limits=asdict(limits))


def compact(data):
    return json.dumps(data,separators=(',',':'),allow_nan=False)


def percentile(values,q):
    if not values:
        return None
    seq=sorted(values)
    return round(seq[min(len(seq)-1,int(q*len(seq)))]/1000,3)


def replay(path,callback=None,stop=None,native=True):
    with open(path,'rb') as f:
        meta=json.loads(f.readline(16384))
        if meta['schema']!=VERSION:
            raise ValueError('Expected an AlgoBot depth capture')
        code=instrument(meta['symbol'])
        engine=Engine(Limits(**meta['limits']),native)
        recent=deque(maxlen=8192)
        start=last=time.perf_counter()
        mode='REPLAY COMPLETE'
        for line in iter(lambda:f.readline(16385),b''):
            if stop and stop.is_set():
                mode='REPLAY STOPPED'
                break
            if len(line)>16384:
                raise ValueError('Oversized record')
            sent,received,bids,asks,closing=json.loads(line)
            if type(closing) is not bool:
                raise ValueError('Invalid session flag')
            b=checked(sent,received,bids,asks)
            t=time.perf_counter_ns()
            engine.ingest(b,closing)
            recent.append(time.perf_counter_ns()-t)
            if callback and time.perf_counter()-last>.25:
                callback(engine.snapshot()|dict(mode='REPLAY',code=code,p99=percentile(recent,.99)))
                last=time.perf_counter()
    duration=time.perf_counter()-start
    if not engine.count:
        raise ValueError('Empty capture')
    engine.finish()
    return engine.snapshot()|dict(code=code,mode=mode,p99=percentile(recent,.99),
        seconds=duration,trades=engine.trades,config=meta['limits'])


def fixture(i):
    # Deterministic feed load only. No historical data or financial inference.
    first=1700000000000+i*2
    price=100000+(i//11)%17
    return compact(dict(mode='depth',instrument='2885',timestamp=first,data=dict(
        bids=[dict(price=(price-k)/100,quantity=10+(i*11+k*13)%199) for k in range(5)],
        asks=[dict(price=(price+1+k)/100,quantity=10+(i*29+k*31)%193) for k in range(5)])))


def bench(n=100000,native=True,progress=None,stop=None):
    if not 1000<=n<=2000000:
        raise ValueError('Count must be 1000–2000000')
    frames=[fixture(i) for i in range(4096)]
    books=[decode(msg,'NSE:2885',1700000000001+2*i) for i,msg in enumerate(frames)]
    # Fixed input ring with strictly increasing clocks. Keep JSON construction outside timing.
    results={}
    for name in ('validated_book','json_to_decision'):
        engine=Engine(native=native)
        for i in range(1000):
            engine.ingest(books[i])
        engine=Engine(native=native)
        samples=[]
        elapsed=0
        for begin in range(0,n,4096):
            if stop and stop.is_set():
                raise Halt('Benchmark stopped')
            length=min(4096,n-begin)
            if name=='validated_book':
                blocks=[b._replace(sent=b.sent+begin*2,received=b.received+begin*2) for b in books[:length]]
            else:
                blocks=[(msg.replace(str(b.sent),str(b.sent+begin*2)),b.received+begin*2)
                        for msg,b in zip(frames[:length],books)]
            started=time.perf_counter_ns()
            for item in blocks:
                t=time.perf_counter_ns()
                if name=='json_to_decision':
                    engine.ingest(decode(item[0],'NSE:2885',item[1]))
                else:
                    engine.ingest(item)
                samples.append(time.perf_counter_ns()-t)
            elapsed+=time.perf_counter_ns()-started
            if progress:
                progress(dict(mode='SYNTHETIC BENCHMARK',code='TEST ONLY',engine=engine.model.backend,
                    quotes=engine.count,state=name,rate=round(engine.count*1e9/elapsed)))
        results[name]=dict(frames=n,rate=round(n*1e9/elapsed),p50=percentile(samples,.5),
                           p95=percentile(samples,.95),p99=percentile(samples,.99),
                           p999=percentile(samples,.999),max_us=round(max(samples)/1000,3))
    return dict(mode='SYNTHETIC BENCHMARK',engine=engine.model.backend,code='TEST ONLY',
                state='COMPLETE',quotes=n,benchmark=results,**results['json_to_decision'])
