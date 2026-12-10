// Evidence evaluation, not independent verification or a fraud probability.
const levels=["strong","adequate","weak","unknown"];
const weights={sellerHistory:25,reviewEvidence:35,returnPolicy:25,warranty:15};
const points={strong:10,adequate:6,weak:2};
const nonblank=x=>typeof x==="string"&&x.trim().length>0;
const dateValue=x=>typeof x==="string"&&Number.isFinite(Date.parse(x));
const evidenceLink=x=>typeof x==="string"&&/^https:\/\/(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63}(?:[/?#][^\s\\]*)?$/i.test(x)&&!/[\x00-\x20\x7f]/.test(x);
const risks=["counterfeit_confirmed","unsafe_confirmed","counterfeit_suspected","safety_concern","review_manipulation_suspected","material_quality_complaints","seller_identity_conflict"];
function validateFact(f){
  if(!f||!levels.includes(f.level))throw Error("Invalid evidence factor");
  if(f.level!=="unknown"&&(!evidenceLink(f.sourceUrl)||!dateValue(f.checkedAt)||!nonblank(f.basis)))throw Error("Evidence required for nonunknown factor");
}
function evaluateSeller(offer,e,policy){
  if(!offer||![offer.productKey,offer.marketplace,offer.seller,offer.variantKey,offer.destination].every(nonblank))throw Error("Exact offer identity required");
  if(!policy||!dateValue(policy.asOf)||!Number.isFinite(policy.maxAgeDays)||policy.maxAgeDays<=0||policy.maxAgeDays>365||typeof policy.requiresAuthenticity!=="boolean"||typeof policy.requiresSafetyEvidence!=="boolean")throw Error("Invalid trust policy");
  if(!e)return {decision:"conditional",score:null,coverage:0,reasons:["evidence_missing"]};
  if(["productKey","marketplace","seller","variantKey","destination"].some(k=>e[k]!==offer[k]))return {decision:"conditional",score:null,coverage:0,reasons:["evidence_identity_mismatch"]};
  if(!e.factors||!Array.isArray(e.risks)||e.risks.length>50||!["verified","unknown","not_applicable"].includes(e.authenticity?.status)||!["verified","unknown","not_applicable"].includes(e.safety?.status))throw Error("Invalid evidence");
  const current=f=>{const age=(Date.parse(policy.asOf)-Date.parse(f.checkedAt))/86400000;return dateValue(f.checkedAt)&&age>=0&&age<=policy.maxAgeDays;};
  const observed=f=>evidenceLink(f.sourceUrl)&&nonblank(f.basis)&&dateValue(f.checkedAt);
  for(const f of [e.authenticity,e.safety])if(f.status==="verified"&&!observed(f))throw Error("Verified claim requires evidence");
  for(const r of e.risks)if(!r||!risks.includes(r.type)||!observed(r))throw Error("Risk requires evidence");
  const hard=e.risks.filter(r=>["counterfeit_confirmed","unsafe_confirmed"].includes(r.type)).map(r=>r.type);
  const caution=e.risks.filter(r=>!hard.includes(r.type)).map(r=>r.type);
  // Old safety/counterfeit findings are never automatically cleared by elapsed time.
  const reasons=[...new Set(caution)];
  if(policy.requiresAuthenticity&&!(e.authenticity.status==="verified"&&current(e.authenticity)))reasons.push("authenticity_unverified");
  if(policy.requiresSafetyEvidence&&!(e.safety.status==="verified"&&current(e.safety)))reasons.push("safety_unverified");
  let coverage=0,weighted=0;const effective={};
  for(const [name,weight] of Object.entries(weights)){
    const f=e.factors[name]??{level:"unknown"};validateFact(f);
    let level=f.level;
    if(level!=="unknown"&&!current(f))level="unknown";
    // Ratings and counts alone are insufficient; product reviews must match the variant.
    if(name==="reviewEvidence"&&level!=="unknown"&&(f.variantMatched!==true||f.substantiveReviews!==true))level="unknown";
    effective[name]=level;
    if(level!=="unknown"){coverage+=weight;weighted+=weight*points[level]/10;}
  }
  const score=coverage?Math.round(weighted/coverage*100):null;
  if(coverage<75)reasons.push("insufficient_evidence_coverage");
  if(effective.returnPolicy==="unknown")reasons.push("return_policy_unverified");
  if(effective.returnPolicy==="weak")reasons.push("weak_return_policy");
  if(effective.reviewEvidence==="weak")reasons.push("weak_review_evidence");
  if(effective.sellerHistory==="weak")reasons.push("weak_seller_history");
  if(score!==null&&score<60)reasons.push("low_evidence_score");
  const decision=hard.length?"exclude":reasons.length?"conditional":"eligible_for_cost_review";
  return {decision,score,coverage,effective,reasons:[...new Set([...hard,...reasons])]};
}
export {evaluateSeller};
