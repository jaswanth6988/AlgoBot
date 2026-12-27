"""Observe INDstocks from the desktop without any trade permission."""
from datetime import datetime, timedelta
from threading import Event
from algo.ind import Market,full_days
from algo.market import IST
from algo.watch import prefix
from .study import vector,scale,pnl

COST=3.
RISK=25.


def states(db):
    import sqlite3
    with sqlite3.connect(db) as c:
        c.execute('''CREATE TABLE IF NOT EXISTS positions(
            symbol TEXT, day TEXT, code TEXT, state TEXT, created TEXT,
            exposure REAL, entry REAL, exit_day TEXT, exit REAL, net REAL,
            PRIMARY KEY(symbol,day))''')
    return sqlite3.connect(db)


def acknowledge(db,symbol,day):
    with states(db) as con:
        con.execute("UPDATE positions SET state='UNKNOWN' WHERE symbol=? AND day=? AND state='REVIEW'",(symbol,day))


def positions(db,symbol):
    with states(db) as con:
        return con.execute('SELECT day,state,exposure,entry,exit_day,exit,net FROM positions WHERE symbol=? ORDER BY day DESC LIMIT 60',(symbol,)).fetchall()


def update(db,symbol,code,now,past,bars):
    """Require an advance observation. Never reconstruct a missed entry from hindsight."""
    day=now.date().isoformat()
    move=bars[-1].c/bars[0].o-1
    s=dict(asof=now.isoformat(),code=code,bars=len(bars),last=bars[-1].c,
           move=move,action='WAIT',reason='Observe through 15:05 IST')
    prior=max(past)
    with states(db) as con:
        con.execute('BEGIN IMMEDIATE')
        row=con.execute("SELECT day,code,exposure,state FROM positions WHERE symbol=? AND state IN ('PENDING','OPEN','REVIEW') ORDER BY day LIMIT 1",(symbol,)).fetchone()
        if row and row[0]<day:
            if row[1]!=code or row[0]!=prior or row[3]!='OPEN':
                con.execute("UPDATE positions SET state='REVIEW' WHERE symbol=? AND day=?",(symbol,row[0]))
                return dict(s,action='REVIEW',reason='Unconfirmed entry or missed exit session. New plans paused.')
            if len(bars)<3:
                return dict(s,action='OPEN',reason='Report 09:25 exit after candle closes at 09:30')
            entry=con.execute('SELECT entry FROM positions WHERE symbol=? AND day=?',(symbol,row[0])).fetchone()[0]
            out=bars[2].o
            net=pnl(1,entry,out,COST,row[2])
            con.execute("UPDATE positions SET state='CLOSED',exit_day=?,exit=?,net=? WHERE symbol=? AND day=?",
                        (day,out,net,symbol,row[0]))
            s.update(action='CLOSED',reason=f'09:25 paper exit recorded at {out:,.2f} ({net:+.2f} bp)')
            row=None
        if len(bars)<70:
            return s
        obs=vector(list(past.values()),bars,now.weekday())
        if not obs:
            raise ValueError('Need 20 prior sessions')
        s.update(signal_change=obs.x[0],exposure=scale(obs,COST,RISK))
        if row and row[1]!=code:
            return dict(s,action='REVIEW',reason='Instrument code changed')
        if row and row[3]=='OPEN':
            return dict(s,action='OPEN',reason='Paper position, exit next session at 09:25')
        if not row:
            if obs.x[0]<=.004:
                return dict(s,reason='15:05 move did not exceed +0.40%',action='SKIP')
            if len(bars)>70 or now.strftime('%H:%M')>='15:10':
                return dict(s,action='MISSED',reason='Started late. No retrospective entry.')
            con.execute('INSERT INTO positions(symbol,day,code,state,created,exposure) VALUES(?,?,?,?,?,?)',
                        (symbol,day,code,'PENDING',s['asof'],s['exposure']))
        if row and len(bars)>=72:
            con.execute("UPDATE positions SET state='OPEN',entry=? WHERE symbol=? AND day=?",(bars[71].o,symbol,day))
            return dict(s,action='OPEN',reason='15:10 simulated entry. Exit next session at 09:25.')
        return dict(s,action='PENDING',reason='15:10 paper entry confirmed only after the 15:15 candle boundary.')


class Reader:
    def __init__(self,token,library):
        self.cancel=Event()
        self.api=Market(token)
        self.library=library
        self.cache={}

    def tick(self,symbol,progress):
        now=datetime.now(IST)
        day=now.replace(hour=0,minute=0,second=0,microsecond=0)
        if not 560<=now.hour*60+now.minute<935:
            return dict(asof=now.isoformat(),action='OFF HOURS',reason='Polling window 09:20 to 15:35 IST')
        key=(symbol,day)
        if key not in self.cache:
            progress('Checking instrument and prior sessions')
            code=self.api.index(symbol)
            past=full_days(self.api.history(code,day-timedelta(days=50),day))
            age=(day.date()-datetime.fromisoformat(max(past)).date()).days
            if not 0<age<=5 or len(past)<20:
                raise ValueError('Missing or stale training history')
            self.cache[key]=(code,past)
        code,past=self.cache[key]
        now=datetime.now(IST)
        rows=self.api.history(code,day.replace(hour=9,minute=15),now)
        received=datetime.now(IST)
        if received.date()!=day.date() or (received-now).total_seconds()>60:
            raise ValueError('Delayed response. Waiting for a new snapshot.')
        bars=prefix(rows,received)
        if self.cancel.is_set():
            raise ValueError('Disconnected')
        s=update(self.library.db,symbol,code,received,past,bars)
        self.library.record(symbol,s)
        return s
