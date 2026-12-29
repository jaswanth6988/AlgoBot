'use strict';
// Shared by the research page and local tests. Rebuild each row from an allowlist.
// Never serialize arbitrary session objects, broker IDs, raw events or credentials.
function reviewPacket(source, rows, archive) {
  const recorded=source==='current';
  if(!recorded&&source!=='options')throw Error('Choose a paper or historical options journal.');
  const actions=['Call','Put','Bull put','Bear call','Straddle','Condor'];
  const statuses=['CLOSED','SKIP','SKIPPED','OBSERVATION ONLY','UNRESOLVED','STOPPED','EXIT PLANNED',
                  'OPEN','PLANNED','OBSERVING','WAITING','ARMED'];
  const reasons=['Target','Stop','Time','Premium cap','Filter','No trade','No entry'];
  const round=(v,d=2)=>Number.isFinite(v)?Number(v.toFixed(d)):null;
  const oneOf=(v,choices)=>choices.includes(v)?v:null;
  const minute=v=>Number.isInteger(v)&&v>=0&&v<1440?v:null;
  const decisions=rows.map(s=>{
    if(typeof s.day!=='string'||!/^\d{4}-\d\d-\d\d$/.test(s.day))throw Error('Invalid journal date.');
    const decision=recorded?s.decision:s;
    const scan=recorded?decision?.pattern:archive.days[s.day]?.scan;
    const choice=oneOf(decision?.action,actions);
    const score=recorded?decision?.scores?.[choice]:s;
    const status=oneOf(s.status,statuses);
    const closed=status==='CLOSED'?(recorded?s.closed:s):null;
    const moves=scan?.moves;
    const path=Array.isArray(moves)&&moves.length===9&&moves[0]===0&&Array.from(moves).every(Number.isFinite);
    return {day:s.day,status,choice,estimated_net:round(score?.ev),win_score:round(score?.p,5),
      ...(recorded&&closed&&decision?.observation?.version==='chain-boost-v1'?
        {chain_boost_score:round(decision.observation.p,6)}:{}),
      path_bp:path?moves.map(v=>round(v)):null,
      patterns:Array.isArray(scan?.tags)?scan.tags.filter(t=>typeof t==='string'&&Object.hasOwn(archive.rules,t)):[],
      match_mean_2x:round(scan?.mean),match_count:round(scan?.support,0),
      reason:oneOf(recorded?closed?.reason:s.reason,reasons),
      exit_minute_ist:minute(recorded?closed?.exitTime:closed?.exit_minute),
      gross:round(closed?.gross),fees:round(closed?.fees),slippage:round(closed?.slippage),
      net:round(closed?.net),net_2x:round(closed?.stress)};
  }).sort((a,b)=>a.day.localeCompare(b.day));
  const closed=decisions.filter(d=>d.net!=null);
  const scored=closed.filter(d=>d.win_score!=null&&d.win_score>=0&&d.win_score<=1);
  const sum=(list,fn)=>list.reduce((s,d)=>s+fn(d),0);
  const total=k=>closed.length&&closed.every(d=>d[k]!=null)?round(sum(closed,d=>d[k])):null;
  const mean=fn=>scored.length?round(sum(scored,fn)/scored.length,5):null;
  let balance=0,peak=0,drawdown=0;
  for(const d of closed){
    balance+=d.net;
    peak=Math.max(peak,balance);
    drawdown=Math.max(drawdown,peak-balance);
  }
  return {format:'algobot.paper-review.v1',source:recorded?'Recorded paper sessions · latest 30 available':'Historical options simulation · all dates',
    scope:'NIFTY options, simulated only. INR per basket. Morning moves in basis points every 5 minutes from 09:20 to 10:00 IST. Null means unavailable. Pattern groups overlap.',
    model:'Ridge estimates net after costs. Logistic regression scores wins. Highest positive estimated net wins before execution checks.',
    summary:{dates:decisions.length,closed:closed.length,wins:closed.filter(d=>d.net>0).length,
      unresolved:decisions.filter(d=>d.status==='UNRESOLVED').length,
      missing_closed_net:decisions.filter(d=>d.status==='CLOSED'&&d.net==null).length,
      open:decisions.filter(d=>d.status==='OPEN'||d.status==='EXIT PLANNED').length,
      estimated_net_on_closed:total('estimated_net'),net:total('net'),fees:total('fees'),net_2x:total('net_2x'),drawdown:closed.length?round(drawdown):null,
      without_top_three:closed.length?round(balance-closed.map(d=>d.net).filter(n=>n>0).sort((a,b)=>b-a).slice(0,3).reduce((s,n)=>s+n,0)):null,
      scored_closed:scored.length,mean_win_score:mean(d=>d.win_score),scored_win_rate:mean(d=>Number(d.net>0)),
      brier:mean(d=>(d.win_score-Number(d.net>0))**2)},
    decisions};
}
if(typeof module!=='undefined')module.exports=reviewPacket;
