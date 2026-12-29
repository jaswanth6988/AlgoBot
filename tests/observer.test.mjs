import test from 'node:test';
import assert from 'node:assert/strict';
import {mkdtempSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {observerScore,observePaper,forwardScores} from '../paper/observer.mjs';
import {database,loadObserver} from '../paper/runner.mjs';
import {fresh} from '../paper/core.mjs';
import {makeServer,storeRecord} from '../paper/server.mjs';
import reviewPacket from '../paper/review.js';

const model=loadObserver();

test('boosted scores require the expected feature vector, single action and new dates',()=>{
  const x=Array(14).fill(0);
  assert.equal(observePaper(model,'2026-09-30','Call',x),null);
  assert.equal(observePaper(model,'2026-10-01','Condor',x),null);
  for(const side of ['Call','Put']){
    const p=observerScore(model,side,x);
    assert(p>0&&p<1);
    assert.deepEqual(observePaper(model,'2026-10-01',side,x),{p,version:model.version});
    assert.equal(observerScore(model,side,x.slice(1)),null);
    assert.equal(observerScore(model,side,[NaN,...x.slice(1)]),null);
  }
});

test('private paper trial pairs the first 100 observed outcomes and excludes other records',async t=>{
  const dir=mkdtempSync(join(tmpdir(),'algobot-test-')),DB=database(dir);
  t.after(()=>{DB.close();rmSync(dir,{recursive:true,force:true})});
  const save=async (n,action='Put',status='CLOSED',version=model.version)=>{
    const day=new Date(Date.UTC(2026,9,1+n)).toISOString().slice(0,10);
    const s={...fresh(day),status,decision:{action,scores:{[action]:{p:.3}},observation:{p:.6,version}},
      closed:{net:10}};
    assert(await storeRecord(DB,s,0,1));
    return s;
  };
  await save(-1);
  await save(0,'Straddle');
  await save(1,'Call','UNRESOLVED');
  await save(2,'Call','CLOSED','old-model');
  const first=await save(3);
  assert.equal(reviewPacket('current',[first],{}).decisions[0].chain_boost_score,.6);
  for(let n=4;n<=104;n++)await save(n,'Call');
  const scores=await forwardScores(DB,model);
  assert.equal(scores.n,100);
  assert.equal(scores.start,first.day);
  assert.equal(scores.missing,1);
  assert.equal(scores.trialCorrect,100);
  assert.equal(scores.originalCorrect,0);
  assert(Math.abs(scores.trialBrier-.16)<1e-8);
  const site=makeServer({options:{model:{}},observer:model},{});
  const path='https://desk.invalid/trial';
  assert.equal((await site.fetch(new Request(path),{DB})).status,401);
  const headers={'oai-authenticated-user-id':'local'};
  assert.deepEqual(await (await site.fetch(new Request(path,{headers}),{DB})).json(),scores);
  const research=await (await site.fetch(new Request('https://desk.invalid/research',{headers}),{DB})).json();
  assert(!research.observer);
});
