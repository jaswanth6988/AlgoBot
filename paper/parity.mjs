// Compare independent JS inference and accounting with Python, using the same archive inputs.
import fs from 'node:fs';
import assert from 'node:assert/strict';
import {observerScore} from './observer.mjs';
import {predict,choose,settle,baskets,SIZE,TARGET,LOSS,END} from './core.mjs';

const data=JSON.parse(fs.readFileSync(process.argv[2]||'out/fno/prepared.json'));
const report=JSON.parse(fs.readFileSync(new URL('../fno/report.json',import.meta.url))).options;
const order=[['ce',0],['pe',0],['pe',-100],['pe',-200],['ce',100],['ce',200]];
let inputs=0,trades=0,exclusions=0,net=0;
for(const t of report.ml_journal){
  const row=data.options.find(q=>q.day===t.day);
  const capped=report.capped.journal.find(q=>q.day===t.day);
  assert(row&&capped,t.day);
  if(!row.x){
    assert.equal(t.status,'SKIP');
    continue;
  }
  const scores=predict(report.model,row.x),action=choose(scores);
  assert.equal(action,t.action||null,t.day);
  inputs++;
  if(!action)continue;
  assert(Math.abs(scores[action].p-t.p)<.000006,t.day);
  const idx=baskets[action].map(([s,k,sign])=>[order.findIndex(([v,w])=>v===s&&w===k),sign]);
  const opening=idx.map(([j,sign])=>({sign,price:row.prices['610'][j]}));
  assert(opening.every(l=>l.price>0),t.day);
  const premium=opening.filter(l=>l.sign>0).reduce((s,l)=>s+SIZE*(l.price+.5),0);
  let pending=false;
  for(let i=615;i<=END;i+=5){
    const exit=idx.map(([j])=>({price:row.prices[i][j]}));
    if(exit.some(a=>!a.price))continue;
    const mark=settle(opening,exit);
    if(pending||i===END){
      trades++;
      assert.equal(i,t.exit_minute,t.day);
      assert(Math.abs(mark.net-t.net)<.011,t.day);
      assert(Math.abs(settle(opening,exit,SIZE,1).net-t.stress)<.011,t.day);
      if(premium>25000){
        assert.equal(capped.reason,'Premium cap');
        exclusions++;
      }else{
        assert.equal(capped.status,'CLOSED');
        net+=mark.net;
      }
      break;
    }
    pending=mark.net>=TARGET||mark.net<=LOSS;
  }
}
assert.equal(trades,report.holdout['ML profit'].closed);
assert.equal(trades-exclusions,report.capped.stats.closed);
assert(Math.abs(net-report.capped.stats.net)<.011);
const observer=JSON.parse(fs.readFileSync(new URL('../fno/observer.json',import.meta.url)));
const {journal}=JSON.parse(fs.readFileSync(new URL('../fno/accuracy.json',import.meta.url)));
let forecasts=0;
for(const t of journal){
  if(t.day>data.options.at(-1).day)continue;
  const row=data.options.find(q=>q.day===t.day);
  assert(row?.x,t.day);
  const score=observerScore(observer,t.side,row.x);
  assert(Number.isFinite(score)&&Math.abs(score-t.fixed)<5.01e-9,t.day);
  forecasts++;
}
assert(forecasts>0);
console.log({inputs,trades,exclusions,net:net.toFixed(2),forecasts});
