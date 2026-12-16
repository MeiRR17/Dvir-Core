import React,{useEffect,useRef,useState} from 'react';
import {NavLink} from 'react-router';
import * as api from './command-api.js';
import {validateList} from './portfolio-client.js';
import {STORAGE_KEY,readPending,writePending,clearPending,withJournal} from './submission-journal.js';
const label=x=>x===undefined||x===null?'לא ידוע':String(x);
const date=x=>Number.isFinite(x)?new Date(x*1000).toLocaleString('he-IL'):'לא ידוע';
const gb=x=>Number.isFinite(x)?(x/1073741824).toFixed(1)+' GiB':'לא ידוע';
const pct=x=>Number.isFinite(x)?x+'%':'לא ידוע';
const empty=()=>({run:null,events:[],artifacts:[],eventCursor:0,artifactCursor:0});
const errorText=e=>e instanceof api.ApiError?e.message:'החיבור ל־Backend נותק או לא זמין';
export function useLiveCommand(enabled,runId){
 const [data,setData]=useState(null),[error,setError]=useState(''),[detail,setDetail]=useState(empty),[fresh,setFresh]=useState(false),[denied,setDenied]=useState(false);
 const current=useRef(empty()),trigger=useRef(()=>{});
 useEffect(()=>{
  setData(null);setDetail(empty());current.current=empty();setFresh(false);setError('');setDenied(false);
  if(!enabled)return;
  let stopped=false,busy=false,timer,controller;
  async function cycle(){
   if(stopped||busy)return;clearTimeout(timer);busy=true;controller=new AbortController();
   try{
    const x=await api.boot(controller.signal);if(stopped)return;
    // A10's exact filtered projection, consumed through A0's single bootstrap.
    try{validateList(x.projects)}catch{throw new api.ApiError(502,'חוזה קטלוג A10 אינו תואם')}
    let d=current.current;
    if(runId){
     const run=await api.readRun(runId,controller.signal);
     let events=d.events,artifacts=d.artifacts,eventCursor=d.eventCursor,artifactCursor=d.artifactCursor;
     // Bounded incremental cursor replay; do not invent events or advance on failure.
     for(let i=0;i<4;i++){const p=await api.page(runId,'events',eventCursor,controller.signal);events=[...events,...p.items].slice(-400);eventCursor=p.next_cursor;if(!p.has_more)break}
     for(let i=0;i<4;i++){const p=await api.page(runId,'artifacts',artifactCursor,controller.signal);artifacts=[...artifacts,...p.items].slice(-400);artifactCursor=p.next_cursor;if(!p.has_more)break}
     d={run,events,artifacts,eventCursor,artifactCursor};
    }
    if(stopped)return;current.current=d;setDetail(d);setData(x);setError('');setDenied(false);setFresh(true);
   }catch(e){if(stopped)return;setFresh(false);setError(errorText(e));if(e instanceof api.ApiError&&[401,403].includes(e.status))setDenied(true);if(e instanceof api.ApiError&&[401,403,404,502].includes(e.status)){current.current=empty();setDetail(empty());setData(null)}}
   finally{busy=false;if(!stopped)timer=setTimeout(cycle,1500)}
  }
  const offline=()=>{setFresh(false);setError('החיבור ל־Backend נותק או לא זמין');controller?.abort()};
  trigger.current=cycle;cycle();window.addEventListener('online',cycle);window.addEventListener('offline',offline);window.addEventListener('focus',cycle);
  return()=>{stopped=true;clearTimeout(timer);controller?.abort();trigger.current=()=>{};window.removeEventListener('online',cycle);window.removeEventListener('offline',offline);window.removeEventListener('focus',cycle)};
 },[enabled,runId]);
 return {data:enabled?data:null,detail:enabled&&detail.run?.run_id===runId?detail:empty(),error:enabled?error:'',denied:enabled&&denied,fresh:enabled&&fresh,refresh:()=>trigger.current()};
}
function Panel({title,children}){return <section className="dc-panel"><h2>{title}</h2>{children}</section>}
function Empty({children}){return <p className="dc-muted">{children}</p>}
function Metric({title,value}){return <article className="dc-metric"><span>{title}</span><strong>{label(value)}</strong><small>Backend</small></article>}
function Row({title,value}){return <div className="dc-item"><b dir="auto">{title}</b><span dir="auto">{label(value)}</span></div>}
function renderOutput(value){if(value===null||value===undefined)return 'לא זמין';return typeof value==='string'?value:JSON.stringify(value,null,2)}
export default function LiveCommand({live,section,link,navigate}){
 const {data,detail,fresh}=live;
 const [project,setProject]=useState(''),[agent,setAgent]=useState(''),[workflow,setWorkflow]=useState(''),[grantKey,setGrantKey]=useState(''),[busy,setBusy]=useState(false),[notice,setNotice]=useState('');
 const sending=useRef(false),mounted=useRef(false),sectionRef=useRef(section);
 sectionRef.current=section;
 const [journal,setJournal]=useState({key:null,blocked:true}),[recovered,setRecovered]=useState(null),[checking,setChecking]=useState(false),[recoveryStatus,setRecoveryStatus]=useState('unknown');
 const syncJournal=()=>{try{setJournal({key:readPending(),blocked:!navigator.locks?.request})}catch{setJournal({key:null,blocked:true})}};
 useEffect(()=>{mounted.current=true;syncJournal();const sync=e=>{if(e.key===STORAGE_KEY||e.key===null){setRecovered(null);setRecoveryStatus('unknown');syncJournal()}};window.addEventListener('storage',sync);return()=>{mounted.current=false;window.removeEventListener('storage',sync)}},[]);
 const projects=data.projects.projects,agents=data.agents,workflows=data.workflows,runs=data.runs,approvals=data.approvals;
 const run=detail.run,runId=run?.run_id;
 const availableWorkflows=workflows.filter(w=>w.enabled&&w.project_ids.includes(project)&&w.agent_ids.includes(agent));
 const selected=availableWorkflows.find(w=>w.id===workflow);
 const grants=data.approved_submissions.filter(g=>g.project_id===project&&g.agent_id===agent&&g.workflow_id===workflow&&g.definition_digest===selected?.definition_digest&&g.expires_at>Date.now()/1000);
 const approved=grants.find(g=>g.idempotency_key===grantKey)??(grants.length===1?grants[0]:null);
 const goal=approved?.goal??'';
 const canSubmit=fresh&&data.capabilities.submit&&!!data.csrf_token&&!!selected&&agents.some(a=>a.id===agent&&a.available)&&projects.some(p=>p.project_id===project)&&!!approved&&!busy&&!checking&&!journal.blocked&&(!journal.key||(journal.key===approved.idempotency_key&&recoveryStatus==='missing'))&&!recovered;
 const canCancel=fresh&&data.capabilities.cancel&&!!data.csrf_token&&['queued','eligible','leased','running','paused','pause_requested','waiting_approval'].includes(run?.state)&&!busy;
 const canApprove=a=>fresh&&data.capabilities.approve&&!!data.csrf_token&&a.expires_at>Date.now()/1000&&!busy;
 useEffect(()=>{setNotice('');if(section!=='new'){setGrantKey('');setProject('');setAgent('');setWorkflow('');setGrantKey('')}},[section,runId]);
 // Read-only reconciliation on startup/reconnect. Absence and denial remain unknown.
 async function reconcile(key=journal.key){
  if(!key||!fresh||checking||sending.current)return;setChecking(true);setNotice('');setRecoveryStatus('unknown');
  try{const x=await api.lookupSubmission(key);if(!mounted.current||readPending()!==key)return;
   if(x.status==='committed'){setRecoveryStatus('committed');setRecovered({key,run_id:x.run_id});setNotice('השרת מצא את ההרצה המקורית.');}
   else {setRecoveryStatus(x.status==='not_found'?'missing':'unknown');setNotice('השרת טרם אישר את תוצאת ההגשה; המפתח נשמר, אין שליחה אוטומטית.');}
  }catch(e){if(mounted.current){setRecoveryStatus(e instanceof api.ApiError&&e.status===404?'missing':'unknown');setNotice(errorText(e)+' · תוצאת ההגשה אינה ידועה; המפתח נשמר.');}}
  finally{if(mounted.current)setChecking(false)}
 }
 useEffect(()=>{if(fresh&&journal.key&&!busy)reconcile(journal.key)},[fresh,journal.key,busy]);
 async function openRecovered(){if(!fresh||!recovered)return;try{await api.readRun(recovered.run_id);await withJournal(()=>{if(!clearPending(recovered.key))throw Error('journal changed')});syncJournal();setRecovered(null);setRecoveryStatus('unknown');navigate(link('session',recovered.run_id))}catch{setNotice('לא ניתן לעדכן את יומן ההגשות; לא נשלחה משימה חדשה.')}}
 // Persist before POST; only explicit same-payload retry while the form is mounted.
 async function submit(e){
  e.preventDefault();if(!canSubmit||sending.current)return;
  const payload={project_id:project,agent_id:agent,workflow_id:selected.id,definition_digest:selected.definition_digest,inputs:{goal:approved.goal},idempotency_key:approved.idempotency_key};
  sending.current=true;setBusy(true);setNotice('');
  try{
   await withJournal(async()=>{
    const old=readPending(),key=approved.idempotency_key;
    if(old&&old!==key)throw Error('unresolved request');
    if(old&&recoveryStatus!=='missing')throw Error('unresolved request');
    // Exact server-issued grant and goal, never a new client-minted key.
    if(approved.expires_at<=Date.now()/1000)throw Error('grant expired');
    writePending(key);if(mounted.current)syncJournal();
    const x=await api.submit(payload,data.csrf_token);
    if(!mounted.current||sectionRef.current!=='new')return;
    clearPending(key);syncJournal();setGrantKey('');setRecoveryStatus('unknown');live.refresh();navigate(link('session',x.run_id));
   });
  }catch(e){if(mounted.current){syncJournal();setNotice(errorText(e)+' · תוצאת ההגשה אינה ידועה; יש לברר מול השרת.');}}
  finally{sending.current=false;if(mounted.current)setBusy(false)}
 }
 async function act(fn){if(sending.current)return;sending.current=true;setBusy(true);setNotice('');try{await fn();setNotice('בקשה התקבלה; ממתין למצב הרשמי של השרת.');live.refresh()}catch(e){setNotice(errorText(e))}finally{sending.current=false;setBusy(false)}}
 function runLink(r){return <NavLink key={r.run_id} className="dc-item" to={link('session',r.run_id)}><b dir="ltr">{r.run_id}</b><span dir="ltr">{r.state}</span></NavLink>}
 function approvalRow(a){return <div key={a.id} className="dc-item"><b dir="auto">{a.summary}</b><span>תוקף: {date(a.expires_at)}</span><span dir="ltr" style={{overflowWrap:'anywhere'}}>SHA-256: {a.action_digest}</span><NavLink to={link('session',a.run_id)}>פרטי הרצה</NavLink><div className="dc-actions"><button disabled={!canApprove(a)} onClick={()=>act(()=>api.approval(a,'approve',data.csrf_token))}>אשר</button><button disabled={!canApprove(a)} onClick={()=>act(()=>api.approval(a,'reject',data.csrf_token))}>דחה</button></div></div>}
 return <>{journal.blocked&&<p role="alert" className="dc-status">יומן הגשות אינו זמין; הגשה חדשה חסומה.</p>}{journal.key&&<div className="dc-status" role="status"><span>קיימת הגשה שטרם יושבה מול השרת.</span><button disabled={!fresh||checking||busy} onClick={()=>reconcile()}>ברר הגשה קודמת</button>{recovered&&<button disabled={!fresh||busy} onClick={openRecovered}>פתח הרצה ששוחזרה</button>}</div>}{notice&&<p role="status" className="dc-status">{notice}</p>}{!fresh&&<p className="dc-status">הנתונים אינם עדכניים; פעולות שינוי מושבתות.</p>}
 {section==='home'&&<><div className="dc-metrics"><Metric title="פרויקטים" value={projects.length}/><Metric title="משימות" value={runs.length}/><Metric title="סוכנים" value={agents.length}/><Metric title="ממתינות לאישור" value={approvals.length}/></div><div className="dc-grid"><Panel title="משימות אחרונות">{runs.length?runs.slice(0,10).map(runLink):<Empty>אין הרצות שהשרת החזיר</Empty>}</Panel><Panel title="פרויקטים">{projects.slice(0,5).map(p=><Row key={p.project_id} title={p.repository.full_name} value={p.status}/>)}</Panel><Panel title="משאבי מערכת">{data.resources.workers.map(w=><Row key={w.id} title={w.id} value={w.fresh===true?pct(w.cpu_busy_percent):'לא עדכני'}/>)}</Panel><Panel title="דורש תשומת לב">{approvals.length?approvals.map(approvalRow):<Empty>אין אישורים שהשרת החזיר</Empty>}</Panel></div></>}
 {section==='projects'&&<Panel title="קטלוג פרויקטים מורשה"><Empty>מקור A10 · {label(data.projects.observed_date)}</Empty>{projects.map(p=><Row key={p.project_id} title={p.repository.full_name} value={p.status}/>)}{!projects.length&&<Empty>אין פרויקטים שהשרת החזיר</Empty>}</Panel>}
 {section==='agents'&&<Panel title="סוכנים וסשנים">{agents.map(a=><Row key={a.id} title={a.label} value={a.available?'זמין לפי השרת':'לא זמין'}/>)}{runs.map(runLink)}{!agents.length&&<Empty>לא הוחזרו יכולות סוכן</Empty>}</Panel>}
 {section==='inbox'&&<Panel title="בקשות אישור">{approvals.map(approvalRow)}{!approvals.length&&<Empty>{data.capabilities.approve?'אין אישורים שהשרת החזיר':'מנגנון אישורים לא הוכשר'}</Empty>}</Panel>}
 {section==='resources'&&<Panel title="משאבים ומכסות"><Row title="הקצאות פעילות" value={data.resources.reserved_jobs??'לא ידוע'}/>{!data.resources.workers.length&&<Empty>אין תצפית חומרה מאומתת</Empty>}{!data.resources.providers.length&&<Empty>אין מכסה מקורית מאומתת</Empty>}{data.resources.workers.map(w=><div key={w.id}><Row title={w.id} value={w.fresh===true?'עדכני':'לא עדכני'}/><Row title="CPU" value={w.fresh===true?pct(w.cpu_busy_percent):'לא עדכני'}/><Row title="זיכרון פנוי" value={w.fresh===true?pct(w.memory_free_percent):'לא עדכני'}/><Row title="דיסק פנוי" value={w.fresh===true?gb(w.disk_free_bytes):'לא עדכני'}/><Empty>תצפית: {date(w.observed_at)}</Empty></div>)}{data.resources.providers.map(p=><div key={p.id}><Row title={p.id} value={p.quota_status??'לא ידוע'}/><Row title="חיוב נוסף כבוי ומאומת" value={p.billing_verified_disabled===true?'כן':'לא מאומת'}/></div>)}</Panel>}
 {section==='new'&&<Panel title="הגשת משימה"><form className="dc-form" onSubmit={submit}>
 <label>פרויקט<select aria-label="פרויקט" value={project} onChange={e=>{setProject(e.target.value);setWorkflow('');setGrantKey('')}} required>{<option value="">בחר פרויקט</option>}{projects.map(p=><option key={p.project_id} value={p.project_id}>{p.repository.full_name}</option>)}</select></label>
 <label>סוכן<select aria-label="סוכן" value={agent} onChange={e=>{setAgent(e.target.value);setWorkflow('');setGrantKey('')}} required><option value="">בחר סוכן</option>{agents.map(a=><option key={a.id} value={a.id} disabled={!a.available}>{a.label}</option>)}</select></label>
 <label>תהליך<select aria-label="תהליך" value={workflow} onChange={e=>{setWorkflow(e.target.value);setGrantKey('')}} required><option value="">בחר תהליך</option>{availableWorkflows.map(w=><option key={w.id} value={w.id}>{w.id}</option>)}</select></label>
 {grants.length>1&&<label>בקשה מאושרת<select aria-label="בקשה מאושרת" value={approved?.idempotency_key??''} onChange={e=>setGrantKey(e.target.value)}><option value="">בחר בקשה שאושרה מראש</option>{grants.map(g=><option key={g.idempotency_key} value={g.idempotency_key}>{g.goal}</option>)}</select></label>}
 <label>מטרה<input aria-label="מטרה" value={goal} readOnly placeholder="נדרש אישור מדויק מהשרת"/></label>
 {!approved&&<Empty>אין בקשה מאושרת מתאימה; הממשק לא יוצר הרשאות או מפתח חדש.</Empty>}
 <Empty>{data.execution_mode==='synthetic'?'Backend בדיקה אמיתי; רק בקשה שאושרה מראש בשרת, ללא הרצת ספק AI.':'השרת קובע הרשאה, זכאות ומגבלות; אין מעבר אוטומטי לספק בתשלום.'}</Empty>
 <button className="dc-primary" disabled={!canSubmit}>{busy?'שולח…':data.capabilities.submit?'הגש משימה':'הגש משימה (חסום)'}</button></form></Panel>}
 {section==='session'&&<Panel title="פרטי סשן">{run?<><Row title={run.run_id} value={run.state}/><Row title="תהליך" value={run.definition_id}/><Row title="ספק" value={run.provider??'לא הוחזר ספק'}/><Row title="שלבים שהושלמו" value={run.nodes.filter(n=>n.state==='succeeded').length+' / '+run.nodes.length}/>{run.reason&&<Empty>{run.reason}</Empty>}
 <button disabled={!canCancel} onClick={()=>act(()=>api.cancel(run.run_id,data.csrf_token))}>בקש ביטול</button>{run.state==='cancel_requested'&&<Empty>ביטול התבקש; סיום טרם אושר.</Empty>}
 <h3>שלבים</h3>{run.nodes.map(n=><Row key={n.id} title={n.id} value={n.state+' · '+n.attempts+' attempts'}/>)}
 <h3>אירועים</h3><Empty>סמן replay: {detail.eventCursor} / {run.last_event_sequence} · עד 400 אירועים אחרונים</Empty><ol className="dc-events">{detail.events.map(e=><li key={e.seq} dir="auto">{e.seq} · {e.kind} · {date(e.at)}</li>)}</ol>
 <h3>אישורים</h3>{approvals.filter(a=>a.run_id===run.run_id).map(approvalRow)}{!data.capabilities.approve&&<Empty>אישורים אמיתיים אינם זמינים בחוזה שרת זה.</Empty>}
 <h3>תוצרים</h3>{detail.artifacts.map(a=><details key={a.seq}><summary dir="auto">{a.node_id} · SHA-256</summary><p dir="ltr" style={{overflowWrap:'anywhere'}}>{a.sha256}</p><pre dir="auto" style={{whiteSpace:'pre-wrap',overflowWrap:'anywhere'}}>{renderOutput(run.nodes.find(n=>n.id===a.node_id&&n.output_digest===a.sha256)?.output)}</pre></details>)}{!detail.artifacts.length&&<Empty>אין תוצרים שהשרת החזיר</Empty>}
 </>:<Empty>ממתין למצב הרצה מאומת</Empty>}</Panel>}
 </>;
}
