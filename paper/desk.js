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

function displayClock(){
  $('clock').textContent=india().toISOString().slice(11,19);
  $('today').textContent=date(day())+'   ·   '+(trial()?'Monday / Wednesday trial':'Observation day')+'   ·   '+(token?'Polling enabled':'Feed disconnected');
}
function message(s=''){
  $('notice').hidden=!s;$('notice').textContent=s;
}
async function api(path,body){
  const res=await fetch('/'+path,body?{method:'POST',headers:{'content-type':'application/json','x-paper-desk':'1'},body:JSON.stringify(body),signal:AbortSignal.timeout(25000)}:{cache:'no-store'});
  let data;
  try{data=await res.json()}catch{throw Error('Site session expired. Sign in again.')}
  if(!res.ok)throw Error(data.error||'Could not read session.');
  return data;
}
function selectTab(name){
  tab=name;
  document.querySelectorAll('.tab').forEach(e=>e.hidden=e.id!==tab);
  document.querySelectorAll('nav button').forEach(e=>e.classList.toggle('active',e.dataset.tab===tab));
  if(tab==='journal')showJournal();
  if(tab==='research')research();
  if(tab==='desk')render();
  window.scrollTo(0,0);
}
function showKind(name){
  kind=name;
  document.querySelectorAll('[data-kind]').forEach(e=>e.classList.toggle('active',e.dataset.kind===kind));
  $('sample').options[2].disabled=kind==='futures';
  if(kind==='futures'&&$('sample').value==='other_weekdays')$('sample').value='holdout';
  render();research();
}
function render(){
  if(!report)return;
  const s=current,m=model(),stats=topline(m);
  const connected=!!token;
  displayClock();
  $('start').hidden=connected||!!(s&&!active(s));
  $('stop').hidden=!connected;
  $('start').textContent=s&&active(s)?'Reconnect INDstocks':'Connect INDstocks';
  $('status').classList.toggle('on',connected&&!monitorError);
  $('status').textContent=monitorError?'Feed issue':s?.status?.replaceAll('_',' ')||(connected?'Checking':'Offline');
  const h=s?.holding,closed=s?.closed,plan=s?.decision,q=s?.latest;
  $('live').innerHTML=row('Expiry',s?.expiry?date(s.expiry):'Next weekly')+
    row('Model choice',clean(plan?(plan.action||'No trade'):!trial()?'Observation only':minute()>=602?'Window closed':'Pending 10:00'))+
    (plan?.comparison?row('Comparison only',clean(plan.comparison.action||'No trade')):'')+
    row('Open risk',h?h.legs.length+' paper leg'+(h.legs.length===1?'':'s'):'None')+
    row(closed?'Booked P&L':'Open P&L',cash((closed||h?.mark)?.net,2))+
    (s?.at?row('Last observation',new Date(s.at+19800000).toISOString().slice(11,19)+' IST'):'');
  const steps=[[555,'Market observation'],[600,'Model decision'],[610,'Paper entry check'],[905,'Time exit check']];
  $('events').innerHTML=(s?.events?.length?s.events.slice(-5).reverse().map(e=>[e.minute,e.event,e.detail]):steps)
    .map(([t,k,v])=>'<div class="event '+(v?'on':'')+'"><strong>'+time(t)+'</strong>'+clean(k)+(v?'<small>'+clean(v)+'</small>':'')+'</div>').join('');
  $('keep').textContent=connected?'Keep this tab open and awake. Reconnect after a refresh.':s&&!active(s)?'Session finished. Open Journal for the full record.':'The feed needs an open tab. Keep this device awake. No real orders.';
  liveChart=!!q;
  $('chartTabs').hidden=liveChart;
  $('caution').textContent=liveChart?'Quotes are observations. An estimated mark is not a booked exit.':
    kind==='options'?'Two additional September sessions are included. Doubling slippage erases the gain. Paper testing only.':
    'The futures model lost money after costs and is disabled for forward trading.';
  if(liveChart){
    $('chartTitle').textContent='Observed NIFTY 50';
    $('equity').textContent=num(q.spot,2);
    $('chartInfo').textContent='Last quote '+time(q.minute)+' IST  ·  ATM '+num(q.atm)+'  ·  '+num(q.delay)+' ms request time';
    series=s.samples.map(p=>[time(p.t),p.v]);
    $('summary').innerHTML=fact('ATM call',money(q.ce,2))+fact('ATM put',money(q.pe,2))+fact('Call IV',num(q.iv[0],1)+'%')+fact('Put IV',num(q.iv[1],1)+'%');
  }else{
    $('chartTitle').textContent='Historical paper P&L';
    $('equity').innerHTML=cash(stats.net,2);
    $('chartInfo').textContent=date(m.test_start)+' – '+date(m.capped?report.latest.end:m.test_end)+'  ·  ML after costs  ·  '+(kind==='options'?'Mon & Wed · ₹25k cap':'Daily');
    let n=0;
    series=ledger(m).map(r=>[r.day,n+=r.net||0]);
    $('summary').innerHTML=fact('Closed trades',stats.closed)+fact('Win rate',rate(stats.win_rate))+fact('Max drawdown',money(stats.drawdown))+fact('2× slippage',cash(stats.stress));
  }
  $('risk').innerHTML=row('Daily limit','1 basket · 65 units')+row('Profit trigger','₹1,500')+row('Loss trigger','−₹1,250')+
    row('Purchased premium','Up to ₹25,000')+row('Exit deadline','15:05 IST')+row('Real orders','Disabled');
  if(plan){
    $('logTitle').textContent='Model estimates at '+time(plan.t);
    $('log').innerHTML=table(['Basket','Win score','Estimated net'],Object.entries(plan.scores).map(([k,v])=>[clean(k),rate(v.p),cash(v.ev)]))+intro('Estimates may be wrong. A missing trade is never counted as a win.');
  }else{
    $('logTitle').textContent='Latest historical decisions';
    $('log').innerHTML=trades(ledger(m).slice(-5).reverse(),true)+intro('Simulated on archived '+kind+' prices. These are historical examples only.');
  }
  $('stop').disabled=stopping;
  requestAnimationFrame(()=>draw());
}
function draw(xHover){
  const cv=$('chart'),w=cv.clientWidth,h=cv.clientHeight,ratio=window.devicePixelRatio||1;
  if(!w||!series.length)return;
  cv.width=w*ratio;cv.height=h*ratio;
  const ctx=cv.getContext('2d');ctx.scale(ratio,ratio);
  const vals=series.map(p=>p[1]),max=Math.max(...vals),min=Math.min(...vals);
  const pad=Math.max(1,(max-min)*.1),hi=Math.ceil((max+pad)/100)*100,lo=Math.floor((min-pad)/100)*100;
  const l=w<430?56:76,r=w-6,b=h-28,t=12;
  const x=i=>l+(r-l)*i/Math.max(1,vals.length-1),y=v=>t+(b-t)*(hi-v)/(hi-lo);
  ctx.font='12px ui-monospace,monospace';ctx.lineWidth=1;ctx.fillStyle='#9aabbf';ctx.textAlign='right';
  for(let i=0;i<5;i++){
    const v=hi-i*(hi-lo)/4;
    ctx.fillText(num(v),l-9,y(v)+4);ctx.strokeStyle='#23303c';ctx.beginPath();ctx.moveTo(l,y(v));ctx.lineTo(r,y(v));ctx.stroke();
  }
  if(lo<0&&hi>0){ctx.strokeStyle='#607382';ctx.setLineDash([3,4]);ctx.beginPath();ctx.moveTo(l,y(0));ctx.lineTo(r,y(0));ctx.stroke();ctx.setLineDash([])}
  const color=liveChart||vals.at(-1)>=0?'#59e0bc':'#ff9089';
  const fill=ctx.createLinearGradient(0,t,0,b);fill.addColorStop(0,color+'52');fill.addColorStop(1,color+'03');
  ctx.beginPath();vals.forEach((v,i)=>i?ctx.lineTo(x(i),y(v)):ctx.moveTo(x(i),y(v)));
  ctx.lineWidth=2;ctx.strokeStyle=color;ctx.lineJoin='round';ctx.stroke();
  ctx.lineTo(x(vals.length-1),b);ctx.lineTo(l,b);ctx.closePath();ctx.fillStyle=fill;ctx.fill();
  const ticks=Math.min(vals.length,w<520?3:5);
  for(let j=0;j<ticks;j++){
    const i=Math.round(j*(vals.length-1)/Math.max(1,ticks-1));
    ctx.textAlign=j===0?'left':j===ticks-1?'right':'center';ctx.fillStyle='#9aabbf';
    ctx.fillText(liveChart?series[i][0]:date(series[i][0]).replace(/^\d+ /,'').replace('20','’'),x(i),h-6);
  }
  const ix=xHover==null?vals.length-1:Math.max(0,Math.min(vals.length-1,Math.round((xHover-l)/(r-l)*(vals.length-1))));
  ctx.fillStyle=color;ctx.beginPath();ctx.arc(x(ix),y(vals[ix]),4,0,2*Math.PI);ctx.fill();
  $('hover').hidden=xHover==null;
  if(xHover!=null)$('hover').textContent=(liveChart?series[ix][0]:date(series[ix][0]))+'   '+(liveChart?num(vals[ix],2):money(vals[ix],2));
}
function trades(rows,short=false){
  return table(short?['Date','Choice','Exit / skip','Net']:['Date','Choice','ATM','Expiry','Win score','Exit / skip','Fees','Net'],rows.map(r=>{
    const name=clean(r.action||'Skipped'),result=clean(r.reason||r.status);
    return short?[date(r.day),name,result,cash(r.net)]:[date(r.day),name,num(r.strike),clean(r.expiry),rate(r.p),result,money(r.fees,2),cash(r.net,2)];
  }));
}
function comparison(data,pick){
  return table(['Method','Trades','Wins','Win rate','Net','2× slippage','Drawdown','Open'],Object.entries(data).map(([k,v])=>{
    const a=[clean(k),v.closed,v.wins,rate(v.win_rate),cash(v.net),cash(v.stress),money(v.drawdown),v.unresolved];a.hot=k===pick;return a;
  }));
}
function research(){
  const m=model(),stats=topline(m),o=kind==='options',key=$('sample').value;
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
function showJournal(){
  const k=$('journalType').value;
  $('export').disabled=k==='current'&&!records.length;
  if(k!=='current'){
    $('journalList').innerHTML='<h2>Historical '+k+' · ML profit</h2>'+intro('Simulated entries and exits. The latest date is first.')+trades(ledger(report[k]).slice().reverse());
    return;
  }
  $('journalList').innerHTML='<h2>Paper sessions</h2>'+(!records.length?intro('Your journal is empty. Connect during a trading session or select a historical journal above.'):records.map((s,i)=>{
    const events=s.events.map(e=>[time(e.minute),clean(e.event),clean(e.detail)]);
    const legs=s.closed?.entry||s.holding?.legs||[];
    return '<details '+(!i?'open':'')+'><summary>'+date(s.day)+'  ·  '+clean(s.status)+'  ·  '+cash(s.closed?.net,2)+'</summary>'+
      intro('Observations '+num(s.steps)+' · Expiry '+clean(s.expiry)+' · Model choice '+clean(s.decision?.action))+
      (s.decision?.comparison?intro('Longer training history · comparison only · '+clean(s.decision.comparison.action||'No trade')):'')+
      (legs.length?table(['Contract','Strike','Side','Entry','Exit'],legs.map((l,j)=>[clean(l.id),l.k,l.side.toUpperCase()+' '+(l.sign>0?'buy':'sell'),money(l.price,2),money(s.closed?.exit[j]?.price,2)])):'')+
      (s.closed?intro('Gross '+money(s.closed.gross,2)+' · Fees '+money(s.closed.fees,2)+' · Slippage '+money(s.closed.slippage,2)):'')+
      table(['Time IST','Event','Details'],events)+'</details>';
  }).join(''));
}
function download(){
  const k=$('journalType').value;
  const contents=k==='current'?records:ledger(report[k]);
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob([JSON.stringify(contents,null,2)],{type:'application/json'}));
  a.download='algobot-'+k+'-'+day()+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);
}
function update(s){
  current=s;records=[s,...records.filter(r=>r.day!==s.day)].slice(0,30);
  if(tab==='journal')showJournal();
}
async function loadSessions(){
  const data=await api('sessions');
  offset=data.now.ms-Date.now();
  records=data.records;current=records.find(s=>s.day===day())||null;
  if(tab==='journal')showJournal();
}
async function keepAwake(){
  if(!token||document.visibilityState!=='visible'||lock||!navigator.wakeLock)return;
  try{
    lock=await navigator.wakeLock.request('screen');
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
    report=await api('research');render();
    await loadSessions();render();
  }catch(e){message('Could not load desk. '+e.message)}
}
$('chart').addEventListener('pointermove',e=>draw(e.clientX-$('chart').getBoundingClientRect().left));
$('chart').addEventListener('pointerleave',()=>draw());
window.addEventListener('resize',()=>draw());
document.querySelectorAll('[data-tab]').forEach(e=>e.addEventListener('click',()=>{
  if(!report)return;
  if(e.innerText==='Full journal')$('journalType').value=current?.decision?'current':kind;
  selectTab(e.dataset.tab);
}));
document.querySelectorAll('[data-kind]').forEach(e=>e.addEventListener('click',()=>{if(report)showKind(e.dataset.kind)}));
$('openSetup').onclick=()=>selectTab('guide');
$('journalType').onchange=showJournal;
$('export').onclick=download;
$('sample').onchange=research;
$('start').onclick=()=>{
  if([0,6].includes(india().getUTCDay())||minute()<420||minute()>=915){
    message('Outside monitoring hours. Connect on a trading day after 07:00 IST, ideally before 09:15.');return;
  }
  $('key').value='';$('modal').showModal();$('key').focus()
};
$('cancel').onclick=()=>$('modal').close();
$('modal').addEventListener('close',()=>{$('key').value=''});
$('stop').onclick=stop;
$('connectForm').onsubmit=e=>{
  e.preventDefault();
  token=$('key').value.trim();$('key').value='';$('modal').close();
  if(!token)return;
  message('Checking the INDstocks feed…');keepAwake();render();poll();
};
document.addEventListener('visibilitychange',()=>{
  if(!document.hidden&&token){keepAwake();poll()}
  else if(!document.hidden&&!token&&report)loadSessions().then(render).catch(e=>message(e.message));
});
setInterval(()=>{
  displayClock();
  if(current&&current.day!==day()){disconnect();current=null;loadSessions().then(render).catch(e=>message(e.message))}
},1000);
displayClock();ready();
