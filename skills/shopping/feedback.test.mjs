import {test} from 'node:test';
import assert from 'node:assert/strict';
import {emptyInventory,upsert,assess,applyFeedback} from './inventory.mjs';
const d="2026-01-01T00:00:00Z", later="2026-01-02T00:00:00Z";
const event=(scope,key,status,observedAt=d)=>({source:"explicit_user",scope,key,status,observedAt});
const candidate=(productKey)=>({capability:"example-need",productKey,prerequisites:[],incrementalBenefitConfirmed:true});
const initial=upsert(emptyInventory(),"example-need","missing",d);
const first=applyFeedback(initial,[event("product","offer-a","declined")]);
const tests=[
["product rejection is scoped",()=>assess(first.state,candidate("offer-a")).decision==="exclude"&&assess(first.state,candidate("offer-b")).decision==="eligible_for_research"],
["capability rejection blocks all offers",()=>assess(applyFeedback(first.state,[event("capability","example-need","declined",later)]).state,candidate("offer-b")).decision==="exclude"],
["duplicate event is idempotent",()=>applyFeedback(first.state,[event("product","offer-a","declined")]).outcomes[0]==="unchanged"],
["newer correction reopens product",()=>assess(applyFeedback(first.state,[event("product","offer-a","unknown",later)]).state,candidate("offer-a")).decision==="eligible_for_research"],
["older event ignored",()=>applyFeedback(applyFeedback(first.state,[event("product","offer-a","unknown",later)]).state,[event("product","offer-a","declined")]).outcomes[0]==="stale_ignored"],
["same-time conflict rejected",()=>{try{applyFeedback(first.state,[event("product","offer-a","unknown")]);return false}catch{return true}}],
["inferred feedback rejected",()=>{try{applyFeedback(initial,[{...event("product","offer-a","declined"),source:"inferred"}]);return false}catch{return true}}],
["unknown capability remains conditional",()=>assess(applyFeedback(initial,[event("capability","example-need","unknown",later)]).state,candidate("offer-a")).decision==="conditional"],
["invalid product ownership rejected",()=>{try{applyFeedback(initial,[event("product","offer-a","owned_adequate")]);return false}catch{return true}}],
["manual inventory update preserves product feedback",()=>assess(upsert(first.state,"example-need","missing",later),candidate("offer-a")).decision==="exclude"],
["batch errors do not mutate input",()=>{const before=JSON.stringify(initial);try{applyFeedback(initial,[event("product","offer-a","declined"),event("product","offer-b","missing")]);return false}catch{return JSON.stringify(initial)===before}}],
["older capability correction ignored",()=>applyFeedback(upsert(initial,"example-need","owned_adequate",later),[event("capability","example-need","missing")]).outcomes[0]==="stale_ignored"]
];
for(const [name,fn] of tests)test(name,()=>assert.equal(fn(),true));
