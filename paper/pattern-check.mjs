// Seeded property check for the scanner only. Synthetic paths never enter research or P&L.
import assert from 'node:assert/strict';
import {classify} from './patterns.mjs';

const opposite={
  'Upside breakout':'Downside breakout','Failed upside break':'Failed downside break',
  'V recovery':'Inverted V','Rising trend':'Falling trend','Tight range':'Tight range','Mixed':'Mixed'
};
for(const [up,down] of Object.entries(opposite))opposite[down]=up;
const count=1_000_000;
let seed=51329;
function random(){
  seed=(Math.imul(1664525,seed)+1013904223)>>>0;
  return seed/4294967296;
}
const seen=new Set();
for(let i=0;i<count;i++){
  const path=[0];
  const scale=1+Math.floor(random()*40);
  for(let j=1;j<9;j++)path.push(path[j-1]+Math.floor(random()*(2*scale+1))-scale);
  const tags=classify(path);
  const reverse=classify(path.map(x=>-x));
  assert(tags.length>0&&tags.length===reverse.length);
  for(const tag of tags){
    seen.add(tag);
    assert(reverse.includes(opposite[tag]),'Asymmetric result at path '+i);
  }
  path[i%9]=i%2?NaN:null;
  assert.equal(classify(path).length,0);
}
assert.equal(seen.size,Object.keys(opposite).length);
console.log(count,'synthetic paths passed direction symmetry and missing-data checks.');
