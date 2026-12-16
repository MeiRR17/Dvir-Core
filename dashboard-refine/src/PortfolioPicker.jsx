import React,{useEffect,useState,useRef} from 'react';
import {loadPortfolio,selectPortfolio} from './portfolio-client.js';

// A1 mounts only in authenticated command center, outside synthetic mode.
// No provider execution or persisted selection. Parent receives null on reset.
export default function PortfolioPicker({onSelect,refreshKey=0}){
 const [catalog,setCatalog]=useState(null),[selection,setSelection]=useState(''),[detail,setDetail]=useState(null),[state,setState]=useState('loading');
 const generation=useRef(0),active=useRef(null),notify=useRef(onSelect);
 notify.current=onSelect;
 function reset(){setSelection('');setDetail(null);notify.current?.(null)}
 useEffect(()=>{
  const epoch=++generation.current;
  active.current?.abort();const c=new AbortController();active.current=c;
  reset();setCatalog(null);setState('loading');
  loadPortfolio(c.signal).then(data=>{if(epoch!==generation.current||c.signal.aborted)return;setCatalog(data);setState('ready')}).catch(e=>{if(epoch===generation.current&&!c.signal.aborted)setState(e.message==='denied'?'denied':'unavailable')});
  return()=>{generation.current++;active.current?.abort();notify.current?.(null)};
 },[refreshKey]);
 async function choose(id){
  const epoch=++generation.current;active.current?.abort();const c=new AbortController();active.current=c;
  reset();if(!id||!catalog){if(catalog)setState('ready');return}setSelection(id);setState('selecting');
  try{const d=await selectPortfolio(id,catalog,c.signal);if(epoch!==generation.current||c.signal.aborted)return;setDetail(d);setState('ready');notify.current?.(d.project.project_id)}
  catch(e){if(epoch!==generation.current||c.signal.aborted)return;reset();setCatalog(null);setState(e.message==='denied'?'denied':'unavailable')}
 }
 const message={loading:'טוען קטלוג מורשה',denied:'גישה לקטלוג נדחתה',unavailable:'הקטלוג אינו זמין',selecting:'מאמת בחירת פרויקט',ready:'קטלוג פרטי לקריאה בלבד'}[state];
 return <section className="dc-panel" dir="rtl"><h2>קטלוג פרויקטים</h2><p role="status">{message}</p>
 {catalog&&<><label>פרויקט מהקטלוג<select aria-label="פרויקט מהקטלוג" value={selection} onChange={e=>choose(e.target.value)}>
 <option value="">בחר פרויקט</option>{catalog.projects.map(p=><option key={p.project_id} value={p.project_id}>{p.repository.full_name}</option>)}</select></label>
 {!catalog.projects.length&&<p>אין פרויקטים מורשים</p>}</>}
 {detail&&<div><strong dir="auto">{detail.project.repository.full_name}</strong><p>{detail.project.division} · {detail.project.status}</p><p>קשרים מורשים: {detail.edges.length}</p><p>בחירה זו אינה הרשאת הרצה.</p></div>}</section>
}
