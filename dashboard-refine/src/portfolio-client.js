// Read-only data client for A0's authenticated portfolio API. No local persistence.
const base='/api/v2/portfolio';
const idOK=id=>typeof id==='string'&&/^gh:[0-9]+$/.test(id);
export function validateList(data){
 if(data?.schema_version!==1||data.classification!=='private'||!Array.isArray(data.projects)||!Array.isArray(data.edges)||data.count!==data.projects.length)throw Error('invalid');
 const ids=new Set();
 for(const p of data.projects){
  if(!idOK(p?.project_id)||ids.has(p.project_id)||p.repository?.id!==p.project_id.slice(3)||typeof p.repository.full_name!=='string'||!Array.isArray(p.workflow_refs))throw Error('invalid');
  ids.add(p.project_id);
 }
 if(data.edges.some(e=>!ids.has(e?.from)||!ids.has(e?.to)||e.from===e.to))throw Error('invalid');
 return data;
}
export function validSelection(data,id,listed){
 if(data?.schema_version!==1||data.classification!=='private'||data.execution_authorized!==false||data.project?.project_id!==id||!listed.projects.some(p=>p.project_id===id)||!Array.isArray(data.edges))throw Error('invalid');
 const ids=new Set(listed.projects.map(p=>p.project_id));
 if(data.edges.some(e=>!ids.has(e?.from)||!ids.has(e?.to)||e.from===e.to||(e.from!==id&&e.to!==id)))throw Error('invalid');
 return data;
}
async function read(url,signal,request){
 const r=await request(url,{method:'GET',credentials:'same-origin',cache:'no-store',signal,redirect:'error'});
 if(r.status===403||r.status===401)throw Error('denied');
 if(!r.ok)throw Error('unavailable');
 return r.json();
}
export async function loadPortfolio(signal,request=fetch){return validateList(await read(base,signal,request))}
export async function selectPortfolio(id,listed,signal,request=fetch){
 if(!idOK(id)||!listed.projects.some(p=>p.project_id===id))throw Error('denied');
 return validSelection(await read(base+'/'+encodeURIComponent(id),signal,request),id,listed);
}
