"""Generate a self-contained Worker. Keep the source of truth in paper/ and fno/."""
from pathlib import Path
import json,re,sys

ROOT=Path(__file__).resolve().parent


def build():
    report=json.loads((ROOT.parent/'fno'/'report.json').read_text())
    for key in ['latest','robustness','extended','friction','patterns','lab','walkforward','accuracy','chart_check','observer']:
        report[key]=json.loads((ROOT.parent/'fno'/(key+'.json')).read_text())
    if report['options']['ml_pick']!='ML profit' or report['protocol']['size']!=65:
        raise ValueError('Model incompatible. Review the forward rule.')
    src=[]
    for name in ['patterns','core','feed','observer','server']:
        js=(ROOT/(name+'.mjs')).read_text(encoding='utf-8')
        src.append(re.sub(r'^(?:export |import ).*?;\s*$', '',js,flags=re.M))
    assets={'page':'index.html','css':'desk.css','client':'desk.js'}
    api='export default makeServer('+json.dumps(report,separators=(',',':'))+','
    content={k:(ROOT/v).read_text(encoding='utf-8') for k,v in assets.items()}
    content['client']=(ROOT/'review.js').read_text(encoding='utf-8')+'\n'+content['client']
    api+=json.dumps(content)+');'
    return '\n'.join(src+[api])+'\n'


if __name__=='__main__':
    target=Path(sys.argv[1] if len(sys.argv)>1 else 'out/worker/index.js')
    target.parent.mkdir(parents=True,exist_ok=True)
    target.write_text(build(),encoding='utf-8')
