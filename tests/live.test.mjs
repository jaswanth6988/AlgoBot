import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync,readFileSync,writeFileSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {DatabaseSync} from 'node:sqlite';
import {runLive,reconcile} from '../paper/live.mjs';

const day='2026-12-30',expiry='2027-01-05';
const midnight=Date.parse(day+'T00:00:00+05:30');
const token='SYNTHETIC_TEST_ONLY';
function fixture(t){
  const dir=mkdtempSync(join(tmpdir(),'algo-order-'));
  t.after(()=>rmSync(dir,{recursive:true,force:true}));
  const f={now:midnight+600*60000+1000,ask:120.10,balance:11000,lot:65,
    lower:5,upper:300,orders:[],positions:[],sent:[],calls:[],log:[],enabled:true};
  const model={models:{Call:{center:Array(14).fill(0),scale:Array(14).fill(1),win:[1],profit:[500]}}};
  const success=data=>Response.json({status:'success',data});
  const request=async(url,options)=>{
    const u=new URL(url);
    assert.equal(u.origin,'https://api.indstocks.com');
    assert.equal(options.headers.Authorization,token);
    assert.equal(options.redirect,'error');
    assert(!url.includes(token));
    f.calls.push([u.pathname,options.method]);
    if(options.method==='POST'){
      assert.equal(u.pathname,'/smart/order');
      const order=JSON.parse(options.body);
      f.sent.push(order);
      const db=new DatabaseSync(join(dir,'live.sqlite'),{readOnly:true});
      assert.equal(db.prepare('SELECT day FROM intents').get().day,day);
      db.close();
      if(f.timeout)throw Error('Untrusted upstream error '+token);
      if(f.offBand)return success({order_data:[{order_id:'GTT-31'}]});
      f.orders=[{...order,id:'DRV-1',status:'SUCCESS',requested_qty:65,
        requested_price:'120.10',traded_qty:65,child_order_id:'GTT-2'},
        {...order,txn_type:'SELL',id:'GTT-2',parent_order_id:'DRV-1',status:'PENDING',requested_qty:65}];
      f.positions=[{security_id:'50000',product:'INTRADAY',segment:'DERIVATIVE',net_qty:65}];
      if(f.partial)f.orders[0].traded_qty=20;
      if(f.pending){
        f.orders[0].traded_qty=0;f.orders[0].status='PENDING';f.positions=[];
      }
      return success({order_data:[{order_id:'DRV-1',order_status:'CREATED',
        child_order_details:{order_id:'GTT-2',order_status:'CREATED'}}]});
    }
    assert.equal(options.method,'GET');
    switch(u.pathname){
      case '/user/profile':return success({user_id:f.user||'12345',is_nse_fno_onboarded:f.enabled});
      case '/funds':return success({detailed_avl_balance:{option_buy:f.balance}});
      case '/order-book':return success(f.orders);
      case '/portfolio/positions':return success(f.positions);
      case '/market/quotes/full':
        assert.equal(u.searchParams.get('scrip-codes'),'NFO_50000');
        return success({NFO_50000:{lower_circuit:f.lower,upper_circuit:f.upper}});
      case '/market/instruments/expiries':return success([expiry]);
      case '/market/instruments/search':return success({instruments:[{security_id:'50000',
        strike_price:25000,expiry,option_type:'CE',lot_size:f.lot}]});
      case '/market/historical/1minute':{
        const data={};
        for(const code of u.searchParams.get('scrip-codes').split(',')){
          const last=Math.floor((f.now-midnight)/60000)-1;
          data[code]={candles:[559,579,last].map(m=>({
            ts:midnight/1000+m*60,c:code.startsWith('NIDX')?25000:120,v:f.stale?0:1200
          }))};
        }
        return Response.json({success:true,data});
      }
      case '/market/option-chain':{
        const strikes={};
        for(let k=24800;k<=25200;k+=50){
          const quote=id=>({security_id:String(id),last_price:120,top_bid_price:119.90,
            top_ask_price:f.ask,top_bid_quantity:130,top_ask_quantity:130});
          strikes[k]={ce:quote(k*2),pe:quote(k*2+1)};
        }
        return success({expiry,strikes,underlying_ltp:25010});
      }
      default:throw Error('Unexpected request');
    }
  };
  f.run=opts=>runLive({mode:'live',token,model,cap:9000,dir,request,time:()=>f.now,
    confirm:async phrase=>phrase,print:(...args)=>f.log.push(args.join(' ')),
    sleep:async ms=>{
      f.now+=ms;
      if(f.sent.length&&ms===20000){
        f.positions[0].net_qty=0;f.positions[0].sell_qty=65;f.orders[1].status='SUCCESS';
      }
    },...opts});
  f.dir=dir;f.model=model;
  return f;
}

test('live preview, confirmed single DAY order, linked exits, actual fill and flat reconciliation',async t=>{
  const f=fixture(t);
  const result=await f.run({confirm:async phrase=>{
    assert.equal(phrase,'BUY 50000 65 AT 120.10');
    assert.equal(f.sent.length,0);
    return phrase;
  }});
  assert.equal(result,'FLAT');
  assert.equal(f.sent.length,1);
  assert.deepEqual(f.sent[0],{txn_type:'BUY',exchange:'NSE',segment:'DERIVATIVE',product:'INTRADAY',
    order_type:'LIMIT',validity:'DAY',security_id:'50000',qty:65,limit_price:120.10,
    sl_trigger_price:100.9,sl_limit_price:100.4,tgt_trigger_price:143.2,tgt_limit_price:143.25,
    remarks:'AlgoBot-NIFTY-'+day});
  assert(f.log.some(x=>x.includes('OPEN')));
  assert.equal(await f.run({mode:'status'}),'FLAT');
  f.user='67890';
  await assert.rejects(f.run({mode:'status'}),/mismatch/);
  await assert.rejects(f.run(),/already exists/);
  assert.equal(f.sent.length,1);
  assert(!f.log.join('').includes(token));
  assert(!readFileSync(join(f.dir,'live.sqlite')).includes(token));
});

test('read-only mode cannot place and unknown modes fail closed',async t=>{
  const f=fixture(t);
  await assert.rejects(f.run({mode:'paper'}),/Explicit/);
  await assert.rejects(f.run({mode:undefined}),/Explicit/);
  assert.equal(await f.run({mode:'check'}),'CHECKED');
  await assert.rejects(f.run({mode:'status'}),/No local attempt/);
  assert(f.calls.every(([,verb])=>verb==='GET'));
});

test('zero or missing funds, budget, eligibility, lot, liquidity and price bands block submission',async t=>{
  for(const patch of [{balance:0},{balance:undefined},{balance:7900},{enabled:false},{lot:75},
    {stale:true},{ask:142},{upper:125},{upper:143.2},{lower:null},{orders:[{segment:'DERIVATIVE',security_id:'50000'}]},
    {positions:[{segment:'DERIVATIVE',net_qty:-65}]}]){
    const f=Object.assign(fixture(t),patch);
    await assert.rejects(f.run());
    assert.equal(f.sent.length,0);
  }
  for(const cap of [0,null,NaN,25001,1000]){
    const f=fixture(t);await assert.rejects(f.run({cap}));assert.equal(f.sent.length,0);
  }
});

test('decline, post-confirmation price change, lower balance, timeout or HALT never submit',async t=>{
  const f=fixture(t);
  assert.equal(await f.run({confirm:async()=>''}),'DECLINED');
  assert.equal(f.sent.length,0);
  for(const change of [x=>x.ask+=.05,x=>x.balance=0,x=>x.now+=46000,
    x=>writeFileSync(join(x.dir,'HALT'),'')]){
    const x=fixture(t);
    await assert.rejects(x.run({confirm:async phrase=>{change(x);return phrase}}));
    assert.equal(x.sent.length,0);
  }
});

test('multi-leg scores and non-positive signals stay out of live execution',async t=>{
  for(const action of ['Straddle','Condor','Bull put','Bear call','Call']){
    const f=fixture(t);
    const model={models:{[action]:{...f.model.models.Call,profit:[action==='Call'?-1:500]}}};
    assert.equal(await f.run({model}),'SKIPPED');
    assert.equal(f.sent.length,0);
  }
});

test('uncertain submissions consume the daily attempt and cannot be retried',async t=>{
  for(const patch of [{timeout:true},{offBand:true}]){
    const f=Object.assign(fixture(t),patch);
    await assert.rejects(f.run(),e=>e.message.includes('uncertain')&&!e.message.includes(token));
    assert.equal(await f.run({mode:'status'}),'REVIEW');
    await assert.rejects(f.run(),/already exists/);
    assert.equal(f.sent.length,1);
  }
});

test('no additional orders after partial, pending, missing or inconsistent broker records',async t=>{
  const f=fixture(t);
  f.partial=true;
  assert.equal(await f.run(),'REVIEW');
  assert.equal(f.sent.length,1);
  const intent={order_json:JSON.stringify(f.sent[0]),parent:'DRV-1',child:'GTT-2'};
  f.orders[0].traded_qty=65;
  assert.match(reconcile(intent,f),/^OPEN/);
  f.orders[1].sl_limit_price=10;
  assert.equal(reconcile(intent,f),'REVIEW');
  f.orders.pop();
  assert.equal(reconcile(intent,f),'REVIEW');
  const pending=fixture(t);
  pending.pending=true;
  assert.equal(await pending.run(),'PENDING');
  assert.equal(pending.sent.length,1);
});

test('concurrent confirmations share one durable attempt, even on transport failure',async t=>{
  const f=fixture(t);
  f.timeout=true;
  let release;
  const gate=new Promise(resolve=>{release=resolve});
  let waiting=0;
  const confirm=async phrase=>{
    if(++waiting===2)release();
    await gate;
    return phrase;
  };
  const results=await Promise.allSettled([f.run({confirm}),f.run({confirm})]);
  assert(results.every(r=>r.status==='rejected'));
  assert.equal(f.sent.length,1);
  assert.equal(await f.run({mode:'status'}),'REVIEW');
});
