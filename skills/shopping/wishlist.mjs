import {compareMarkets} from './market-comparison.mjs';

const key=x=>typeof x==="string"&&/^[a-z0-9][a-z0-9-]{0,79}$/.test(x);
const text=x=>typeof x==="string"&&x.trim().length>0&&x.length<=200;
const amount=x=>Number.isSafeInteger(x)&&x>=0&&x<=1e12;
const date=x=>typeof x==="string"&&Number.isFinite(Date.parse(x));
const states=["draft","approved","deferred","removed","purchased"];
const idFields=["marketplace","seller","productKey","variantKey","destination","quantity"];
const matches=(a,b)=>idFields.every(k=>a[k]===b[k]);
function validateIdentity(x){
  if(!x||!text(x.marketplace)||!text(x.seller)||!key(x.productKey)||!key(x.variantKey)||!/^[A-Z]{2}$/.test(x.destination)||!Number.isInteger(x.quantity)||x.quantity<1||x.quantity>100)throw Error("Invalid exact offer identity");
}
function createWishlist(currency,budgetMinor){
  if(typeof currency!=="string"||!/^[A-Z]{3}$/.test(currency)||!(budgetMinor===null||amount(budgetMinor)))throw Error("Invalid budget");
  return {schemaVersion:1,currency,budgetMinor,items:[]};
}
function validateWishlist(w){
  if(!w||w.schemaVersion!==1||!Array.isArray(w.items)||w.items.length>200)throw Error("Invalid wishlist");
  createWishlist(w.currency,w.budgetMinor);
  const seen=new Set(),active=new Set();
  for(const item of w.items){
    if(!item||!key(item.id)||!key(item.capability)||!states.includes(item.status)||!Number.isInteger(item.priority)||item.priority<1||item.priority>5||!date(item.updatedAt)||!date(item.createdAt)||Date.parse(item.updatedAt)<Date.parse(item.createdAt)||seen.has(item.id))throw Error("Invalid wishlist item");
    validateIdentity(item.identity);seen.add(item.id);
    if(["draft","approved"].includes(item.status)){if(active.has(item.capability))throw Error("Duplicate active capability");active.add(item.capability);}
    if(item.status==="approved"&&(!amount(item.ceilingMinor)||!date(item.approvedAt)||Date.parse(item.approvedAt)>Date.parse(item.updatedAt)||Date.parse(item.approvedAt)<Date.parse(item.createdAt)))throw Error("Invalid approval");
    if(item.status==="purchased"&&!amount(item.paidMinor))throw Error("Missing actual paid amount");
  }
  return w;
}
function addDraft(w,input,at){
  validateWishlist(w);
  if(!input||!key(input.id)||!key(input.capability)||!Number.isInteger(input.priority)||input.priority<1||input.priority>5||!date(at)||w.items.some(x=>x.id===input.id))throw Error("Invalid or duplicate draft");
  validateIdentity(input.identity);
  const item={id:input.id,capability:input.capability,priority:input.priority,identity:Object.fromEntries(idFields.map(k=>[k,input.identity[k]])),status:"draft",createdAt:new Date(at).toISOString(),updatedAt:new Date(at).toISOString()};
  return validateWishlist({...w,items:[...w.items,item]});
}
function updateWishlist(w,event){
  validateWishlist(w);
  if(!event||event.source!=="explicit_user"||!key(event.id)||!date(event.at)||!["approve","defer","remove","reopen","record_purchase","priority"].includes(event.action))throw Error("Explicit user event required");
  const old=w.items.find(x=>x.id===event.id);
  if(!old||Date.parse(event.at)<=Date.parse(old.updatedAt))throw Error("Unknown item or stale event");
  if(["removed","purchased"].includes(old.status))throw Error("Terminal item");
  let next={...old,updatedAt:new Date(event.at).toISOString()};
  if(event.action==="approve"){
    if(!["draft","approved"].includes(old.status)||!amount(event.ceilingMinor))throw Error("Invalid approval");
    next={...next,status:"approved",ceilingMinor:event.ceilingMinor,approvedAt:next.updatedAt};
  }else if(event.action==="priority"){
    if(!Number.isInteger(event.priority)||event.priority<1||event.priority>5)throw Error("Invalid priority");
    next.priority=event.priority;
  }else if(event.action==="record_purchase"){
    if(!amount(event.paidMinor)||event.currency!==w.currency)throw Error("Explicit actual paid amount and currency required");
    next={...next,status:"purchased",paidMinor:event.paidMinor};
  }else{
    if(event.action==="reopen"&&old.status!=="deferred")throw Error("Only deferred items can reopen");
    next.status={defer:"deferred",remove:"removed",reopen:"draft"}[event.action];
  }
  if(next.status!=="approved"){delete next.ceilingMinor;delete next.approvedAt;}
  return validateWishlist({...w,items:w.items.map(x=>x.id===next.id?next:x)});
}
function setBudget(w,event){
  validateWishlist(w);
  if(!event||event.source!=="explicit_user"||!(event.budgetMinor===null||amount(event.budgetMinor)))throw Error("Explicit budget required");
  return {...w,budgetMinor:event.budgetMinor};
}
function planWishlist(w,inventory,rechecks,asOf){
  validateWishlist(w);
  if(!date(asOf)||!Array.isArray(rechecks)||rechecks.length>200||new Set(rechecks.map(x=>x?.id)).size!==rechecks.length)throw Error("Invalid rechecks");
  const purchasedMinor=w.items.filter(x=>x.status==="purchased").reduce((s,x)=>s+x.paidMinor,0);
  let remainingMinor=w.budgetMinor===null?null:w.budgetMinor-purchasedMinor;
  const result={selected:[],held:[],excluded:[],purchasedMinor,remainingMinor,proposedMinor:0,currency:w.currency,scope:"proposal_only"};
  const items=w.items.filter(x=>["draft","approved"].includes(x.status)).sort((a,b)=>b.priority-a.priority||a.createdAt.localeCompare(b.createdAt)||a.id.localeCompare(b.id));
  for(const item of items){
    if(item.status!=="approved"){result.held.push({id:item.id,reason:"approval_missing"});continue;}
    if(Date.parse(item.approvedAt)>Date.parse(asOf)){result.held.push({id:item.id,reason:"future_approval"});continue;}
    const check=rechecks.find(x=>x.id===item.id);
    if(!check||!check.request||!check.policy||!Array.isArray(check.entries)||Date.parse(check.request.asOf)!==Date.parse(asOf)||check.request.capability!==item.capability||check.request.variantKey!==item.identity.variantKey||check.request.destination!==item.identity.destination||check.request.quantity!==item.identity.quantity||check.policy.targetCurrency!==w.currency){result.held.push({id:item.id,reason:"current_recheck_missing_or_mismatched"});continue;}
    const rows=check.entries.filter(e=>e?.offer&&matches(e.offer,item.identity));
    const comparison=compareMarkets(inventory,check.request,rows,check.policy);
    const candidate=comparison.preferred;
    if(!candidate){result[comparison.excluded.length&&!comparison.conditional.length?"excluded":"held"].push({id:item.id,reason:"eligibility_not_verified"});continue;}
    const total=candidate.cost.totalMinor;
    if(total>item.ceilingMinor){result.held.push({id:item.id,reason:"approval_ceiling_exceeded",totalMinor:total});continue;}
    if(remainingMinor===null){result.held.push({id:item.id,reason:"budget_not_set",totalMinor:total});continue;}
    if(total>remainingMinor){result.held.push({id:item.id,reason:"aggregate_budget_limit",totalMinor:total});continue;}
    result.selected.push({id:item.id,capability:item.capability,identity:item.identity,totalMinor:total});
    remainingMinor-=total;result.proposedMinor+=total;
  }
  result.remainingMinor=remainingMinor;
  return result;
}
export {createWishlist,validateWishlist,addDraft,updateWishlist,setBudget,planWishlist};
