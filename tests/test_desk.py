import csv
from datetime import datetime,timedelta
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from algo.market import Bar, IST, demo, save
from desk.storage import Library, PERIODS, SYMBOLS, archive, export, seed
from desk.study import vector, training, evaluate, scale, Observation, pnl, score, verdict
from desk.monitor import positions, update, acknowledge, Reader


class Study(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.days=demo(255)
        cls.keys=list(cls.days)
        cls.trial=evaluate(cls.days,cls.keys[190],cls.keys[-1])

    def test_no_future_labels_or_bars(self):
        idx=235
        days=dict(list(self.days.items())[:idx+1])
        forecast=training(days,3)[-1]
        self.assertIsNotNone(forecast[1])
        days[self.keys[idx]]=days[self.keys[idx]][:70]+[Bar(900,901,899,900)]*5
        self.assertEqual(training(days,3)[-1],forecast)
        self.assertEqual(training(self.days,3)[idx],forecast)

    def test_no_hypothetical_last_exit(self):
        nights=self.trial['events']['All nights']
        self.assertEqual(len(nights),len(self.trial['days'])-1)
        self.assertEqual(nights[-1]['exit_day'],self.keys[-1])
        for t in nights:
            self.assertLess(t['day'],t['exit_day'])
            self.assertEqual((t['entered'],t['exited']),('15:10','09:25'))
            self.assertEqual(t['entry'],self.days[t['day']][71].o)
            self.assertEqual(t['exit'],self.days[t['exit_day']][2].o)
            self.assertLess(t['double'],t['bp'])
            self.assertLess(t['bp'],t['gross'])

    def test_risk_and_cost(self):
        self.assertAlmostEqual(pnl(1,100,100,3,.5),-3)
        self.assertAlmostEqual(scale(Observation((),100),3,25),25/206)
        for value in [-1,101,float('nan')]:
            with self.assertRaises(ValueError):
                evaluate(self.days,'2023','2024',cost=value)

    def test_partial_sessions_rejected(self):
        with self.assertRaises(ValueError):
            evaluate({self.keys[0]:[Bar(100,100,100,100)]},'2023','2026')

    def test_probabilities(self):
        r=score([(.2,.5,0),(.8,.5,1)])
        self.assertEqual(r['accuracy'],1.)
        self.assertAlmostEqual(r['brier'],.04)
        self.assertEqual(r['baseline'],.5)

    def test_seed_consistency(self):
        for sym in SYMBOLS:
            for period in PERIODS:
                r=seed(sym,period)
                for name,m in r['metrics'].items():
                    self.assertAlmostEqual(m['net'],m['curve'][-1],places=6)
                    self.assertEqual(len(m['curve']),len(r['days']))
                if period.startswith('2026'):
                    self.assertFalse(verdict(r['metrics']['Strength']))
        r=seed('NIFTY50','2026 holdout')
        self.assertEqual(r['metrics']['Strength']['wins'],23)
        self.assertEqual(r['accuracy']['n'],223)

    def test_run_storage(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            lib=Library(folder)
            p=folder/'local.csv'
            save(p,self.days)
            r=lib.study('NIFTY50','',3,25,lambda _:None,p,(self.keys[190],self.keys[-1]))
            self.assertEqual(r['metrics'],self.trial['metrics'])
            self.assertEqual(len(lib.history()),1)
            again=Library(folder).load(r['run_id'])
            self.assertEqual(again,r)
            export(folder/'export.csv',r)
            with (folder/'export.csv').open(encoding='utf-8-sig') as f:
                self.assertEqual(len(list(csv.DictReader(f))),sum(m['n'] for m in r['metrics'].values()))

    def test_tampered_cache(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)
            (folder/'NIFTY50_1min_2018.csv').write_text('tampered')
            with self.assertRaisesRegex(ValueError,'changed'):
                archive('NIFTY50',folder,lambda _:None)


class Monitoring(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.lib=Library(self.tmp.name)
        self.past=demo(24)
        self.today=datetime.fromisoformat(max(self.past)).replace(tzinfo=IST)+timedelta(days=1)
        self.bars=[Bar(100,102,99,101)]*75

    def tick(self,n,day=0,code='NIDX_1'):
        now=self.today+timedelta(days=day,minutes=555+5*n)
        return update(self.lib.db,'NIFTY50',code,now,self.past,self.bars[:n])

    def test_lifecycle_and_idempotence(self):
        self.assertEqual(self.tick(69)['action'],'WAIT')
        self.assertEqual(self.tick(70)['action'],'PENDING')
        self.assertEqual(self.tick(70)['action'],'PENDING')
        self.assertEqual(self.tick(71)['action'],'PENDING')
        self.assertEqual(self.tick(72)['action'],'OPEN')
        self.lib=Library(self.tmp.name)
        self.past[str(self.today.date())]=self.bars
        self.assertEqual(self.tick(2,1)['action'],'OPEN')
        self.assertEqual(self.tick(3,1)['action'],'CLOSED')
        self.tick(3,1)
        rows=positions(self.lib.db,'NIFTY50')
        self.assertEqual(len(rows),1)
        self.assertLess(rows[0][-1],0)

    def test_no_lookback_order(self):
        self.assertEqual(self.tick(72)['action'],'MISSED')
        self.assertEqual(positions(self.lib.db,'NIFTY50'),[])

    def test_missed_session_is_unresolved(self):
        self.tick(70)
        self.tick(72)
        self.assertEqual(self.tick(5,3)['action'],'REVIEW')
        acknowledge(self.lib.db,'NIFTY50',str(self.today.date()))
        row=positions(self.lib.db,'NIFTY50')[0]
        self.assertEqual(row[1],'UNKNOWN')
        self.assertIsNone(row[-1])

    def test_bad_token(self):
        with self.assertRaises(ValueError):
            Reader('invalid\n',self.lib)


@unittest.skipUnless(os.environ.get('ALGOBOT_UI_TEST')=='1','Needs a test display')
class Desktop(unittest.TestCase):
    def test_navigation(self):
        import tkinter as tk
        from tkinter import ttk
        from desk.app import Desk
        errors=[]
        root=tk.Tk()
        root.report_callback_exception=lambda *exc:errors.append(exc)
        self.addCleanup(root.destroy)
        def children(parent):
            for w in parent.winfo_children():
                yield w
                yield from children(w)
        with tempfile.TemporaryDirectory() as temp:
            desk=Desk(root,temp)
            for view in ['Journal','Studies','Model','Monitor','Depth','Summary']:
                desk.switch(view)
                root.update()
            tree=next(w for w in children(root) if isinstance(w,ttk.Treeview))
            tree.selection_set('2')
            root.update()
            self.assertEqual(desk.name,'Forecast')
            desk.choose('SENSEX','2024–25 selection')
            root.update()
            self.assertEqual(desk.run['symbol'],'SENSEX')
            path=Path(temp)/'result.csv'
            with patch('desk.app.filedialog.asksaveasfilename',return_value=str(path)):
                desk.save_csv()
            self.assertTrue(path.exists())
            self.assertEqual(errors,[])
