import {test} from 'node:test';
import assert from 'node:assert/strict';
import {createCapturedProvider} from './captured-provider.mjs';
const req={query:"Synthetic adapter",variantKey:"variant-a",destination:"IL",currency:"ILS",quantity:1};
const entry={offer:{capability:"sample",variantKey:"variant-a",destination:"IL",currency:"USD",quantity:1,priceKind:"unknown",unitPriceMinor:null,shippingMinor:null}};
const cap={request:req,capability:"sample",status:"ok",entries:[entry]};
const make=(captures=[cap])=>createCapturedProvider({id:"host-search",captures});
test("foreign currency retained",async()=>assert.equal((await make().search(req))[0].offer.currency,"USD"));
test("unknown shipping retained",async()=>assert.equal((await make().search(req))[0].offer.shippingMinor,null));
test("explicit empty capture",async()=>assert.equal((await make([{...cap,entries:[]}]).search(req)).length,0));
for(const [field,value] of Object.entries({quantity:2,destination:"US",variantKey:"other",currency:"USD",query:"different"})){
 test("reject unmatched "+field,async()=>assert.rejects(make().search({...req,[field]:value})));
}
test("unavailable capture throws",async()=>assert.rejects(make([{...cap,status:"unavailable",entries:[]}]).search(req)));
test("duplicate capture rejected",()=>assert.throws(()=>make([cap,cap])));
test("capability mismatch rejected",()=>assert.throws(()=>make([{...cap,entries:[{offer:{...entry.offer,capability:"other"}}]}])));
test("quantity mismatch rejected",()=>assert.throws(()=>make([{...cap,entries:[{offer:{...entry.offer,quantity:2}}]}])));
test("unavailable cannot contain rows",()=>assert.throws(()=>make([{...cap,status:"unavailable"}])));
test("returned data isolated",async()=>{const p=make();const rows=await p.search(req);rows[0].offer.shippingMinor=0;assert.equal((await p.search(req))[0].offer.shippingMinor,null)});
