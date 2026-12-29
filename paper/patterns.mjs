// Decision-time observations only. Both the worker and archive replay call scanMorning.
const patternRules = {
  'Upside breakout': 'The final move is at least 5 bp above the 09:20–09:40 high.',
  'Downside breakout': 'The final move is at least 5 bp below the 09:20–09:40 low.',
  'Failed upside break': 'Price broke the early high by 5 bp, then returned inside the range.',
  'Failed downside break': 'Price broke the early low by 5 bp, then returned inside the range.',
  'V recovery': 'Spot fell at least 10 bp by 09:40 and recovered at least 10 bp by 10:00.',
  'Inverted V': 'Spot rose at least 10 bp by 09:40 and gave back at least 10 bp by 10:00.',
  'Rising trend': 'Spot gained at least 15 bp with net movement at least 60% of total travel.',
  'Falling trend': 'Spot lost at least 15 bp with net movement at least 60% of total travel.',
  'Tight range': 'The entire morning path spans at most 15 bp.',
  'Double bottom': 'Two local lows at least 5 bp below the open, within 5 bp of each other. Bounce at least 8 bp between them, then finish 2 bp above that bounce.',
  'Double top': 'Two local highs at least 5 bp above the open, within 5 bp of each other. Dip at least 8 bp between them, then finish 2 bp below that dip.',
  'Bullish pullback': 'Up 12 bp by 09:40, pull back at least 6 bp while above the open, then finish at least 2 bp above the 09:40 level.',
  'Bearish pullback': 'Down 12 bp by 09:40, rebound at least 6 bp while below the open, then finish at least 2 bp below the 09:40 level.',
  'Upside squeeze break': 'Early range at most 10 bp through 09:40, then finish at least 10 bp above its high.',
  'Downside squeeze break': 'Early range at most 10 bp through 09:40, then finish at least 10 bp below its low.',
  'Late surge': 'The final two moves are positive, gain at least 12 bp together and finish at a new high.',
  'Late selloff': 'The final two moves are negative, lose at least 12 bp together and finish at a new low.',
  'Rising staircase': 'Each successive group of three observations raises both the high and low by at least 3 bp.',
  'Falling staircase': 'Each successive group of three observations lowers both the high and low by at least 3 bp.',
  'Bullish reversal': 'Fall at least 12 bp by 09:40, finish at least 8 bp above the open, and gain at least 5 bp in the last ten minutes.',
  'Bearish reversal': 'Rise at least 12 bp by 09:40, finish at least 8 bp below the open, and lose at least 5 bp in the last ten minutes.',
  'Mixed': 'No named rule matched the complete path.'
};
// First tag is the bullish interpretation. An ambiguous pair has no directional signal.
const directionPairs = {
  'Range break':['Upside breakout','Downside breakout'],
  'Failed break':['Failed downside break','Failed upside break'],
  'V turn':['V recovery','Inverted V'],
  'Efficient trend':['Rising trend','Falling trend'],
  'Double turn':['Double bottom','Double top'],
  'Pullback':['Bullish pullback','Bearish pullback'],
  'Squeeze break':['Upside squeeze break','Downside squeeze break'],
  'Late impulse':['Late surge','Late selloff'],
  'Staircase':['Rising staircase','Falling staircase'],
  'Opening reversal':['Bullish reversal','Bearish reversal']
};
function directions(p) {
  const hits=classify(p);
  return Object.values(directionPairs).map(([up,down])=>Number(hits.includes(up))-Number(hits.includes(down)));
}
function doubleBottom(p){
  const low=i=>p[i]<=-5&&p[i]<p[i-1]&&p[i]<p[i+1];
  for(let i=1;i<=5;i++)if(low(i)){
    for(let j=i+2;j<=7;j++)if(low(j)&&Math.abs(p[i]-p[j])<=5){
      const bounce=Math.max(...p.slice(i+1,j));
      if(bounce>=Math.max(p[i],p[j])+8&&p[8]>=bounce+2)return true;
    }
  }
  return false;
}
function staircase(p){
  let lo=-Infinity,hi=-Infinity;
  for(let i=0;i<9;i+=3){
    const block=p.slice(i,i+3),l=Math.min(...block),h=Math.max(...block);
    if(l<lo+3||h<hi+3)return false;
    lo=l;hi=h;
  }
  return true;
}
function validPath(p) {
  return Array.isArray(p) && p.length===9 && p[0]===0 && Array.from(p).every(Number.isFinite);
}
function classify(p) {
  if(!validPath(p))return [];
  const early=p.slice(0,5), high=Math.max(...early), low=Math.min(...early);
  const mid=p[4], last=p[8], later=p.slice(5,8);
  const travel=p.slice(1).reduce((sum,v,i)=>sum+Math.abs(v-p[i]),0);
  const hits=[];
  if(last>=high+5)hits.push('Upside breakout');
  if(last<=low-5)hits.push('Downside breakout');
  if(last>=low&&last<=high){
    if(Math.max(...later)>=high+5)hits.push('Failed upside break');
    if(Math.min(...later)<=low-5)hits.push('Failed downside break');
  }
  if(mid<=-10&&last-mid>=10)hits.push('V recovery');
  if(mid>=10&&mid-last>=10)hits.push('Inverted V');
  if(Math.abs(last)>=15&&Math.abs(last)>=travel*.6)hits.push(last>0?'Rising trend':'Falling trend');
  if(Math.max(...p)-Math.min(...p)<=15)hits.push('Tight range');
  for(const sign of [1,-1]){
    const a=sign===1?p:p.map(v=>-v);
    const trough=Math.min(...a.slice(5,8)),lo=Math.min(...a.slice(0,5)),hi=Math.max(...a.slice(0,5));
    const add=key=>hits.push(directionPairs[key][sign===1?0:1]);
    if(doubleBottom(a))add('Double turn');
    if(a[4]>=12&&trough>0&&trough<=a[4]-6&&a[8]>=a[4]+2)add('Pullback');
    if(hi-lo<=10&&a[8]>=hi+10)add('Squeeze break');
    if(a[7]>a[6]&&a[8]>Math.max(...a.slice(0,8))&&a[8]-a[6]>=12)add('Late impulse');
    if(staircase(a))add('Staircase');
    if(lo<=-12&&a[8]>=8&&a[8]-a[6]>=5)add('Opening reversal');
  }
  return hits.length?hits:['Mixed'];
}
function scanMorning(day,moves,action,archive) {
  if(!validPath(moves))return null;
  const matches=[];
  for(const row of archive.training){
    if(row.day>=archive.cutoff||row.day>=day||!validPath(row.moves))continue;
    const distance=Math.sqrt(moves.reduce((sum,v,i)=>sum+(v-row.moves[i])**2,0)/8);
    matches.push({row,distance});
  }
  matches.sort((a,b)=>a.distance-b.distance||a.row.day.localeCompare(b.row.day));
  const nearest=matches.slice(0,20);
  const values=action?nearest.map(({row})=>row.outcomes[action]).filter(Number.isFinite):[];
  const average=values.length>=15?values.reduce((s,v)=>s+v,0)/values.length:null;
  return {moves,tags:classify(moves),support:values.length,action,
    mean:average==null?null:Math.round(average*100)/100,
    passes:average==null?null:average>0,
    nearest:nearest.slice(0,3).map(({row,distance})=>({
      day:row.day,moves:row.moves,distance:Math.round(distance*100)/100
    }))};
}
function replayPatterns(archive) {
  const days={};
  for(const [day,{moves,action,late,baskets}] of Object.entries(archive.replay)){
    days[day]={scan:scanMorning(day,moves,action,archive),late,baskets};
  }
  return {days,rules:patternRules,count:archive.training.length,cutoff:archive.cutoff};
}
export {directionPairs,directions,classify,scanMorning,replayPatterns};
