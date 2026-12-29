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
  'Mixed': 'No named rule matched the complete path.'
};
function validPath(p) {
  return Array.isArray(p) && p.length===9 && p[0]===0 && p.every(Number.isFinite);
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
export {classify,scanMorning,replayPatterns};
