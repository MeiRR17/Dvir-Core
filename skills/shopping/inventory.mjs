// Public code only. Actual inventory is private and stored outside the repository.
const statuses = ["owned_adequate","owned_insufficient","missing","declined","deferred","unknown"];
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
  return state;
}

function upsert(state,key,status,updatedAt,note){
  validateInventory(state);
  if(!validKey(key)||!statuses.includes(status))throw Error("Invalid key or status");
  const prior=state.capabilities.find(x=>x.key===key);
  if(prior&&Date.parse(updatedAt)<Date.parse(prior.updatedAt))throw Error("Stale correction");
  const record={key,status,updatedAt,...(note!==undefined?{note}:{})};
  return validateInventory({schemaVersion:1,capabilities:[...state.capabilities.filter(x=>x.key!==key),record].sort((a,b)=>a.key.localeCompare(b.key))});
}

function assess(state, candidate){
  validateInventory(state);
  if(!candidate||!validKey(candidate.capability)||!Array.isArray(candidate.prerequisites)||!candidate.prerequisites.every(validKey))throw Error("Invalid candidate");
  const find=k=>state.capabilities.find(x=>x.key===k)?.status??"unknown";
  const status=find(candidate.capability);
  const reasons=[];
  if(["owned_adequate","declined","deferred"].includes(status))reasons.push(status);
  const blocked=candidate.prerequisites.filter(k=>["missing","owned_insufficient","declined","deferred"].includes(find(k)));
  if(blocked.length)reasons.push("unmet_prerequisite");
  if(reasons.length)return {decision:"exclude",status,reasons,blocked};
  const unknown=candidate.prerequisites.filter(k=>find(k)==="unknown");
  if(status==="unknown"||unknown.length||candidate.incrementalBenefitConfirmed!==true)return {decision:"conditional",status,unknown,reasons:["need_or_prerequisite_unverified"]};
  return {decision:"eligible_for_research",status,reasons:[]};
}
export { statuses, emptyInventory, validateInventory, upsert, assess };
