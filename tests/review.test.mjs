import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import reviewPacket from '../paper/review.js';
import {replayPatterns} from '../paper/patterns.mjs';

const read=name=>JSON.parse(readFileSync(new URL('../fno/'+name+'.json',import.meta.url)));
const archive=replayPatterns(read('patterns'));
const rows=read('report').options.capped.journal.concat(read('latest').extra);

test('full options review agrees with the ledger and preserves skips and costs',()=>{
  const copy=structuredClone(rows),stats=read('latest').stats;
  const {summary:s,decisions}=reviewPacket('options',rows,archive);
  for(const key of ['net','fees','drawdown','closed','wins'])assert.equal(s[key],stats[key]);
  assert.equal(s.net_2x,stats.stress);
  assert.equal(s.dates,rows.length);
  assert.equal(s.scored_closed,s.closed);
  assert.equal(s.scored_win_rate,Number((stats.wins/stats.closed).toFixed(5)));
  assert.ok(s.brier>0&&s.brier<1);
  assert(s.without_top_three<0);
  assert.equal(decisions.filter(d=>d.status==='SKIP').length,30);
  assert(decisions.some(d=>d.path_bp?.length===9&&d.patterns.length));
  assert.deepEqual(rows,copy);
});

test('review allows only selected numeric fields and exact known labels from sessions',()=>{
  const secret='DO_NOT_INCLUDE';
  const session={day:'2026-09-30',token:secret,events:[{detail:secret}],account:secret,status:'CLOSED',
    decision:{action:'Put',scores:{Put:{p:.4,ev:6,private:secret}},
      pattern:{tags:['Double top',secret,'__proto__'],moves:[0,1,2,3,4,5,6,7,8],mean:secret}},
    closed:{net:-22.5,fees:2,entry:[{id:secret}],reason:secret,exitTime:secret}};
  const open={...session,day:'2026-09-29',status:'UNRESOLVED',decision:{action:secret}};
  const p=reviewPacket('current',[session,open],archive);
  assert(!JSON.stringify(p).includes(secret));
  assert.deepEqual(p.decisions[1].patterns,['Double top']);
  assert.equal(p.decisions[0].choice,null);
  assert.equal(p.decisions[0].net,null);
  assert.equal(p.summary.net,-22.5);
  assert.equal(p.summary.net_2x,null);
  assert.equal(p.summary.unresolved,1);
  assert.equal(p.summary.brier,.16);
  assert.equal(p.summary.drawdown,22.5);
  assert.equal(reviewPacket('current',[open],archive).summary.net,null);
  assert.throws(()=>reviewPacket('live',[session],archive));
  assert.throws(()=>reviewPacket('current',[{...session,day:secret}],archive));
});
