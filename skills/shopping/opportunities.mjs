import { assess, validateInventory } from './inventory.mjs';

// Prioritizes problems, not offers. All numeric inputs are user-confirmed or
// explicit estimates; unknown values are null, never silently zero.
const domains=["work","study","home","mobility","clothing","hobbies","daily-routine"];
function evaluateOpportunity(inventory,o){
  validateInventory(inventory);
  if(!o||!domains.includes(o.domain)||typeof o.friction!=="string"||!o.friction.trim()||typeof o.currentSolution!=="string"||!o.currentSolution.trim()||!["confirmed","hypothesis"].includes(o.evidence)||!["solves","partial","insufficient","unknown"].includes(o.noPurchaseAlternative))throw Error("Invalid opportunity");
  for(const [key,max] of [["usesPerWeek",168],["minutesSavedPerUse",1440],["impact",5]]){
    if(o[key]!==null&&(!Number.isFinite(o[key])||o[key]<0||o[key]>max))throw Error("Invalid "+key);
  }
  const gate=assess(inventory,{capability:o.capability,prerequisites:o.prerequisites,incrementalBenefitConfirmed:o.incrementalBenefitConfirmed===true&&o.evidence==="confirmed"});
  const weeklyMinutes=o.usesPerWeek===null||o.minutesSavedPerUse===null?null:o.usesPerWeek*o.minutesSavedPerUse;
  // Explicit heuristic; cap at 120 minutes/week to avoid time dominating.
  const priority=weeklyMinutes===null||o.impact===null?null:Math.round(60*Math.min(weeklyMinutes/120,1)+40*o.impact/5);
  let decision,reasons;
  if(gate.decision==="exclude"){decision="exclude";reasons=gate.reasons;}
  else if(o.noPurchaseAlternative==="solves"){decision="no_purchase";reasons=["existing_or_free_solution"];}
  else if(gate.decision==="conditional"||o.noPurchaseAlternative==="unknown"||priority===null){decision="conditional";reasons=[...gate.reasons,...(o.noPurchaseAlternative==="unknown"?["free_alternative_unverified"]:[]),...(priority===null?["impact_unverified"]:[])];}
  else if(priority===0){decision="no_purchase";reasons=["no_measurable_benefit"];}
  else {decision="research";reasons=[];}
  return {capability:o.capability,domain:o.domain,friction:o.friction,currentSolution:o.currentSolution,decision,reasons,weeklyMinutes,priority,evidence:o.evidence};
}
function rankOpportunities(inventory,opportunities,limit=5){
  validateInventory(inventory);
  if(!Array.isArray(opportunities)||opportunities.length>100||!Number.isInteger(limit)||limit<0||limit>20)throw Error("Invalid opportunity batch or limit");
  const evaluated=opportunities.map(o=>evaluateOpportunity(inventory,o));
  const groups=new Map();
  for(const row of evaluated){
    const list=groups.get(row.capability)??[];list.push(row);groups.set(row.capability,list);
  }
  const order=(a,b)=>(b.priority??-1)-(a.priority??-1)||a.capability.localeCompare(b.capability)||a.friction.localeCompare(b.friction);
  const result={research:[],conditional:[],noPurchase:[],excluded:[]};
  for(const rows of groups.values()){
    // Conservative: a conflicting alternative or exclusion needs review,
    // never silently promote a duplicate into the research shortlist.
    const decisions=new Set(rows.map(r=>r.decision));
    if(decisions.size>1){result.conditional.push({...rows.slice().sort(order)[0],decision:"conditional",reasons:["conflicting_capability_assessments"]});continue;}
    const row=rows.slice().sort(order)[0];
    result[({research:"research",conditional:"conditional",no_purchase:"noPurchase",exclude:"excluded"})[row.decision]].push(row);
  }
  for(const key of Object.keys(result))result[key].sort(order);
  const totalResearch=result.research.length;
  result.research=result.research.slice(0,limit);
  return {...result,totalResearch};
}
export { evaluateOpportunity, rankOpportunities };
