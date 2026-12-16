// A0-approved synthetic pilot contract, C003. This client never authenticates a caller by ID.
export const BASE='/api/v2';
export const uuid=x=>typeof x==='string'&&/^[a-f0-9]{8}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{4}-[a-f0-9]{12}$/.test(x);
export const requestKey=x=>typeof x==='string'&&/^[A-Za-z0-9_.-]{1,128}$/.test(x);
const digest=x=>typeof x==='string'&&/^[a-f0-9]{64}$/.test(x);
const id=x=>typeof x==='string'&&/^[A-Za-z0-9_.:-]{1,128}$/.test(x);
const seq=x=>Number.isSafeInteger(x)&&x>=0;
const arr=(x,check,max=1000)=>Array.isArray(x)&&x.length<=max&&x.every(check);
const unique=(rows,key)=>new Set(rows.map(x=>x[key])).size===rows.length;
const obj=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
export class ApiError extends Error{constructor(status,message){super(message);this.status=status}}
function require(ok){if(!ok)throw new ApiError(502,'חוזה Backend אינו תואם')}
export async function request(path,{signal,csrf,body}={}){
 if(!path.startsWith(BASE+'/'))throw new Error('invalid path');
 const controller=new AbortController(),abort=()=>controller.abort();if(signal?.aborted)abort();else signal?.addEventListener('abort',abort,{once:true});
 const timeout=setTimeout(abort,10000);
 try{
  const res=await fetch(path,{credentials:'same-origin',cache:'no-store',redirect:'error',signal:controller.signal,method:body===undefined?'GET':'POST',headers:{Accept:'application/json',...(body===undefined?{}:{'Content-Type':'application/json','X-Dvir-CSRF':csrf??''})},...(body===undefined?{}:{body:JSON.stringify(body)})});
  if(!res.ok)throw new ApiError(res.status,[401,403].includes(res.status)?'אין הרשאה או שההרשאה פגה':res.status===409?'הפעולה נדחתה עקב שינוי מצב או התנגשות':res.status===404?'ממשק Backend אינו זמין':'בקשת Backend נכשלה');
  if(!/\bapplication\/json\b/i.test(res.headers.get('content-type')??''))throw new ApiError(502,'תגובה לא תקינה');
  return await res.json();
 }finally{clearTimeout(timeout);signal?.removeEventListener('abort',abort)}
}
export function validateBootstrap(x){
 require(obj(x)&&x.schema_version==='2.0'&&x.execution_mode==='synthetic'&&obj(x.capabilities)&&['submit','cancel','approve'].every(k=>typeof x.capabilities[k]==='boolean'));
 require(obj(x.projects)&&x.projects.schema_version===1&&arr(x.projects.projects,p=>obj(p)&&id(p.project_id)&&obj(p.repository)&&typeof p.repository.full_name==='string')&&unique(x.projects.projects,'project_id'));
 require(obj(x.resources)&&typeof x.resources.schema_version==='string'&&arr(x.resources.workers,w=>obj(w)&&id(w.id))&&arr(x.resources.providers,p=>obj(p)&&id(p.id)));
 require(arr(x.agents,a=>obj(a)&&id(a.id)&&typeof a.label==='string'&&typeof a.available==='boolean')&&unique(x.agents,'id'));
 require(arr(x.workflows,w=>obj(w)&&id(w.id)&&digest(w.definition_digest)&&arr(w.project_ids,id)&&arr(w.agent_ids,id)&&typeof w.enabled==='boolean')&&unique(x.workflows,'id'));
 require(arr(x.runs,r=>obj(r)&&uuid(r.run_id)&&id(r.project)&&typeof r.state==='string')&&unique(x.runs,'run_id'));
 require(arr(x.approvals,a=>obj(a)&&id(a.id)&&uuid(a.run_id)&&digest(a.action_digest)&&typeof a.summary==='string'&&Number.isFinite(a.expires_at))&&unique(x.approvals,'id'));
 require(x.capabilities.approve===false&&x.approvals.length===0);
 require(arr(x.approved_submissions,g=>obj(g)&&requestKey(g.idempotency_key)&&id(g.project_id)&&id(g.agent_id)&&id(g.workflow_id)&&digest(g.definition_digest)&&typeof g.goal==='string'&&g.goal.length>=1&&g.goal.length<=2000&&Number.isFinite(g.expires_at))&&unique(x.approved_submissions,'idempotency_key'));
 if(Object.values(x.capabilities).some(v=>v===true))require(typeof x.csrf_token==='string'&&x.csrf_token.length>=16);
 return x;
}
export function validateRun(x,run){require(obj(x)&&x.schema_version==='1.0'&&x.run_id===run&&typeof x.state==='string'&&seq(x.last_event_sequence)&&arr(x.nodes,n=>obj(n)&&id(n.id)&&typeof n.state==='string'&&seq(n.attempts)));return x}
export function validatePage(x,after,kind){
 require(obj(x)&&arr(x.items,e=>obj(e)&&seq(e.seq)&&(kind==='events'?typeof e.kind==='string':id(e.node_id)&&digest(e.sha256)),50)&&seq(x.next_cursor)&&seq(x.last_event_sequence)&&typeof x.has_more==='boolean');
 let cursor=after;for(const e of x.items){require(e.seq>cursor&&e.seq<=x.last_event_sequence&&(kind!=='events'||e.seq===cursor+1));cursor=e.seq}
 require(x.next_cursor===cursor&&(!x.has_more||x.items.length>0)&&x.last_event_sequence>=after);
 return x;
}
export const boot=async signal=>validateBootstrap(await request(BASE+'/command-center',{signal}));
const runPath=run=>{if(!uuid(run))throw new ApiError(400,'מזהה הרצה אינו תקין');return BASE+'/workflow-runs/'+run};
export const readRun=async (run,signal)=>validateRun(await request(runPath(run),{signal}),run);
export const page=async (run,kind,after,signal)=>validatePage(await request(runPath(run)+'/'+kind+'?after='+after+'&limit=50',{signal}),after,kind);
export async function submit(data,csrf){const x=await request(BASE+'/workflow-runs',{body:data,csrf});require(obj(x)&&uuid(x.run_id));return x}
export async function cancel(run,csrf){const x=await request(runPath(run)+'/cancel',{body:{},csrf});require(obj(x)&&typeof x.state==='string');return x}
export async function approval(a,decision,csrf){if(!id(a.id)||!digest(a.action_digest)||!['approve','reject'].includes(decision))throw new ApiError(400,'אישור לא תקין');return request(runPath(a.run_id)+'/approvals/'+encodeURIComponent(a.id),{body:{decision,action_digest:a.action_digest},csrf})}

// A4 scoped lookup; absence or denied access never proves non-commit.
export async function lookupSubmission(key,signal){if(!requestKey(key))throw new ApiError(400,'מפתח בירור אינו תקין');const x=await request(BASE+'/workflow-runs/by-key?idempotency_key='+encodeURIComponent(key),{signal});if(obj(x)&&uuid(x.run_id))return {status:'committed',run_id:x.run_id};if(obj(x)&&['pending','not_found'].includes(x.status)&&!x.run_id)return {status:x.status};throw new ApiError(502,'תשובת בירור אינה תקינה')}
