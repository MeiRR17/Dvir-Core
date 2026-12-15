// Read-only discovery staging: never upgrade a search hit to purchase evidence.
function stageListings({request,capability,status,hits}){
 const key=x=>typeof x==="string"&&/^[a-z0-9][a-z0-9-]{0,79}$/.test(x);
 const text=x=>typeof x==="string"&&x.trim().length>0&&x.length<=500;
 const url=x=>typeof x==="string"&&/^https:\/\/(?:[a-z0-9](?:[a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,63}(?:[/?#][^\s\\]*)?$/i.test(x)&&!(/[\x00-\x20\x7f]/.test(x));
 const currency=x=>typeof x==="string"&&/^[A-Z]{3}$/.test(x);
 const time=x=>typeof x==="string"&&Number.isFinite(Date.parse(x));
 const money=x=>x===null||(Number.isSafeInteger(x)&&x>=0&&x<=1e12);
 if(!request||!text(request.query)||!key(request.variantKey)||!key(capability)||!/^[A-Z]{2}$/.test(request.destination)||!currency(request.currency)||!Number.isSafeInteger(request.quantity)||request.quantity<1||request.quantity>100||!["ok","unavailable"].includes(status)||!Array.isArray(hits)||hits.length>50||(status==="unavailable"&&hits.length))throw Error("Invalid discovery input");
 const groups=new Map();
 for(const h of hits){
  if(!h||!key(h.listingKey)||!text(h.marketplace)||!text(h.seller)||!text(h.title)||!url(h.url)||!time(h.retrievedAt)||!["search_index","merchant_page"].includes(h.sourceKind)||!(h.variantKey===null||key(h.variantKey))||!currency(h.currency)||!money(h.displayPriceMinor))throw Error("Invalid discovery observation");
  const id=JSON.stringify([h.marketplace,h.seller,h.listingKey,h.variantKey,h.currency]);
  const rows=groups.get(id)??[];
  rows.push(Object.fromEntries(["listingKey","marketplace","seller","title","url","retrievedAt","sourceKind","variantKey","currency","displayPriceMinor"].map(k=>[k,h[k]])));
  groups.set(id,rows);
 }
 const discovery=[],entries=[];
 for(const rows of groups.values()){
  const newest=rows.slice().sort((a,b)=>Date.parse(b.retrievedAt)-Date.parse(a.retrievedAt))[0];
  const prices=[...new Set(rows.map(r=>r.displayPriceMinor).filter(x=>x!==null))].sort((a,b)=>a-b);
  const reasons=["discovery_only","checkout_unverified","availability_unverified","compatibility_unverified"];
  if(prices.length>1)reasons.push("display_price_conflict");
  if(newest.variantKey!==request.variantKey)reasons.push("variant_unverified");
  discovery.push({...newest,observedDisplayPricesMinor:prices,reasons,observations:rows});
  if(newest.variantKey!==request.variantKey)continue;
  // Search hits never become exact order prices. The retrieval timestamp is
  // recorded only for this conditional discovery row, not as proof of live stock.
  entries.push({offer:{productKey:newest.listingKey,capability,marketplace:newest.marketplace,seller:newest.seller,title:newest.title,url:newest.url,evidenceUrl:newest.url,checkedAt:newest.retrievedAt,destination:request.destination,currency:newest.currency,priceKind:"unknown",variantKey:newest.variantKey,quantity:request.quantity,unitPriceMinor:null,shippingMinor:null,compatibility:"unknown",availability:"unknown"},trust:null,cost:null,service:null});
 }
 return {discovery,capture:{request:Object.fromEntries(["query","variantKey","destination","currency","quantity"].map(k=>[k,request[k]])),capability,status,entries}};
}
export {stageListings};
