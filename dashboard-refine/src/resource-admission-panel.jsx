import React from 'react';
// A1 handoff: only an authenticated, no-store resource-intelligence.v1 projection.
// Never load this data via unauthenticated /api/status or localStorage.
const value=x=>Number.isFinite(x)?x.toLocaleString('he-IL'):'לא ידוע';
const bytes=x=>Number.isFinite(x)?(x/1073741824).toFixed(1)+' GiB':'לא ידוע';
const stamp=x=>Number.isFinite(x)?new Date(x*1000).toLocaleString('he-IL'):'לא ידוע';
export default function ResourceAdmissionPanel({resource,failed=false}){
 if(failed||resource?.schema_version!=='resource-intelligence.v1')return <section className="dc-panel"><h2>הקצאת משאבים</h2><p className="dc-muted">מקור משאבים מאומת אינו זמין. אין אישור הפעלה.</p></section>;
 return <section className="dc-panel" dir="rtl"><h2>הקצאת משאבים</h2>
 <div className="dc-item"><span>שריונות פעילים</span><b>{value(resource.reserved_jobs)} / {value(resource.concurrency_limit)}</b></div>
 <div className="dc-item"><span>תקציב הוצאה נוספת</span><b dir="ltr">{value(resource.incremental_spend_ceiling_usd)} USD</b></div>
 {(resource.workers??[]).map(w=><div key={w.id}><h3 dir="ltr">{w.id}</h3><p>{w.fresh&&w.available===true?'תצפית עדכנית':'לא זמין או מיושן'} · {stamp(w.observed_at)}</p><div className="dc-item"><span>CPU</span><b>{w.fresh?value(w.cpu_busy_percent):'לא ידוע'}{w.fresh&&Number.isFinite(w.cpu_busy_percent)?'%':''}</b></div><div className="dc-item"><span>דיסק פנוי</span><b>{w.fresh?bytes(w.disk_free_bytes):'לא ידוע'}</b></div></div>)}
 {(resource.providers??[]).map(p=><div key={p.id}><h3 dir="ltr">{p.id}</h3><p>{p.billing_verified_disabled===true?'חיוב נוסף אומת ככבוי':'הגדרת חיוב נוסף אינה מאומתת — חסום'}</p><p>מכסה: {p.quota_status==='available'?'זמינה בתצפית':p.quota_status==='quota_exhausted'?'מוצתה':'לא מאומתת'}</p>{(p.quota_windows??[]).map(q=><div className="dc-item" key={q.window_minutes}><span>{q.window_minutes===300?'5 שעות':'שבוע'} · {stamp(q.observed_at)}</span><b>{p.quota_status==='available'&&q.evidence==='quota'&&Number.isFinite(q.value)?value(q.value)+'% נוצלו':'לא ידוע'}</b></div>)}</div>)}
 <p className="dc-muted">זמינות מכסה אינה הרשאת הפעלה; הנתונים אינם נשמרים בדפדפן.</p></section>;
}
