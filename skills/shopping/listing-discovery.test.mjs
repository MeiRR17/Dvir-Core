import {test} from 'node:test';
import assert from 'node:assert/strict';
import {stageListings} from './listing-discovery.mjs';
import {createCapturedProvider} from './captured-provider.mjs';
const request={query:"test",variantKey:"gray",destination:"IL",currency:"ILS",quantity:1};
const h={listingKey:"sku-1",marketplace:"Example",seller:"Example",title:"Example gray",url:"https://example.com/item/1",retrievedAt:"2026-12-10T00:00:00Z",sourceKind:"search_index",variantKey:"gray",currency:"ILS",displayPriceMinor:3900};
const run=(hits=[h],status="ok")=>stageListings({request,capability:"test-need",status,hits});
for(const [field,value] of Object.entries({priceKind:"unknown",unitPriceMinor:null,shippingMinor:null,availability:"unknown",compatibility:"unknown"})){
 test("discovery preserves "+field,()=>assert.equal(run().capture.entries[0].offer[field],value));
}
test("no inferred trust",()=>assert.equal(run().capture.entries[0].trust,null));
test("conflicting price evidence",()=>assert.ok(run([h,{...h,displayPriceMinor:4900,sourceKind:"merchant_page"}]).discovery[0].reasons.includes("display_price_conflict")));
test("deduplicated listing",()=>assert.equal(run([h,h]).discovery.length,1));
test("unknown variant not captured",()=>assert.equal(run([{...h,variantKey:null}]).capture.entries.length,0));
test("wrong variant not captured",()=>assert.equal(run([{...h,variantKey:"blue"}]).capture.entries.length,0));
test("unavailable distinguished",()=>assert.equal(run([],"unavailable").capture.status,"unavailable"));
test("unavailable rejects rows",()=>assert.throws(()=>run([h],"unavailable")));
test("insecure URL rejected",()=>assert.throws(()=>run([{...h,url:"http://example.com"}])));
test("negative amount rejected",()=>assert.throws(()=>run([{...h,displayPriceMinor:-1}])));
test("source currency retained",()=>assert.equal(run([{...h,currency:"USD"}]).capture.entries[0].offer.currency,"USD"));
test("bridge preserves conditional offer",async()=>{const provider=createCapturedProvider({id:"host-search",captures:[run().capture]});const entries=await provider.search(request);assert.equal(entries[0].offer.priceKind,"unknown");assert.equal(entries[0].offer.unitPriceMinor,null)});
