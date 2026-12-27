"""Standalone local report. No live scripts or external resources."""
import csv
import json
from pathlib import Path
from .review import packet


def write(reports,folder,title='Historical replay'):
    template = Path(__file__).with_name('report.html').read_text(encoding='utf8')
    def compact(v):
        if isinstance(v,float):
            return round(v,6)
        if isinstance(v,list):
            return list(map(compact,v))
        if isinstance(v,dict):
            return {k:compact(x) for k,x in v.items()}
        return v
    data = json.dumps(compact(dict(title=title,runs=reports)),allow_nan=False,
                      separators=(',',':')).replace('<','\\u003c')
    path = folder/'AlgoBot.html'
    path.write_text(template.replace('/*DATA*/',data),encoding='utf8')
    with (folder/'trades.csv').open('w',encoding='utf8',newline='') as f:
        fields = 'market method day state signal side entry_time entry initial_stop stop target exit_bar exit reason points net_points exposure bp r anchor score style distance'.split()
        w = csv.DictWriter(f,fieldnames=fields)
        w.writeheader()
        for market,report in reports.items():
            print(market,'|',report['days'][0],'through',report['days'][-1])
            for method,m in report['metrics'].items():
                print(f"{method:16s} {m['n']:4d} trades | net {m['net']:7.2f}% | max DD {m['dd']:7.2f}%")
                for t in report['trades'][method]:
                    w.writerow(dict(market=market,method=method,**t))
    (folder/'Review.md').write_text(packet(reports),encoding='utf8')
    print(path.resolve())
    return path
