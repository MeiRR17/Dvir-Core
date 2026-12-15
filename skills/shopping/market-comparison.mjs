import {compareOffers} from './offers.mjs';
import {evaluateSeller} from './seller-trust.mjs';
import {calculateLandedCost} from './landed-cost.mjs';

// Compare like-for-like purchase routes. Domestic is based on documented
// fulfillment and service terms, not a Hebrew website or seller name.
const keys=["marketplace","seller","productKey","variantKey","destination","currency","quantity"];
const same=(a,b)=>keys.every(k=>a[k]===b[k]);
const nonnegative=x=>Number.isSafeInteger(x)&&x>=0;
const validCountry=x=>typeof x==="string"&&/^[A-Z]{2}$/.test(x);
const dated=x=>typeof x==="string"&&Number.isFinite(Date.parse(x));
const link=x=>typeof x==="string"&&/^https:\/\/(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63}(?:[/?#][^\s\\]*)?$/i.test(x);
function compareMarkets(inventory,request,entries,policy){
  if(!Array.isArray(entries)||entries.length>500||!policy||!dated(request.asOf)||!policy.cost||!policy.trust||Date.parse(policy.cost.asOf)!==Date.parse(request.asOf)||Date.parse(policy.trust.asOf)!==Date.parse(request.asOf)||policy.cost.targetCurrency!==policy.targetCurrency||!["maxDeliveryDays","minWarrantyMonths","maxLocalPremiumMinor"].every(k=>policy[k]===null||nonnegative(policy[k]))||typeof policy.requireLocalReturns!=="boolean")throw Error("Invalid market comparison policy");
  if(entries.some(e=>!e||!e.offer))throw Error("Invalid entry");
  // Compare source-currency observations individually, then use landed-cost
  // conversion into a common target currency. Duplicate identities are
  // resolved by latest observation within each source currency.
  const currencies=[...new Set(entries.map(e=>e.offer.currency))];
  if(!currencies.length)compareOffers(inventory,request,[]);
  const result={domestic:[],international:[],conditional:[],excluded:[],invalidCount:0};
  for(const currency of currencies){
    const group=entries.filter(e=>e.offer.currency===currency);
    const compared=compareOffers(inventory,{...request,currency},group.map(e=>e.offer));
    result.invalidCount+=compared.invalidCount;
    result.conditional.push(...compared.conditional);
    result.excluded.push(...compared.excluded);
    for(const offer of compared.comparable){
      const matches=group.filter(e=>same(e.offer,offer)&&Date.parse(e.offer.checkedAt)===Date.parse(offer.checkedAt));
      const e=matches[0];
      if(matches.length>1&&matches.some(x=>JSON.stringify([x.service,x.trust,x.cost])!==JSON.stringify([e.service,e.trust,e.cost]))){result.conditional.push({...offer,reasons:["conflicting_market_evidence"]});continue}
      const trust=evaluateSeller(offer,e.trust,policy.trust);
      if(trust.decision!=="eligible_for_cost_review"){result[trust.decision==="exclude"?"excluded":"conditional"].push({...offer,reasons:trust.reasons});continue}
      const cost=calculateLandedCost(offer,e.cost,policy.cost);
      if(cost.decision!=="complete"){result[cost.decision==="exclude"?"excluded":"conditional"].push({...offer,cost,reasons:["cost_"+cost.decision]});continue}
      const s=e.service, reasons=[];
      const age=s&&dated(s.checkedAt)?(Date.parse(request.asOf)-Date.parse(s.checkedAt))/3600000:Infinity;
      if(!s||!same(s,offer)||!link(s.sourceUrl)||age<0||age>request.maxAgeHours||!validCountry(s.shipFrom)||!validCountry(s.sellerCountry)||!validCountry(s.returnCountry)||!(s.warrantyMonths===null||nonnegative(s.warrantyMonths))||!(s.deliveryMaxDays===null||nonnegative(s.deliveryMaxDays))){result.conditional.push({...offer,cost,reasons:["service_evidence_missing_or_invalid"]});continue}
      const route=s.shipFrom===request.destination&&s.sellerCountry===request.destination?"domestic":"international";
      if(policy.maxDeliveryDays!==null&&s.deliveryMaxDays===null)reasons.push("delivery_unknown");
      if(policy.minWarrantyMonths!==null&&s.warrantyMonths===null)reasons.push("warranty_unknown");
      const hard=[];
      if(policy.maxDeliveryDays!==null&&s.deliveryMaxDays!==null&&s.deliveryMaxDays>policy.maxDeliveryDays)hard.push("delivery_limit");
      if(policy.minWarrantyMonths!==null&&s.warrantyMonths!==null&&s.warrantyMonths<policy.minWarrantyMonths)hard.push("warranty_limit");
      if(policy.requireLocalReturns&&s.returnCountry!==request.destination)hard.push("local_returns_required");
      const row={...offer,route,cost,trust,service:s,reasons:hard.length?hard:reasons};
      result[hard.length?"excluded":reasons.length?"conditional":route].push(row);
    }
  }
  const order=(a,b)=>a.cost.totalMinor-b.cost.totalMinor||a.seller.localeCompare(b.seller)||a.productKey.localeCompare(b.productKey);
  result.domestic.sort(order);result.international.sort(order);
  const local=result.domestic[0]??null,foreign=result.international[0]??null;
  const premiumMinor=local&&foreign?local.cost.totalMinor-foreign.cost.totalMinor:null;
  const localServiceAdvantage=local&&foreign?{
    faster:local.service.deliveryMaxDays===null||foreign.service.deliveryMaxDays===null?null:local.service.deliveryMaxDays<foreign.service.deliveryMaxDays,
    longerWarranty:local.service.warrantyMonths===null||foreign.service.warrantyMonths===null?null:local.service.warrantyMonths>foreign.service.warrantyMonths,
    localReturns:local.service.returnCountry===request.destination&&foreign.service.returnCountry!==request.destination
  }:null;
  const cheapest=!local?foreign:!foreign?local:premiumMinor<=0?local:foreign;
  // Do not monetize convenience without an explicit user premium ceiling.
  const preferred=local&&foreign&&premiumMinor>0&&policy.maxLocalPremiumMinor!==null&&premiumMinor<=policy.maxLocalPremiumMinor&&Object.values(localServiceAdvantage).includes(true)?local:cheapest;
  return {...result,local,foreign,premiumMinor,localServiceAdvantage,cheapest,preferred,scope:"among_verified_candidates_only"};
}
export {compareMarkets};
