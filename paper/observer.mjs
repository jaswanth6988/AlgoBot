// Passive paper comparison. No trading decisions, wall clock, network calls or order access.
function observerScore(model, action, x) {
  if (!['Call','Put'].includes(action) || !Array.isArray(x) || x.length!==14) return null;
  const side=model?.sides?.[action];
  if (!side || side.trees?.length!==40 || model.columns?.length!==8) return null;
  // DecisionTreeClassifier and the regression trees in sklearn use float32 inputs.
  const inputs=model.columns.map((c,i)=>{
    if (!Number.isFinite(x[c]) || !(side.scale[i]>0)) return NaN;
    return Math.fround(Math.max(-3,Math.min(3,(x[c]-side.center[i])/side.scale[i])));
  });
  if (!inputs.every(Number.isFinite)) return null;
  let logit=side.intercept;
  for (let node of side.trees) {
    while (Array.isArray(node)) {
      const [index,threshold,left,right]=node;
      if (!Number.isFinite(inputs[index]) || !Number.isFinite(threshold)) return null;
      node=inputs[index]<=threshold?left:right;
    }
    if (!Number.isFinite(node)) return null;
    logit+=side.rate*node;
  }
  return Number.isFinite(logit)?1/(1+Math.exp(-logit)):null;
}

function observePaper(model, day, action, x) {
  if (model?.version!=='chain-boost-v1' || !(day>model.observe_after)) return null;
  const p=observerScore(model,action,x);
  return p===null?null:{version:model.version,p};
}

async function forwardScores(db,model) {
  // Get only comparison fields. Avoid reading tokens, events or full session histories.
  const sql=`SELECT day,json_extract(record,'$.decision.action') AS side,
    json_extract(record,'$.decision.scores.Call.p') AS call_p,
    json_extract(record,'$.decision.scores.Put.p') AS put_p,
    json_extract(record,'$.decision.observation.version') AS model_version,
    json_extract(record,'$.decision.observation.p') AS trial_p,
    json_extract(record,'$.closed.net') AS net
    FROM sessions WHERE day > ? AND json_extract(record,'$.status')='CLOSED'
    AND json_extract(record,'$.decision.action') IN ('Call','Put') ORDER BY day`;
  const {results}=await db.prepare(sql).bind(model.observe_after).all();
  const valid=v=>Number.isFinite(v)&&v>=0&&v<=1;
  const study={n:0,missing:0,originalCorrect:0,trialCorrect:0,originalBrier:0,trialBrier:0,wins:0};
  for (const row of results) {
    const original=row.side==='Call'?row.call_p:row.put_p, trial=row.trial_p;
    if(row.model_version!==model.version||!valid(original)||!valid(trial)||!Number.isFinite(row.net)){
      study.missing++;
      continue;
    }
    const win=row.net>0;
    if(!study.n)study.start=row.day;
    study.end=row.day;
    study.wins+=Number(win);
    study.originalCorrect+=Number((original>=.5)===win);
    study.trialCorrect+=Number((trial>=.5)===win);
    study.originalBrier+=(original-Number(win))**2;
    study.trialBrier+=(trial-Number(win))**2;
    if(++study.n===100)break;
  }
  for(const k of ['originalBrier','trialBrier'])study[k]=study.n?study[k]/study.n:null;
  return study;
}
export {observerScore,observePaper,forwardScores};
