"""One-step logistic model. Score the last forecast before learning its label."""
import ctypes as ct
from math import exp,sqrt
from pathlib import Path
import sys


class Stats(ct.Structure):
    _fields_=[(key,ct.c_double) for key in (
        'bid ask bq aq pressure depth flow micro prob up count right naive brier prior_brier '
        'bias w_queue w_depth w_flow').split()]

    def __init__(self):
        super().__init__()
        self.prob=.5


def reference(s,bid,ask,bq,aq,bs,az):
    if s.bid:
        change=(bid+ask)-(s.bid+s.ask)
        if change:
            target=int(change>0)
            ref=(s.up+1)/(s.count+2)
            s.right+=int((s.prob>=.5)==target)
            s.naive+=int((ref>=.5)==target)
            s.brier+=(s.prob-target)**2
            s.prior_brier+=(ref-target)**2
            s.count+=1
            s.up+=target
            rate=.075/sqrt(1+s.count/5000)
            delta=rate*(target-s.prob)
            s.bias+=delta
            s.w_queue=.99995*s.w_queue+delta*s.pressure
            s.w_depth=.99995*s.w_depth+delta*s.depth
            s.w_flow=.99995*s.w_flow+delta*s.flow
        signed=(bq if bid>=s.bid else 0)-(s.bq if bid<=s.bid else 0)
        signed+=(s.aq if ask>=s.ask else 0)-(aq if ask<=s.ask else 0)
        s.flow=.80*s.flow+.20*signed/(bq+aq+s.bq+s.aq)
    s.pressure=(bq-aq)/(bq+aq)
    s.depth=(bs-az)/(bs+az)
    s.micro=(ask*bq+bid*aq)/(bq+aq)
    z=s.bias+s.w_queue*s.pressure+s.w_depth*s.depth+s.w_flow*s.flow
    s.prob=1/(1+exp(-max(-25.,min(25.,z))))
    s.bid,s.ask,s.bq,s.aq=bid,ask,bq,aq


def library():
    file='book.dll' if sys.platform=='win32' else 'book.dylib' if sys.platform=='darwin' else 'book.so'
    path=Path(__file__).resolve().parent/'native'/file
    if not path.exists():
        return None
    lib=ct.CDLL(str(path))
    lib.book_abi.restype=ct.c_int
    if lib.book_abi()!=1000+ct.sizeof(Stats):
        raise RuntimeError('Native library version mismatch. Rebuild the accelerator.')
    step=lib.book_step
    step.restype=None
    step.argtypes=[ct.POINTER(Stats)]+[ct.c_double]*6
    return step


class Model:
    def __init__(self,native=True):
        self.stats=Stats()
        self.step=(library() if native else None) or reference
        self.backend='Python' if self.step is reference else 'C++17'

    def observe(self,b):
        # Matching ranks get identical weights. Top quantities remain unweighted.
        bs=sum(q*(60//(i+1)) for i,(_,q) in enumerate(b.bids))
        az=sum(q*(60//(i+1)) for i,(_,q) in enumerate(b.asks))
        self.step(self.stats,b.bid,b.ask,b.bids[0][1],b.asks[0][1],bs,az)
        return self.stats
