import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,readFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {once} from 'node:events';
import {directionPairs,directions,classify,replayPatterns,scanMorning} from '../paper/patterns.mjs';
import {localDesk,offline} from '../paper/local.mjs';

const read=name=>JSON.parse(readFileSync(new URL('../fno/'+name+'.json',import.meta.url)));
const archive=read('patterns');
const day='2025-07-02';
const path=[0,2,4,6,8,10,12,14,20];

test('morning rules distinguish directional, failed, reversal and quiet paths',()=>{
  const cases=[
    [path,['Upside breakout','Rising trend','Upside squeeze break','Rising staircase']],
    [[0,-2,-4,-6,-8,-10,-12,-14,-20],['Downside breakout','Falling trend','Downside squeeze break','Falling staircase']],
    [[0,2,4,6,8,15,22,12,7],['Failed upside break']],
    [[0,-2,-4,-6,-8,-15,-22,-12,-7],['Failed downside break']],
    [[0,-4,-8,-9,-13,-10,-8,-4,0],['V recovery','Tight range']],
    [[0,4,8,9,13,10,8,4,0],['Inverted V','Tight range']],
    [[0,17,-5,5,3,2,0,1,4],['Mixed']]
  ];
  for(const [moves,want] of cases)assert.deepEqual(classify(moves),want);
  for(const invalid of [null,path.slice(1),[...path.slice(0,8),NaN]]){
    assert.equal(scanMorning(day,invalid,'Call',archive),null);
  }
});

test('nearest paths enforce the date boundary, minimum usable count and basket identity',()=>{
  const training=Array.from({length:20},(_,i)=>({
    day:'2025-06-'+String(i+1).padStart(2,'0'),moves:path,outcomes:{Call:i>=5?10:null,Put:-10}
  }));
  const scan=action=>scanMorning(day,path,action,{training,cutoff:archive.cutoff});
  training.unshift(...['2025-07-01',day,'2026-01-01'].map(day=>({day,moves:path,outcomes:{Call:-99999}})));
  assert.equal(scan('Call').support,15);
  assert.equal(scan('Call').mean,10);
  assert.equal(scan('Call').passes,true);
  assert.equal(scan('Put').passes,false);
  assert.equal(scan(null).passes,null);
  training.pop();
  assert.equal(scan('Call').passes,null);
});

test('pattern support is evaluated independently of later net, delayed fill and replay outcomes',()=>{
  const {days}=replayPatterns(archive);
  const ledger=read('report').options.capped.journal.concat(read('latest').extra);
  assert.deepEqual(Object.keys(days),ledger.map(r=>r.day));
  assert.equal(archive.training.length,198);
  assert(archive.training.every(r=>r.day<archive.cutoff));
  const support=ledger.filter(r=>days[r.day].scan?.passes);
  const total=(rows,key)=>Number(rows.reduce((s,r)=>s+(r[key]||0),0).toFixed(2));
  assert.equal(support.filter(r=>r.status==='CLOSED').length,39);
  assert.equal(total(support,'net'),-7618.02);
  assert.equal(total(support,'stress'),-10281.06);
  assert.equal(total(support.map(r=>days[r.day]),'late'),-18106.40);
  for(const row of ledger){
    const {scan,baskets}=days[row.day];
    assert(scan.nearest.every(n=>n.day<archive.cutoff));
    if(row.status==='CLOSED'){
      assert.equal(scan.action,row.action);
      assert.equal(baskets[row.action].net,row.net);
      assert.equal(baskets[row.action].ev,row.ev);
    }
    if(Object.keys(baskets).length)assert.equal(Object.keys(baskets).length,6);
  }
  const replay={[day]:{...archive.replay[day],late:999999,baskets:{}}};
  assert.deepEqual(replayPatterns({...archive,replay}).days[day].scan,days[day].scan);
});

test('loopback desk serves historical views and refuses foreign requests or forged identity',async t=>{
  const dir=mkdtempSync(join(tmpdir(),'paper-desk-'));
  const server=localDesk(dir,{request:()=>assert.fail('unexpected broker request')});
  t.after(async()=>{
    await new Promise(resolve=>server.close(resolve));
    rmSync(dir,{recursive:true});
  });
  server.listen(0,'127.0.0.1');
  await once(server,'listening');
  const url='http://127.0.0.1:'+server.address().port;
  for(const path of ['/','/desk.js','/desk.css','/sessions','/research']){
    const r=await fetch(url+path);
    assert.equal(r.status,200);
    assert.match(r.headers.get('content-security-policy'),/frame-ancestors 'none'/);
    if(path==='/research'){
      const data=await r.json();
      assert.equal(data.patterns.count,198);
      assert(!data.patterns.training);
    }else await r.text();
  }
  const headers={origin:'https://foreign.invalid','oai-authenticated-user-id':'test','x-paper-desk':'1','content-type':'application/json'};
  assert.equal((await fetch(url+'/sessions',{headers})).status,403);
  assert.equal((await fetch(url+'/stop',{method:'POST',headers,body:'{}'})).status,403);
  assert.equal((await fetch(url+'/tick',{method:'POST',body:'{}'})).status,403);
  assert.equal((await fetch(url+'/tick',{method:'POST',body:'x'.repeat(10001)})).status,413);
  assert.equal((await fetch(url+'/orders',{method:'POST'})).status,405);
  const file=join(dir,'offline.html');
  await offline(file);
  const html=readFileSync(file,'utf8');
  assert(html.includes('id="snapshot"'));
  assert(!html.includes('<script src='));
  assert(!html.includes('"training":'));
});

test('new morning pairs mirror both ways and ambiguous breaks stay neutral',()=>{
  const cases={
    'Double turn':[0,-9,-2,3,0,-8,-1,6,7],
    'Pullback':[0,3,9,10,13,6,7,9,16],
    'Squeeze break':[0,1,-2,0,2,6,8,9,12],
    'Late impulse':[0,3,1,0,1,2,0,6,12],
    'Staircase':[0,1,2,3,4,5,6,7,8],
    'Opening reversal':[0,-15,-9,-8,-4,-1,2,6,8]
  };
  for(const [family,p] of Object.entries(cases)){
    const i=Object.keys(directionPairs).indexOf(family);
    assert.equal(directions(p)[i],1);
    assert.equal(directions(p.map(x=>-x))[i],-1);
    assert(classify(p).includes(directionPairs[family][0]));
    assert(classify(p.map(x=>-x)).includes(directionPairs[family][1]));
  }
  assert.equal(directions([0,1,-1,1,0,10,-10,1,0])[1],0);
  assert(!classify([0,-9,-2,3,0,-8,-1,4,4]).includes('Double bottom'));
  assert(!classify([0,3,9,10,13,0,7,9,16]).includes('Bullish pullback'));
  assert.deepEqual(classify([0,1,2,3,,5,6,7,8]),[]);
  assert.deepEqual(directions(null),Array(10).fill(0));
});
