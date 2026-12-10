import {assess} from './inventory.mjs';
import {rankOpportunities} from './opportunities.mjs';
import {compareOffers} from './offers.mjs';
import {compareMarkets} from './market-comparison.mjs';
import {planWishlist,validateWishlist} from './wishlist.mjs';
import {recordObservation,summarizeWatch} from './price-history.mjs';

const sameKeys=(a,b)=>["marketplace","seller","productKey","variantKey","destination","quantity"].every(k=>a[k]===b[k]);
const validTime=x=>typeof x==="string"&&Number.isFinite(Date.parse(x));
const sameTime=(a,b)=>validTime(a)&&validTime(b)&&Date.parse(a)===Date.parse(b);
const id=x=>typeof x==="string"&&/^[a-z0-9][a-z0-9-]{0,79}$/.test(x);

// Providers return structured evidence bundles, not unverified search hits.
// No raw user context or inventory is sent to the provider.
async function runResearch({inventory,opportunities,jobs,providers=[],asOf,limit=5,wishlist=null}){
  if(!validTime(asOf)||!Array.isArray(jobs)||jobs.length>20||jobs.some(j=>!j||!id(j.capability)||!j.request||!j.policy)||new Set(jobs.map(j=>j.capability)).size!==jobs.length||!Array.isArray(providers)||providers.length>10||providers.some(p=>!p||!id(p.id)||typeof p.search!=="function")||new Set(providers.map(p=>p.id)).size!==providers.length)throw Error("Invalid session");
  if(wishlist!==null)validateWishlist(wishlist);
  const discovery=rankOpportunities(inventory,opportunities,limit);
  const results=[],rechecks=[];
  for(const need of discovery.research){
    const job=jobs.find(j=>j.capability===need.capability);
    if(!job){results.push({capability:need.capability,status:"missing_job"});continue;}
    const source=opportunities.filter(o=>o.capability===need.capability);
    const prerequisites=[...new Set([...source.flatMap(o=>o.prerequisites),...(job.request.prerequisites??[])])];
    const request={...job.request,prerequisites,incrementalBenefitConfirmed:true};
    const policy=job.policy;
    if(request.capability!==need.capability||!sameTime(request.asOf,asOf)||!sameTime(policy.cost?.asOf,asOf)||!sameTime(policy.trust?.asOf,asOf)){results.push({capability:need.capability,status:"invalid_job"});continue;}
    try{compareOffers(inventory,request,[]);compareMarkets(inventory,request,[],policy);}catch{results.push({capability:need.capability,status:"invalid_job"});continue;}
    const gate=assess(inventory,{capability:need.capability,prerequisites,incrementalBenefitConfirmed:true});
    if(gate.decision!=="eligible_for_research"){results.push({capability:need.capability,status:"blocked",gate});continue;}
    const entries=[],reports=[];
    if(job.entries!==undefined){
      if(!Array.isArray(job.entries)||job.entries.length>500){results.push({capability:need.capability,status:"invalid_evidence"});continue;}
      entries.push(...job.entries);
    }
    for(const p of providers){
      try{
        const rows=await p.search({query:request.query,variantKey:request.variantKey,destination:request.destination,currency:request.currency,quantity:request.quantity});
        if(!Array.isArray(rows)||rows.length>50||entries.length+rows.length>500)throw Error("Invalid provider response");
        entries.push(...rows);reports.push({id:p.id,status:"ok",count:rows.length});
      }catch{reports.push({id:p.id,status:"unavailable"});}
    }
    let comparison;
    try{comparison=compareMarkets(inventory,request,entries,policy);}catch{results.push({capability:need.capability,status:"invalid_evidence",providers:reports});continue;}
    const available=job.entries!==undefined||reports.some(r=>r.status==="ok");
    results.push({capability:need.capability,status:!available?"unavailable":comparison.preferred?"candidate":"no_verified_candidate",providers:reports,comparison});
    for(const item of wishlist?.items??[]){
      if(item.capability===need.capability&&item.status==="approved")rechecks.push({id:item.id,request,policy,entries});
    }
  }
  const basket=wishlist===null?null:planWishlist(wishlist,inventory,rechecks,asOf);
  return {asOf,discovery,results,basket,scope:"research_and_proposal_only"};
}
// Record only an exact eligible candidate with a separately confirmed price
// context. A missing or unverified price never generates an alert.
function observeWatchFromSession(watch,session,context){
  if(!context||context.pricingContext!==watch.identity.pricingContext||context.confirmed!==true)throw Error("Price context unverified");
  const offers=session.results.flatMap(r=>r.status==="candidate"?[...r.comparison.domestic,...r.comparison.international]:[]);
  const matches=offers.filter(o=>sameKeys(o,watch.identity)&&o.cost.currency===watch.identity.currency);
  if(matches.length!==1)return {watch,outcome:"unverified",summary:null};
  const o=matches[0];
  const update=recordObservation(watch,{...watch.identity,checkedAt:o.checkedAt,sourceUrl:o.evidenceUrl,costStatus:"complete",availability:"in_stock",eligibility:"eligible",totalMinor:o.cost.totalMinor},session.asOf);
  return {...update,summary:summarizeWatch(update.watch,session.asOf)};
}
export {runResearch,observeWatchFromSession};
