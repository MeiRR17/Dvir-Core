import { assess, validateInventory } from './inventory.mjs';
const nonempty=x=>typeof x==="string"&&x.trim().length>0;
const offerKey=x=>nonempty(x)&&/^[a-z0-9][a-z0-9-]{0,79}$/.test(x);
const isoCountry=x=>typeof x==="string"&&/^[A-Z]{2}$/.test(x);
const isoCurrency=x=>typeof x==="string"&&/^[A-Z]{3}$/.test(x);
const stamp=x=>typeof x==="string"&&Number.isFinite(Date.parse(x));
const money=x=>x===null||(Number.isSafeInteger(x)&&x>=0&&x<=1e12);
const qty=x=>Number.isSafeInteger(x)&&x>=1&&x<=100;
const exact=x=>["exact_variant","checkout"].includes(x);
// Intentionally conservative HTTPS link validation, not a network fetch.
function safeLink(x){return typeof x==="string"&&/^https:\/\/(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63}(?:[/?#][^\s\\]*)?$/i.test(x)&&!/[\x00-\x20\x7f]/.test(x);}
function normalizeOffer(o){
  if(!o||!offerKey(o.productKey)||!offerKey(o.capability)||![o.marketplace,o.seller,o.title].every(nonempty)||!safeLink(o.url)||!safeLink(o.evidenceUrl)||!stamp(o.checkedAt)||!isoCountry(o.destination)||!isoCurrency(o.currency)||!["starting","exact_variant","checkout","unknown"].includes(o.priceKind)||!money(o.unitPriceMinor)||!money(o.shippingMinor)||!qty(o.quantity)||!(o.variantKey===null||offerKey(o.variantKey))||!["verified","incompatible","unknown"].includes(o.compatibility)||!["in_stock","out_of_stock","unknown"].includes(o.availability))throw Error("Invalid offer");
  if(exact(o.priceKind)&&(!o.variantKey||o.unitPriceMinor===null))throw Error("Exact price requires variant");
  if(o.priceKind==="unknown"&&o.unitPriceMinor!==null)throw Error("Unknown price must be null");
  const subtotalMinor=exact(o.priceKind)?o.unitPriceMinor*o.quantity:null;
  const knownTotalMinor=subtotalMinor===null||o.shippingMinor===null?null:subtotalMinor+o.shippingMinor;
  const fields=["productKey","capability","marketplace","seller","title","url","evidenceUrl","checkedAt","destination","currency","priceKind","variantKey","quantity","unitPriceMinor","shippingMinor","compatibility","availability"];
  return {...Object.fromEntries(fields.map(k=>[k,o[k]])),subtotalMinor,knownTotalMinor};
}
function validateSearch(r){
  if(!r||!offerKey(r.capability)||!nonempty(r.query)||!isoCountry(r.destination)||!isoCurrency(r.currency)||!offerKey(r.variantKey)||!qty(r.quantity)||!Array.isArray(r.prerequisites)||!r.prerequisites.every(offerKey)||!stamp(r.asOf)||!Number.isFinite(r.maxAgeHours)||r.maxAgeHours<=0||r.maxAgeHours>720)throw Error("Invalid request");
}
function compareOffers(inventory,r,raw){
  validateInventory(inventory);validateSearch(r);
  if(!Array.isArray(raw)||raw.length>500)throw Error("Invalid offer batch");
  const result={comparable:[],conditional:[],excluded:[],invalidCount:0},groups=new Map();
  for(const row of raw){
    let o;try{o=normalizeOffer(row)}catch{result.invalidCount++;continue}
    const id=JSON.stringify([o.marketplace,o.seller,o.productKey,o.variantKey,o.destination,o.currency,o.quantity,o.capability]);
    const rows=groups.get(id)??[];rows.push(o);groups.set(id,rows);
  }
  for(const rows of groups.values()){
    const o=rows.slice().sort((a,b)=>Date.parse(b.checkedAt)-Date.parse(a.checkedAt))[0];
    const signature=x=>JSON.stringify([x.unitPriceMinor,x.shippingMinor,x.priceKind,x.compatibility,x.availability]);
    const conflict=rows.some(x=>Date.parse(x.checkedAt)===Date.parse(o.checkedAt)&&signature(x)!==signature(o));
    const gate=assess(inventory,{capability:r.capability,productKey:o.productKey,prerequisites:r.prerequisites,incrementalBenefitConfirmed:r.incrementalBenefitConfirmed===true});
    const hard=[...(gate.decision==="exclude"?gate.reasons:[]),...(o.capability!==r.capability?["wrong_capability"]:[]),...(o.compatibility==="incompatible"?["incompatible"]:[]),...(o.availability==="out_of_stock"?["out_of_stock"]:[])];
    if(hard.length){result.excluded.push({...o,reasons:hard});continue}
    const age=(Date.parse(r.asOf)-Date.parse(o.checkedAt))/3600000;
    const reasons=[...(gate.decision==="conditional"?gate.reasons:[]),...(conflict?["conflicting_observations"]:[]),...(age<0||age>r.maxAgeHours?["stale_or_future"]:[]),...(o.variantKey!==r.variantKey?["variant_mismatch"]:[]),...(o.quantity!==r.quantity?["quantity_mismatch"]:[]),...(o.destination!==r.destination?["destination_mismatch"]:[]),...(o.currency!==r.currency?["currency_mismatch"]:[]),...(!exact(o.priceKind)?["exact_price_missing"]:[]),...(o.knownTotalMinor===null?["price_or_shipping_missing"]:[]),...(o.compatibility!=="verified"?["compatibility_unverified"]:[]),...(o.availability!=="in_stock"?["availability_unverified"]:[])];
    result[reasons.length?"conditional":"comparable"].push({...o,reasons});
  }
  result.comparable.sort((a,b)=>a.knownTotalMinor-b.knownTotalMinor||a.productKey.localeCompare(b.productKey)||a.seller.localeCompare(b.seller));
  return result;
}
async function searchOffers(inventory,r,providers){
  validateInventory(inventory);validateSearch(r);
  if(!Array.isArray(providers)||providers.length>10||providers.some(p=>!p||!offerKey(p.id)||typeof p.search!=="function")||new Set(providers.map(p=>p.id)).size!==providers.length)throw Error("Invalid providers");
  const gate=assess(inventory,{capability:r.capability,prerequisites:r.prerequisites,incrementalBenefitConfirmed:r.incrementalBenefitConfirmed===true});
  if(gate.decision!=="eligible_for_research")return {status:"blocked",gate,providers:[],comparable:[],conditional:[],excluded:[],invalidCount:0};
  const observations=[],reports=[];
  for(const p of providers){
    try{
      const rows=await p.search({query:r.query,capability:r.capability,variantKey:r.variantKey,destination:r.destination,currency:r.currency,quantity:r.quantity});
      if(!Array.isArray(rows)||rows.length>50)throw Error("Invalid provider response");
      observations.push(...rows);reports.push({id:p.id,status:"ok",count:rows.length});
    }catch{reports.push({id:p.id,status:"unavailable"});}
  }
  return {status:reports.some(x=>x.status==="ok")?"searched":"unavailable",gate,providers:reports,...compareOffers(inventory,r,observations)};
}
export {normalizeOffer,compareOffers,searchOffers};
