// Public code only. Actual inventory is private and stored outside the repository.
const statuses = ["owned_adequate","owned_insufficient","missing","declined","deferred","unknown"];
// Explicit, structured user feedback only; no raw chat or inferred preferences.
const productStatuses = ["declined","deferred","unknown"];
function validateProductFeedback(rows){
  if(!Array.isArray(rows))throw Error("Invalid product feedback");
  const seen=new Set();
  for(const row of rows){
    if(!row||!validKey(row.key)||seen.has(row.key)||!productStatuses.includes(row.status)||typeof row.updatedAt!=="string"||!Number.isFinite(Date.parse(row.updatedAt)))throw Error("Invalid product feedback record");
    seen.add(row.key);
  }
  return rows;
}
function applyFeedback(state, events){
  validateInventory(state);
  if(!Array.isArray(events)||events.length>100)throw Error("Expected up to 100 feedback events");
  let next=state;
  const outcomes=[];
  for(const event of events){
    if(!event||event.source!=="explicit_user"||!["capability","product"].includes(event.scope)||!validKey(event.key)||typeof event.observedAt!=="string"||!Number.isFinite(Date.parse(event.observedAt)))throw Error("Invalid or non-explicit feedback");
    const allowed=event.scope==="capability"?statuses:productStatuses;
    if(!allowed.includes(event.status))throw Error("Invalid feedback status for scope");
    const rows=event.scope==="capability"?next.capabilities:(next.productFeedback??[]);
    const prior=rows.find(row=>row.key===event.key);
    const observed=Date.parse(event.observedAt);
    if(prior&&observed<Date.parse(prior.updatedAt)){outcomes.push("stale_ignored");continue}
    if(prior&&observed===Date.parse(prior.updatedAt)){
      if(prior.status!==event.status)throw Error("Conflicting feedback at same timestamp");
      outcomes.push("unchanged");continue;
    }
    const updatedAt=new Date(observed).toISOString();
    if(event.scope==="capability")next=upsert(next,event.key,event.status,updatedAt);
    else next={...next,productFeedback:[...rows.filter(row=>row.key!==event.key),{key:event.key,status:event.status,updatedAt}].sort((a,b)=>a.key.localeCompare(b.key))};
    outcomes.push("applied");
  }
  return {state:validateInventory(next),outcomes};
}

function validKey(x){return typeof x==="string"&&/^[a-z0-9][a-z0-9-]{0,79}$/.test(x)}

function emptyInventory(){return {schemaVersion:1,capabilities:[]}}

function validateInventory(state){
  if(!state||state.schemaVersion!==1||!Array.isArray(state.capabilities))throw Error("Invalid inventory schema");
  const seen=new Set();
  for(const row of state.capabilities){
    if(!row||!validKey(row.key)||seen.has(row.key)||!statuses.includes(row.status)||typeof row.updatedAt!=="string"||!Number.isFinite(Date.parse(row.updatedAt)))throw Error("Invalid or duplicate capability record");
    if(row.note!==undefined&&(typeof row.note!=="string"||row.note.length>1000))throw Error("Invalid note");
    seen.add(row.key);
  }
  if(state.productFeedback!==undefined)validateProductFeedback(state.productFeedback);
  return state;
}

function upsert(state,key,status,updatedAt,note){
  validateInventory(state);
  if(!validKey(key)||!statuses.includes(status))throw Error("Invalid key or status");
  const prior=state.capabilities.find(x=>x.key===key);
  if(prior&&Date.parse(updatedAt)<Date.parse(prior.updatedAt))throw Error("Stale correction");
  const record={key,status,updatedAt,...(note!==undefined?{note}:{})};
  return validateInventory({...state,schemaVersion:1,capabilities:[...state.capabilities.filter(x=>x.key!==key),record].sort((a,b)=>a.key.localeCompare(b.key))});
}

function assess(state, candidate){
  validateInventory(state);
  if(!candidate||!validKey(candidate.capability)||!Array.isArray(candidate.prerequisites)||!candidate.prerequisites.every(validKey))throw Error("Invalid candidate");
  const find=k=>state.capabilities.find(x=>x.key===k)?.status??"unknown";
  if(candidate.productKey!==undefined&&!validKey(candidate.productKey))throw Error("Invalid product key");
  const productStatus=state.productFeedback?.find(x=>x.key===candidate.productKey)?.status;
  const status=find(candidate.capability);
  const reasons=[];
  if(["declined","deferred"].includes(productStatus))reasons.push("product_"+productStatus);
  if(["owned_adequate","declined","deferred"].includes(status))reasons.push(status);
  const blocked=candidate.prerequisites.filter(k=>["missing","owned_insufficient","declined","deferred"].includes(find(k)));
  if(blocked.length)reasons.push("unmet_prerequisite");
  if(reasons.length)return {decision:"exclude",status,reasons,blocked};
  const unknown=candidate.prerequisites.filter(k=>find(k)==="unknown");
  if(status==="unknown"||unknown.length||candidate.incrementalBenefitConfirmed!==true)return {decision:"conditional",status,unknown,reasons:["need_or_prerequisite_unverified"]};
  return {decision:"eligible_for_research",status,reasons:[]};
}
export { statuses, emptyInventory, validateInventory, upsert, assess, applyFeedback };
