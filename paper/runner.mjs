// Local alternative to the hosted tab. No web listener or access to the hosted journal.
import {readFileSync,writeFileSync,mkdirSync,renameSync} from 'node:fs';
import {DatabaseSync} from 'node:sqlite';
import {resolve,join} from 'node:path';
import {fileURLToPath} from 'node:url';
import {setTimeout as wait} from 'node:timers/promises';
import {makeServer,stateFor,describeState} from './server.mjs';
import {clock,hh} from './core.mjs';

const local='https://local.invalid';
export function loadObserver() {
  try {
    return JSON.parse(readFileSync(new URL('../fno/observer.json',import.meta.url)));
  } catch {
    console.warn('Optional paper forecast unavailable. Original decisions still active.');
    return null;
  }
}
export function database(dir) {
  mkdirSync(dir,{recursive:true,mode:0o700});
  const db=new DatabaseSync(join(dir,'sessions.sqlite'));
  db.exec('PRAGMA busy_timeout=4000;');
  db.exec(readFileSync(new URL('./schema.sql',import.meta.url),'utf8'));
  return {close:()=>db.close(),prepare(sql){
    const q=db.prepare(sql);
    return {bind(...args){return {first:async()=>q.get(...args),all:async()=>({results:q.all(...args)}),run:async()=>({meta:q.run(...args)})}},
      all:async()=>({results:q.all()})};
  }};
}
export async function run({dir,token,bundle,time=Date.now,sleep=wait,request=fetch,print=console.log}){
  const DB=database(dir);
  const site=makeServer(bundle,{},request,time);
  const start=clock(time()).day;
  const file=join(dir,start+'.json');
  function snapshot(state) {
    const tmp=file+'.'+process.pid+'.part';
    writeFileSync(tmp,JSON.stringify(state,null,2)+'\n',{mode:0o600});
    renameSync(tmp,file);
  }
  let previous='';
  try{
    const initial=clock(time());
    if(initial.minute<420||initial.minute>=915||initial.weekday===0||initial.weekday===6){
      const old=await stateFor(DB,start);
      if(old.version)snapshot(describeState(old.state,initial));
      print('Outside the weekday 07:00 to 15:15 IST monitoring window.');
      return;
    }
    for(;;){
      const n=clock(time());
      if(n.day!==start||n.minute>=915) {
        const final=describeState((await stateFor(DB,start)).state,n);
        snapshot(final);print(start,final.status);return final;
      }
      // In-process Request exercises exactly the same tick and concurrency checks as the Worker.
      const req=new Request(local+'/tick',{method:'POST',headers:{origin:local,
        'x-paper-desk':'1','content-type':'application/json','oai-authenticated-user-id':'local'},
        body:JSON.stringify({token})});
      const response=await site.fetch(req,{DB});
      const {state:s,error}=await response.json();
      if(error){
        print(hh(n.minute),error);
        if(/rejected access|Check the INDstocks/.test(error))throw Error('Authorization');
      }else{
        snapshot(s);
        const msg=[hh(n.minute),s.status,s.latest?.spot??'',s.decision?.action??'',
          s.closed?.net??s.holding?.mark?.net??'',s.events.at(-1)?.detail??'',
          s.decision?.pattern?'Pattern: '+s.decision.pattern.tags.join(', '):'',
          s.decision?.comparison?'Comparison only: '+(s.decision.comparison.action||'Skip'):''].join(' ');
        if(msg!==previous)print(msg);
        previous=msg;
        if(['SKIPPED','CLOSED','UNRESOLVED','STOPPED'].includes(s.status))return s;
      }
      await sleep(n.minute<554?60000:20000);
    }
  }finally{DB.close()}
}

if(process.argv[1]&&resolve(process.argv[1])===fileURLToPath(import.meta.url)){
  try{
    if(process.stdin.isTTY)throw Error('Launch with the masked prompt');
    process.umask(0o077);
    const dir=resolve('out/fno/paper');
    const bundle=JSON.parse(readFileSync(new URL('../fno/report.json',import.meta.url)));
    bundle.observer=loadObserver();
    bundle.extended=JSON.parse(readFileSync(new URL('../fno/extended.json',import.meta.url)));
    bundle.patterns=JSON.parse(readFileSync(new URL('../fno/patterns.json',import.meta.url)));
    if(bundle.options.ml_pick!=='ML profit'||bundle.protocol.size!==65)throw Error('Incompatible model');
    const token=readFileSync(0,'utf8').trim();
    if(!token)throw Error('Missing credential');
    console.log('Paper only. Keep this computer online and awake. Journal in',dir);
    await run({dir,token,bundle});
  }catch{
    console.error('Runner stopped. Check the daily token, Node.js version, model and local storage.');
    process.exitCode=1;
  }
}
