"""Native Tk workspace. Network and training tasks never touch the UI thread."""
import os
import sys
import queue
import threading
import tkinter as tk
from tkinter import ttk, filedialog, simpledialog, messagebox
from datetime import datetime
from pathlib import Path

from algo.market import IST
from .storage import Library,seed,PERIODS,SYMBOLS,export
from .study import METHODS,REASONS,verdict
from .monitor import Reader,positions

BG='#0a101b'
SIDE='#0e1625'
CARD='#131e30'
RAISED='#1a2940'
BORDER='#23344b'
TEXT='#edf3fa'
SOFT='#9fadc3'
TEAL='#54dcc1'
RED='#ff8d82'
GOLD='#f6c46d'
BLUE='#9db8ff'
FONT='Segoe UI' if os.name=='nt' else 'DejaVu Sans'
MONO='Consolas' if os.name=='nt' else 'DejaVu Sans Mono'
TITLES={'Summary':'Performance','Journal':'Session journal','Model':'Forecast audit',
        'Studies':'Run a study','Monitor':'Paper monitor','Depth':'Order book'}
DISPLAY={'NIFTY50':'NIFTY 50','BANKNIFTY':'BANK NIFTY','SENSEX':'SENSEX','CSV':'Custom CSV'}


def f(size=13,bold=False,mono=False):
    return (MONO if mono else FONT,-size,'bold' if bold else 'normal')


def pct(x):
    return '—' if x is None else f'{x*100:.2f}%'


def num(x):
    return '—' if x is None else f'{x:,.2f}'


def tone(x):
    return TEAL if x>0 else RED if x<0 else SOFT


def box(parent,bg=None,**kw):
    return tk.Frame(parent,bg=bg or parent['bg'],**kw)


def label(parent,text,size=13,color=TEXT,bold=False,mono=False,**kw):
    return tk.Label(parent,text=text,font=f(size,bold,mono),bg=parent['bg'],
                    fg=color,anchor='w',bd=0,padx=0,pady=0,**kw)


def button(parent,text,click,bright=False):
    return tk.Button(parent,text=text,command=click,bg=TEAL if bright else RAISED,
        fg=BG if bright else TEXT,font=f(13,True),cursor='hand2',bd=0,relief='flat',
        padx=15,pady=9,activebackground=BLUE,activeforeground=BG,highlightthickness=0)


def entry(parent,var,w):
    return tk.Entry(parent,textvariable=var,width=w,bg=BG,fg=TEXT,insertbackground=TEAL,
        font=f(14,False,True),bd=0,highlightthickness=1,highlightbackground=BORDER,highlightcolor=TEAL)


def table(parent,columns,rows,height=6):
    frame=box(parent,CARD)
    frame.pack(fill='both',expand=True)
    t=ttk.Treeview(frame,columns=list(range(len(columns))),show='headings',height=height,selectmode='browse')
    for i,(heading,width) in enumerate(columns):
        t.heading(i,text=heading,anchor='w' if i==0 else 'e')
        t.column(i,width=width,minwidth=48,anchor='w' if i==0 else 'e',stretch=True)
    bar=ttk.Scrollbar(frame,command=t.yview)
    t.configure(yscrollcommand=bar.set)
    bar.pack(side='right',fill='y')
    t.pack(fill='both',expand=True)
    for tag,col in [('gain',TEAL),('loss',RED),('quiet',SOFT)]:
        t.tag_configure(tag,foreground=col)
    for i,row in enumerate(rows):
        t.insert('','end',iid=str(i),values=row)
    return t


def card(parent):
    return box(parent,CARD,highlightthickness=1,highlightbackground=BORDER)


def line(parent,title,value,color=TEXT):
    row=box(parent)
    row.pack(fill='x',pady=5)
    label(row,title,12,SOFT).pack(side='left')
    label(row,value,13,color,True,True).pack(side='right')


def tiles(parent,items):
    grid=box(parent)
    grid.pack(fill='x',pady=(0,14))
    for i,(title,value,caption,c) in enumerate(items):
        grid.columnconfigure(i,weight=1,uniform='even')
        cell=card(grid)
        cell.grid(row=0,column=i,sticky='nsew',padx=(0,10 if i<len(items)-1 else 0))
        label(cell,title,12,SOFT,True).pack(anchor='w',padx=16,pady=(12,3))
        label(cell,value,24,c,True).pack(anchor='w',padx=16)
        label(cell,caption,11,SOFT).pack(anchor='w',padx=16,pady=(2,12))


def without_best(m):
    # Each sleeve has at most one realized trade per session, including idle days.
    if m['n']<2:
        return None
    best=max(m['daily'])
    if best<=0:
        return None
    return (1+m['net'])/(1+best/10000)-1


def plot(canvas,run,name,mode):
    canvas.delete('all')
    w,h=canvas.winfo_width(),canvas.winfo_height()
    if w<140 or h<90:
        return
    data=run['metrics']
    def values(m):
        v=[0.]+data[m]['curve']
        if mode=='Drawdown':
            high=0.
            for i,r in enumerate(v):
                high=max(r,high)
                v[i]=(1+r)/(1+high)-1
        return v
    a,b=values(name),values('All nights')
    lo,hi=min(*a,*b,-.0001),max(*a,*b,.0001)
    x=lambda i:65+(w-85)*i/(len(a)-1)
    y=lambda v:15+(h-50)*(hi-v)/(hi-lo)
    for i in range(5):
        val=lo+(hi-lo)*i/4
        canvas.create_line(65,y(val),w-20,y(val),fill=BORDER)
        canvas.create_text(55,y(val),text=pct(val),font=f(11,False,True),anchor='e',fill=SOFT)
    canvas.create_line(65,y(0),w-20,y(0),fill='#54657c',dash=(3,4))
    marks=4 if w>=560 else 3
    for i in range(marks+1):
        j=round(i*(len(a)-1)/marks)
        canvas.create_text(x(j),h-14,text=run['days'][max(0,j-1)][:7],font=f(11),
                           anchor='w' if not i else 'e' if marks==i else 'center',fill=SOFT)
    for v,color,size in [(b,BLUE,1.5),(a,TEAL,2.3)]:
        canvas.create_line(*[p for i,r in enumerate(v) for p in (x(i),y(r))],fill=color,width=size)
    def hover(e):
        canvas.delete('tip')
        i=max(1,min(len(a)-1,round((e.x-65)/(w-85)*(len(a)-1))))
        at=x(i)
        canvas.create_line(at,6,at,h-31,fill=SOFT,dash=(3,3),tags='tip')
        u=min(w-188,at+7)
        canvas.create_rectangle(u,7,u+186,68,fill=BG,outline=BORDER,tags='tip')
        for j,(t,col) in enumerate([(run['days'][i-1],TEXT),(name+'    '+pct(a[i]),TEAL),('All nights   '+pct(b[i]),BLUE)]):
            canvas.create_text(u+10,18+18*j,anchor='w',text=t,fill=col,font=f(12),tags='tip')
    canvas.bind('<Motion>',hover)
    canvas.bind('<Leave>',lambda e:canvas.delete('tip'))


class Desk:
    def __init__(self,root,folder=None):
        self.root=root
        root.title('AlgoBot   /   Indian markets')
        root.geometry(f'{min(1380,root.winfo_screenwidth()-30)}x{min(892,root.winfo_screenheight()-70)}+8+8')
        root.minsize(1060,690)
        root.configure(bg=BG)
        style=ttk.Style(root)
        style.theme_use('clam')
        style.configure('.',bordercolor=BORDER,lightcolor=BORDER,darkcolor=BORDER,focuscolor=TEAL)
        style.map('Vertical.TScrollbar',background=[('active',SOFT)],arrowcolor=[('active',TEXT)])
        style.configure('Treeview',background=CARD,fieldbackground=CARD,font=f(13),
                        foreground=TEXT,rowheight=30,borderwidth=0,relief='flat')
        style.configure('Treeview.Heading',background=RAISED,foreground=SOFT,
                        font=f(12,True),relief='flat',padding=(5,7),borderwidth=0)
        style.map('Treeview',background=[('selected','#214843')],foreground=[('selected',TEAL)])
        style.map('Treeview.Heading',background=[('active',BORDER)])
        style.configure('Vertical.TScrollbar',background=BORDER,troughcolor=CARD,arrowcolor=SOFT,
                        borderwidth=0,width=12)
        style.configure('TCombobox',arrowcolor=TEAL,background=RAISED,borderwidth=0,padding=6)
        style.map('TCombobox',fieldbackground=[('readonly',RAISED)],foreground=[('readonly',TEXT)],
                  selectbackground=[('readonly',RAISED)],selectforeground=[('readonly',TEXT)])
        root.option_add('*TCombobox*Listbox.background',RAISED)
        root.option_add('*TCombobox*Listbox.foreground',TEXT)
        root.option_add('*TCombobox*Listbox.font',f(13))
        self.library=Library(folder or Path('out')/'desk')
        self.q=queue.Queue()
        self.busy=False
        self.monitor=None
        from ticks.panel import Panel
        self.depth=Panel(self)
        self.ticket=0
        self.tick_id=None
        self.status=tk.StringVar(value='Offline benchmark loaded')
        self.feed_status=tk.StringVar(value='Disconnected   /   no broker access')
        self.symbol='NIFTY50'
        self.period=next(iter(PERIODS))
        self.name=METHODS[0]
        self.mode='Return'
        self.page='Summary'
        self.run=seed(self.symbol,self.period)
        self.cost=tk.StringVar(value='3')
        self.risk=tk.StringVar(value='25')
        self.file=tk.StringVar()
        self.start=tk.StringVar(value='2024-01-01')
        self.end=tk.StringVar(value='2026-11-30')
        self.search=tk.StringVar()
        self.left=box(root,SIDE,width=207)
        self.left.pack(side='left',fill='y')
        self.left.pack_propagate(False)
        self.right=box(root)
        self.right.pack(side='left',fill='both',expand=True)
        self.render()
        self.poll()
        self.root.protocol('WM_DELETE_WINDOW',self.close)

    def close(self):
        if self.depth.running:
            self.depth.cancel()
            self.root.after(150,self.close)
            return
        if self.monitor:
            self.monitor.cancel.set()
        self.root.destroy()

    def switch(self,page):
        if self.depth.running and page!='Depth':
            self.status.set('Stop the order book session before leaving.')
            return
        self.page=page
        self.render()

    def choose(self,sym,period):
        if self.depth.running:
            self.status.set('Stop the order book session before changing markets.')
            return
        if self.page=='Depth':
            self.page='Summary'
        if self.monitor and self.watched!=sym:
            if not messagebox.askyesno('Switch market','Disconnect the running monitor and change market? Existing paper positions will be saved.'):
                return
            self.disconnect()
        self.status.set('Offline benchmark loaded')
        self.symbol,self.period=sym,period
        self.run=seed(sym,period)
        self.search.set('')
        self.render()

    def select_method(self,name):
        self.name=name
        self.render()

    def render(self):
        for node in [self.left,self.right]:
            for child in node.winfo_children():
                child.destroy()
        left=self.left
        brand=box(left)
        brand.pack(fill='x',padx=20,pady=(28,36))
        mark=tk.Canvas(brand,width=31,height=26,bg=SIDE,highlightthickness=0)
        mark.pack(side='left')
        mark.create_line(1,23,11,3,21,23,29,23,21,7,12,23,6,23,fill=TEAL,width=3,joinstyle='round')
        label(brand,'AlgoBot',22,TEXT,True).pack(side='left',padx=9)
        label(left,'WORKSPACE',11,SOFT,True).pack(anchor='w',padx=22,pady=(0,9))
        for name,title in TITLES.items():
            b=button(left,title,lambda n=name:self.switch(n))
            b.configure(anchor='w',bg='#163535' if name==self.page else SIDE,
                        fg=TEAL if name==self.page else SOFT,pady=11)
            b.pack(fill='x',padx=9,pady=1)
        label(left,'INDEX STUDIES',11,SOFT,True).pack(anchor='w',padx=22,pady=(30,8))
        for sym in SYMBOLS:
            b=button(left,('●   ' if self.symbol==sym else '○   ')+DISPLAY[sym],
                     lambda s=sym:self.choose(s,self.period))
            b.configure(anchor='w',bg=SIDE,fg=TEXT if self.symbol==sym else SOFT)
            b.pack(fill='x',padx=9,pady=1)
        label(left,'v3.0    /    Paper research',11,SOFT).pack(side='bottom',anchor='w',padx=22,pady=(3,21))
        label(left,'●   PAPER ONLY',12,TEAL,True).pack(side='bottom',anchor='w',padx=22)
        footer=box(self.right,SIDE)
        footer.pack(side='bottom',fill='x')
        label(footer,'No order routing',11,SOFT).pack(side='right',padx=20,pady=8)
        label(footer,'',12,SOFT,textvariable=self.status).pack(side='left',padx=22)
        main=box(self.right)
        main.pack(fill='both',expand=True,padx=24,pady=(18,12))
        head=box(main)
        head.pack(fill='x',pady=(0,16))
        title=box(head)
        title.pack(side='left')
        r=self.run
        label(title,TITLES[self.page],25,TEXT,True).pack(anchor='w')
        if self.page=='Depth':
            label(title,'Level 2    /    INDstocks    /    local paper research',12,SOFT).pack(anchor='w',pady=(4,0))
            button(head,'Save results',self.depth.export).pack(side='right')
        elif self.page in ('Summary','Journal','Model'):
            dates=r['days']
            label(title,f"{DISPLAY[r['symbol']]}    /    {dates[0]}  –  {dates[-1]}    /    {len(dates)} sessions",12,SOFT).pack(anchor='w',pady=(4,0))
            button(head,'Export CSV',self.save_csv).pack(side='right',padx=(9,0))
            if r['symbol'] in SYMBOLS:
                self.combo(head,PERIODS,self.period,lambda p:self.choose(self.symbol,p),17).pack(side='right',padx=(9,0))
            if self.page=='Journal':
                self.combo(head,METHODS,self.name,self.select_method,12).pack(side='right')
        else:
            label(title,DISPLAY[self.symbol]+'    /    Indian Standard Time',12,SOFT).pack(anchor='w',pady=(4,0))
        {'Summary':self.summary,'Journal':self.journal,'Studies':self.studies,
         'Model':self.model,'Monitor':self.monitor_view,'Depth':self.depth.render}[self.page](main)

    def combo(self,parent,values,default,action,width):
        c=ttk.Combobox(parent,values=list(values),width=width,state='readonly',font=f(13))
        c.set(default)
        c.bind('<<ComboboxSelected>>',lambda e:action(c.get()))
        return c

    def summary(self,main):
        r=self.run
        m=r['metrics'][self.name]
        tiles(main,[('Net return',pct(m['net']),f"{r['cost']:g} bp per side",tone(m['net'])),
                    ('Win rate',pct(m['win']),f"{m['wins']} of {m['n']} trades",TEXT),
                    ('Max drawdown',pct(m['drawdown']),'Realized daily P&L',RED),
                    ('Profit factor',num(m['pf']),'Sum of wins / losses',TEXT)])
        body=box(main)
        body.pack(fill='both',expand=True,pady=(0,12))
        audit=card(body)
        audit.pack(side='right',fill='y',padx=(12,0))
        pane=box(audit)
        pane.pack(padx=16,pady=13,fill='x')
        label(pane,'Stress test',15,TEXT,True).pack(anchor='w')
        line(pane,'No costs',pct(m['gross']),tone(m['gross']))
        line(pane,'Double costs',pct(m['double']),tone(m['double']))
        line(pane,'Later exit',pct(m['delay']) if self.name not in ('Morning','Late') else '—')
        line(pane,'Worst trade',num(m['worst'])+' bp')
        omit=without_best(m)
        line(pane,'Without best',pct(omit),tone(omit) if omit is not None else SOFT)
        label(pane,'95% interval  /  mean daily bp',11,SOFT).pack(anchor='w',pady=(10,3))
        label(pane,'  to  '.join(num(v) for v in m['ci']) if m['ci'] else 'Too few observations',13,TEXT,True,True).pack(anchor='w')
        flag='REVIEW ONLY' if verdict(m) else 'INSUFFICIENT EVIDENCE'
        label(pane,flag,11,GOLD,True,width=26).pack(anchor='w',pady=(12,0))
        panel=card(body)
        panel.pack(side='left',fill='both',expand=True)
        legend=box(panel)
        legend.pack(fill='x',padx=16,pady=(12,0))
        label(legend,'━  '+self.name,14,TEAL,True).pack(side='left')
        label(legend,'  ┄  All nights',13,BLUE).pack(side='left',padx=8)
        def view(mode):
            self.mode=mode
            self.render()
        self.combo(legend,['Return','Drawdown'],self.mode,view,11).pack(side='right')
        graph=tk.Canvas(panel,bg=CARD,height=140,width=320,highlightthickness=0)
        graph.pack(fill='both',expand=True,padx=8,pady=(5,0))
        graph.bind('<Configure>',lambda e:plot(graph,r,self.name,self.mode))
        bottom=card(main)
        bottom.pack(fill='both',expand=True)
        row=box(bottom)
        row.pack(fill='x',padx=16,pady=11)
        label(row,'Strategy comparison',15,TEXT,True).pack(side='left')
        label(row,r['source']+'   /   Simulated',11,SOFT).pack(side='right')
        rows=[]
        for key,stats in r['metrics'].items():
            rows.append((key,stats['n'],pct(stats['win']),num(stats['avg']),pct(stats['drawdown']),pct(stats['net'])))
        t=table(bottom,[('Method',150),('Trades',70),('Win rate',85),('Mean bp',80),('Drawdown',110),('Net',80)],rows,5)
        t.selection_set(str(METHODS.index(self.name)))
        t.see(str(METHODS.index(self.name)))
        def change(e):
            hit=t.selection()
            if hit and METHODS[int(hit[0])]!=self.name:
                self.select_method(METHODS[int(hit[0])])
        t.bind('<<TreeviewSelect>>',change)
        label(main,REASONS[self.name]+'    ·    '+('09:50–15:10' if self.name=='Morning' else '14:40–15:10' if self.name=='Late' else '15:10 to 09:25 next session')+' IST',12,SOFT).pack(anchor='w',pady=(9,0))

    def journal(self,main):
        r=self.run
        controls=box(main)
        controls.pack(fill='x',pady=(0,14))
        label(controls,'Filter by date',13,SOFT).pack(side='left',padx=(0,10))
        field=entry(controls,self.search,15)
        field.pack(side='left',ipady=7)
        details=tk.StringVar(value='')
        label(controls,'',12,SOFT,textvariable=details).pack(side='left',padx=12)
        if not r['events']:
            button(controls,'Load full prices',lambda:self.build(False),True).pack(side='right')
        block=card(main)
        block.pack(fill='both',expand=True)
        title='Simulated positions   /   IST' if r['events'] else 'Net portfolio change by exit date   /   bp'
        label(block,title,15,TEXT,True).pack(anchor='w',padx=16,pady=14)
        if r['events']:
            heads=[('Entry day',111),('Side',65),('Time',56),('Entry',90),('Exit day',105),
                   ('Time',56),('Exit',90),('Size',72),('Net bp',78)]
            items=list(reversed(r['events'][self.name]))
            rows=[(t['day'],t['side'],t['entered'],num(t['entry']),t['exit_day'],t['exited'],
                   num(t['exit']),pct(t['exposure']),num(t['bp'])) for t in items]
        else:
            heads=[('Exit day',110)]+[(key,90) for key in METHODS]
            rows=[(d,*[num(r['metrics'][k]['daily'][i]) for k in METHODS])
                  for i,d in reversed(list(enumerate(r['days'])))]
        t=table(block,heads,[],10)
        note=tk.StringVar()
        label(main,'',13,SOFT,textvariable=note,justify='left',wraplength=805).pack(fill='x',pady=13)
        def refresh(*_):
            t.delete(*t.get_children())
            for i,row in enumerate(rows):
                if row[0].startswith(self.search.get().strip()):
                    value=float(row[-1 if r['events'] else 1+METHODS.index(self.name)].replace(',',''))
                    t.insert('','end',iid=str(i),values=row,tags=('gain' if value>0 else 'loss' if value<0 else 'quiet',))
            count=len(t.get_children())
            details.set(f'{count} rows   ·   YYYY-MM-DD')
            note.set('Select a trade for the decision context.' if r['events'] else
                     'Bundled summary only. Zero means no realized change. Load full prices to verify source files and inspect entry and exit prices.')
        def select(_):
            if not r['events'] or not t.selection():
                return
            tr=items[int(t.selection()[0])]
            info=r['explain'][tr['day']]
            text=f"{tr['signal']} IST   /   {REASONS[self.name]}   /   {tr['points']:+.2f} points before costs"
            if self.name not in ('Morning','Late'):
                text+=f"   /   Session move {pct(info['change'])}"
                if info['forecast']:
                    text+=f"   /   Model win estimate {pct(info['forecast']['prob'])}"
            note.set(text)
        field.bind('<KeyRelease>',refresh)
        t.bind('<<TreeviewSelect>>',select)
        refresh()

    def model(self,main):
        a=self.run['accuracy']
        if not a:
            label(main,'Not enough resolved observations to train. Supply at least 181 earlier sessions.',14,GOLD).pack(anchor='w')
            return
        delta=a['accuracy']-a['baseline']
        tiles(main,[('Model accuracy',pct(a['accuracy']),f"{a['n']} resolved forecasts",TEXT),
                    ('Baseline accuracy',pct(a['baseline']),'Prior majority class',TEXT),
                    ('Difference',f'{delta*100:+.2f} pp','Percentage points',tone(delta)),
                    ('Brier score',f"{a['brier']:.4f}",f"Baseline {a['base_brier']:.4f} · lower is better",tone(a['base_brier']-a['brier']))])
        panel=card(main)
        panel.pack(fill='both',expand=True)
        label(panel,'Predicted and observed win rates',16,TEXT,True).pack(anchor='w',padx=18,pady=(16,3))
        label(panel,'Each forecast asks whether a long overnight trade would earn money after costs.',13,SOFT).pack(anchor='w',padx=18,pady=(0,18))
        rows=[(f"{b['from_pct']}–{b['from_pct']+10}%",b['n'],pct(b['predicted']),pct(b['actual']),
               f"{100*(b['actual']-b['predicted']):+.2f} pp") for b in a['buckets']]
        table(panel,[('Probability',125),('Forecasts',100),('Predicted',100),('Observed',100),('Error',105)],rows,7)
        block=card(main)
        block.pack(fill='x',pady=(14,0))
        label(block,'How to read this',14,TEAL,True).pack(anchor='w',padx=17,pady=(14,5))
        label(block,'The logistic model estimates the chance of a win. A second model estimates the net return. Forecast trades need at least 55% estimated probability and a positive estimated return. Accuracy covers all eligible nights, including those the bot skipped. A higher hit rate alone can still lose money.',13,SOFT,
              wraplength=750,justify='left').pack(anchor='w',padx=17,pady=(0,15))

    def studies(self,main):
        panel=card(main)
        panel.pack(fill='x')
        form=box(panel)
        form.pack(fill='x',padx=18,pady=15)
        label(form,'Test settings',16,TEXT,True).pack(anchor='w')
        row=box(form)
        row.pack(fill='x',pady=(12,8))
        controls=[('Instrument',lambda p:self.combo(p,SYMBOLS,self.symbol,lambda s:self.choose(s,self.period),13)),
                  ('Window',lambda p:self.combo(p,PERIODS,self.period,lambda a:self.choose(self.symbol,a),18)),
                  ('Cost per side · bp',lambda p:entry(p,self.cost,11)),
                  ('Risk budget · bp',lambda p:entry(p,self.risk,11))]
        for i,(title,make) in enumerate(controls):
            cell=box(row)
            cell.pack(side='left',padx=(0,16))
            label(cell,title,12,SOFT).pack(anchor='w',pady=(0,5))
            make(cell).pack(anchor='w',ipady=0 if i<2 else 6)
        button(row,'Run study',lambda:self.build(False),True).pack(side='right',anchor='s')
        label(form,'Downloads public one-minute prices from Technovus on GitHub, verifies file IDs and trains only on prior outcomes.\nOne bp is 0.01%. The risk budget controls sizing. Gaps can exceed it.',12,SOFT,justify='left').pack(anchor='w',pady=(5,0))
        local=card(main)
        local.pack(fill='x',pady=12)
        content=box(local)
        content.pack(fill='x',padx=18,pady=14)
        label(content,'Your five-minute CSV',15,TEXT,True).pack(anchor='w')
        line1=box(content)
        line1.pack(fill='x',pady=8)
        def browse():
            path=filedialog.askopenfilename(filetypes=[('Market data','*.csv')])
            if path:
                self.file.set(path)
                self.status.set('Selected '+Path(path).name)
        button(line1,'Choose file',browse).pack(side='left')
        for name,var in [('From',self.start),('To',self.end)]:
            label(line1,name,12,SOFT).pack(side='left',padx=(16,6))
            entry(line1,var,12).pack(side='left',ipady=6)
        button(line1,'Run import',lambda:self.build(True)).pack(side='right')
        label(content,'Header   time,open,high,low,close,volume     •     IST bar opens     •     Keep 20+ prior dates for warm-up',12,SOFT).pack(anchor='w')
        history=card(main)
        history.pack(fill='both',expand=True)
        data=self.library.history()
        label(history,'Saved runs   /   double-click to reopen' if data else 'Saved runs   /   no local runs yet',14,TEXT,True).pack(anchor='w',padx=16,pady=11)
        t=table(history,[('Time · IST',140),('Market',105),('Window',200),('Source',170)],
                [(r[1][:16].replace('T',' '),r[2],r[3],r[4]) for r in data],4)
        def reopen(e):
            if t.selection():
                self.show_run(self.library.load(data[int(t.selection()[0])][0]))
        t.bind('<Double-1>',reopen)
        t.bind('<Return>',reopen)

    def show_run(self,result):
        self.run=result
        if result['symbol'] in SYMBOLS:
            self.symbol=result['symbol']
            self.period=result['period']
        self.search.set('')
        self.status.set(f"Run {result['run_id']}   •   {result['total']:,} sessions including warm-up   •   {len(result['excluded'])} dates excluded")
        self.switch('Summary')

    def build(self,local):
        if self.busy:
            self.status.set('Another task is in progress')
            return
        if self.monitor:
            messagebox.showinfo('Monitoring','Disconnect the monitor before fitting a study to avoid missing a signal.')
            return
        try:
            cost,risk=float(self.cost.get()),float(self.risk.get())
            if not (0<=cost<=100 and 1<=risk<=100):
                raise ValueError('Cost must be 0–100 and risk 1–100, both in bp.')
            if local and not self.file.get():
                raise ValueError('Select a five-minute CSV first.')
        except ValueError as e:
            messagebox.showerror('Settings',str(e))
            return
        args=(self.symbol,self.period,cost,risk,self.progress,self.file.get() if local else None,
              (self.start.get(),self.end.get()) if local else None)
        self.work(lambda:self.library.study(*args),self.show_run)

    def save_csv(self):
        path=filedialog.asksaveasfilename(defaultextension='.csv',initialfile=self.run['symbol']+'-paper.csv',
                                          filetypes=[('CSV','*.csv')])
        if path:
            try:
                export(path,self.run)
                self.status.set('Saved '+Path(path).name)
            except OSError as err:
                messagebox.showerror('Export failed',str(err))

    def monitor_view(self,main):
        panel=card(main)
        panel.pack(fill='x')
        row=box(panel)
        row.pack(fill='x',padx=16,pady=16)
        label(row,'INDstocks   /   read-only',16,TEXT,True).pack(side='left')
        if self.monitor:
            button(row,'Disconnect',self.disconnect).pack(side='right')
        else:
            button(row,'Connect locally',self.connect,True).pack(side='right')
        label(panel,'',13,TEAL,textvariable=self.feed_status,wraplength=760,justify='left').pack(anchor='w',padx=16,pady=(0,16))
        info=card(main)
        info.pack(fill='x',pady=12)
        label(info,'Overnight strength   /   forward paper test',15,TEXT,True).pack(anchor='w',padx=16,pady=(13,5))
        label(info,'At 15:05 IST, a gain above 0.40% from the open schedules a 15:10 simulated long entry. The exit is at 09:25 next session. Entry and exit prices appear after their bars close. Fixed 3 bp per side and 25 bp sizing budget. Keep this app connected during both windows. Disconnection stops observations. No orders are placed.',13,SOFT,justify='left',wraplength=745).pack(anchor='w',padx=16,pady=(0,15))
        p=card(main)
        p.pack(fill='both',expand=True)
        label(p,'Saved paper positions   /   '+DISPLAY[self.symbol],14,TEXT,True).pack(anchor='w',padx=16,pady=12)
        rows=positions(self.library.db,self.symbol)
        table(p,[('Date',115),('State',109),('Size',80),('Entry',90),('Exit day',108),('Exit',90),('Net bp',80)],
              [(d,state,pct(size),num(price),exitday or '—',num(out),num(net)) for d,state,size,price,exitday,out,net in rows],6)
        if rows and rows[0][1]=='REVIEW':
            def unresolved():
                if messagebox.askyesno('Archive unresolved position','Keep this record with unknown P&L and allow new paper plans?'):
                    from .monitor import acknowledge
                    acknowledge(self.library.db,self.symbol,rows[0][0])
                    self.render()
            button(main,'Acknowledge unresolved position',unresolved).pack(side='right',pady=(8,0))
        label(main,'REVIEW pauses new plans. Never share a token in chat.',12,GOLD).pack(anchor='w',pady=(10,0))

    def connect(self):
        if self.busy:
            self.status.set('Wait for the current task to finish')
            return
        token=simpledialog.askstring('INDstocks access','Access token for local market-data requests only',show='*',parent=self.root)
        if not token:
            return
        try:
            self.monitor=Reader(token,self.library)
        except ValueError as e:
            messagebox.showerror('Token',str(e))
            return
        self.watched=self.symbol
        self.feed_status.set('Starting '+self.watched)
        self.render()
        self.tick()

    def disconnect(self):
        if self.monitor:
            self.monitor.cancel.set()
        self.ticket+=1
        self.monitor=None
        if self.tick_id:
            self.root.after_cancel(self.tick_id)
            self.tick_id=None
        self.feed_status.set('Disconnected   /   no further polling')
        self.render()

    def tick(self):
        self.tick_id=None
        if not self.monitor:
            return
        if self.busy:
            self.tick_id=self.root.after(4000,self.tick)
            return
        token=self.ticket
        reader=self.monitor
        sym=self.watched
        def finish(event):
            if token!=self.ticket:
                return
            self.feed_status.set(f"{sym}   /   {event['asof'][11:19]}   /   {event['action']}   /   {num(event.get('last'))}    {event['reason']}")
            if self.page=='Monitor':
                self.render()
            self.tick_id=self.root.after(60000,self.tick)
        def failed(err):
            if token!=self.ticket:
                return
            self.feed_status.set(f'{sym}   /   HALT   /   {err}')
            self.tick_id=self.root.after(60000,self.tick)
        self.work(lambda:reader.tick(sym,self.progress),finish,failed)

    def progress(self,text):
        self.q.put(('progress',text))

    def work(self,action,success,failure=None):
        self.busy=True
        self.status.set('Working locally…')
        def background():
            try:
                self.q.put(('result',success,action()))
            except Exception as e:
                self.q.put(('error',failure,str(e)[:250]))
        threading.Thread(target=background,daemon=True).start()

    def poll(self):
        try:
            while True:
                job=self.q.get_nowait()
                if job[0]=='progress':
                    self.status.set(job[1])
                    continue
                self.busy=False
                self.status.set('Ready' if job[0]=='result' else 'Run stopped')
                if job[1]:
                    job[1](job[2])
                else:
                    messagebox.showerror('Unable to complete',job[2])
        except queue.Empty:
            pass
        self.root.after(120,self.poll)


def main():
    root=tk.Tk()
    app=Desk(root)
    if "--depth" in sys.argv:
        app.switch("Depth")
    root.mainloop()
