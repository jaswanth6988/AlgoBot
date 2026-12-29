import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import {makeServer,storeRecord,stateFor,describeState} from '../paper/server.mjs';
import {advance,clock,fresh,features,predict,settle,choose,fill} from '../paper/core.mjs';
import {step,market,nextExpiry,confirmContracts,recent} from '../paper/feed.mjs';
const origin='https://desk.example',day='2026-12-30',expiry='2027-01-05';
const ms=t=>Date.parse(day+'T00:00:00+05:30')+t*60000+12000;
const now=t=>clock(ms(t));
const token='TEST_ONLY_DO_NOT_SAVE';
const model={models:{Call:{center:Array(14).fill(0),scale:Array(14).fill(1),win:[1],profit:[500]}}};
const resources={page:'preview',css:'*{}',client:'void 0;'};
const assets={options:{model}};
const report=JSON.parse(fs.readFileSync(new URL('../fno/report.json',import.meta.url)));
function quotes(value=120){
  const strikes={};
  for(let k=24700;k<=25300;k+=50){
    const sides={};
    for(const side of ['ce','pe']){
      const sign=side==='ce'?1:-1;
      const price=side==='ce'&&k===25000?value:Math.max(5,120+(25000-k)*sign*.52);
      sides[side]={security_id:String(2*k+(sign<0?1:0)),last_price:price,volume:7500,iv:14,
        top_bid_price:price-.1,top_ask_price:price+.1,top_ask_quantity:130,top_bid_quantity:130};
    }
    strikes[k]=sides;
  }
  return {spot:25010,expiry,atm:25000,strikes,reference:{open:{spot:24980,strikes},mid:24995}};
}
function broker(time,price=()=>120){
  return async (url,opt)=>{
    const u=new URL(url);
    assert.equal(u.origin,'https://api.indstocks.com');
    assert.equal(opt.method,'GET');
    assert.equal(opt.headers.Authorization,token);
    assert.equal(opt.redirect,'error');
    assert(!url.includes(token));
    let data;
    if(u.pathname.endsWith('/expiries'))data=[day,expiry];
    else if(u.pathname.endsWith('/search')){
      data={instruments:[{security_id:'50000',strike_price:25000,option_type:'CE',expiry,lot_size:65}]};
    }else if(u.pathname.endsWith('/option-chain')){
      const q=quotes(price());
      data={underlying_ltp:q.spot,strikes:q.strikes,expiry};
    }else if(u.pathname.endsWith('/1minute')){
      data={};
      for(const code of u.searchParams.get('scrip-codes').split(',')){
        const at=clock(time()).minute;
        data[code]={candles:[559,579,at-1].map(t=>({ts:(ms(t)-12000)/1000,c:code.startsWith('NIDX')?24980:121,v:1000}))};
      }
      return Response.json({success:true,data});
    }else assert.fail(u.pathname);
    return Response.json({status:'success',data});
  };
}
function database(){
  const db=new DatabaseSync(':memory:');
  db.exec(fs.readFileSync(new URL('../paper/schema.sql',import.meta.url),'utf8'));
  return {db,prepare(sql){
    const q=db.prepare(sql);
    return {bind(...args){return {first:async()=>q.get(...args),run:async()=>({meta:q.run(...args)})}},
      all:async()=>({results:q.all()})};
  }};
}
function request(path,method='GET',options={}){
  return new Request(origin+path,{method,headers:{origin,'oai-authenticated-user-id':'owner','content-type':'application/json',
     'x-paper-desk':'1',...options},body:method==='POST'?JSON.stringify({token}):undefined});
}
function planAndEnter(){
  const planned=advance(fresh(day),quotes(),now(600),model);
  assert.equal(planned.status,'PLANNED');
  return advance(planned,quotes(),now(610),model);
}
test('all ticks use read-only market routes and no credential persists',async()=>{
  const DB=database();
  let t=540;
  const feed=broker(()=>ms(t),()=>t>=615?155:120);
  const site=makeServer(assets,resources,feed,()=>ms(t));
  const tick=async()=>{
    const res=await site.fetch(request('/tick','POST'),{DB});
    const json=await res.json();
    assert.equal(res.status,200,JSON.stringify(json).slice(0,150));
    return json.state;
  };
  assert.equal((await tick()).status,'ARMED');
  for(t=555;t<600;t++)assert.equal((await tick()).status,'OBSERVING');
  assert.equal((await tick()).status,'PLANNED');
  t=610;
  assert.equal((await tick()).status,'OPEN');
  assert.equal((await tick()).status,'OPEN');
  t=615;
  assert.equal((await tick()).status,'EXIT PLANNED');
  t=620;
  const s=await tick();
  assert.equal(s.status,'CLOSED');
  assert(s.closed.net>0);
  assert(s.closed.stress<s.closed.net);
  assert.equal(s.closed.reason,'Target');
  assert.deepEqual((await tick()).closed,s.closed);
  assert.equal(s.events.filter(e=>e.event==='Paper entry').length,1);
  assert.equal(s.events.filter(e=>e.event==='Paper exit').length,1);
  const history=await site.fetch(request('/sessions'),{DB});
  assert.equal((await history.json()).records.length,1);
  const saved=JSON.parse(DB.db.prepare('SELECT record FROM sessions').get().record);
  assert.equal(saved.lastEvent.event,'Paper exit');
  assert.equal(saved.action,'Call');
  assert.equal(saved.closed.reason,'Target');
  assert(!JSON.stringify(DB.db.prepare('SELECT * FROM sessions').all()).includes(token));
  DB.db.close();
});
test('optimistic concurrency rejects stale writes across tabs',async()=>{
  const db=database();
  assert(await storeRecord(db,fresh(day),0,1));
  assert(!await storeRecord(db,fresh(day),0,2));
  const old=await stateFor(db,day);
  assert.equal(old.version,1);
  assert(await storeRecord(db,old.state,1,3));
  assert(!await storeRecord(db,old.state,1,4));
  db.db.close();
});
test('site refuses absent identity, foreign origins and arbitrary endpoints',async()=>{
  const site=makeServer(assets,resources);
  const status=async req=>(await site.fetch(req,{})).status;
  assert.equal(await status(new Request(origin)),401);
  assert.equal(await status(request('/tick','POST',{origin:'https://example.org'})),403);
  assert.equal(await status(request('/orders','POST')),405);
  assert.equal(await status(request('/research')),200);
});
test('broker failure never echoes token or raw response',async()=>{
  const DB=database();
  const site=makeServer(assets,resources,async()=>{throw new Error(token)},()=>ms(600));
  const r=await site.fetch(request('/tick','POST'),{DB});
  assert.equal(r.status,422);
  assert(!(await r.text()).includes(token));
  assert.equal((await stateFor(DB,day)).version,0);
  DB.db.close();
});
test('session restarts preserve records and stop is final',async()=>{
  const DB=database();
  const site=makeServer(assets,resources,broker(()=>ms(610)),()=>ms(610));
  await storeRecord(DB,planAndEnter(),0,ms(610));
  const r=await site.fetch(request('/stop','POST'),{DB});
  assert.equal((await r.json()).state.status,'UNRESOLVED');
  const resumed=await site.fetch(request('/tick','POST'),{DB});
  assert.equal((await resumed.json()).state.status,'UNRESOLVED');
  DB.db.close();
});
test('model and clock inputs use India time',()=>{
  assert.equal(now(600).minute,600);
  assert.equal(now(600).weekday,3);
  const chain=quotes(),f=features(day,expiry,chain.reference.open,chain.reference.mid,chain);
  assert.equal(f.strike,25000);assert.equal(f.x.length,14);assert.equal(f.x[1],6);
  const p=predict(report.options.model,f.x);
  assert.equal(Object.keys(p).length,6);
  assert(Object.values(p).every(x=>Number.isFinite(x.ev)&&x.p>=0&&x.p<=1));
  assert.equal(choose({Call:{ev:-1,p:.95}}),null);
  assert.throws(()=>predict(report.options.model,[1]));
});
test('entry checks displayed quantity, bid-ask spread and contract identity',()=>{
  const s=advance(fresh(day),quotes(),now(600),model);
  for(const change of [{top_ask_quantity:64},{top_bid_price:100},{security_id:'1'}]){
    const q=quotes();Object.assign(q.strikes[25000].ce,change);
    assert.throws(()=>advance(s,q,now(610),model));
  }
  assert.equal(advance(s,quotes(500),now(610),model).status,'SKIPPED');
  assert.equal(advance(s,quotes(),now(612),model).status,'SKIPPED');
  assert.equal(advance(fresh(day),quotes(),now(609),model).status,'SKIPPED');
});
test('stop waits for a later quote and can lose more than trigger',()=>{
  let s=planAndEnter();
  s=advance(s,quotes(90),now(615),model);
  assert.equal(s.pending.reason,'Stop');
  assert(!s.closed);
  s=advance(s,quotes(70),now(620),model);
  assert.equal(s.status,'CLOSED');
  assert(s.closed.net< -1250);
});
test('time exit, insufficient size and disconnection leave accurate state',()=>{
  const open=planAndEnter();
  const q=quotes();q.strikes[25000].ce.top_bid_quantity=0;
  assert.throws(()=>advance(open,q,now(905),model));
  assert.equal(advance(open,quotes(),now(905),model).closed.reason,'Time');
  assert.equal(describeState(open,now(915)).status,'UNRESOLVED');
  assert.equal(open.closed,null);
});
test('late, wrong expiry, invalid size and stale observations block new entries',async()=>{
  const s=fresh(day);
  await assert.rejects(step(s,model,market(token,broker(()=>ms(600))),(()=>{let i=0;return ()=>ms(600)+i++*13500})()),/Slow response/);
  await assert.rejects(nextExpiry(async()=>['2027-01-28'],day));
  await assert.rejects(confirmContracts(async()=>({instruments:[]}),expiry,[{id:'1',side:'ce',k:25000}]));
  await assert.rejects(recent(async()=>({}),now(610),quotes(),[{id:'1'}],false));
  await assert.rejects(market(token)('orders',{}));
  assert.throws(()=>market('line\nbreak'));
});
test('other weekdays are observation only',()=>{
  const time=clock(ms(600)-86400000);
  const s=advance(fresh(time.day),quotes(),time,model);
  assert.equal(s.status,'OBSERVATION ONLY');
  assert(!s.decision);
});
test('two opposing legs account for fees on both round trips',()=>{
  const m=settle([{price:50,sign:-1},{price:20,sign:1}],[{price:30},{price:10}]);
  assert.equal(m.gross,650);assert.equal(m.slippage,130);
  assert(m.fees>94&&m.net<426);
});

import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {run} from '../paper/runner.mjs';

test('local runner survives an interruption and resumes the same basket',async()=>{
  const dir=fs.mkdtempSync(join(tmpdir(),'nifty-'));
  const log=[];
  let t=540;
  const args={dir,token,bundle:assets,time:()=>ms(t),print:(...a)=>log.push(a.join(' ')),
     request:broker(()=>ms(t),()=>t>=615?158:120)};
  try{
    await assert.rejects(run({...args,sleep:async()=>{
      if(t===610)throw Error('test interruption');
      t=t===540?600:610;
    }}),/test interruption/);
    const row=()=>JSON.parse(fs.readFileSync(join(dir,day+'.json'),'utf8'));
    assert.equal(row().status,'OPEN');
    t=615;
    const result=await run({...args,sleep:async()=>{t+=5}});
    assert.equal(result.status,'CLOSED');
    assert.equal(result.closed.reason,'Target');
    assert.equal(row().events.filter(e=>e.event==='Paper entry').length,1);
    assert(!log.join('').includes(token));
    for(const name of fs.readdirSync(dir))assert(!fs.readFileSync(join(dir,name)).includes(token));
  }finally{fs.rmSync(dir,{recursive:true})}
});

test('weekday rehearsal with three checks per minute, an outage and an end-of-day exit',async()=>{
  const dir=fs.mkdtempSync(join(tmpdir(),'nifty-'));
  let at=ms(540),errors=0;
  const feed=broker(()=>at);
  let checks=0;
  try{
    const s=await run({dir,token,bundle:assets,time:()=>at,print:()=>{},
       request:async (...a)=>{
         const t=clock(at).minute;
         if(t>=660&&t<665){errors++;throw Error('temporary outage')}
         return feed(...a);
       },
       sleep:async duration=>{checks++;at+=duration;if(checks>1200)assert.fail('no time exit')}});
    assert.equal(s.status,'CLOSED');assert.equal(s.closed.reason,'Time');
    assert.equal(s.closed.exitTime,905);
    assert(s.steps>=1000);
    assert(errors===15);
    assert(!s.samples.some(o=>o.t>=660&&o.t<665));
    assert.equal(s.events.filter(e=>e.event==='Paper entry').length,1);
    assert.equal(s.events.filter(e=>e.event==='Paper exit').length,1);
  }finally{fs.rmSync(dir,{recursive:true})}
});

test('the longer-history comparison cannot change a primary trade or override a skip',()=>{
  const extra=JSON.parse(fs.readFileSync(new URL('../fno/extended.json',import.meta.url)));
  const shadow=extra.earlier_model;
  const packet=quotes();
  const base=advance(fresh(day),packet,now(600),model);
  const x=advance(fresh(day),packet,now(600),{...model,comparison:shadow});
  assert.equal(x.decision.action,base.decision.action);
  assert.deepEqual(x.decision.legs,base.decision.legs);
  assert.equal(Object.keys(x.decision.comparison.scores).length,6);
  const skip=advance(fresh(day),packet,now(600),{models:{},comparison:model});
  assert.equal(skip.status,'SKIPPED');
  assert.equal(skip.decision.comparison.action,'Call');
  assert(!skip.holding);
});

test('pattern observations use exact earlier closes and ignore a later chain move on a late check',async()=>{
  const q=quotes();
  const stamps=Array.from({length:9},(_,i)=>559+i*5);
  const makeRows=times=>times.map((t,i)=>({ts:(ms(t)-12000)/1000,c:25000+25*i,v:10}));
  const read=async()=>Object.fromEntries(['NIDX_40000001','NFO_50000','NFO_50001'].map(code=>[code,{candles:makeRows(stamps)}]));
  q.reference=await recent(read,now(600),q,[],true);
  assert.deepEqual(q.reference.moves,[0,10,20,30,40,50,60,70,4]);
  const late=await recent(read,now(601),q,[],true);
  assert.equal(late.moves[8],80);
  const patterns=JSON.parse(fs.readFileSync(new URL('../fno/patterns.json',import.meta.url)));
  const base=advance(fresh(day),q,now(600),model);
  const check=advance(fresh(day),q,now(600),{...model,patterns});
  assert(check.decision.pattern.tags.length);
  assert.deepEqual(check.decision.legs,base.decision.legs);
  stamps.splice(2,1);
  q.reference=await recent(read,now(600),q,[],true);
  assert.equal(q.reference.moves,null);
  const sparse=advance(fresh(day),q,now(600),{...model,patterns});
  assert.equal(sparse.decision.pattern,null);
  assert.deepEqual(sparse.decision.legs,base.decision.legs);
  stamps.push(559);
  await assert.rejects(recent(read,now(600),q,[],true),/Missing exact/);
});

test('malformed top-of-book and candle data cannot authorize a fill',async()=>{
  const plan=advance(fresh(day),quotes(),now(600),model);
  for(const bad of [NaN,Infinity,'119.9']){
    const q=quotes();q.strikes[25000].ce.top_bid_price=bad;
    assert.throws(()=>advance(plan,q,now(610),model),/liquidity/);
  }
  for(const change of [{ts:(ms(609)-12000)/1000+.1},{v:'100'},{c:Infinity},{c:'120'}]){
    const candles=[{ts:(ms(609)-12000)/1000,c:120,v:100,...change}];
    await assert.rejects(recent(async()=>({NFO_50000:{candles}}),now(610),quotes(),plan.decision.legs,false),/fresh/);
  }
  const updated=advance(plan,quotes(),clock(ms(600)+20000),model);
  assert.equal(updated.samples.length,1);
});

test('paper comparison is saved before entry and cannot alter a plan, fill or exit',async()=>{
  const observer=JSON.parse(fs.readFileSync(new URL('../fno/observer.json',import.meta.url)));
  const simulate=async bundle=>{
    const DB=database();
    let t=600;
    const site=makeServer(bundle,resources,broker(()=>ms(t),()=>t>=615?155:120),()=>ms(t));
    let state;
    for(t of [600,610,615,620]){
      const response=await site.fetch(request('/tick','POST'),{DB});
      assert.equal(response.status,200);
      state=(await response.json()).state;
      if(t===600){
        assert.equal(state.status,'PLANNED');
        assert.equal(state.closed,null);
        const stored=(await stateFor(DB,day)).state;
        assert.deepEqual(stored.decision.observation,state.decision.observation);
      }
    }
    DB.db.close();
    return state;
  };
  const base=await simulate(assets), compared=await simulate({...assets,observer});
  assert.equal(compared.decision.observation.version,'chain-boost-v1');
  assert(Number.isFinite(compared.decision.observation.p));
  delete compared.decision.observation;
  assert.deepEqual(compared,base);
  const broken=structuredClone(observer);
  broken.sides.Call.trees=null;
  assert.deepEqual(await simulate({...assets,observer:broken}),base);
  const failure=advance(fresh(day),quotes(),now(600),{...model,observe:()=>{throw Error('missing')}});
  assert.deepEqual(failure,advance(fresh(day),quotes(),now(600),model));
});
