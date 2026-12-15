// Host-captured evidence bridge for runResearch. No network requests, credentials,
// purchases or claims of source verification. The authorized collector supplies
// evidence bundles; existing comparison gates remain authoritative. Missing capture
// is unavailable, not an empty successful search. Query must contain public data only.
function createCapturedProvider({id, captures}){
  const key=x=>typeof x==="string"&&/^[a-z0-9][a-z0-9-]{0,79}$/.test(x);
  const fields=["query","variantKey","destination","currency","quantity"];
  const project=r=>{
    if(!r||typeof r.query!=="string"||!r.query.trim()||r.query.length>500||!key(r.variantKey)||!/^[A-Z]{2}$/.test(r.destination)||!/^[A-Z]{3}$/.test(r.currency)||!Number.isInteger(r.quantity)||r.quantity<1||r.quantity>100)throw Error("Invalid public request");
    return fields.map(k=>r[k]);
  };
  const copy=x=>JSON.parse(JSON.stringify(x));
  if(!key(id)||!Array.isArray(captures)||captures.length>20)throw Error("Invalid capture registry");
  const records=new Map();
  for(const c of captures){
    if(!c||!key(c.capability)||!["ok","unavailable"].includes(c.status)||!Array.isArray(c.entries)||c.entries.length>50||(c.status==="unavailable"&&c.entries.length))throw Error("Invalid capture");
    const requestKey=JSON.stringify(project(c.request));
    if(records.has(requestKey))throw Error("Ambiguous capture request");
    for(const e of c.entries){
      const o=e?.offer;
      if(!o||o.capability!==c.capability||o.variantKey!==c.request.variantKey||o.destination!==c.request.destination||o.quantity!==c.request.quantity)throw Error("Capture identity mismatch");
    }
    records.set(requestKey,{status:c.status,entries:copy(c.entries)});
  }
  return Object.freeze({id,async search(request){
    const c=records.get(JSON.stringify(project(request)));
    if(!c||c.status!=="ok")throw Error("No successful matching source capture");
    return copy(c.entries);
  }});
}
export {createCapturedProvider};
