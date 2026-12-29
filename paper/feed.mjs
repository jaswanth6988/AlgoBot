// Fixed read-only requests. Never include the token in a URL, event, error, log or saved state.
import {clock,daysTo,ensure,SIZE,advance,closeDay,note} from './core.mjs';
const allowed=new Set(['instruments/expiries','instruments/search','historical/1minute','option-chain']);
const INDEX='NIDX_40000001';
function market(token,request=fetch){
  ensure(typeof token==='string'&&/^[!-~]{4,8192}$/.test(token),'Check the INDstocks token');
  return async function read(path,params){
    ensure(allowed.has(path),'Unsupported market request');
    const url='https://api.indstocks.com/market/'+path+'?'+new URLSearchParams(params);
    let res;
    try{
      res=await request(url,{method:'GET',headers:{Authorization:token,Accept:'application/json'},
        redirect:'error',signal:AbortSignal.timeout(8000),cache:'no-store'});
    }catch{throw Error('Broker connection failed or timed out')}
    if(!res.ok){
      if(res.status===401||res.status===403)throw Error('Broker rejected access. Check the daily token and data permissions.');
      throw Error('Market data HTTP '+Number(res.status));
    }
    let body;
    try{body=await res.json()}catch{throw Error('Broker response is not valid JSON')}
    ensure((path==='historical/1minute'?body?.success===true:body?.status==='success')&&body.data,
      'Broker data missing');
    return body.data;
  };
}
async function nextExpiry(read,day){
  const list=await read('instruments/expiries',{underlying:'NIFTY',segment:'DERIVATIVE'});
  ensure(Array.isArray(list),'Expiry list unavailable');
  const expiry=list.filter(ex=>/^\d{4}-\d\d-\d\d$/.test(ex)&&daysTo(day,ex)>0&&daysTo(day,ex)<=7).sort()[0];
  ensure(expiry,'No weekly expiry in the next seven days');return expiry;
}
async function chainAt(read,expiry){
  const data=await read('option-chain',{exchange:'NSE',segment:'INDEX','underlying-scrip':'40000001',expiry,strike_count:30});
  ensure(data.expiry===expiry&&data.strikes&&Number.isFinite(data.underlying_ltp)&&data.underlying_ltp>0,
    'Unexpected NIFTY option chain');
  const spot=data.underlying_ltp,atm=Math.floor(spot/50+.5)*50;
  const strikes={};
  for(const [k,v] of Object.entries(data.strikes)){
    if(Number.isFinite(+k))strikes[+k]=v;
  }
  const at=strikes[atm];
  ensure([at?.ce?.last_price,at?.pe?.last_price].every(v=>Number.isFinite(v)&&v>0),'Both ATM premiums are required');
  const ce=at.ce,pe=at.pe;
  return {spot,atm,expiry,strikes,ce:ce.last_price,pe:pe.last_price,
    iv:[ce.iv,pe.iv].map(v=>Number.isFinite(v)?v:null),oi:[ce.oi,pe.oi].map(v=>Number.isFinite(v)?v:null)};
}
async function confirmContracts(read,expiry,legs){
  const info=await read('instruments/search',{underlying:'NIFTY',segment:'DERIVATIVE',
    instrument_type:'OPTIDX',expiry,strike_from:Math.min(...legs.map(l=>l.k)),
    strike_to:Math.max(...legs.map(l=>l.k)),page_size:100});
  ensure(Array.isArray(info.instruments),'Missing option instrument details');
  for(const l of legs){
    const match=info.instruments.filter(r=>String(r.security_id)===l.id&&
      Number(r.strike_price)===l.k&&r.expiry===expiry&&r.option_type===l.side.toUpperCase());
    ensure(match.length===1&&Number(match[0].lot_size)===SIZE,'Contract identity or lot size failed verification');
  }
}
function optionID(row){
  const id=String(row?.security_id);
  ensure(/^\d+$/.test(id),'No contract ID');
  return 'NFO_'+id;
}
async function recent(read,now,chain,legs,featureTime){
  const dt=Date.parse(now.day+'T00:00:00+05:30');
  const atm=chain.strikes[chain.atm];
  const codes=featureTime?[INDEX,optionID(atm.ce),optionID(atm.pe)]:legs.map(l=>'NFO_'+l.id);
  ensure(codes.length>0&&codes.length<=5,'Unexpected set of instruments');
  const end=Math.floor(now.ms/60000)*60000;
  const candles=await read('historical/1minute',{'scrip-codes':codes.join(','),
    start_time:featureTime?dt+555*60000:end-300000,end_time:end});
  const array=code=>candles[code]?.candles;
  for(const code of codes){
    const rows=array(code);
    ensure(Array.isArray(rows)&&rows.some(c=>Number.isInteger(c.ts)&&c.ts%60===0&&
        c.ts*1000>=end-180000&&c.ts*1000<end&&Number.isFinite(c.c)&&c.c>0&&
        (code===INDEX||(Number.isFinite(c.v)&&c.v>0))),'Missing fresh completed bars. No simulated fill.');
  }
  if(!featureTime)return;
  function before(code,t,required=true){
    const rows=array(code).filter(c=>c.ts===dt/1000+(t-1)*60);
    const v=rows.length===1?rows[0].c:null;
    if(Number.isFinite(v)&&v>0)return v;
    ensure(!required,'Missing exact morning reference bars');
    return null;
  }
  // Optional five-minute samples must never substitute a later bar or block the base model.
  const open=before(INDEX,560);
  const last=now.minute===600?chain.spot:before(INDEX,600,false);
  const path=Array.from({length:8},(_,i)=>before(INDEX,560+i*5,false)).concat(last);
  const moves=path.includes(null)?null:path.map(v=>Math.round((v/open-1)*1e6)/100);
  return {moves,open:{spot:open,strikes:{[chain.atm]:{
    ce:{last_price:before(codes[1],560)},pe:{last_price:before(codes[2],560)}}}},mid:before(INDEX,580)};
}
async function step(prev,model,read,time=Date.now){
  const n=clock(time()),t=n.minute;
  const s=structuredClone(prev);
  ensure(s.day===n.day,'Start a new session');
  if(['CLOSED','SKIPPED','UNRESOLVED','STOPPED'].includes(s.status))return s;
  if([0,6].includes(n.weekday)||t>=915){
    closeDay(s,t);return s;
  }
  if(t<420)throw Error('Use a new broker token after 07:00 IST');
  if([1,3].includes(n.weekday)&&t>=612&&!s.holding){
    s.status='SKIPPED';note(s,t,'Skipped','Too late for new plans or entries');return s;
  }
  if(!s.expiry){
    s.expiry=await nextExpiry(read,n.day);
    note(s,t,'Feed verified','Nearest non-expiring NIFTY series · '+s.expiry);
  }
  if(t<555){s.status='ARMED';s.at=n.ms;return s}
  const chain=await chainAt(read,s.expiry);
  const isSignal=[1,3].includes(n.weekday)&&!s.decision&&t>=600&&t<602;
  if(isSignal)chain.reference=await recent(read,n,chain,[],true);
  if(s.decision&&t>=610){
    const legs=s.decision.legs;
    if(!s.holding)await confirmContracts(read,s.expiry,legs);
    await recent(read,n,chain,legs,false);
  }
  const now=clock(time());
  chain.delay=now.ms-n.ms;
  ensure(now.day===n.day&&chain.delay<=12000&&now.minute===t,
    'Slow response or changed minute. Waiting for a new snapshot.');
  return advance(s,chain,now,model);
}
export {market,nextExpiry,confirmContracts,recent,chainAt,step};
