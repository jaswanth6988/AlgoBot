import {fresh,note,clock,closeDay,ensure} from './core.mjs';
import {replayPatterns} from './patterns.mjs';
import {observePaper,forwardScores} from './observer.mjs';
import {market,step} from './feed.mjs';

const heads={'Cache-Control':'no-store, max-age=0','X-Content-Type-Options':'nosniff',
 'Referrer-Policy':'no-referrer','Permissions-Policy':'camera=(), microphone=(), geolocation=()',
 'Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"};
function result(body,code=200,type='application/json'){
  return new Response(type==='application/json'?JSON.stringify(body):body,
     {status:code,headers:{...heads,'Content-Type':type+'; charset=utf-8'}});
}
async function stateFor(db,day){
  const row=await db.prepare('SELECT record,version FROM sessions WHERE day=?').bind(day).first();
  return row?{state:JSON.parse(row.record),version:row.version}:{state:fresh(day),version:0};
}
async function storeRecord(db,state,version,ms){
  // Keep a compact, readable summary before the larger observation history.
  const summary={day:state.day,status:state.status,steps:state.steps,
    lastEvent:state.events.at(-1)??null,lastCheck:state.at,action:state.decision?.action??null,
    closed:state.closed};
  const value=JSON.stringify({...summary,...state,...summary});
  const update=version
   ?db.prepare('UPDATE sessions SET record=?,version=version+1,saved=? WHERE day=? AND version=?')
       .bind(value,ms,state.day,version)
   :db.prepare('INSERT OR IGNORE INTO sessions (record,version,saved,day) VALUES (?,1,?,?)')
       .bind(value,ms,state.day);
  const change=await update.run();
  return change.meta.changes===1;
}
function describeState(s,now){
  const copy=structuredClone(s);
  if(s.day<now.day||now.minute>=915)closeDay(copy,915);
  return copy;
}
function makeServer(bundle,resources,request=fetch,time=Date.now){
  const archive=bundle.patterns;
  // Keep later simulation results out of the object supplied to the forward engine.
  const patterns=archive&&{cutoff:archive.cutoff,training:archive.training};
  const signalModel={...bundle.options.model,comparison:bundle.extended?.earlier_model,patterns};
  const {observer,...publicReport}=bundle;
  if(observer)signalModel.observe=(day,side,x)=>observePaper(observer,day,side,x);
  let research;
  return {async fetch(req,env){
    try{
      const u=new URL(req.url),path=u.pathname;
      if(!req.headers.get('oai-authenticated-user-id'))return result({error:'Sign in to the private desk.'},401);
      if(req.method==='GET'){
        if(path==='/')return result(resources.page,200,'text/html');
        if(path==='/desk.css')return result(resources.css,200,'text/css');
        if(path==='/desk.js')return result(resources.client,200,'text/javascript');
        if(path==='/research'){
          research??=bundle.patterns?{...publicReport,patterns:replayPatterns(bundle.patterns)}:publicReport;
          return result(research);
        }
        if(path==='/trial'&&observer)return result(await forwardScores(env.DB,observer));
        if(path==='/sessions'){
          const n=clock(time());
          const history=await env.DB.prepare('SELECT record FROM sessions ORDER BY day DESC LIMIT 30').all();
          const records=history.results.map(r=>describeState(JSON.parse(r.record),n));
          return result({now:n,records});
        }
        return result({error:'Unknown path'},404);
      }
      if(req.method!=='POST'||!['/tick','/stop'].includes(path))return result({error:'Unsupported operation'},405);
      if(req.headers.get('origin')!==u.origin||req.headers.get('x-paper-desk')!=='1'||
          req.headers.get('content-type')!=='application/json')return result({error:'Open the private desk directly'},403);
      if(Number(req.headers.get('content-length')||0)>10000)return result({error:'Request too large'},413);
      const n=clock(time()),{state,version}=await stateFor(env.DB,n.day);
      if(path==='/stop'){
        if(!['CLOSED','STOPPED','SKIPPED','UNRESOLVED'].includes(state.status)){
          state.status=state.holding?'UNRESOLVED':'STOPPED';
          note(state,n.minute,'Stopped',state.holding?'Open paper basket left unresolved':'No further entries today');
          if(!await storeRecord(env.DB,state,version,n.ms))return result({error:'Session changed. Refresh before stopping.'},409);
        }
        return result({state});
      }
      if(state.at&&n.ms-state.at<10000)return result({state});
      if(['CLOSED','STOPPED','SKIPPED','UNRESOLVED'].includes(state.status))return result({state});
      let next;
      try{
        const read=market((await req.json()).token,request);
        next=await step(state,signalModel,read,time);
      }catch(e){
        const safe=publicMessage(e);
        return result({error:safe,state},422);
      }
      if(!await storeRecord(env.DB,next,version,time())){
        return result({state:(await stateFor(env.DB,n.day)).state});
      }
      return result({state:next});
    }catch{
      return result({error:'Session unavailable. Check storage and connection before continuing.'},503);
    }
  }};
}
function publicMessage(e){
  // Expose only short messages generated here, never upstream body, credentials or URLs.
  const s=String(e.message||'');
  return /^(Check the INDstocks|Broker |Market data HTTP|Missing |No weekly|Use a new|Insufficient |Entry spread|Expiry list|Both ATM|Slow response|Contract identity|Unexpected NIFTY|Contract changed)/.test(s)
    &&s.length<95?s:'Market check failed. No fill recorded.';
}
export {makeServer,storeRecord,stateFor,describeState};
