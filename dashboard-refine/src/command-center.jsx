import React,{useEffect,useState} from 'react';
import LiveCommand,{useLiveCommand} from './live-command.jsx';
import {NavLink,useNavigate,useLocation} from 'react-router';
import {House,FolderGit2,Bot,Inbox,Monitor,Plus,ArrowLeft,RefreshCw,Sun,Moon,FileText,ShieldCheck} from 'lucide-react';

// Explicit synthetic demonstration only. Never connected to a provider, server or private data.
const demoProjects=[{id:'fixture-project',name:'Synthetic project',branch:'fixture/main'}];
const demoAgents=[{id:'fixture-agent',name:'Synthetic agent'}];
const labels={home:'בית',projects:'פרויקטים',agents:'סוכנים',inbox:'אישורים',resources:'משאבים',new:'משימה חדשה',session:'סשן'};
const sections=[['home',House],['projects',FolderGit2],['agents',Bot],['inbox',Inbox],['resources',Monitor]];
const fixtureKey='dvir-a1-synthetic-v1';
const isFixtureId=x=>typeof x==='string'&&/^fixture-[a-z0-9-]{1,80}$/.test(x);
function restoreFixture(){try{const r=JSON.parse(localStorage.getItem(fixtureKey)||'[]');return Array.isArray(r)?r.filter(x=>isFixtureId(x?.id)&&x.project==='fixture-project'&&x.agent==='fixture-agent'&&['waiting_approval','succeeded','canceled'].includes(x.state)).slice(0,20):[]}catch{return []}}
const time=x=>x?new Date(x).toLocaleString('he-IL'):'לא ידוע';
const size=x=>Number.isFinite(x)?(x/1073741824).toFixed(1)+' GiB':'לא ידוע';
const word=x=>x===null||x===undefined?'לא ידוע':String(x);
function Panel({title,children}){return <section className="dc-panel"><h2>{title}</h2>{children}</section>}
function Empty({children}){return <p className="dc-muted">{children}</p>}
function Metric({label,value,detail}){return <article className="dc-metric"><span>{label}</span><strong>{word(value)}</strong><small>{detail}</small></article>}
function useRelease(){
 const [release,setRelease]=useState(null),[next,setNext]=useState(null),[worker,setWorker]=useState('לא זמין');
 useEffect(()=>{
  let stop=false,baseline=null;
  async function check(){try{const res=await fetch('/refine/version.json',{cache:'no-store',credentials:'same-origin'});if(!res.ok)return;const {version}=await res.json();if(!/^[a-f0-9]{16}$/.test(version)||stop)return;if(!baseline){baseline=version;setRelease(version)}else if(baseline!==version)setNext(version)}catch{}}
  check();const interval=setInterval(check,30000);window.addEventListener('focus',check);
  if('serviceWorker'in navigator&&window.isSecureContext){navigator.serviceWorker.register('/refine/sw.js',{scope:'/refine/',updateViaCache:'none'}).then(r=>{if(!stop)setWorker('רשום · רשת בלבד');return r.update()}).catch(()=>{if(!stop)setWorker('הרשמה נכשלה')})}
  return()=>{stop=true;clearInterval(interval);window.removeEventListener('focus',check)};
 },[]);
 return {release,next,worker};
}
export default function CommandCenter({snapshot:rawSnapshot,failed,refresh,refreshing,theme,setTheme}){
 const loc=useLocation(),nav=useNavigate();
 const parts=loc.pathname.split('/'),section=labels[parts[2]]?parts[2]:'home';
 const fixture=new URLSearchParams(loc.search).get('mode')==='fixture';
 const [runs,setRuns]=useState(restoreFixture),[project,setProject]=useState(''),[agent,setAgent]=useState(''),[notice,setNotice]=useState('');
 const [persistError,setPersistError]=useState(false);
 const version=useRelease();
 const live=useLiveCommand(!fixture,section==='session'?parts[3]:null);
 const snapshot=live.denied?null:rawSnapshot;
 useEffect(()=>{setProject('');setAgent('');setNotice('')},[fixture]);
 useEffect(()=>{const old=document.documentElement.lang;document.documentElement.lang='he';return()=>{document.documentElement.lang=old}},[]);
 const link=(page,id)=>'/command/'+page+(id?'/'+encodeURIComponent(id):'')+(fixture?'?mode=fixture':'');
 const projects=fixture?demoProjects:(snapshot?.projects?.projects??[]);
 const agents=fixture?demoAgents:[]; // No canonical live capability catalog is exposed by v1.0.
 const visibleRuns=fixture?runs:[];
 const pending=visibleRuns.filter(r=>r.state==='waiting_approval');
 const session=fixture?runs.find(r=>r.id===parts[3]):null;
 function persist(next){try{localStorage.setItem(fixtureKey,JSON.stringify(next));setRuns(next);setPersistError(false);return true}catch{setPersistError(true);return false}}
 function submit(e){e.preventDefault();if(!fixture||project!=='fixture-project'||agent!=='fixture-agent')return;if(runs.length>=20){setNotice('מגבלת 20 משימות בדיקה; מחק את נתוני הבדיקה.');return}
  const id='fixture-'+crypto.randomUUID();const row={id,project,agent,state:'waiting_approval',at:new Date().toISOString(),decisionAt:null};
  if(persist([row,...runs]))nav(link('session',id));
 }
 function decide(run,state){if(!fixture||run.state!=='waiting_approval')return;persist(runs.map(x=>x.id===run.id?{...x,state,decisionAt:new Date().toISOString()}:x))}
 function download(){const data=new Blob(['Synthetic test artifact. No agent execution occurred.\n'],{type:'text/plain'});const url=URL.createObjectURL(data);const a=document.createElement('a');a.href=url;a.download='fixture-output.txt';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000)}
 const origin=!fixture&&live.data?((live.data.execution_mode==='synthetic'?'Backend סינתטי אמיתי · ללא ספק AI':'Backend · מקור שרת')+(live.error?' · החיבור נכשל, הנתונים אינם עדכניים':'')):fixture?'נתוני בדיקה בלבד · אין הרצת סוכן':failed?'החיבור נכשל · נתונים קודמים עלולים להיות מיושנים':snapshot?'תצפית API מקומי · לא אישור גישה מרחוק':'החיבור ל־API לא זמין';
 return <div className="dc-shell" dir="rtl" lang="he">
  <div className="dc-top"><div><span className="dc-brand">DVIR CORE</span><small>מרכז שליטה אישי</small></div><div className="dc-actions"><button aria-label="רענון נתונים" onClick={()=>{refresh();live.refresh()}} disabled={refreshing}><RefreshCw size={18}/></button><button aria-label="שינוי ערכת נושא" onClick={()=>setTheme(theme==='dark'?'light':'dark')}>{theme==='dark'?<Sun size={18}/>:<Moon size={18}/>}</button><NavLink className="dc-link" to="/overview">ממשק קיים <ArrowLeft size={15}/></NavLink></div></div>
  <div className="dc-layout"><aside className="dc-nav" aria-label="ניווט מרכז שליטה">{sections.map(([k,Icon])=><NavLink key={k} className={section===k?'selected':''} to={link(k)}><Icon size={20}/><span>{labels[k]}</span></NavLink>)}</aside>
  <main className="dc-main"><div className="dc-title"><div><p className="dc-eyebrow">סביבת עבודה / {labels[section]}</p><h1>{labels[section]}</h1></div><NavLink className="dc-primary" to={link('new')}><Plus size={19}/>משימה חדשה</NavLink></div>
   <div role="status" className={'dc-status '+(fixture?'dc-fixture':'')}><ShieldCheck size={18}/><span>{origin}{!fixture&&snapshot?' · '+time(snapshot.at):''}</span></div>
   <div className="dc-mode"><button onClick={()=>nav('/command/home'+(fixture?'':'?mode=fixture'))}>{fixture?'חזרה לנתונים אמיתיים':'פתח סביבת בדיקה סינתטית'}</button>{fixture&&<button onClick={()=>{if(persist([]))nav(link('home'))}}>מחק נתוני בדיקה</button>}<span dir="ltr">Build {version.release??'unknown'}</span></div>
   {version.next&&<div role="status" className="dc-status">גרסה חדשה זמינה <button onClick={()=>location.reload()}>טען גרסה</button></div>}
   {persistError&&<p role="alert" className="dc-status dc-fixture">שמירת נתוני הבדיקה נכשלה; הפעולה לא נשמרה.</p>}
   {!fixture&&live.error&&<p role="alert" className="dc-status">{live.error}</p>}
   {!fixture&&live.data?<LiveCommand live={live} section={section} link={link} navigate={nav}/>:<>
   {section==='home'&&<><div className="dc-metrics"><Metric label="פרויקטים" value={fixture?1:snapshot?.projects?.available?projects.length:null} detail={fixture?'Fixture':snapshot?.projects?.partial?'מלאי מקומי חלקי':'מלאי מקומי שמור'}/><Metric label="משימות" value={fixture?runs.length:null} detail={fixture?'Fixture':'חוזה הרצות טרם זמין'}/><Metric label="סוכנים" value={fixture?1:null} detail={fixture?'Fixture':'קטלוג יכולות טרם זמין'}/><Metric label="ממתינות לאישור" value={fixture?pending.length:null} detail={fixture?'Fixture':'לא נמדד'}/></div>
    <div className="dc-grid"><Panel title="משימות אחרונות">{visibleRuns.length?visibleRuns.map(r=><NavLink key={r.id} className="dc-item" to={link('session',r.id)}><b dir="ltr">{r.id.slice(0,16)}</b><span dir="ltr">{r.state}</span></NavLink>):<Empty>{fixture?'אין עדיין משימות בדיקה':'אין מקור הרצות מאושר; לא מוצג מצב מומצא.'}</Empty>}<NavLink className="dc-link" to={link('new')}>פתיחת משימה <ArrowLeft size={15}/></NavLink></Panel>
    <Panel title="פרויקטים">{projects.slice(0,5).map(p=><div className="dc-item" key={p.id}><b dir="auto">{p.name}</b><span dir="ltr">{word(p.branch)}</span></div>)}{!projects.length&&<Empty>מלאי אינו זמין</Empty>}<NavLink className="dc-link" to={link('projects')}>כל הפרויקטים <ArrowLeft size={15}/></NavLink></Panel>
    <Panel title="משאבי מערכת"><div className="dc-item"><span>זיכרון פיזי</span><b dir="ltr">{fixture?'Fixture בלבד':size(snapshot?.memory_bytes)}</b></div><div className="dc-item"><span>שטח דיסק פנוי</span><b dir="ltr">{fixture?'Fixture בלבד':size(snapshot?.disk?.free)}</b></div><NavLink className="dc-link" to={link('resources')}>משאבים <ArrowLeft size={15}/></NavLink></Panel>
    <Panel title="דורש תשומת לב"><Empty>{fixture?pending.length+' בקשות בדיקה ממתינות':'בקשות אישור חיות אינן זמינות בחוזה הקיים.'}</Empty><NavLink className="dc-link" to={link('inbox')}>מרכז אישורים <ArrowLeft size={15}/></NavLink></Panel></div></>}
   {section==='projects'&&<Panel title={fixture?'פרויקט בדיקה':'מלאי Git מקומי שמור'}>{!fixture&&<p className="dc-muted">עודכן: {time(snapshot?.projects?.at)} · {snapshot?.projects?.partial?'חלקי':'אין הבטחת שלמות'} · לא קטלוג Apex חי</p>}{projects.map(p=><div className="dc-item" key={p.id}><b dir="auto">{p.name}</b><span dir="ltr">{word(p.branch)}</span>{!fixture&&<NavLink to={'/projects/'+encodeURIComponent(p.id)}>פרטים</NavLink>}</div>)}{!projects.length&&<Empty>אין תצפית זמינה</Empty>}</Panel>}
   {section==='agents'&&<Panel title="סוכנים וסשנים">{fixture?<><div className="dc-item"><b>Synthetic agent</b><span>Fixture</span></div>{runs.map(r=><NavLink key={r.id} className="dc-item" to={link('session',r.id)}><span dir="ltr">{r.id}</span><span>{r.state}</span></NavLink>)}</>:<><Empty>פעולות סוכן חסומות עד לחוזה A0/A2 מאומת. אין קריאת מצב ספק חדש.</Empty>{Object.entries(snapshot?.agent_deck??{}).map(([state,count])=><div key={state} className="dc-item"><span dir="ltr">{state}</span><b>{typeof count==="number"?count:"לא ידוע"}</b></div>)}<p className="dc-muted">Agent Deck בלבד · לא כלל הסשנים הפעילים.</p><NavLink to="/agents">נתוני Gateway ו־Agent Deck קיימים (ראיות מוגבלות)</NavLink></>}</Panel>}
   {section==='inbox'&&<Panel title="בקשות אישור">{fixture?pending.map(r=><NavLink className="dc-item" key={r.id} to={link('session',r.id)}><b>אישור בדיקה</b><span dir="ltr">{r.id}</span></NavLink>):<Empty>מקור אישורים חי טרם חובר. אין הרשאות שניתן לשנות כאן.</Empty>}{fixture&&!pending.length&&<Empty>אין בקשות בדיקה ממתינות</Empty>}</Panel>}
   {section==='resources'&&<Panel title="משאבים ומקור נתונים"><div className="dc-item"><span>זיכרון</span><b dir="ltr">{fixture?'Fixture בלבד':size(snapshot?.memory_bytes)}</b></div><div className="dc-item"><span>דיסק פנוי</span><b dir="ltr">{fixture?'Fixture בלבד':size(snapshot?.disk?.free)}</b></div><div className="dc-item"><span>מקור</span><span>{fixture?'Fixture':word(snapshot?.provenance?'API v1.0':'לא ידוע')}</span></div><NavLink to="/health">מדידות קיימות והיסטוריה</NavLink></Panel>}
   {section==='new'&&<Panel title="הגשת משימה"><form className="dc-form" onSubmit={submit}><label>פרויקט<select aria-label="פרויקט" value={project} onChange={e=>setProject(e.target.value)} required><option value="">בחר פרויקט</option>{projects.map(p=><option key={p.id} value={p.id}>{p.name}</option>)}</select></label><label>סוכן<select aria-label="סוכן" required value={agent} onChange={e=>setAgent(e.target.value)}><option value="">בחר סוכן</option>{agents.map(a=><option key={a.id} value={a.id}>{a.name}</option>)}</select></label><label>מטרה<input aria-label="מטרה" value={fixture?'Synthetic approval exercise':''} readOnly placeholder="ממתין לחוזה הגשת משימות מאושר"/></label><p className="dc-muted">{fixture?'פעולת בדיקה קבועה בלבד; אין קלט פרטי או הרצת מודל.':'הגשה חיה אינה זמינה: נדרש חוזה הרשאה, idempotency ו־capability catalog מאושרים.'}</p><button className="dc-primary" disabled={!fixture||!project||!agent}> {fixture?'צור משימת בדיקה':'הגש משימה (חסום)'}</button>{notice&&<p role="alert">{notice}</p>}</form></Panel>}
   {section==='session'&&<Panel title="פרטי סשן">{session?<><div className="dc-item"><b dir="ltr">{session.id}</b><span dir="ltr">{session.state}</span></div><p>סוכן ופרויקט סינתטיים · לא נוצר סשן ספק</p><h3>אירועים</h3><ol className="dc-events"><li>1 · משימת בדיקה נוצרה · {time(session.at)}</li><li>2 · בקשת אישור סינתטית · {time(session.at)}</li>{session.decisionAt&&<li>3 · {session.state==='succeeded'?'אושרה והסתיימה בדיקת UI':'נדחתה בדיקת UI'} · {time(session.decisionAt)}</li>}</ol>{session.state==='waiting_approval'&&<div className="dc-actions"><button onClick={()=>decide(session,'succeeded')}>אשר בדיקה</button><button onClick={()=>decide(session,'canceled')}>דחה בדיקה</button></div>}<h3>תוצרים</h3>{session.state==='succeeded'?<button onClick={download}><FileText size={16}/> הורד תוצר סינתטי</button>:<Empty>אין תוצר זמין</Empty>}</>:<Empty>סשן אינו זמין במצב הנוכחי. לא נטענו נתונים פרטיים מהדפדפן.</Empty>}</Panel>}
   </>}
   <p className="dc-foot">PWA: {version.worker} · אין שמירת API, סשנים אמיתיים או תוצרים פרטיים במטמון; נשמר רק מפתח בירור שהונפק בשרת עד יישוב ההגשה · {fixture?'רק Fixture קבוע נשמר מקומית':'נתונים חיים נטענים מחדש'}</p>
  </main></div>
 </div>
}
