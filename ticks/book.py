"""Single-instrument feed contract. Integer price units are hundredths."""
import json
import math
import re
from typing import NamedTuple

URL = 'wss://ws-prices.indstocks.com/api/v1/ws/prices'


def instrument(value):
    if not isinstance(value,str) or not re.fullmatch(r'(NSE|BSE|NFO|BFO):[1-9][0-9]{0,9}',value):
        raise ValueError('Enter an equity or contract token, e.g. NSE:2885. No index depth.')
    return value


def subscription(code):
    return json.dumps(dict(action='subscribe',mode='depth',level=5,instruments=[instrument(code)]))


class Book(NamedTuple):
    sent: int
    received: int
    bids: tuple
    asks: tuple

    @property
    def bid(self):
        return self.bids[0][0]

    @property
    def ask(self):
        return self.asks[0][0]


def integer(x):
    if type(x) is not int or not 0<x<10**15:
        raise ValueError('Bad clock or integer')
    return x


def levels(values,direction):
    if not isinstance(values,(list,tuple)) or not 1<=len(values)<=5:
        raise ValueError('Missing or oversized depth')
    result=[]
    for price,qty in values:
        if integer(price)>10**10 or integer(qty)>10**10:
            raise ValueError('Depth exceeds supported range')
        if result and direction*(price-result[-1][0])<=0:
            raise ValueError('Unsorted levels')
        result.append((price,qty))
    return tuple(result)


def checked(sent,received,bids,asks):
    book=Book(integer(sent),integer(received),levels(bids,-1),levels(asks,1))
    if book.bid>=book.ask:
        raise ValueError('Locked or crossed book')
    return book


def side(data):
    values=[]
    for level in data:
        p,q=level['price'],level['quantity']
        if type(p) not in (float,int) or not math.isfinite(p) or not 0<=p<=10**8:
            raise ValueError('Invalid book price')
        if p==0 and type(q) is int and q==0:
            continue
        price=round(p*100)
        if abs(p*100-price)>.00001:
            raise ValueError('Sub-paisa instruments unsupported')
        values.append((price,q))
    return values


def decode(raw,code,received):
    msg=json.loads(raw)
    if msg.get('mode')!='depth' or str(msg.get('instrument')) not in (code,code.split(':')[1]):
        raise ValueError('Unexpected instrument or non-depth message')
    data=msg['data']
    return checked(msg['timestamp'],received,side(data['bids']),side(data['asks']))
