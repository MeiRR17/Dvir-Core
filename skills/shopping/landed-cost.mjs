import {normalizeOffer} from './offers.mjs';

// Amounts in integer minor units. No jurisdiction-specific tax rates are built in.
const costFields=["prepaidTax","deliveryTax","mandatoryFees","discount"];
const validAmount=x=>Number.isSafeInteger(x)&&x>=0&&x<=1e12;
const costDate=x=>typeof x==="string"&&Number.isFinite(Date.parse(x));
const costCurrency=x=>typeof x==="string"&&/^[A-Z]{3}$/.test(x);
const costLink=x=>typeof x==="string"&&/^https:\/\/(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63}(?:[/?#][^\s\\]*)?$/i.test(x);
const costIdentity=["productKey","marketplace","seller","variantKey","destination","currency","quantity"];
function calculateLandedCost(raw,record,policy){
  const o=normalizeOffer(raw);
  if(!policy||!costCurrency(policy.targetCurrency)||!costDate(policy.asOf)||!Number.isFinite(policy.maxAgeHours)||policy.maxAgeHours<=0||policy.maxAgeHours>720||!(policy.budgetMinor===null||validAmount(policy.budgetMinor)))throw Error("Invalid cost policy");
  const reasons=[],missing=[],estimated=[];
  const current=t=>costDate(t)&&Date.parse(t)<=Date.parse(policy.asOf)&&Date.parse(policy.asOf)-Date.parse(t)<=policy.maxAgeHours*3600000;
  const evidence=f=>costLink(f.sourceUrl)&&costDate(f.checkedAt)&&typeof f.basis==="string"&&f.basis.trim().length>0;
  const blank=()=>({decision:"conditional",totalMinor:null,knownSubtotalMinor:null,budgetStatus:"unknown",currency:policy.targetCurrency,missing:[],estimated:[],reasons});
  if(!record||costIdentity.some(k=>record[k]!==o[k])){reasons.push("cost_evidence_identity_missing_or_mismatched");return blank();}
  if(o.subtotalMinor===null){missing.push("exact_item_price");}
  if(o.shippingMinor===null)missing.push("shipping");
  if(!current(o.checkedAt))missing.push("current_offer");
  if(o.compatibility!=="verified"||o.availability!=="in_stock")reasons.push("offer_not_ready");
  if(!record.components||typeof record.components!=="object")throw Error("Invalid components");
  function component(name,f){
    if(!f||f.status==="unknown"){missing.push(name);return 0;}
    if(!["included","none","additional"].includes(f.status)||!["confirmed","estimated"].includes(f.confidence)||!evidence(f)||!validAmount(f.amountMinor)||(f.status==="none"&&f.amountMinor!==0))throw Error("Invalid "+name);
    if(!current(f.checkedAt)){missing.push(name);return 0;}
    if(name==="discount"&&f.confidence!=="confirmed"){missing.push(name);return 0;}
    if(f.confidence==="estimated")estimated.push(name);
    return f.status==="additional"?f.amountMinor:0;
  }
  const values=Object.fromEntries(costFields.map(k=>[k,component(k,record.components[k])]));
  const base=(o.subtotalMinor??0)+(o.shippingMinor??0)+values.prepaidTax+values.deliveryTax+values.mandatoryFees;
  if(values.discount>base)throw Error("Discount exceeds known charges");
  const sourceKnownMinor=base-values.discount;
  let converted=null;
  if(o.currency===policy.targetCurrency){converted=sourceKnownMinor;}
  else{
    const fx=record.fx;
    if(!fx||!current(fx.checkedAt)){missing.push("exchange_rate");}
    else{
      if(fx.from!==o.currency||fx.to!==policy.targetCurrency||!evidence(fx)||!["confirmed","estimated"].includes(fx.confidence)||!Number.isSafeInteger(fx.numerator)||!Number.isSafeInteger(fx.denominator)||fx.numerator<=0||fx.denominator<=0||fx.numerator>1e9||fx.denominator>1e9)throw Error("Invalid exchange rate");
      // Rational target minor units per source minor unit; round half up.
      const n=BigInt(sourceKnownMinor)*BigInt(fx.numerator),d=BigInt(fx.denominator);
      const rounded=(2n*n+d)/(2n*d);
      if(rounded>BigInt(Number.MAX_SAFE_INTEGER))throw Error("Converted amount too large");
      converted=Number(rounded);
      if(fx.confidence==="estimated")estimated.push("exchange_rate");
    }
  }
  const cardFee=component("cardFee",record.cardFee);
  const knownSubtotalMinor=converted===null?null:converted+cardFee;
  if(knownSubtotalMinor!==null&&!Number.isSafeInteger(knownSubtotalMinor))throw Error("Total too large");
  const totalMinor=missing.length===0&&reasons.length===0?knownSubtotalMinor:null;
  const budgetStatus=policy.budgetMinor===null?"not_set":totalMinor===null?"unknown":totalMinor>policy.budgetMinor?"over":"within";
  const decision=budgetStatus==="over"?(estimated.length?"estimated_over_budget":"exclude"):totalMinor===null?"conditional":estimated.length?"estimated":"complete";
  return {decision,totalMinor,knownSubtotalMinor,sourceKnownMinor,budgetStatus,currency:policy.targetCurrency,missing,estimated,reasons,components:values,cardFeeMinor:cardFee};
}
export {calculateLandedCost};
