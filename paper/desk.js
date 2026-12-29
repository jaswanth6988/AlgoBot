'use strict';
const $=id=>document.getElementById(id);
const clean=s=>String(s??'—').replace(/[&<>"']/g,k=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'})[k]);
const num=(n,d=0)=>n==null?'—':Number(n).toLocaleString('en-IN',{minimumFractionDigits:d,maximumFractionDigits:d});
const money=(n,d=0)=>n==null?'—':(n<0?'−':'')+'₹'+num(Math.abs(n),d);
const color=n=>n>0?'pos':n<0?'neg':'';
const cash=(n,d=0)=>'<span class="'+color(n)+'">'+money(n,d)+'</span>';
const rate=n=>n==null?'—':num(100*n,1)+'%';
const time=t=>t==null?'—':String(Math.floor(t/60)).padStart(2,'0')+':'+String(t%60).padStart(2,'0');
const date=d=>new Date(d+'T00:00:00Z').toLocaleDateString('en-IN',{day:'numeric',month:'short',year:'numeric',timeZone:'UTC'});
const row=(a,b)=>'<div class="row"><span>'+clean(a)+'</span><b>'+b+'</b></div>';
const fact=(a,b)=>'<div class="fact"><span class="small">'+clean(a)+'</span><b class="value">'+b+'</b></div>';
const intro=s=>'<p class="fine">'+s+'</p>';
const table=(cols,rows)=>'<div class="table"><table><thead><tr>'+cols.map(c=>'<th>'+clean(c)+'</th>').join('')+'</tr></thead><tbody>'+rows.map(r=>'<tr'+(r.hot?' class="highlight"':'')+'>'+r.map(c=>'<td>'+c+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>';
let report,records=[],current=null,kind='options',tab='desk',series=[],liveChart=false;
let token='',timer,requesting=false,offset=0,lock=null,monitorError='',stopping=false;
const india=()=>new Date(Date.now()+offset+19800000);
const day=()=>india().toISOString().slice(0,10);
const minute=()=>india().getUTCHours()*60+india().getUTCMinutes();
const trial=()=>[1,3].includes(india().getUTCDay());
const model=()=>report[kind];
const ledger=m=>m.capped?[...m.capped.journal,...report.latest.extra]:m.ml_journal;
const topline=m=>m.capped?report.latest.stats:m.holdout[m.ml_pick];
const active=s=>s&&!['CLOSED','SKIPPED','STOPPED','UNRESOLVED'].includes(s.status);

const icons={
  grid:'M3 3h7v7H3zM14 3h7v7h-7zM3 14h7v7H3zM14 14h7v7h-7z',
  scan:'M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5M5 14l4-5 5 6 5-6',
  chart:'M4 19V12m6 7V5m6 14V9m5 10H2',
  book:'M12 6Q7 3 2 5v14q5-2 10 1 5-3 10-1V5q-5-2-10 1v14',
  settings:'M3 6h8m4 0h6M3 12h3m4 0h11M3 18h11m4 0h3M15 6a2 2 0 1 1-4 0 2 2 0 1 1 4 0M10 12a2 2 0 1 1-4 0 2 2 0 1 1 4 0M18 18a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
  clock:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 6v6l4 2',
  sun:'M17 12a5 5 0 1 1-10 0 5 5 0 1 1 10 0M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.5 1.5m11 11L19 19M5 19l1.5-1.5m11-11L19 5',
  moon:'M21 14A10 10 0 0 1 10 3a9.5 9.5 0 1 0 11 11Z',
  flask:'M9 3h6m-5 0v7L4 19q-1 2 2 2h12q3 0 2-2l-6-9V3M8 14h8',
  plug:'M14 3v5m4-5v5M10 8h12M11 8v4a5 5 0 0 0 10 0V8m-5 9v1q0 3-3 3H8q-4 0-4-4v-3',
  pulse:'M2 12h5l3-9 4 18 3-9h5',
  shield:'M12 2C9 4 6 5 4 5v7q0 6 8 10 8-4 8-10V5q-3 0-8-3M8 12l3 3 5-6',
  history:'M3 4v6h6M3 10a9 9 0 1 1 2 8M12 7v5l3 2',
  info:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0M12 11v6m0-10v.3',
  arrow:'M4 12h16m-6-6 6 6-6 6',
  download:'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5',
  up:'M3 17l6-6 4 4 8-9m-7 0h7v7',
  down:'M3 7l6 6 4-4 8 9m-7 0h7v-7',
  target:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0m-5 0a5 5 0 1 1-10 0 5 5 0 1 1 10 0m-5 0v.1',
  layers:'M2 8l10-5 10 5-10 5zM2 12l10 5 10-5M2 16l10 5 10-5',
  rise:'M5 19 18 6H6m12 0v12',fall:'M5 5l13 13H6m12 0V6'
};
const icon=name=>`<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${icons[name]}"/></svg>`;
document.querySelectorAll('[data-icon]').forEach(el=>el.innerHTML=icon(el.dataset.icon));
const snapshot=$('snapshot');
let months=0,drawdown=false,cursor=null,frame,historyLoaded=false,useHistory=false;
const fmtDay=new Intl.DateTimeFormat('en-IN',{weekday:'short',day:'numeric',month:'short',year:'numeric',timeZone:'UTC'});
function displayClock(){
  $('clock').textContent=india().toISOString().slice(11,19);
  $('today').textContent=fmtDay.format(india());
}
function message(s=''){
  $('notice').hidden=!s;$('notice').textContent=s;
}
async function api(path,body){
  if(snapshot)throw Error('Offline research only.');
  const res=await fetch('/'+path,{cache:'no-store',redirect:'error',signal:AbortSignal.timeout(25000),
    ...body&&{method:'POST',headers:{'content-type':'application/json','x-paper-desk':'1'},body:JSON.stringify(body)}});
  let data;
  try{data=await res.json()}catch{throw Error('Site session expired. Sign in again.')}
  if(!res.ok)throw Error(data.error||'Could not read session.');
  return data;
}
function selectTab(name){
  if(!report&&name!=='guide')return;
  tab=name;
  document.querySelectorAll('.tab').forEach(e=>e.hidden=e.id!==tab);
  document.querySelectorAll('nav button').forEach(e=>{
    const yes=e.dataset.tab===tab;
    e.classList.toggle('active',yes);
    if(yes)e.setAttribute('aria-current','page');else e.removeAttribute('aria-current');
  });
  if(tab==='journal')showJournal();
  if(tab==='research')research();
  if(tab==='patterns')showPatterns();
  if(tab==='desk')render();
  window.scrollTo(0,0);
}
function activate(selector,key,value){
  document.querySelectorAll(selector).forEach(e=>{
    const on=e.dataset[key]===String(value);
    e.classList.toggle('active',on);
    e.setAttribute('aria-pressed',on);
  });
}
function showKind(name){
  kind=name;
  activate('[data-kind]','kind',kind);
  $('sample').options[2].disabled=kind==='futures';
  if(kind==='futures'&&$('sample').value==='other_weekdays')$('sample').value='holdout';
  if(tab==='research')research();else render();
}
function spark(values,id){
  if(values.length<2)return '';
  const lo=Math.min(...values),span=Math.max(...values)-lo||1;
  const path=values.map((v,i)=>((i*100)/(values.length-1)).toFixed(1)+','+(40-37*(v-lo)/span).toFixed(1)).join(' ');
  return `<svg viewBox="0 0 100 44" preserveAspectRatio="none" class="spark" aria-hidden="true">
    <defs><linearGradient id="${id}" x2="0" y2="1"><stop stop-color="currentColor" stop-opacity=".23"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/></linearGradient></defs>
    <polygon fill="url(#${id})" points="0,44 ${path} 100,44"/>
    <polyline fill="none" points="${path}" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" vector-effect="non-scaling-stroke"/></svg>`;
}
function metric(tone,symbol,title,value,desc,values=[]){
  return `<div class="metric ${tone}"><div class="metric-label"><i data-icon>${icon(symbol)}</i>${title}</div>
    <b>${value}</b><span class="metric-desc">${desc}</span>${spark(values,'spark-'+symbol)}</div>`;
}
function historyMetrics(rows,stats){
  let sum=0,peak=0,closed=0,wins=0;
  const pl=[],dd=[],counts=[],rates=[];
  for(const r of rows){
    if(r.status==='CLOSED'){closed++;if(r.net>0)wins++}
    sum+=r.net||0;peak=Math.max(peak,sum);
    pl.push(sum);dd.push(sum-peak);counts.push(closed);rates.push(closed?wins/closed:0);
  }
  const tail=v=>v.slice(-28);
  return metric(stats.net<0?'rose':'mint',stats.net<0?'fall':'up','Net P&L',cash(stats.net,2),'Historical · after costs',tail(pl))+
    metric('blue','target','Win rate',rate(stats.win_rate),`${wins} of ${closed} trades`,tail(rates))+
    metric('violet','layers','Closed trades',closed,`${stats.missed} skipped sessions`,tail(counts))+
    metric('rose','down','Max drawdown',money(stats.drawdown),'Peak to trough',dd.filter((_,i)=>i%3===0||i===dd.length-1));
}
function render(){
  if(!report)return;
  const s=current,h=s?.holding,closed=s?.closed,plan=s?.decision,q=s?.latest;
  const connected=!!token;
  // Keep the research market separate from the real-time options monitor.
  liveChart=!!q&&kind==='options'&&!useHistory;
  $('sourceToggle').hidden=!q||kind!=='options';
  $('sourceToggle').textContent=liveChart?'History':'Session';
  displayClock();
  $('market').textContent=kind==='options'?'Index options':'Futures research';
  $('start').hidden=connected||stopping||!!(s&&!active(s));
  $('start').disabled=!historyLoaded;
  $('stop').hidden=!connected&&!stopping;
  $('stop').disabled=stopping;
  $('startText').textContent=snapshot?'Session setup':s&&active(s)?'Reconnect INDstocks':'Connect INDstocks';
  const status=$('status');
  status.classList.toggle('on',connected&&!monitorError);
  status.classList.toggle('issue',!!monitorError||s?.status==='UNRESOLVED');
  status.textContent=monitorError?'Feed issue':stopping?'Stopping':s&&!active(s)?s.status:
    connected?s?.status||'Checking':s?'Paused':'Offline';
  const weekday=india().getUTCDay();
  const choice=!trial()?([0,6].includes(weekday)?'Weekend':'Observe only'):minute()>=602?'Window closed':'Pending 10:00';
  $('live').innerHTML=row('Expiry',s?.expiry?date(s.expiry):'Next weekly')+
    row('Model choice',clean(plan?(plan.action||'No trade'):choice))+
    (plan?.comparison?row('Comparison only',clean(plan.comparison.action||'No trade')):'')+
    row('Open risk',h?h.legs.length+' paper leg'+(h.legs.length===1?'':'s'):'None')+
    row(closed?'Booked P&L':s?.status==='UNRESOLVED'?'Last mark':'Open P&L',cash((closed||h?.mark)?.net,2))+
    (s?.at?row('Last check',new Date(s.at+19800000).toISOString().slice(11,19)+' IST'):'');
  const steps=[[555,'Market observation'],[600,'Model decision'],[610,'Paper entry check'],[905,'Time exit check']];
  const logged=s?.events?.length;
  $('timeline').textContent=logged?'Recent events · IST':'Mon & Wed schedule · IST';
  $('events').innerHTML=(logged?s.events.slice(-4).reverse().map(e=>[e.minute,e.event,e.detail]):steps)
    .map(([t,k,v])=>`<div class="event ${logged?'on':''}"><strong>${time(t)}</strong>${clean(k)}${v?'<small>'+clean(v)+'</small>':''}</div>`).join('');
  $('keep').textContent=connected?'Keep this tab visible and awake. Reconnect after a refresh.':
    s&&!active(s)?'Session finished. See the journal for details.':snapshot?'Offline research. Use the local desk to monitor.':
    'Connect before 09:15 IST. No real orders.';
  const m=model(),stats=topline(m);
  $('ranges').hidden=$('mode').hidden=$('stressLabel').hidden=liveChart;
  cursor=null;$('hover').hidden=true;
  if(liveChart){
    $('chartTitle').textContent='Observed NIFTY 50';
    $('chartInfo').textContent=`Last quote ${time(q.minute)} IST  ·  ATM ${num(q.atm)}  ·  ${num(q.delay)} ms request`;
    series=s.samples.map(p=>[time(p.t),p.v]);
    const iv=n=>n==null?'IV unavailable':'IV '+num(n,1)+'%';
    $('metrics').innerHTML=metric('mint','pulse','NIFTY 50',num(q.spot,2),'Observed spot',series.slice(-28).map(p=>p[1]))+
      metric('blue','rise','ATM call',money(q.ce,2),iv(q.iv[0]))+metric('violet','fall','ATM put',money(q.pe,2),iv(q.iv[1]))+
      metric('rose','layers',closed?'Booked P&L':'Paper mark',cash((closed||h?.mark)?.net,2),closed?'Closed basket':h?'Last estimate':'No position');
    $('caution').textContent='Quotes are observations only';
  }else{
    const rows=ledger(m);
    $('metrics').innerHTML=historyMetrics(rows,stats);
    $('chartTitle').textContent=drawdown?'Drawdown':'Cumulative P&L';
    $('mode').querySelector('span').textContent=drawdown?'Net P&L':'Drawdown';
    $('mode').setAttribute('aria-pressed',drawdown);
    $('mode').querySelector('i').innerHTML=icon(drawdown?'up':'down');
    let net=0,stress=0,peak=0,stressPeak=0;
    const end=rows.at(-1).day;
    const since=new Date(end+'T00:00:00Z');
    const dayOfMonth=since.getUTCDate();
    since.setUTCMonth(since.getUTCMonth()-months,1);
    const last=new Date(Date.UTC(since.getUTCFullYear(),since.getUTCMonth()+1,0));
    since.setUTCDate(Math.min(dayOfMonth,last.getUTCDate()));
    const cutoff=since.toISOString().slice(0,10);
    series=rows.map(r=>{
      net+=r.net||0;stress+=r.stress||0;
      peak=Math.max(peak,net);stressPeak=Math.max(stressPeak,stress);
      return [r.day,drawdown?net-peak:net,drawdown?stress-stressPeak:stress];
    }).filter(([d])=>!months||d>=cutoff);
    $('chartInfo').textContent=`Historical · ${date(series[0][0])} – ${date(end)}`;
    $('caution').innerHTML=kind==='options'?'Net at 2× slippage &nbsp;'+cash(stats.stress,2):'Futures are research only';
  }
  $('metrics').setAttribute('aria-label',liveChart?'Observed market data':'Historical results over the entire test');
  $('lineName').textContent=liveChart?'Spot index':drawdown?'Drawdown':'Net P&L';
  $('lineName').classList.toggle('loss',!liveChart&&(drawdown||stats.net<0));
  $('risk').innerHTML=row('Daily limit','1 basket · 65 units')+row('Profit trigger',cash(1500))+row('Loss trigger',cash(-1250))+
    row('Purchased premium','Up to ₹25,000')+row('Max entry spread','2.5%')+row('Time exit','15:05 IST')+row('Broker orders','Disabled');
  if(plan&&liveChart){
    $('logTitle').textContent='Model estimates at '+time(plan.t);
    $('log').innerHTML=table(['Basket','Win score','Estimated net'],Object.entries(plan.scores).map(([k,v])=>[clean(k),rate(v.p),cash(v.ev)]))+
      (plan.pattern?intro('Pattern check · '+scanDescription(plan.pattern)):intro('No complete pattern available.'))+
      intro('Estimates may be wrong. A missing trade never counts as a win.');
  }else{
    $('logTitle').textContent='Recent decisions';
    $('log').innerHTML=trades(ledger(m).slice(-5).reverse(),true)+intro('Historical paper trades on archived '+kind+' prices.');
  }
  scheduleDraw();
}


function scheduleDraw(){
  if(frame)return;
  frame=requestAnimationFrame(()=>{
    frame=null;
    if(tab==='desk'&&series.length)drawChart();
    if(tab==='patterns'&&report)drawPath();
    if(tab==='research'&&report&&kind==='options')drawCase();
  });
}
// The chart window clips a full-history curve. Neither its baseline nor its high-water mark resets.
function plot(cv,points,options){
  const w=cv.clientWidth,h=cv.clientHeight,dpr=window.devicePixelRatio||1;
  if(!w||!h)return;
  const ctx=cv.getContext('2d');
  const px=Math.round(w*dpr),py=Math.round(h*dpr);
  if(cv.width!==px||cv.height!==py){cv.width=px;cv.height=py}
  ctx.setTransform(dpr,0,0,dpr,0,0);
  ctx.clearRect(0,0,w,h);
  if(!points.length)return;
  const styles=getComputedStyle(document.documentElement);
  const css=name=>styles.getPropertyValue('--'+name).trim();
  const color=css(options.tone),other=css('violet');
  const values=points.flatMap(p=>options.compare?p.slice(1,3):[p[1]]);
  const min=Math.min(...values),max=Math.max(...values);
  if(options.spot&&points.length===1){
    ctx.textAlign='center';ctx.fillStyle=css('text');ctx.font='600 22px Arial, sans-serif';
    ctx.fillText(num(points[0][1],2),w/2,h/2-12);
    ctx.fillStyle=css('dim');ctx.font='13px Arial, sans-serif';
    ctx.fillText('First observation at '+points[0][0]+' IST',w/2,h/2+15);
    ctx.fillText('The chart starts at the next sampled minute.',w/2,h/2+36);
    return 0;
  }
  const rough=(max-min||1)/5;
  const order=10**Math.floor(Math.log10(rough));
  const step=[1,1.5,2,2.5,3,4,5,6,8,10].find(v=>v*order>=rough)*order;
  const lo=Math.floor(min/step)*step-(max===min?step:0),hi=Math.ceil(max/step)*step+(max===min?step:0);
  const tick=v=>Math.abs(v)>=1000&&!options.spot?+(v/1000).toFixed(2)+'k':num(v,step<1?2:step%1?1:0);
  const axis=v=>(options.money?'₹':'')+tick(v);
  ctx.font='12px "Segoe UI", Arial, sans-serif';
  const l=Math.ceil(Math.max(ctx.measureText(axis(lo)).width,ctx.measureText(axis(hi)).width))+12;
  const r=w-10,t=12,b=h-30;
  const x=i=>l+(r-l)*i/Math.max(1,points.length-1);
  const y=v=>t+(b-t)*(hi-v)/(hi-lo);
  ctx.textAlign='right';ctx.lineWidth=1;
  for(let i=0;i<=Math.round((hi-lo)/step);i++){
    const v=lo+i*step,at=Math.round(y(v))+.5;
    ctx.fillStyle=css('dim');ctx.fillText(axis(v),l-10,at+4);
    ctx.setLineDash(v===0?[4,4]:[]);
    ctx.strokeStyle=css(v===0?'soft':'grid');
    ctx.beginPath();ctx.moveTo(l,at);ctx.lineTo(r,at);ctx.stroke();
  }
  ctx.setLineDash([]);
  const ticks=Math.min(points.length,w<415?3:w<630?5:7);
  for(let j=0;j<ticks;j++){
    const i=Math.round(j*(points.length-1)/Math.max(1,ticks-1));
    ctx.textAlign=j===0?'left':j===ticks-1?'right':'center';
    ctx.fillText(options.label(points[i][0]),x(i),h-5);
  }
  function line(column,ink){
    ctx.lineWidth=column===1?2.25:1.65;
    ctx.strokeStyle=ink;ctx.lineJoin=ctx.lineCap='round';
    ctx.setLineDash(column===1?[]:[5,4]);
    ctx.beginPath();
    points.forEach((p,i)=>ctx.lineTo(x(i),y(p[column])));
    ctx.stroke();ctx.setLineDash([]);
    if(column===1){
      const fill=ctx.createLinearGradient(0,t,0,b);
      fill.addColorStop(0,ink+'47');fill.addColorStop(1,ink+'02');
      ctx.lineTo(x(points.length-1),b);ctx.lineTo(l,b);
      ctx.closePath();ctx.fillStyle=fill;ctx.fill();
    }
  }
  if(options.compare)line(2,other);
  line(1,color);
  const focus=options.cursor;
  const i=focus==null?points.length-1:Math.max(0,Math.min(points.length-1,
    typeof focus==='number'?focus:Math.round((focus.x-l)/(r-l)*(points.length-1))));
  function dot(at,ink){
    ctx.beginPath();ctx.arc(x(i),at,8,0,2*Math.PI);ctx.fillStyle=ink+'30';ctx.fill();
    ctx.beginPath();ctx.arc(x(i),at,4,0,2*Math.PI);ctx.fillStyle=ink;ctx.fill();
  }
  if(focus!=null){
    ctx.lineWidth=1;ctx.strokeStyle=css('soft');ctx.setLineDash([4,4]);
    ctx.beginPath();ctx.moveTo(x(i),t);ctx.lineTo(x(i),b);ctx.stroke();
    if(options.compare)dot(y(points[i][2]),other);
  }
  dot(y(points[i][1]),color);
  return i;
}
function drawChart(){
  const compare=!liveChart&&$('stress').checked;
  const cv=$('chart');
  const i=plot(cv,series,{
    money:!liveChart,spot:liveChart,cursor,compare,
    tone:$('lineName').classList.contains('loss')?'red':'green',
    label:d=>liveChart?d:months&&months<=3?date(d).slice(0,-5):date(d).replace(/^\d+ /,'').replace('20','’')
  });
  if(i==null)return;
  const tip=$('hover');
  tip.hidden=cursor==null;
  const [d,v,stress]=series[i];
  const label=liveChart?d+' IST':date(d);
  const value=liveChart?num(v,2):money(v,2);
  const second=compare?' · 2× '+money(stress,2):'';
  cv.setAttribute('aria-label',`${$('chartTitle').textContent}. ${label}, ${value}${second}. Use arrow keys to inspect points.`);
  if(cursor!=null){
    cursor=i;
    tip.classList.toggle('flip',i<series.length/2);
    tip.innerHTML=label+'<b>'+value+second+'</b>';
  }
}
function actionTag(action){
  const up=['Call','Long','Bull put'].includes(action);
  const down=['Put','Short','Bear call'].includes(action);
  const tone=up?'mint':down?'rose':action?'violet':'';
  return `<span class="tag ${tone}">${action?'<i>'+icon(up?'rise':down?'fall':'layers')+'</i>':''}${clean(action||'Skipped')}</span>`;
}
function trades(rows,short=false,options=kind==='options'){
  return table(short?['Date','Choice','Win score','Exit / skip','Net P&L']:['Date','Choice','ATM','Expiry','Win score','Exit / skip','Fees','Net P&L'],rows.map(r=>{
    const name=actionTag(r.action),result=clean(r.reason||r.status);
    const when=options&&report.patterns.days[r.day]?.scan?
      `<button class="date-link" data-day="${clean(r.day)}" title="Compare option baskets">${date(r.day)}<i>${icon('rise')}</i></button>`:date(r.day);
    const expiry=r.expiry?.replace(/^(\d{4})(\d\d)(\d\d)$/,'$1-$2-$3');
    return short?[when,name,rate(r.p),result,cash(r.net,2)]:
      [when,name,num(r.strike),expiry?date(expiry):'—',rate(r.p),result,money(r.fees,2),cash(r.net,2)];
  }));
}

function scanDescription(scan){
  const note=scan.passes==null?(scan.action?'insufficient history':'no candidate'):
    scan.passes?'positive historical mean':'non-positive historical mean';
  return clean(scan.tags.join(' · '))+' · '+note;
}
function fillSelect(el,items){
  const old=el.value;
  el.replaceChildren(...items.map(([k,v])=>new Option(v,k)));
  if(items.some(([k])=>k===old))el.value=old;
}
function patternDays(){
  const filter=$('patternFilter').value;
  const data=report.patterns.days;
  const items=Object.keys(data).reverse().filter(d=>{
    const scan=data[d].scan;
    return scan&&(!filter||scan.tags.includes(filter));
  }).map(d=>[d,date(d)]);
  fillSelect($('scanDay'),items);
  showScan();
}
function selectedScan(){
  return report.patterns.days[$('scanDay').value]?.scan;
}
function drawPath(){
  const scan=selectedScan();
  const similar=scan?.nearest[0];
  const points=scan?.moves.map((v,i)=>[time(560+i*5),v,similar?.moves[i]])||[];
  plot($('path'),points,{tone:'green',compare:!!similar,label:x=>x});
}
function showScan(){
  const scan=selectedScan(),nearest=scan?.nearest[0];
  const r=ledger(report.options).find(r=>r.day===$('scanDay').value);
  const candidates=Object.entries(report.patterns.days[r?.day]?.baskets||{}).sort((a,b)=>b[1].ev-a[1].ev);
  $('baskets').innerHTML=candidates.length?
    table(['Basket','Estimated net','Win score','Exit / skip','Simulated net'],candidates.map(([k,v])=>{
      const a=[actionTag(k),cash(v.ev,2),rate(v.p),clean(v.result),cash(v.net,2)];
      a.hot=k===scan.action;
      return a;
    }))+intro((scan.action?'The highlighted basket had the highest positive estimate.':'All estimates were non-positive, so the model skipped.')+
        ' Estimates use only information available at decision time. The last two columns replay each choice separately with the premium cap and trading costs.'):
    intro('The model could not score this date. '+clean(r?.reason||'Missing inputs')+'.');
  $('scanTitle').textContent=scan?'Morning path · '+date(r.day):'No matches';
  $('tags').innerHTML=scan?scan.tags.map(k=>`<span class="tag mint">${clean(k)}</span>`).join(''):'';
  $('comparisonLabel').innerHTML=scan?'<span>Selected date</span>'+(nearest?'<span class="second">Closest · '+date(nearest.day)+'</span>':''):'';
  $('path').setAttribute('aria-label',scan?'Morning moves in basis points, 09:20 to 10:00 IST. '+scan.moves.join(', '):'No data');
  $('matches').innerHTML=scan?
    row('Model candidate',actionTag(scan.action))+row('09:20–10:00 move',num(scan.moves.at(-1),2)+' bp')+
    row('Usable matches',scan.action?scan.support+' of 20':'—')+
    row('Mean at 2× slippage',cash(scan.mean,2))+
    row('Pattern support',scan.passes==null?'Unavailable':scan.passes?'Yes':'No')+
    row('Paper result',r.net==null?clean(r.reason||r.status):cash(r.net,2))+
    intro('Each match uses the same basket on an earlier date. The average requires 15 usable matches. One basis point (bp) is 0.01%.'):
    intro('No complete path matched this filter.');
  scheduleDraw();
}
function showPatterns(){
  const {days,rules,count,cutoff}=report.patterns;
  const rows=ledger(report.options).map(r=>({...r,...days[r.day]}));
  const withTag=k=>rows.filter(r=>r.scan?.tags.includes(k));
  const totals=(name,list)=>{
    const trades=list.filter(r=>r.status==='CLOSED');
    const sum=k=>list.some(r=>r[k]!=null)?cash(list.reduce((s,r)=>s+(r[k]??0),0),2):'—';
    return [clean(name),sum('net'),trades.length,list.length,rate(trades.length?trades.filter(r=>r.net>0).length/trades.length:null),
      sum('stress'),sum('late')];
  };
  const cols=['Rule','Net','Closed','Dates','Win rate','2× slippage','5 min late'];
  $('patternStudy').innerHTML=table(cols,[totals('Paper model',rows),totals('With pattern support',rows.filter(r=>r.scan?.passes))])+
    intro(`This exploratory filter requires positive mean net at double slippage for the model’s candidate. It compares nine moves against the 20 closest of ${count} paths before ${date(cutoff)}. Dates include skipped sessions. Late entry uses a separate simulation at 10:15. The filter stays off in paper trading.`);
  $('patternGroups').innerHTML=table(['Pattern',...cols.slice(1)],Object.keys(rules).map(k=>totals(k,withTag(k))))+
    intro('Groups can overlap. Small samples and selection on known dates limit what these results tell us about the future.')+
    '<details><summary>How each pattern is defined</summary>'+Object.entries(rules).map(([k,v])=>intro('<b>'+clean(k)+'</b> · '+clean(v))).join('')+'</details>';
  fillSelect($('patternFilter'),[['','All patterns'],...Object.keys(rules).filter(k=>withTag(k).length).map(k=>[k,k])]);
  patternDays();
}
function showCosts(){
  const f=report.friction;
  const scenarios=Object.entries(f.scenarios).sort((a,b)=>Number(a[0])-Number(b[0]));
  const select=$('cost');
  if(!select.options.length){
    fillSelect(select,scenarios.map(([k])=>[k,money(k,2)]));select.value='0.5';
  }
  const s=f.scenarios[select.value];
  $('costResult').innerHTML='<div class="facts">'+fact('Net after costs',cash(s.net,2))+fact('Winning baskets',s.wins)+
    fact('Break-even per fill',money(f.break_even_per_fill,4))+'</div>'+
    intro('Reprices the same '+f.round_trips+' option leg round trips. Exit times stay fixed. This test does not change the paper session.');
}

function comparison(data,pick){
  return table(['Method','Trades','Wins','Win rate','Net','2× slippage','Drawdown','Open'],Object.entries(data).map(([k,v])=>{
    const a=[clean(k),v.closed,v.wins,rate(v.win_rate),cash(v.net),cash(v.stress),money(v.drawdown),v.unresolved];a.hot=k===pick;return a;
  }));
}
function hitBars(rows){
  return rows.map(([label,hits,count])=>{
    const pct=hits/count;
    return '<div class="hit-row"><span>'+clean(label)+'</span>'+
      '<svg viewBox="0 0 100 6" preserveAspectRatio="none" aria-hidden="true">'+
      '<rect width="100" height="6" rx="1" fill="var(--raised)"/>'+
      '<rect width="'+100*pct+'" height="6" rx="1" fill="currentColor"/>'+
      '<path stroke="var(--dim)" stroke-width=".4" d="M50 0v6"/></svg>'+
      '<span>'+hits+' / '+count+'</span><b>'+rate(pct)+'</b></div>';
  }).join('');
}

// Historical practice only. Local picks are forgotten on refresh and never enter the paper engine.
const chartPicks=new Map();
const chartSources=['V reversal','Reverse squeeze','Ridge regression'];
const chartTitles={'Fade · Squeeze break':chartSources[1],'V turn':chartSources[0],'Ridge · base':chartSources[2]};
const reasons={
  drive:'Sustained movement in the proposed direction',
  turn:'Recovery with support from the premium',
  retest:'The pullback held and the move resumed',
  adverse:'Movement against the proposed side',
  chop:'No clear direction',
  fading:'Weak follow-through or a fading premium',
  spike:'A single jump without enough confirmation',
  missing:'Missing premium history'
};

function drawCase(){
  const item=report.chart_check.charts[Number($('caseIndex').value)];
  if(!item)return;
  const points=item.spot.map((v,i)=>[time(560+i*5),v,item.premium?.[i]]);
  $('casePlot').setAttribute('aria-label','Directional NIFTY and scaled option premium from 09:20 to 10:00. '+
    points.map(([t,s,p])=>t+' · '+s+' / '+(p??'unavailable')).join(', '));
  plot($('casePlot'),points,{tone:'green',compare:!!item.premium,label:x=>x});
}

function showCase(){
  const charts=report.chart_check.charts,i=Number($('caseIndex').value),c=charts[i];
  const done=chartPicks.has(i);
  $('caseSetup').textContent=c.side+' · '+c.days+' day'+(c.days===1?'':'s')+' to expiry';
  $('caseSource').textContent=c.sources.map(k=>chartSources[k]).join(' + ');
  $('caseKeep').disabled=$('caseSkip').disabled=done;
  $('caseResult').innerHTML=done?
    row(date(c.day),chartPicks.get(i)?'You kept it':'You skipped it')+
    '<div class="row"><span>Trade after costs</span><b>'+cash(c.net,2)+'</b></div>'+
    intro('<b>ChatGPT · '+(c.keep?'Keep':'Skip')+'</b><br>'+clean(reasons[c.reason])+'.'):
    intro('Choose to reveal the date, the 10:10 simulated trade and the recorded ChatGPT review. The decision is final until you reload the page.');
  const taken=[...chartPicks].filter(([,keep])=>keep).map(([j])=>charts[j].net).filter(Number.isFinite);
  $('caseScore').innerHTML=chartPicks.size+' / '+charts.length+' reviewed · '+taken.filter(v=>v>0).length+
    ' wins in '+taken.length+' kept · '+cash(taken.reduce((a,v)=>a+v,0),2);
  scheduleDraw();
}

function showCombined(){
  const d=report.chart_check,key=$('combineScenario').value;
  $('combineStats').innerHTML=table(['Method','Wins / closed','Win rate','No trade','Net','Max drawdown','Worst day'],
    Object.entries(d.results).map(([method,scenarios])=>{
      const s=scenarios[key],line=[clean(chartTitles[method]||method),s.wins+' / '+s.closed,rate(s.closed?s.wins/s.closed:null),
        d.days-s.closed,cash(s.net,2),rate(s.drawdown),cash(s.worst,2)];
      line.hot=method==='Chart review';return line;
    }))+
    intro('Combined keeps any signal unless another strategy disagrees. Chart review adds the recorded decisions. Two agree requires at least two matching signals. Prior profits selects up to three methods using only earlier quarters. All rows use weekdays unless marked Mon/Wed. The chart exercise above always uses standard costs.');
}

function showChartCheck(){
  const d=report.chart_check,base=d.results.Combined.standard,review=d.results['Chart review'].standard;
  const t=d.thinning,desk=d.desk;
  $('chartIntro').innerHTML=intro('Three strategies chosen after seeing past profits · '+d.days+' weekdays from '+
    date(d.start)+' to '+date(d.end)+'. A one-time ChatGPT review used shuffled morning charts with outcomes hidden. No strategy reached 80%.')+
    '<div class="facts">'+fact('Combined wins',base.wins+' / '+base.closed+' · '+rate(base.wins/base.closed))+
    fact('After review',review.wins+' / '+review.closed+' · '+rate(review.wins/review.closed))+
    fact('Change in net',cash(review.net-base.net,2))+fact('Drawdown after review',rate(review.drawdown))+'</div>'+
    intro('Standard fills. The review skipped '+(base.closed-review.closed)+' trades including '+(base.wins-review.wins)+
    ' winners. The dates were used in earlier research. These results do not change the trading rule.');
  if(!$('caseIndex').options.length)fillSelect($('caseIndex'),d.charts.map((c,i)=>[String(i),'Chart '+(i+1)+' / '+d.charts.length]));
  showCase();
  showCombined();
  $('reviewMethods').innerHTML=intro('The fixed trio combines the V reversal, reverse squeeze and ridge regression. '+
    d.conflicts+' conflicting proposals were skipped. Each of the remaining '+d.charts.length+' charts ended at 10:00. The review looked for continued momentum, a recovery or a retest supported by the option premium. It could only keep or skip the proposed trade. This was a single subjective exercise. No ChatGPT service runs in the bot.')+
    intro('Of '+num(t.draws)+' random subsets of '+review.closed+' closed trades, '+rate(t.as_profitable)+' earned at least as much as the review and '+
    rate(t.as_small_dd)+' had a drawdown as small or smaller. These comparisons reuse the same fills. The separate paper model’s highest win score for a call or put with positive estimated net was '+
    rate(desk.max_score)+' across '+desk.days+' Monday and Wednesday sessions.')+
    intro('Prior profits ranks the 26 non-control methods by net at double slippage since January 2024. Each needed 20 earlier closed trades and a positive total under both cost assumptions.')+
    table(['Quarter','History through','Prior profit leaders'],d.picks.map(q=>[clean(q.period),date(q.through),clean(q.names.map(n=>chartTitles[n]||n).join(' · '))]));
}

function showAccuracy(){
  const d=report.accuracy;
  const [orig,fixed]=d.evaluated.map(r=>r.forecast);
  const selection=d.selection;
  $('accuracyTop').innerHTML=intro('We tested '+d.models+' probability models and '+d.trials+' filters. These forecasts cover the same '+orig.n+
    ' closed single-option trades on Mondays and Wednesdays from '+date(d.start)+' to '+date(d.end)+'. A score of 50% or higher predicts a win.');
  $('hitRates').innerHTML=hitBars([['Original model',orig.correct,orig.n],['Gradient boost',fixed.correct,fixed.n],['Always predict loss',orig.n-orig.wins,orig.n]]);
  const pp=v=>(v>0?'+':'')+num(100*v,1);
  $('accuracyNote').innerHTML=intro('Gradient boost predicted a win only '+fixed.called_win+' times. It missed '+fixed.missed_wins+' of the '+fixed.wins+
    ' winners. Its accuracy changed by '+pp(fixed.accuracy-orig.accuracy)+' percentage points. The paired 95% range runs from '+
    d.paired.accuracy.map(pp).join(' to ')+' points and includes zero. The trading rule is unchanged.');
  $('forecastStats').innerHTML=table(['Method','Correct','Predicted wins','Wins caught','Mean score','Brier score'],
    d.evaluated.map(({name,forecast:f})=>[name==='Fixed'?'Gradient boost':name,rate(f.accuracy),f.called_win,f.true_wins+' / '+f.wins,rate(f.mean),num(f.brier,4)]))+
    intro('Lower Brier scores mean smaller probability errors. Gradient boosting uses option chain features. Average gives equal weight to all models. Quarterly reselects and retrains with earlier dates only. All four predict the same trades before any filtering.');
  $('selectionStats').innerHTML=intro('Six quarters from January 2024 through June 2025 were scored using only earlier training dates. '+
    selection.choice.eligible+' of '+d.trials+' filters met the activity minimum. They made '+selection.choice.distinct+
    ' distinct sequences of trades across the selection period. Each filter had to retain at least 30 trades and half the original count under each execution assumption.')+
    intro('The probability comparison selected the lowest Brier score. Separately, filters ranked by the lowest 95% Wilson win-rate bound across four execution assumptions. Both selected gradient boosting on option chain features. The filter used a '+rate(selection.choice.threshold)+
    ' minimum score. Its earlier net was '+cash(selection.filtered.normal.net,2)+'. The later dates have been studied before, so this is exploratory.')+
    table(['Forecast','Features','History','Earlier accuracy','Earlier Brier'],selection.grid.map(g=>[clean(g.method),clean(g.features),clean(g.history),rate(g.accuracy),num(g.brier,5)]));
  $('tradeAudit').innerHTML=intro('Original entries at 10:10 with standard costs. The fixed filter can only skip the original model’s choice. It cannot open a different position.')+
    table(['Date','Side','Original score','Boosted score','Fixed filter','Original net'],d.journal.map(r=>[date(r.day),clean(r.side),rate(r.original),rate(r.fixed),r.kept?'Keep':'Skip',cash(r.net,2)]));
  showScreens();
}

function showScreens(){
  const d=report.accuracy,key=$('accuracyScenario').value;
  const [orig,fixed]=d.evaluated.map(r=>r.fills[key]);
  const delta=fixed.net-orig.net;
  $('screenStats').innerHTML=table(['Filter','Wins / closed','Trade win rate','Net','Ending cash','Max drawdown','Worst day'],
    d.evaluated.map(({name,fills})=>{
      const a=fills[key];
      const line=[name==='Original'?'No filter':name==='Fixed'?'Gradient boost':name,a.wins+' / '+a.closed,rate(a.rate),cash(a.net,2),money(a.net+d.cash,2),rate(a.dd_rate),cash(a.worst,2)];
      line.hot=name==='Original';return line;
    }))+
    intro('The gradient boost filter used a '+rate(d.selection.choice.threshold)+' minimum win score. Its net difference from the original was '+cash(delta,2)+
      '. Win rate counts only trades taken. Drawdown measures the largest decline from a prior closing balance. Each replay checks the ₹25,000 premium cap and available cash with a ₹250 reserve.');
}

let trialBusy=false;
async function showForwardTrial(){
  if(snapshot||trialBusy||$('forwardTrial').hidden)return;
  trialBusy=true;
  $('refreshTrial').disabled=true;
  try{
    const d=await api('trial');
    $('forwardStats').innerHTML=d.n?intro(d.n+' / 100 paired trades · '+date(d.start)+' – '+date(d.end)+' · '+d.missing+' without a matched forecast')+
      hitBars([['Original model',d.originalCorrect,d.n],['Gradient boost',d.trialCorrect,d.n],['Always predict loss',d.n-d.wins,d.n]])+
      intro('Mean squared probability error (lower is better) · Original '+num(d.originalBrier,4)+' · Gradient boost '+num(d.trialBrier,4)):
      intro('No paired results yet. '+d.missing+' closed trades lacked a matching forecast.');
  }catch{
    $('forwardStats').innerHTML=intro('Comparison unavailable. The paper session runs independently.');
  }finally{trialBusy=false;$('refreshTrial').disabled=false}
}

function showExperiments(){
  const study=report.walkforward,menu=$('strategy');
  if(!menu.options.length){
    fillSelect(menu,study.results.map(r=>[r.name,r.name]));
    menu.value='V turn';
  }
  const significant=study.results.filter(r=>r.adjusted_p<.05&&r.full.net>0);
  $('experimentNote').innerHTML=study.results.length+' strategies across '+study.days+' dates, '+date(study.start)+' – '+date(study.end)+
    '. Each quarter, models train on earlier sessions only. '+(significant.length?
      significant.length+' passed the adjusted 5% test.':'None passed the adjusted 5% test.')+
    ' These dates have been studied before. The tests do not change the trading rule.';
  const cuts=[...new Set(study.reversal.map(t=>t.cutoff))];
  const pivots=[...new Set(study.reversal.map(t=>t.minute))];
  const net=(cutoff,minute)=>study.reversal.find(t=>t.cutoff===cutoff&&t.minute===minute).net;
  $('reversalGrid').innerHTML=intro('The V turn buys a call after a drop and recovery, or a put after a rise and reversal. Both moves must meet the threshold. We changed the midpoint and threshold after seeing the original results. Each cell shows net after estimated costs.')+
    table(['Threshold',...pivots.map(t=>time(t)+' IST')],cuts.map(c=>{
      const cells=[c+' bp',...pivots.map(t=>cash(net(c,t),2))];
      cells.hot=c===10;
      return cells;
    }))+intro('The original rule uses 10 basis points (0.10%) and 09:40. Moving the midpoint by five minutes in either direction erased the gain. Entry was held at 10:10 throughout.');
  showStrategy();
  compareStrategies();
}

function showStrategy(){
  const study=report.walkforward;
  const item=study.results.find(r=>r.name===$('strategy').value);
  $('reversal').hidden=item.name!=='V turn';
  const a=item.full;
  $('strategyFacts').innerHTML='<div class="facts">'+fact('Net after costs',cash(a.net,2))+
    fact('At 2× slippage',cash(a.stress,2))+fact('Without 3 best',cash(a.trim,2))+
    fact('Positive quarters',item.quarterly.filter(q=>q.net>0).length+' / '+study.folds.length)+'</div>';
  const scale=60/Math.max(1,...item.quarterly.flatMap(q=>[Math.abs(q.net),Math.abs(q.stress)]));
  const bar=(v,x,stress)=>'<rect x="'+x+'" width="14" y="'+(68-Math.max(0,v)*scale)+'" height="'+(Math.abs(v)*scale)+
    '" rx="2" fill="'+(stress?'var(--violet)':v>=0?'var(--green)':'var(--red)')+'"/>';
  const columns=item.quarterly.map((q,i)=>{
    const label=study.folds[i].quarter;
    const title=label+' · '+money(q.net,2)+' / '+money(q.stress,2);
    return '<div class="quarter" title="'+title+'"><svg viewBox="0 0 44 136" preserveAspectRatio="none" aria-hidden="true">'+
      '<path d="M0 68H44" stroke="var(--soft)"/>'+bar(q.net,6,false)+bar(q.stress,23,true)+'</svg>'+
      '<span>'+label.slice(-2)+'</span><span>’'+label.slice(2,4)+'</span></div>';
  });
  $('quarterPlot').innerHTML='<div class="quarter-chart" role="img" aria-label="Quarterly net results. See table below for amounts.">'+columns.join('')+'</div>'+
    '<div class="legend"><span>Gain</span><span class="loss">Loss</span><span class="second">2× slippage</span></div>'+
    intro('All weekdays · '+item.signals+' signals, '+a.closed+' closed. 95% resampling range '+item.interval.map(v=>money(v)).join(' to ')+
      ' before adjusting for multiple tests. Adjusted p-value '+num(item.adjusted_p,4)+'.');
  $('folds').innerHTML=table(['Quarter','Trained through','Training pairs','Dates','Closed','Net','2× slippage'],study.folds.map((p,i)=>{
    const q=item.quarterly[i],fit=item.group==='Model';
    return [clean(p.quarter),fit?date(p.through):'—',fit?num(p.paired):'—',p.dates,q.closed,cash(q.net,2),cash(q.stress,2)];
  }));
}

function compareStrategies(){
  const study=report.walkforward,key=$('strategyDays').value,group=$('strategyGroup').value;
  const list=study.results.filter(r=>group==='All'||r.group===group);
  $('strategyComparison').innerHTML=table(['Strategy','Wins / closed','Net','2× slippage','5 min late','Late at 2×','Drawdown','Without 3 best'],
    list.map(r=>{
      const a=r[key];
      const cells=[clean(r.name),a.wins+' / '+a.closed,cash(a.net),cash(a.stress),cash(a.late),cash(a.late_stress),money(a.drawdown),cash(a.trim)];
      cells.hot=r.name===$('strategy').value;
      return cells;
    }))+intro((key==='full'?study.days:study.primary_days)+' dates in this table. The chart above always shows all weekdays. '+
    'Skipping every trade would yield ₹0. Slippage, fees and entry timing can erase apparent gains.');
}

function showLab(){
  const lab=report.lab;
  const menu=$('labFamily');
  if(!menu.options.length){
    fillSelect(menu,lab.families.map(f=>[f.family,f.family]));
    menu.value=lab.selected;
  }
  const chosen=lab.families.find(f=>f.family===lab.selected);
  $('labSummary').innerHTML='<div class="facts">'+
    fact('Configurations',num(lab.configurations))+fact('Distinct entry paths',num(lab.distinct_entry_paths))+
    fact('Eligible configurations',num(lab.eligible))+fact('Later sessions',num(lab.test))+'</div>'+
    intro(clean(chosen.family)+' ranked first during selection. Its net went from '+cash(chosen.validation.net,2)+
      ' in that period to '+cash(chosen.test.net,2)+' on later dates. The search used all weekdays. Many settings produced the same trades.');
  const f=lab.families.find(r=>r.family===menu.value);
  const netLabels=['Period','Net','Wins / closed','2× slippage','5 min late','Late at 2×','Drawdown'];
  const period=(label,row)=>[clean(label),cash(row.net,2),row.wins+' / '+row.closed,cash(row.stress,2),
    cash(row.late_net,2),cash(row.late_stress,2),money(row.drawdown)];
  $('labResult').innerHTML=table(netLabels,[
    period('Selection',f.validation),period('Later dates',f.test)])+
    intro('Later dates · '+date(lab.start)+' – '+date(lab.end)+' · Net after removing the three best trades '+cash(f.test.without_three_best,2)+
      '. The 95% resampling range is '+f.test.block_interval.map(v=>money(v)).join(' to ')+'. It excludes the effect of searching many rules.')+
    '<details><summary>Entry and exit settings</summary>'+
    row('Direction',clean(f.orientation))+row('Minimum signal strength',f.strength_percentile?'Above percentile '+f.strength_percentile:'Any nonzero signal')+
    ['Days to expiry','Straddle / spot','Premium change','Absolute spot move'].map((name,i)=>row(name,clean(f.bands[i]))).join('')+
    row('Target / loss trigger',money(f.take)+' / '+money(-f.stop))+row('Time exit',time(f.end)+' IST')+
    intro('Bands use 2023 observations. Selection ran from January 2024 through June 2025. The model buys a call for a positive direction and a put for a negative direction. Fade reverses the direction. Each entry uses one lot with a ₹25,000 premium cap.')+'</details>';
  const walk=lab.quarterly;
  $('quarterlyTest').innerHTML=intro('At the start of each quarter, rerank the same rules using only the previous 18 months. Skip the quarter if no score is positive.')+
    table(['Start','Family','History through','Closed','Net','2× slippage'],walk.periods.map(p=>[
      date(p.start),clean(p.family),date(p.last_used),p.closed,cash(p.net,2),cash(p.stress,2)]))+
    intro('Across '+walk.total.closed+' closed trades, quarterly selection returned '+cash(walk.total.net,2)+
      '. With an extra five minutes of entry delay it returned '+cash(walk.total.late_net,2)+'.');
  $('labTable').innerHTML=table(['Family',...netLabels.slice(1)],lab.families.map(item=>{
    const cells=period(item.family,item.test);
    cells.hot=item.family===lab.selected;
    return cells;
  }))+intro('Each row shows the family’s selection winner on later dates. The highlighted family ranked first before those outcomes were calculated. Earlier research already examined these dates. No experimental rule is enabled for trading.');
}

function research(){
  const m=model(),stats=topline(m),o=kind==='options',key=$('sample').value;
  $('chartCheck').hidden=$('accuracy').hidden=$('experiments').hidden=$('lab').hidden=$('costPanel').hidden=!o;
  if(o){showCosts();showLab();showExperiments();showAccuracy();showChartCheck()}
  $('range').textContent='Model check  ·  '+date(m.test_start)+' – '+date(o?report.latest.end:m.test_end);
  $('audit').innerHTML='<div class="facts">'+fact('Win rate',rate(stats.win_rate))+fact('Win interval',stats.interval.map(rate).join(' – '))+
    fact('Net',cash(stats.net))+fact('Worst trade',cash(stats.worst))+fact('Profit factor',num(stats.profit_factor,3))+'</div>'+
    intro('ML profit is the forward paper rule for options. The futures model stays in research. The estimated range of total net P&L from resampling blocks of dates is '+money((o?report.latest:m).block_interval[0])+' to '+money((o?report.latest:m).block_interval[1])+'. A loss remains plausible.');
  $('comparison').innerHTML=comparison(o&&key==='holdout'?{'ML with cap':m.capped.stats,...m[key]}:m[key],o&&key==='holdout'?'ML with cap':m.ml_pick)+intro('ML profit was selected within the model family on January–June 2025. The ₹25,000 premium cap was applied afterwards to the main options result. Its separate row shows the effect. ML 60 and ML 80 require estimated win scores of at least 60% and 80%. A high cutoff may produce no trades. The top overall validation rule was '+clean(m.pick)+'.');
  $('quarters').innerHTML=comparison((o?report.latest:m).quarters);
  $('robust').hidden=!o;
  if(o){
    const tests=report.robustness.comparisons;
    $('comparison').innerHTML+=intro('The original comparison ends '+date(m.test_end)+'. The model check and chart include the two later dates below.');
    $('robust').innerHTML='<h2>Additional sessions</h2>'+trades(report.latest.extra,true)+
      intro('Same frozen model and premium cap. Across all '+stats.days+' eligible dates, gross '+money(stats.gross,2)+
      ' less fees of '+money(stats.fees,2)+' and slippage of '+money(stats.slippage,2)+' leaves '+money(stats.net,2)+'.')+
      '<h2>Timing and retraining</h2>'+intro('Original comparison dates. The delayed simulation enters at 10:15. A monthly refit uses only dates before that month.')+
      comparison({'Fixed model':tests.frozen.stats,'5 minutes late':tests.frozen_late.stats,
        'Monthly refit':tests.monthly.stats,'Monthly, late':tests.monthly_late.stats})+
      intro('Excluding the three best trades leaves '+money(tests.frozen.net_without_top_three,2)+' on the original dates. This illustrates sensitivity to outliers.');
  }
  if(o){
    const extended=report.extended,alt=extended.additional_checks;
    $('robust').innerHTML+='<h2>Longer training history</h2>'+
      intro('The comparison model includes '+(extended.train_count-m.model.n)+' usable earlier sessions. It scores the same six baskets at 10:00 without opening a second position. These tests reuse dates that had already been inspected.')+
      comparison({'Paper model':stats,'Longer history':alt.complete.stats,'Longer history, late':alt.late.stats})+
      intro('Across both models these results remain sensitive to timing. With the paper model, just ₹'+num(report.friction.cushion,3)+' more slippage per unit per fill erases the historical gain.');
  }
  $('sensitivity').hidden=!o;
  if(o){
    $('sensitivity').innerHTML='<h2>Target and stop tests</h2>'+intro('Separate Tuesday, Thursday and Friday sample. Each variant refits ML profit on all pre-test weekdays.')+
      comparison(Object.fromEntries(report.sensitivity.map(r=>[money(r.take)+' / '+money(r.stop),r.scores['ML profit']])));
  }
  $('method').innerHTML='<p>The initial study uses '+num(report.inputs.option_rows)+' option rows across '+report.inputs.option_days+' sessions and '+num(report.inputs.futures.sessions)+' futures sessions. The primary options study uses Mondays and Wednesdays. Other weekdays are reported separately.</p>'+
    '<p>Including the earlier and later checks, the options archive spans '+num(report.inputs.option_rows+report.extended.extra_rows)+' rows across '+num(report.inputs.option_days+report.extended.extra_sessions)+' dates. Only eligible past observations enter training.</p>'+
    '<p>The model learns from contract prices using regularised logistic and linear regression. It compares estimated profits and can skip. Selection used '+m.valid_sessions+' dates after '+m.train_sessions+' training dates. The holdout contains '+m.test_sessions+' dates. Trade outcomes use actual archived prices with simulated execution. Some last prices may have been stale.</p>'+
    '<p>Assumptions include 65 units, ₹20 per leg per order, estimated statutory costs and adverse slippage of ₹0.50 on each option fill or one point on each futures fill. No return on margin is inferred. The estimates are not guaranteed.</p>'+
    '<p><a href="https://github.com/jaswanth6988/AlgoBot/blob/main/docs/FNO.md" target="_blank" rel="noreferrer">Read the methodology and data sources</a></p>';
}

function journalRows(k){
  if(k==='current')return records;
  const result=$('outcome').value,basket=$('basket').value;
  return ledger(report[k]).filter(r=>(!basket||basket===r.action)&&
    (result==='all'||result==='win'&&r.net>0||result==='loss'&&r.net<0||result==='skip'&&r.status==='SKIP'));
}
function showJournal(refresh=true){
  const k=$('journalType').value;
  $('basket').hidden=$('outcome').hidden=k==='current';
  if(k!=='current'){
    const actions=[...new Set(ledger(report[k]).map(r=>r.action).filter(Boolean))];
    fillSelect($('basket'),[['','All choices'],...actions.map(a=>[a,a])]);
  }
  const rows=journalRows(k);
  $('journalCount').textContent=rows.length+' '+(k==='current'?'recorded sessions':'historical decisions');
  $('export').disabled=!rows.length;
  $('forwardTrial').hidden=k!=='current'||!!snapshot;
  if(refresh)showForwardTrial();
  $('review').hidden=k==='futures';
  if(k!=='futures'){
    const packet=journalReview(k),s=packet.summary;
    $('reviewDownload').disabled=!s.dates;
    $('reviewStats').innerHTML=!s.dates?intro('No recorded sessions yet. Choose Historical options to review the simulation.'):
      '<div class="facts">'+fact('Closed trades',num(s.closed))+fact('Mean win score',rate(s.mean_win_score))+
      fact('Actual win rate',rate(s.scored_win_rate))+fact('Without 3 best',cash(s.without_top_three,2))+'</div>'+
      intro((k==='current'?'Latest '+s.dates+' recorded paper sessions, up to 30. '+s.open+' open and '+s.unresolved+' unresolved.':
        'All '+s.dates+' simulated dates, regardless of filters.')+
        ' Only closed results count toward performance. Save the file locally to review it in a chat.');
  }
  if(k!=='current'){
    $('journalList').innerHTML='<h2>Historical '+k+' · ML profit</h2>'+intro('Simulated entries and exits. The latest date is first.')+
      (rows.length?trades(rows.reverse(),false,k==='options'):intro('No results for this combination. Try a different choice or result.'));
    return;
  }

  $('journalList').innerHTML='<h2>Paper sessions</h2>'+(!records.length?intro('Your journal is empty. Connect during a trading session or select a historical journal above.'):records.map((s,i)=>{
    const events=s.events.map(e=>[time(e.minute),clean(e.event),clean(e.detail)]);
    const legs=s.closed?.entry||s.holding?.legs||[];
    return '<details '+(!i?'open':'')+'><summary>'+date(s.day)+'  ·  '+clean(s.status)+'  ·  '+cash(s.closed?.net,2)+'</summary>'+
      intro('Observations '+num(s.steps)+' · Expiry '+clean(s.expiry)+' · Model choice '+clean(s.decision?.action))+
      (s.closed&&Number.isFinite(s.decision?.observation?.p)?intro('Before entry · Original '+rate(s.decision.scores[s.decision.action].p)+' · Gradient boost '+rate(s.decision.observation.p)):'')+
      (s.decision?.pattern?intro('Pattern check · '+scanDescription(s.decision.pattern)):'')+
      (s.decision?.comparison?intro('Longer training history · comparison only · '+clean(s.decision.comparison.action||'No trade')):'')+
      (legs.length?table(['Contract','Strike','Side','Entry','Exit'],legs.map((l,j)=>[clean(l.id),l.k,l.side.toUpperCase()+' '+(l.sign>0?'buy':'sell'),money(l.price,2),money(s.closed?.exit[j]?.price,2)])):'')+
      (s.closed?intro('Gross '+money(s.closed.gross,2)+' · Fees '+money(s.closed.fees,2)+' · Slippage '+money(s.closed.slippage,2)):'')+
      table(['Time IST','Event','Details'],events)+'</details>';
  }).join(''));
}
function journalReview(k){
  return reviewPacket(k,k==='current'?records:ledger(report.options),report.patterns);
}
function saveJSON(k,contents){
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([JSON.stringify(contents,null,2)],{type:'application/json'}));
  a.download='algobot-'+k+'-'+day()+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
}
function update(s){
  current=s;records=[s,...records.filter(r=>r.day!==s.day)].slice(0,30);
  if(tab==='journal')showJournal(!active(s));
}
async function loadSessions(){
  if(snapshot)return;
  const data=await api('sessions');
  if(token||stopping)return;
  offset=data.now.ms-Date.now();
  historyLoaded=true;records=data.records;current=records.find(s=>s.day===day())||null;
  if(tab==='journal')showJournal();
}
async function keepAwake(){
  if(!token||document.visibilityState!=='visible'||lock||!navigator.wakeLock)return;
  try{
    lock=await navigator.wakeLock.request('screen');
    if(!token){lock.release();lock=null;return}
    lock.addEventListener('release',()=>{lock=null});
  }catch{}
}
function disconnect(){
  token='';clearTimeout(timer);lock?.release();lock=null;
}
async function poll(){
  if(!token||requesting||stopping)return;
  clearTimeout(timer);
  requesting=true;
  try{
    const data=await api('tick',{token});
    update(data.state);
    monitorError='';message();
    if(!active(current)){
      disconnect();
      if(current.holding)message('An open paper position remains unresolved. No exit has been assumed.');
    }
  }catch(e){
    monitorError=e.message;
    if(/rejected access|Check the INDstocks|after 07:00/.test(e.message))disconnect();
    message(monitorError+(token?' Retrying automatically.':''));
  }finally{
    requesting=false;
    if(token&&!stopping)timer=setTimeout(poll,minute()<554?60000:20000);
    render();
  }
}
async function stop(){
  if(!confirm('End monitoring for today? Any open paper basket will be marked unresolved.'))return;
  stopping=true;disconnect();render();
  while(requesting)await new Promise(resolve=>setTimeout(resolve,100));
  try{
    const data=await api('stop',{});update(data.state);message();monitorError='';
  }catch(e){message('Polling stopped here. '+e.message)}
  finally{stopping=false;render()}
}

async function ready(){
  try{
    report=snapshot?JSON.parse(snapshot.textContent):await api('research');
    if(snapshot){
      $('journalType').options[0].disabled=true;
      $('journalType').value='options';
      historyLoaded=true;
    }
    render();
    if(!snapshot){
      await loadSessions();
      lastDay=day();lastMinute=minute();render();
    }
  }catch(e){message('Could not load desk. '+e.message)}
}
function theme(light){
  document.documentElement.classList.toggle('light',light);
  $('theme').innerHTML='<i>'+icon(light?'moon':'sun')+'</i>';
  $('theme').setAttribute('aria-label',light?'Use dark theme':'Use light theme');
  scheduleDraw();
}
try{theme(localStorage.getItem('desk-theme')==='light')}catch{theme(false)}
$('theme').onclick=()=>{
  const light=!document.documentElement.classList.contains('light');
  theme(light);
  try{localStorage.setItem('desk-theme',light?'light':'dark')}catch{}
};
$('chart').addEventListener('pointermove',e=>{
  cursor={x:e.clientX-$('chart').getBoundingClientRect().left};scheduleDraw();
});
function clearHover(){cursor=null;scheduleDraw()}
$('chart').addEventListener('pointerleave',clearHover);
$('chart').addEventListener('blur',clearHover);
$('chart').addEventListener('keydown',e=>{
  if(e.key==='Escape')return clearHover();
  if(!['ArrowRight','ArrowLeft','Home','End'].includes(e.key))return;
  e.preventDefault();
  const i=typeof cursor==='number'?cursor:series.length-1;
  cursor=e.key==='Home'?0:e.key==='End'?series.length-1:i+(e.key==='ArrowLeft'?-1:1);
  scheduleDraw();
});
const resize=new ResizeObserver(scheduleDraw);
document.querySelectorAll('.plot').forEach(el=>resize.observe(el));
document.querySelectorAll('[data-tab]').forEach(e=>e.onclick=()=>selectTab(e.dataset.tab));
document.querySelectorAll('[data-kind]').forEach(e=>e.onclick=()=>{if(report)showKind(e.dataset.kind)});
document.querySelectorAll('[data-range]').forEach(e=>e.onclick=()=>{
  months=Number(e.dataset.range);activate('[data-range]','range',months);render();
});
$('sourceToggle').onclick=()=>{useHistory=!useHistory;render()};
$('mode').onclick=()=>{drawdown=!drawdown;render()};
$('stress').onchange=scheduleDraw;
document.addEventListener('click',e=>{
  const d=e.target.closest('button[data-day]')?.dataset.day;
  if(!d)return;
  $('patternFilter').value='';
  selectTab('patterns');
  $('scanDay').value=d;showScan();
});
$('patternFilter').onchange=patternDays;
$('scanDay').onchange=showScan;
$('cost').onchange=showCosts;
$('combineScenario').onchange=showCombined;
$('caseIndex').onchange=showCase;
for(const id of ['caseKeep','caseSkip'])$(id).onclick=()=>{
  const i=Number($('caseIndex').value);
  if(!chartPicks.has(i))chartPicks.set(i,id==='caseKeep');
  showCase();
};
$('caseNext').onclick=()=>{
  const el=$('caseIndex'),count=el.options.length;
  let step=1;
  while(step<count&&chartPicks.has((el.selectedIndex+step)%count))step++;
  el.selectedIndex=(el.selectedIndex+(step===count?1:step))%count;
  showCase();
};
$('accuracyScenario').onchange=showScreens;
$('refreshTrial').onclick=showForwardTrial;
$('labFamily').onchange=showLab;
$('strategy').onchange=()=>{showStrategy();compareStrategies()};
$('strategyGroup').onchange=$('strategyDays').onchange=compareStrategies;
$('fullJournal').onclick=()=>{
  $('journalType').value=current?.decision&&liveChart?'current':kind;
  $('outcome').value='all';$('basket').value='';
  selectTab('journal');
};
$('journalType').onchange=()=>{$('outcome').value='all';$('basket').value='';showJournal()};
$('basket').onchange=$('outcome').onchange=showJournal;
$('export').onclick=()=>{
  const k=$('journalType').value;
  saveJSON(k,journalRows(k));
};
$('reviewDownload').onclick=()=>{
  const k=$('journalType').value;
  saveJSON('review-'+k,journalReview(k));
};
$('sample').onchange=research;
$('start').onclick=()=>{
  if(snapshot)return selectTab('guide');
  if([0,6].includes(india().getUTCDay())||minute()<420||minute()>=915){
    message('Outside monitoring hours. Connect on a trading day after 07:00 IST, ideally before 09:15.');return;
  }
  useHistory=false;
  if(kind!=='options')showKind('options');
  $('key').value='';$('modal').showModal();$('key').focus();
};
$('cancel').onclick=()=>$('modal').close();
$('modal').addEventListener('close',()=>{$('key').value=''});
$('stop').onclick=stop;
$('connectForm').onsubmit=e=>{
  e.preventDefault();
  if(snapshot||!historyLoaded||stopping||token)return;
  token=$('key').value.trim();$('key').value='';$('modal').close();
  if(!token)return;
  monitorError='';
  message('Checking the INDstocks feed…');keepAwake();render();poll();
};
document.addEventListener('visibilitychange',()=>{
  if(document.hidden||snapshot||!report)return;
  if(token){keepAwake();poll()}
  else if(report)loadSessions().then(render).catch(e=>message(e.message));
});
let lastDay=day(),lastMinute=minute();
setInterval(()=>{
  displayClock();
  if(lastDay!==day()){
    lastDay=day();useHistory=false;disconnect();current=null;monitorError='';message();
    if(!snapshot&&report)loadSessions().then(render).catch(e=>message(e.message));
  }
  if(minute()!==lastMinute){
    lastMinute=minute();
    if(tab==='desk'&&!token)render();
  }
},1000);
displayClock();ready();
