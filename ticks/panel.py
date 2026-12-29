"""A native, throttled workbench for the depth reader and deterministic replays."""
import json
import threading
from datetime import datetime
from pathlib import Path
import tkinter as tk
from tkinter import filedialog,messagebox,simpledialog

from algo.market import IST
from desk.app import (BG,SOFT,TEXT,TEAL,RED,GOLD,CARD,box,button,card,
                      label,entry,pct,num,f,tone,table)
from .book import instrument
from .engine import Limits
from .feed import run
from .replay import bench,replay


class Panel:
    def __init__(self,desk):
        self.desk=desk
        self.code=tk.StringVar(value='NSE:2885')
        self.quantity=tk.StringVar(value='1')
        self.cost=tk.StringVar(value='3')
        self.delay=tk.StringVar(value='50')
        self.current={}
        self.stop=threading.Event()
        self.running=False
        self.folder=desk.library.root.parent/'depth'

    def start(self,kind):
        if self.running or self.desk.busy or self.desk.monitor:
            messagebox.showinfo('One active reader','Finish the current task or disconnect the paper monitor first.')
            return
        self.stop=threading.Event()
        if kind=='capture':
            try:
                code=instrument(self.code.get().strip().upper())
                cfg=Limits(units=int(self.quantity.get()),fee_bp=float(self.cost.get()),
                           latency_ms=int(self.delay.get()))
            except ValueError as exc:
                messagebox.showerror('Check settings',str(exc))
                return
            if code.startswith(('NFO:','BFO:')) and not messagebox.askyesno(
                    'Contract size',f'Have you verified that {cfg.units} units is a valid lot multiple for {code}?'):
                return
            token=simpledialog.askstring('Read-only INDstocks feed',
                f'Local market data token for {code}. No order access is used.',show='*',parent=self.desk.root)
            if not token:
                return
            def action():
                return run(code,token,self.folder,cfg,self.stop,self.publish)
        elif kind=='soak':
            def action():
                from .soak import soak
                return soak(seconds=30,hz=250,stop=self.stop,publish=self.publish)
        elif kind=='replay':
            file=filedialog.askopenfilename(title='Replay a depth capture',initialdir=str(self.folder),
                                            filetypes=[('AlgoBot depth','*.ndjson')])
            if not file:
                return
            def action():
                return replay(file,self.publish,self.stop)
        else:
            def action():
                return bench(100000,progress=self.publish,stop=self.stop)
        mode={'soak':'SYNTHETIC LOCALHOST','bench':'SYNTHETIC BENCHMARK'}.get(kind,kind.upper())
        self.current=dict(mode=mode,state='Starting')
        self.running=True
        self.desk.render()
        self.desk.work(action,self.done,self.error)
        self.desk.status.set('Order book   /   '+kind)

    def publish(self,event):
        # Publish one immutable-by-convention snapshot rather than a UI task per quote.
        self.current=event

    def done(self,result):
        self.running=False
        self.current=result
        self.desk.render()
        self.desk.status.set('Order book   /   '+result['mode'].lower())

    def error(self,reason):
        self.done(dict(mode='HALTED',state=reason))

    def cancel(self):
        if self.running:
            self.stop.set()
            self.desk.status.set('Stopping and flushing local data…')

    def export(self):
        if self.running or not self.current:
            return
        path=filedialog.asksaveasfilename(defaultextension='.json',initialfile='depth-results.json',
                                         filetypes=[('JSON','*.json')])
        if path:
            try:
                Path(path).write_text(json.dumps(self.current,indent=2,allow_nan=False),encoding='utf8')
                self.desk.status.set('Saved '+Path(path).name)
            except OSError as err:
                messagebox.showerror('Export failed',str(err))

    def render(self,main):
        top=box(main)
        top.pack(fill='x',pady=(0,10))
        for title,var,width in [('Instrument',self.code,13),('Units',self.quantity,6),
                                ('Cost · bp',self.cost,6),('Delay · ms',self.delay,7)]:
            cell=box(top)
            cell.pack(side='left',padx=(0,10))
            label(cell,title,11,SOFT).pack(anchor='w',pady=(0,5))
            e=entry(cell,var,width)
            e.pack(ipady=6)
            if self.running:
                e.configure(state='disabled',disabledbackground=BG,disabledforeground=SOFT)
        if self.running:
            button(top,'Stop session',self.cancel,True).pack(side='right',anchor='s')
        else:
            for title,kind in [('Connect','capture'),('Replay','replay'),('Speed test','bench'),('Test feed','soak')]:
                b=button(top,title,lambda k=kind:self.start(k),kind=='capture')
                b.configure(padx=10)
                b.pack(side='right',anchor='s',padx=(7,0))
        self.banner=label(main,'',12,GOLD,True,wraplength=780,justify='left')
        self.banner.pack(anchor='w',pady=(1,10))
        self.kpis=[]
        row=box(main)
        row.pack(fill='x',pady=(0,10))
        for i in range(4):
            row.columnconfigure(i,weight=1,uniform='summary')
            k=card(row)
            k.grid(row=0,column=i,sticky='nsew',padx=(0,9 if i<3 else 0))
            a=label(k,'',12,SOFT)
            a.pack(anchor='w',padx=13,pady=(9,1))
            b=label(k,'',20,TEXT,True)
            b.pack(anchor='w',padx=13,pady=(0,10))
            self.kpis.append((a,b))
        middle=box(main)
        middle.pack(fill='both',expand=True,pady=(0,10))
        info=card(middle)
        info.pack(side='right',fill='y',padx=(10,0))
        self.heading=label(info,'Signal diagnostics',14,TEXT,True)
        self.heading.pack(anchor='w',padx=15,pady=(12,6))
        self.fields=[]
        for i in range(7):
            row=box(info)
            row.pack(fill='x',padx=15,pady=3)
            key=label(row,'',12,SOFT,width=17)
            key.pack(side='left')
            field=label(row,'—',12,TEXT,True,True,width=11)
            field.configure(anchor='e')
            field.pack(side='right')
            self.fields.append((key,field))
        panel=card(middle)
        panel.pack(fill='both',expand=True)
        self.chart=tk.Canvas(panel,bg=CARD,highlightthickness=0,height=180,width=260)
        self.chart.pack(fill='both',expand=True,padx=12,pady=8)
        self.chart.bind('<Configure>',lambda e:self.draw(self.current))
        lower=card(main)
        lower.pack(fill='both',expand=True)
        self.log=table(lower,[('IST',90),('Event',90),('Details',390)],[],3)
        self.show()
        def refresh():
            if not main.winfo_exists():
                return
            if self.running:
                self.show()
            self.desk.root.after(250,refresh)
        self.desk.root.after(250,refresh)

    def draw(self,s):
        c=self.chart
        c.delete('all')
        w,h=c.winfo_width(),c.winfo_height()
        if w<120:
            return
        def txt(x,y,msg,col=TEXT,size=13,anchor='w'):
            c.create_text(x,y,text=msg,fill=col,font=f(size,False,True),anchor=anchor)
        if s.get('benchmark'):
            txt(8,15,'Synthetic five-level frames',TEAL)
            txt(8,43,'Stage',SOFT,11)
            for i,title in enumerate(['p50','p95','p99','p99.9']):
                txt(w*(.52+.15*i),43,title,SOFT,11,'e')
            for j,(key,r) in enumerate(s['benchmark'].items()):
                y=72+j*34
                txt(8,y,'Validated book' if j==0 else 'JSON + decision',TEXT,12)
                for i,col in enumerate(['p50','p95','p99','p999']):
                    txt(w*(.52+.15*i),y,num(r[col]),TEAL,12,'e')
            txt(8,148,'Microseconds   /   local CPU only',SOFT,11)
            return
        txt(8,14,'BID SIZE',TEAL,12)
        txt(w/2,14,'PRICE',SOFT,12,'center')
        txt(w-8,14,'ASK SIZE',RED,12,'e')
        bids,asks=s.get('bids',[]),s.get('asks',[])
        if not bids:
            txt(w/2,h*.39,'Waiting for depth',TEXT,15,'center')
            txt(w/2,h*.57,'Connect, replay or run a test feed.',SOFT,12,'center')
            txt(w/2,h*.73,'Both tests use generated messages.',SOFT,11,'center')
            return
        top=max(q for p,q in list(bids)+list(asks))
        for i in range(5):
            y=30+(i+.5)*(h-37)/5
            for levels,sign,color,shade in [(bids,-1,TEAL,'#17413c'),(asks,1,RED,'#4c2a35')]:
                if i>=len(levels):
                    continue
                p,q=levels[i]
                x=w/2+6*sign
                c.create_rectangle(x,y-11,x+sign*(w/2-10)*q/top,y+11,fill=shade,width=0)
                txt(x+sign*5,y,num(p/100),color,12,'e' if sign<0 else 'w')
                txt(9 if sign<0 else w-9,y,f'{q:,}',TEXT,12,'w' if sign<0 else 'e')

    def show(self):
        if self.desk.page!='Depth' or not hasattr(self,'chart') or not self.chart.winfo_exists():
            return
        s=self.current
        test=s.get('mode')=='SYNTHETIC BENCHMARK'
        loop=s.get('mode')=='SYNTHETIC LOCALHOST'
        def put(i,name,value,col=TEXT):
            self.kpis[i][0].configure(text=name)
            self.kpis[i][1].configure(text=value,fg=col)
        self.banner.configure(text='   /   '.join(str(a) for a in (
            s.get('mode','OFFLINE'),s.get('code',''),s.get('engine',''),
            s.get('state','Select an equity or contract token. Research only.'),
            'OPEN RISK UNRESOLVED' if s.get('unresolved') and not self.running else '') if a))
        put(0,'Messages' if test else 'Snapshots',f"{s.get('quotes',0):,}")
        put(1,'Local frames/s' if test else 'Mid-price up estimate',f"{s.get('rate',0):,}" if test else pct(s.get('p_up')),TEAL)
        put(2,'Local p99 · µs',num(s.get('p99')))
        put(3,'Local p50 · µs' if test else 'Realized paper P&L · INR',
            num(s.get('p50' if test else 'net')),TEXT if test else tone(s.get('net',0)))
        self.heading.configure(text='Benchmark details' if test else 'Feed diagnostics' if loop else 'Signal diagnostics')
        if loop:
            put(1,'Scheduled messages/s','250',TEAL)
            put(3,'Feed age p99 · ms',num(s.get('age_p99_ms')))
            data=[('Top imbalance',num(s.get('pressure'))),('Depth imbalance',num(s.get('depth'))),
                  ('Order flow',num(s.get('flow'))),('Microprice',num(s.get('micro'))),
                  ('Late snapshots',str(s.get('late_quotes','—'))),('Duplicates',str(s.get('duplicates','—'))),
                  ('Closed trades',str(s.get('completed','—')))]
        elif test:
            book=s.get('benchmark',{}).get('validated_book',{})
            data=[('Book frames/s',f"{book['rate']:,}" if book else '—'),
                  ('Book p99 · µs',num(book.get('p99'))),('JSON p95 · µs',num(s.get('p95'))),
                  ('JSON max · ms',num(s['max_us']/1000) if 'max_us' in s else '—'),
                  ('Levels / side','5'),('Network','Excluded'),('Orders sent','0')]
        else:
            data=[('Top imbalance',num(s.get('pressure'))),('Depth imbalance',num(s.get('depth'))),
                  ('Order flow',num(s.get('flow'))),('Microprice',num(s.get('micro'))),
                  ('Model accuracy',pct(s.get('accuracy'))),('Baseline',pct(s.get('baseline'))),
                  ('Closed trades',str(s.get('completed','—')))]
        for (key,field),(title,value) in zip(self.fields,data):
            key.configure(text=title)
            field.configure(text=value)
        self.draw(s)
        self.log.delete(*self.log.get_children())
        rows=s.get('events',[])
        if s.get('mode')=='SYNTHETIC LOCALHOST':
            msg='Generated data   |   30 seconds   |   250 messages/s   |   No broker'
            self.log.insert('','end',values=('Local','Test feed',msg))
        if s.get('server_age_ms') is not None:
            msg=f"Last {s['server_age_ms']} ms   |   p99 {s['age_p99_ms']} ms   |   Late {s['late_quotes']:,}"
            self.log.insert('','end',values=('Feed','Test lag' if loop else 'Server age',msg))
        if s.get('completed'):
            msg=f"Mid move {s['mid_move']:+.3f}   |   Spread {s['spread_cost']:.3f}   |   Fees {s['fees']:.3f}"
            self.log.insert('','end',values=('INR','Closed P&L',msg))
        if s.get('capture'):
            self.log.insert('','end',values=('Local','Saved',s['capture']))
        for ts,kind,msg in reversed(rows):
            self.log.insert('','end',values=(datetime.fromtimestamp(ts/1000,IST).strftime('%H:%M:%S'),kind,msg))
        if not rows and s.get('mode')!='SYNTHETIC LOCALHOST':
            text='Network, exchange and disk delays excluded.' if test else 'No paper orders yet. Capture files stay on this computer.'
            self.log.insert('','end',values=('—','Info',text))
