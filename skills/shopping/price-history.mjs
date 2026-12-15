// Pure, serializable price history; no network, scheduler, or notification side effects.
const identityFields=["marketplace","seller","productKey","variantKey","destination","currency","quantity","pricingContext"];
const str=x=>typeof x==="string"&&x.trim().length>0&&x.length<=200;
const price=x=>Number.isSafeInteger(x)&&x>=0&&x<=1e12;
const when=x=>typeof x==="string"&&Number.isFinite(Date.parse(x));
const link=x=>typeof x==="string"&&/^https:\/\/(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63}(?:[/?#][^\s\\]*)?$/i.test(x)&&!/[\x00-\x20\x7f]/.test(x);
function validateIdentity(x){
  if(!x||!identityFields.filter(k=>k!=="quantity").every(k=>str(x[k]))||!/^[A-Z]{2}$/.test(x.destination)||!/^[A-Z]{3}$/.test(x.currency)||!Number.isInteger(x.quantity)||x.quantity<1||x.quantity>100)throw Error("Invalid watch identity");
}
function createWatch(identity,targetMinor,approvedAt){
  validateIdentity(identity);
  if(!price(targetMinor)||!when(approvedAt))throw Error("Invalid explicit watch target");
  return {schemaVersion:1,identity:Object.fromEntries(identityFields.map(k=>[k,identity[k]])),targetMinor,approvedAt:new Date(approvedAt).toISOString(),active:true,observations:[]};
}
function normalizeObservation(identity,o){
  validateIdentity(o);
  if(identityFields.some(k=>o[k]!==identity[k]))throw Error("Observation identity mismatch");
  if(!when(o.checkedAt)||!link(o.sourceUrl)||!["complete","estimated","incomplete"].includes(o.costStatus)||!["in_stock","out_of_stock","unknown"].includes(o.availability)||!["eligible","conditional","excluded"].includes(o.eligibility))throw Error("Invalid observation");
  if(o.costStatus==="incomplete"?o.totalMinor!==null:!price(o.totalMinor))throw Error("Invalid total");
  return {checkedAt:new Date(o.checkedAt).toISOString(),sourceUrl:o.sourceUrl,costStatus:o.costStatus,availability:o.availability,eligibility:o.eligibility,totalMinor:o.totalMinor};
}
function validateWatch(w){
  if(!w||w.schemaVersion!==1||!price(w.targetMinor)||!when(w.approvedAt)||typeof w.active!=="boolean"||!Array.isArray(w.observations)||w.observations.length>5000)throw Error("Invalid watch");
  validateIdentity(w.identity);
  const seen=new Set();
  for(const o of w.observations){
    const n=normalizeObservation(w.identity,{...w.identity,...o});
    if(n.checkedAt!==o.checkedAt||seen.has(n.checkedAt))throw Error("Invalid history timestamp");
    seen.add(n.checkedAt);
  }
}
const signature=o=>JSON.stringify([o.costStatus,o.availability,o.eligibility,o.totalMinor]);
function recordObservation(w,raw,asOf){
  validateWatch(w);
  if(!w.active)throw Error("Watch is paused");
  if(!when(asOf))throw Error("Invalid as-of time");
  const o=normalizeObservation(w.identity,raw);
  if(Date.parse(o.checkedAt)>Date.parse(asOf))throw Error("Future observation");
  const prior=w.observations.find(x=>x.checkedAt===o.checkedAt);
  if(prior){
    if(signature(prior)!==signature(o))throw Error("Conflicting observations at same timestamp");
    return {watch:w,outcome:"unchanged"};
  }
  if(w.observations.length>=5000)throw Error("History full; archive privately before adding");
  return {watch:{...w,observations:[...w.observations,o].sort((a,b)=>a.checkedAt.localeCompare(b.checkedAt))},outcome:"recorded"};
}
const comparable=o=>o.costStatus==="complete"&&o.availability==="in_stock"&&o.eligibility==="eligible";
function summarizeWatch(w,asOf,{maxAgeHours=24,lookbackDays=30,minBaselineDays=5}={}){
  validateWatch(w);
  if(!when(asOf)||!Number.isFinite(maxAgeHours)||maxAgeHours<=0||maxAgeHours>720||!Number.isInteger(lookbackDays)||lookbackDays<1||lookbackDays>365||!Number.isInteger(minBaselineDays)||minBaselineDays<2||minBaselineDays>lookbackDays)throw Error("Invalid summary policy");
  const now=Date.parse(asOf),approved=Date.parse(w.approvedAt);
  const rows=w.observations.filter(o=>Date.parse(o.checkedAt)<=now).sort((a,b)=>a.checkedAt.localeCompare(b.checkedAt));
  const latest=rows[rows.length-1]??null;
  const result={status:"unverified",latest,baselineMedianMinor:null,baselineDays:0,dropPercent:null,observedLowMinor:null,targetReached:false,targetCrossing:false,alertCandidateKey:null};
  if(!w.active){result.status="paused";return result;}
  if(!latest||!comparable(latest)||now-Date.parse(latest.checkedAt)>maxAgeHours*3600000||Date.parse(latest.checkedAt)<approved)return result;
  result.status="current";
  const day=latest.checkedAt.slice(0,10),cutoff=Date.parse(day+"T00:00:00Z")-lookbackDays*86400000;
  const days=new Map();
  // Latest observation of each earlier UTC day wins, even if unavailable.
  for(const o of rows)if(o.checkedAt.slice(0,10)<day&&Date.parse(o.checkedAt)>=cutoff)days.set(o.checkedAt.slice(0,10),o);
  const values=[...days.values()].filter(comparable).map(o=>o.totalMinor).sort((a,b)=>a-b);
  result.baselineDays=values.length;
  result.observedLowMinor=Math.min(latest.totalMinor,...values);
  if(values.length>=minBaselineDays){
    const m=Math.floor(values.length/2);
    result.baselineMedianMinor=values.length%2?values[m]:(values[m-1]+values[m])/2;
    if(result.baselineMedianMinor>0)result.dropPercent=Math.round((1-latest.totalMinor/result.baselineMedianMinor)*10000)/100;
  }
  result.targetReached=latest.totalMinor<=w.targetMinor;
  const prior=rows.slice(0,-1).filter(o=>Date.parse(o.checkedAt)>=approved&&comparable(o)).at(-1);
  // An initial qualifying observation counts once; repeated below-target readings do not.
  result.targetCrossing=result.targetReached&&(!prior||prior.totalMinor>w.targetMinor);
  if(result.targetCrossing)result.alertCandidateKey=JSON.stringify([...identityFields.map(k=>w.identity[k]),w.targetMinor,w.approvedAt,latest.checkedAt]);
  return result;
}
export {createWatch,recordObservation,summarizeWatch};
