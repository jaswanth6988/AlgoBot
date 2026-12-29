// Supervised terminal only. This module is never imported into the Worker or the web desk.
import {DatabaseSync} from 'node:sqlite';
import {existsSync,mkdirSync,readFileSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {fileURLToPath} from 'node:url';
import {createInterface} from 'node:readline';
import {setTimeout as wait} from 'node:timers/promises';
import {createHash} from 'node:crypto';
import {clock,fresh,fill,SIZE,LOSS,TARGET,END} from './core.mjs';
import {market,step,chainAt,confirmContracts,recent} from './feed.mjs';

class Guard extends Error {}
function check(ok,message){if(!ok)throw new Guard(message)}
const tag=day=>'AlgoBot-NIFTY-'+day;
const terminal=new Set(['REJECTED','FAILED','CANCELLED','ABORTED','EXPIRED']);
const pending=new Set(['CREATED','QUEUED','INITIATED','PENDING','PROCESSING','MODIFIED']);
const attention='Check orders, linked exits and positions in INDmoney immediately. Do not resubmit.';
const validId=id=>typeof id==='string'&&/^DRV-[0-9]+$/.test(id);
const validChild=id=>typeof id==='string'&&/^GTT-[0-9]+$/.test(id);
const paise=v=>Math.round(v*100);
const rupees=v=>'INR '+v.toFixed(2);

function broker(token,request){
  // Only fixed destinations and verbs. No redirects, retries or raw upstream error text.
  const read=market(token,request);
  async function call(path,body){
    let response,data;
    try{
      response=await request('https://api.indstocks.com/'+path,{
        method:body?'POST':'GET',redirect:'error',cache:'no-store',signal:AbortSignal.timeout(8000),
        headers:{Authorization:token,Accept:'application/json',...(body&&{'Content-Type':'application/json'})},
        ...(body&&{body:JSON.stringify(body)})
      });
      if(response.ok)data=await response.json();
    }catch{}
    check(data?.status==='success'&&data.data!=null,
      body?'Order acknowledgement unavailable. '+attention:'Broker check unavailable. Verify access and account status.');
    return data.data;
  }
  return {
    read,
    async identity(){
      const p=await call('user/profile');
      check(typeof p.user_id==='string'&&/^[a-zA-Z0-9_-]+$/.test(p.user_id),'Unknown account.');
      return {account:createHash('sha256').update(p.user_id).digest('hex'),
        suffix:p.user_id.slice(-4),enabled:p.is_nse_fno_onboarded===true};
    },
    async available(){
      const amount=(await call('funds')).detailed_avl_balance?.option_buy;
      check(Number.isFinite(amount)&&amount>0,'No verified funds available for option purchases.');
      return amount;
    },
    async books(){
      const [orders,positions]=await Promise.all([call('order-book'),call('portfolio/positions')]);
      check(Array.isArray(orders)&&Array.isArray(positions),'Missing order or position book.');
      return {orders,positions};
    },
    async limits(id){
      const code='NFO_'+id;
      return (await call('market/quotes/full?scrip-codes='+code))[code];
    },
    place:order=>call('smart/order',order)
  };
}

function journal(dir){
  mkdirSync(dir,{recursive:true,mode:0o700});
  const db=new DatabaseSync(join(dir,'live.sqlite'));
  db.exec(`PRAGMA busy_timeout=3000;
           PRAGMA synchronous=FULL;
           CREATE TABLE IF NOT EXISTS intents(day TEXT PRIMARY KEY,account TEXT,order_json TEXT,
              parent TEXT,child TEXT,created INTEGER);
           CREATE TABLE IF NOT EXISTS events(day TEXT,at INTEGER,state TEXT);`);
  return {
    get:day=>db.prepare('SELECT * FROM intents WHERE day=?').get(day),
    reserve(day,account,order,now){
      // Commit before the only write to INDstocks. Remarks are NOT idempotency keys.
      const r=db.prepare('INSERT OR IGNORE INTO intents(day,account,order_json,created) VALUES(?,?,?,?)')
        .run(day,account,JSON.stringify(order),now);
      check(r.changes===1,'Already attempted today. Use --status. '+attention);
    },
    ids(day,parent,child){
      db.prepare('UPDATE intents SET parent=?,child=? WHERE day=?').run(parent,child,day);
    },
    event(day,ms,state){db.prepare('INSERT INTO events VALUES(?,?,?)').run(day,ms,state)},
    close(){db.close()}
  };
}

function checkBooks(day,id,{orders,positions}){
  check(orders.every(o=>o&&typeof o.segment==='string'&&o.remarks!==tag(day)&&
    !(o.segment==='DERIVATIVE'&&(!o.security_id||String(o.security_id)===id))),
    'Existing order or duplicate strategy tag. Review INDmoney.');
  check(positions.every(p=>p&&typeof p.segment==='string'&&
    (p.segment!=='DERIVATIVE'||p.net_qty===0)),'An open or unverified derivative position blocks entry.');
}

function makeOrder(day,leg){
  check(leg.sign===1&&/^[1-9][0-9]*$/.test(leg.id)&&Number.isFinite(leg.price)&&leg.price>0,
    'Only a single long option may be submitted.');
  const buy=paise(leg.price);
  check(buy%5===0&&Math.abs(buy/100-leg.price)<1e-8,'Unexpected NIFTY price increment.');
  // Price triggers are gross approximations. They cannot cap a gap or guarantee a fill.
  const stop=buy-Math.floor(-LOSS*100/SIZE/5)*5;
  const target=buy+Math.ceil(TARGET*100/SIZE/5)*5;
  check(stop>50,'Premium too small for the linked stop.');
  return {txn_type:'BUY',exchange:'NSE',segment:'DERIVATIVE',product:'INTRADAY',
    order_type:'LIMIT',validity:'DAY',security_id:leg.id,qty:SIZE,limit_price:buy/100,
    sl_trigger_price:stop/100,sl_limit_price:(stop-50)/100,
    tgt_trigger_price:target/100,tgt_limit_price:(target+5)/100,remarks:tag(day)};
}

async function ticket(api,plan,cap,time,approved){
  const {day,decision,expiry}=plan;
  const start=clock(time());
  const inWindow=n=>n.day===day&&[1,3].includes(n.weekday)&&n.minute>=610&&n.minute<612;
  check(inWindow(start),'The 10:10–10:11 IST entry window is closed.');
  const leg=decision.legs[0];
  check(leg.k===decision.strike&&leg.side===(decision.action==='Call'?'ce':'pe')&&leg.sign===1,
    'Selected instrument does not match the decision.');
  await confirmContracts(api.read,expiry,[leg]);
  const chain=await chainAt(api.read,expiry);
  const [quote]=fill([leg],chain,false);
  const side=chain.strikes[leg.k][leg.side];
  check(Number.isFinite(side.top_bid_quantity)&&side.top_bid_quantity>=SIZE,'Insufficient exit depth.');
  await recent(api.read,start,chain,[leg],false);
  const order=approved||makeOrder(day,quote);
  check(quote.price<=order.limit_price&&quote.price>=order.limit_price*.9975,
    'Quote moved beyond the confirmed limit. No order sent.');
  const [funds,books,limits]=await Promise.all([api.available(),api.books(),api.limits(leg.id)]);
  checkBooks(day,leg.id,books);
  check(Number.isFinite(limits?.lower_circuit)&&limits.lower_circuit>=0&&
    Number.isFinite(limits.upper_circuit)&&limits.lower_circuit<=order.sl_limit_price&&
    limits.upper_circuit>=order.tgt_limit_price,'Cannot verify the price bands for all legs.');
  const cost=paise(order.limit_price)*SIZE;
  check(cost<=cap*100&&cost<=2500000,'Premium budget exceeded.');
  check(Math.floor(funds*100)>=cost+25000,'Insufficient option balance including the INR 250 reserve.');
  const now=clock(time());
  check(inWindow(now)&&now.minute===start.minute&&now.ms>=start.ms&&now.ms-start.ms<=8000,
    'Slow or stale order checks. No order sent.');
  return order;
}

// Use actual order and position records. Do not infer a fill from a placement response.
function reconcile(intent,{orders,positions}){
  const order=JSON.parse(intent.order_json),id=order.security_id;
  const rows=orders.filter(o=>o.txn_type==='BUY'&&o.remarks===order.remarks);
  if(rows.length!==1)return 'REVIEW';
  const p=rows[0];
  if(!validId(p.id)||(intent.parent&&p.id!==intent.parent)||p.exchange!=='NSE'||
      p.segment!=='DERIVATIVE'||p.product!=='INTRADAY'||String(p.security_id)!==id||
      p.requested_qty!==SIZE||Number(p.requested_price)!==order.limit_price||
      !Number.isInteger(p.traded_qty))return 'REVIEW';
  const pos=positions.filter(x=>x.segment==='DERIVATIVE'&&String(x.security_id)===id);
  if(pos.length>1||(pos.length&&pos[0].product!=='INTRADAY'))return 'REVIEW';
  const units=pos.length?pos[0].net_qty:0;
  if(p.traded_qty===0&&units===0){
    if(terminal.has(p.status))return 'NO FILL';
    if(pending.has(p.status))return 'PENDING';
  }
  if(p.traded_qty!==SIZE||p.status!=='SUCCESS')return 'REVIEW';
  const child=p.child_order_id||intent.child;
  if(!validChild(child)||(intent.child&&child!==intent.child))return 'REVIEW';
  const exits=orders.filter(o=>o.id===child);
  if(exits.length!==1)return 'REVIEW';
  const exit=exits[0];
  if(exit.txn_type!=='SELL'||String(exit.security_id)!==id||exit.requested_qty!==SIZE||
     exit.segment!=='DERIVATIVE'||exit.product!=='INTRADAY'||exit.exchange!=='NSE'||
     (exit.parent_order_id&&exit.parent_order_id!==p.id)||
     ['sl_limit_price','sl_trigger_price','tgt_limit_price','tgt_trigger_price']
       .some(k=>Number(exit[k])!==order[k]))return 'REVIEW';
  if(units===SIZE&&['PENDING','SL-PENDING','CREATED','INITIATED'].includes(exit.status))
    return 'OPEN · linked exit listed';
  if(units===0&&pos[0]?.sell_qty===SIZE&&exit.status==='SUCCESS')return 'FLAT';
  return 'REVIEW';
}

async function runLive({mode,dir,token,model,cap,confirm,request=fetch,time=Date.now,sleep=wait,print=console.log}){
  check(mode==='live'||mode==='status'||mode==='check','Explicit terminal mode required.');
  const api=broker(token,request);
  const first=clock(time()),day=first.day;
  if(mode==='check'){
    const owner=await api.identity();
    check(owner.enabled,'NSE derivatives are not enabled.');
    const amount=await api.available();
    print('Read-only · NSE F&O enabled · option buying power',rupees(amount));
    print('Order permission, static IP registration and actual execution remain unverified.');
    return 'CHECKED';
  }
  const log=journal(dir);
  const halt=()=>check(!existsSync(join(dir,'HALT')),'Live entry blocked by HALT.');
  let attempted=false;
  try{
    const record=log.get(day);
    if(mode==='status'){
      check(record,'No local attempt today. Check the broker for any independent orders.');
      check((await api.identity()).account===record.account,'Account mismatch.');
      const state=reconcile(record,await api.books());
      log.event(day,time(),state);
      print(day,state,tag(day),record.parent||'Unconfirmed ID');
      if(!['FLAT','NO FILL'].includes(state))print(attention);
      return state;
    }
    check(!record,'An attempt already exists today. Use --status. '+attention);
    check([1,3].includes(first.weekday)&&first.minute>=420&&first.minute<602,
      'Start on Monday or Wednesday after 07:00 and before 10:02 IST.');
    check(Number.isInteger(cap)&&cap>=1&&cap<=25000,'An explicit INR premium budget of 1–25000 is required.');
    halt();
    const owner=await api.identity();
    check(owner.enabled,'NSE derivatives are not enabled.');
    check(await api.available()>250,'Insufficient funds for the fee reserve.');
    async function until(minute){
      for(;;){
        halt();
        const now=clock(time());
        check(now.day===day,'Session date changed.');
        if(now.minute>=minute)return;
        await sleep(Math.min(30000,(minute-now.minute)*60000-now.ms%60000+250));
      }
    }
    print('LIVE · Waiting for the 10:00 IST model decision. No orders without a typed confirmation.');
    await until(600);
    const plan=await step(fresh(day),model,api.read,time);
    const d=plan.decision;
    if(plan.status!=='PLANNED'||!['Call','Put'].includes(d?.action)||d.legs.length!==1){
      print('No eligible single long call or put. No order sent.');
      return 'SKIPPED';
    }
    print('Candidate',d.action,d.strike,plan.expiry,'· Be ready to review at 10:10 IST.');
    await until(610);
    const order=await ticket(api,plan,cap,time);
    const phrase='BUY '+order.security_id+' '+SIZE+' AT '+order.limit_price.toFixed(2);
    print('LIVE INDstocks · Account ending',owner.suffix,'· NSE NIFTY',d.strike,d.legs[0].side.toUpperCase(),plan.expiry);
    print('INTRADAY DAY · BUY',SIZE,'units at limit',rupees(order.limit_price),
      '· Premium up to',rupees(order.limit_price*SIZE),'plus charges.');
    print('Stop trigger / limit',order.sl_trigger_price,order.sl_limit_price,
      '· Target trigger / limit',order.tgt_trigger_price,order.tgt_limit_price);
    print('You can lose the full premium and fees. A DAY order may fill late. Monitor and cancel or close in INDmoney.');
    const shown=time();
    if(await confirm(phrase)!==phrase){print('Declined. No order sent.');return 'DECLINED'}
    check(time()>=shown&&time()-shown<=45000,'Confirmation expired.');
    await sleep(1100); // separate the two groups of market-data requests
    await ticket(api,plan,cap,time,order);
    halt();
    const now=clock(time());
    check(now.day===day&&now.minute>=610&&now.minute<612&&now.ms-shown<=55000,'Order window expired.');
    log.reserve(day,owner.account,order,now.ms);
    attempted=true;
    halt();
    const sending=clock(time());
    check(sending.day===day&&sending.minute===now.minute&&sending.ms>=now.ms&&sending.ms-now.ms<1000,
      'Local write delayed submission.');
    const ack=await api.place(order);
    const item=ack.order_data?.[0];
    check(ack.order_data?.length===1&&validId(item?.order_id),'Unexpected smart order acknowledgement.');
    const child=item.child_order_details?.order_id;
    log.ids(day,item.order_id,validChild(child)?child:null);
    print('Order reference',item.order_id,'· Checking broker records. '+attention);
    let previous='',reported=0;
    for(;;){
      const state=reconcile(log.get(day),await api.books());
      log.event(day,time(),state);
      if(state!==previous||time()-reported>=300000){
        print(day,state);
        previous=state;reported=time();
      }
      if(state==='PENDING'&&time()-now.ms<20000){await sleep(3000);continue}
      if(state==='OPEN · linked exit listed'&&clock(time()).day===day&&clock(time()).minute<END){
        await sleep(20000);
        continue;
      }
      if(state==='PENDING')print('A DAY order can still fill. Review cancellation in INDmoney now.');
      if(state.startsWith('OPEN'))print('Time exit. Manage the open position and linked orders in INDmoney now.');
      if(!['NO FILL','FLAT'].includes(state))print(attention);
      return state;
    }
  }catch(e){
    if(attempted){
      try{log.event(day,time(),'REVIEW')}catch{}
      throw new Guard('Submission or position uncertain. '+attention);
    }
    throw e;
  }finally{log.close()}
}

if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  process.umask(0o077);
  const input=createInterface({input:process.stdin,terminal:false});
  const lines=input[Symbol.asyncIterator]();
  try{
    check(process.argv.length===3&&!process.stdin.isTTY&&['--live','--status','--check'].includes(process.argv[2]),'Use the masked launcher.');
    const {token,cap}=JSON.parse((await lines.next()).value);
    const report=JSON.parse(readFileSync(new URL('../fno/report.json',import.meta.url)));
    check(report.protocol.size===SIZE&&report.options.ml_pick==='ML profit','Model mismatch.');
    const result=await runLive({mode:process.argv[2].slice(2),token,cap,dir:resolve('out/fno/live'),
      model:report.options.model,confirm:async phrase=>{
        console.log('CONFIRM '+phrase);
        return (await lines.next()).value;
      }});
    if(['PENDING','REVIEW'].includes(result)||result.startsWith('OPEN'))process.exitCode=2;
  }catch(e){
    console.error(e instanceof Guard?e.message:'Stopped. Check access, contracts, data, storage and broker orders.');
    process.exitCode=1;
  }finally{input.close();process.stdin.pause()}
}
export {runLive,reconcile};
