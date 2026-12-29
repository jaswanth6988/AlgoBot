// Pure NIFTY decision and paper fill logic. The broker adapter only supplies quotes.
import {scanMorning} from './patterns.mjs';
const SIZE=65, TARGET=1500, LOSS=-1250, END=905;
const baskets={Call:[['ce',0,1]],Put:[['pe',0,1]],
  'Bull put':[['pe',-100,-1],['pe',-200,1]],
  'Bear call':[['ce',100,-1],['ce',200,1]],
  Straddle:[['ce',0,1],['pe',0,1]],
  Condor:[['ce',100,-1],['ce',200,1],['pe',-100,-1],['pe',-200,1]]};
const rnd=n=>Math.round(n*100)/100;
const hh=t=>String(Math.floor(t/60)).padStart(2,'0')+':'+String(t%60).padStart(2,'0');
function clock(ms=Date.now()){
  const when=new Date(ms+19800000);
  return {day:when.toISOString().slice(0,10),minute:when.getUTCHours()*60+when.getUTCMinutes(),
    weekday:when.getUTCDay(),ms};
}
function daysTo(d,expiry){
  return (Date.parse(expiry+'T00:00:00Z')-Date.parse(d+'T00:00:00Z'))/86400000;
}
function ensure(b,msg){if(!b)throw new Error(msg)}
function fresh(day){
  return {day,status:'WAITING',expiry:null,samples:[],events:[],at:null,decision:null,
    holding:null,pending:null,closed:null,latest:null,reference:null,steps:0};
}
function note(s,time,event,detail){
  s.events.push({minute:time,event,detail});
  if(s.events.length>120)s.events.shift();
}
function predict(model,x){
  const scores={};
  for(const [action,m] of Object.entries(model.models)){
    ensure(m.center.length===x.length&&x.every(Number.isFinite),'Incomplete model inputs');
    const norm=[1,...x.map((v,i)=>Math.max(-3,Math.min(3,(v-m.center[i])/m.scale[i])))];
    const dot=w=>w.reduce((z,b,i)=>z+b*norm[i],0);
    const p=1/(1+Math.exp(-Math.max(-25,Math.min(25,dot(m.win)))));
    scores[action]={p,ev:dot(m.profit)};
  }
  return scores;
}
function choose(scores){
  const ranked=Object.entries(scores).filter(([,s])=>s.ev>0).sort((a,b)=>b[1].ev-a[1].ev);
  return ranked[0]?.[0]||null;
}
function features(day,expiry,open,mid,chain){
  const spot=chain.spot,k=50*Math.floor(spot/50+.5),dte=daysTo(day,expiry);
  const quote=(chain,side,px)=>chain.strikes[px]?.[side]?.last_price;
  const [c,p,c0,p0,up,down,cu,pd]=[quote(chain,'ce',k),quote(chain,'pe',k),
    quote(open,'ce',k),quote(open,'pe',k),quote(chain,'ce',k+100),quote(chain,'pe',k-100),
    quote(chain,'ce',k+200),quote(chain,'pe',k-200)];
  ensure([open.spot,mid,spot,c,p,c0,p0,up,down,cu,pd].every(v=>Number.isFinite(v)&&v>0)&&
    dte>=1&&dte<=7,'Missing weekly expiry or feature quote');
  const a=mid/open.spot-1,b=spot/mid-1,move=spot/open.spot-1,total=c+p;
  return {strike:k,x:[Number(new Date(day).getUTCDay()===1),dte,(spot-k)/50,a,b,move,
    Math.abs(move),total/spot,(down-up)/total,(cu+pd)/total,(c-p+k-spot)/spot,
    total/(c0+p0)-1,b-a,move/dte]};
}
function settle(legs,closing,qty=SIZE,slip=.5){
  let gross=0,fees=0,slippage=0;
  legs.forEach((leg,i)=>{
    const a=leg.price,b=closing[i].price;
    const buy=leg.sign>0?a:b,sell=leg.sign>0?b:a;
    const debit=(buy+slip)*qty,credit=Math.max(.05,sell-slip)*qty;
    gross+=(sell-buy)*qty;
    slippage+=(sell-buy)*qty-(credit-debit);
    fees+=1.18*(40+(debit+credit)*.000356301)+credit*.0015+debit*.00003;
  });
  return {gross:rnd(gross),fees:rnd(fees),slippage:rnd(slippage),net:rnd(gross-fees-slippage)};
}
function fill(legs,chain,exit){
  return legs.map(l=>{
    const q=chain.strikes[l.k]?.[l.side];
    ensure(q&&String(q.security_id)===l.id,'Contract changed or missing');
    const buy=exit?l.sign<0:l.sign>0;
    const price=buy?q.top_ask_price:q.top_bid_price;
    const amount=buy?q.top_ask_quantity:q.top_bid_quantity;
    ensure(Number.isFinite(price)&&price>0&&Number.isFinite(amount)&&amount>=SIZE&&
      Number.isFinite(q.top_bid_price)&&Number.isFinite(q.top_ask_price)&&
      q.top_bid_price>0&&q.top_ask_price>=q.top_bid_price,'Insufficient displayed liquidity');
    if(!exit){
      ensure((q.top_ask_price-q.top_bid_price)/q.top_ask_price<=.025,'Entry spread exceeds 2.5%');
    }
    return {...l,price};
  });
}
function makeLegs(s,chain){
  return baskets[s.decision.action].map(([side,offset,sign])=>{
    const k=s.decision.strike+offset;
    const id=String(chain.strikes[k]?.[side]?.security_id);
    ensure(/^\d+$/.test(id),'Missing contract identity');
    return {side,k,sign,id};
  });
}
function closeDay(s,t){
  if(s.holding){
    if(s.status!=='UNRESOLVED')note(s,t,'Unresolved','No executable closing quote before cutoff');
    s.status='UNRESOLVED';
  }else if(!['CLOSED','SKIPPED','STOPPED'].includes(s.status)){
    s.status='SKIPPED';note(s,t,'Skipped','Session finished without entry');
  }
}
function advance(prior,packet,now,model){
  const s=structuredClone(prior),t=now.minute;
  ensure(now.day===s.day&&(!s.at||now.ms>=s.at),'Session clock mismatch');
  if(['CLOSED','SKIPPED','STOPPED','UNRESOLVED'].includes(s.status))return s;
  if(t>=915){closeDay(s,t);return s}
  if(t<555||[0,6].includes(now.weekday))return s;
  ensure(packet&&Number.isFinite(packet.spot)&&packet.spot>0&&packet.expiry&&(!s.expiry||s.expiry===packet.expiry),
         'Invalid or changed option expiry');
  s.expiry=packet.expiry;s.at=now.ms;s.steps++;
  s.latest={minute:t,spot:packet.spot,atm:packet.atm,ce:packet.ce,pe:packet.pe,
    iv:packet.iv,oi:packet.oi,delay:packet.delay};
  if(s.samples.at(-1)?.t!==t)s.samples.push({t,v:packet.spot});
  else s.samples.at(-1).v=packet.spot;
  if(![1,3].includes(now.weekday)){
    if(s.status!=='OBSERVATION ONLY')note(s,t,'No entry','Tuesday, Thursday and Friday are excluded');
    s.status='OBSERVATION ONLY';
    return s;
  }
  if(!s.holding&&t>=612){
    s.status='SKIPPED';note(s,t,'Skipped','Entry window elapsed. No backfill.');return s;
  }
  if(!s.decision){
    s.status='OBSERVING';
    if(t<600)return s;
    if(t>=602){
      s.status='SKIPPED';note(s,t,'Skipped','Missed 10:00 decision window');return s;
    }
    ensure(packet.reference,'Earlier bars unavailable');
    const f=features(s.day,s.expiry,packet.reference.open,packet.reference.mid,packet);
    const scores=predict(model,f.x),action=choose(scores);
    s.decision={strike:f.strike,scores,action,t,move:f.x[5]};
    if(model.patterns){
      s.decision.pattern=scanMorning(s.day,packet.reference.moves,action,model.patterns);
    }
    if(model.comparison){
      const extra=predict(model.comparison,f.x);
      s.decision.comparison={action:choose(extra),scores:extra};
    }
    if(!action){s.status='SKIPPED';note(s,t,'No trade','All estimated profits are non-positive');return s}
    s.decision.legs=makeLegs(s,packet);
    s.status='PLANNED';
    // The paper server can record a second forecast only after the decision and legs are fixed.
    if(model.observe){
      try{
        const observation=model.observe(s.day,action,[...f.x]);
        if(observation)s.decision.observation=observation;
      }catch{} // An unavailable comparison must never prevent a paper session.
    }
    note(s,t,'Plan',action+' · ATM '+f.strike+' · next entry check 10:10');
    return s;
  }
  if(!s.holding){
    if(t<610)return s;
    const legs=fill(s.decision.legs,packet,false);
    if(legs.filter(l=>l.sign>0).reduce((sum,l)=>sum+(l.price+.5)*SIZE,0)>25000){
      s.status='SKIPPED';note(s,t,'Skipped','Purchased premium exceeds ₹25,000');return s;
    }
    s.holding={legs,t,mark:null,lastCheck:610};
    s.status='OPEN';
    note(s,t,'Paper entry',legs.map(l=>(l.sign>0?'Buy ':'Sell ')+l.k+' '+l.side.toUpperCase()+' @ '+l.price).join(' · '));
    return s;
  }
  const h=s.holding,exit=fill(h.legs,packet,true);
  const mark=settle(h.legs,exit);
  h.mark=mark;
  if((s.pending&&t>=s.pending.due)||t>=END){
    const reason=s.pending?.reason||'Time';
    s.closed={...mark,stress:settle(h.legs,exit,SIZE,1).net,reason,entry:h.legs,entryTime:h.t,exit,exitTime:t};
    note(s,t,'Paper exit',reason+' · net ₹'+mark.net.toFixed(2));
    s.holding=null;s.pending=null;s.status='CLOSED';return s;
  }
  const checkpoint=t-t%5;
  if(!s.pending&&checkpoint>h.lastCheck){
    h.lastCheck=checkpoint;
    if(mark.net>=TARGET||mark.net<=LOSS){
      s.pending={reason:mark.net>=TARGET?'Target':'Stop',due:checkpoint+5};
      s.status='EXIT PLANNED';
      note(s,t,s.pending.reason,'Exit check at '+hh(checkpoint+5)+' · net mark ₹'+mark.net.toFixed(2));
    }
  }
  return s;
}
export {SIZE,TARGET,LOSS,END,baskets,clock,daysTo,fresh,advance,closeDay,settle,predict,choose,
        features,makeLegs,fill,ensure,note,hh};
