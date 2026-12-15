/* Observed native samples only; no interpolation or predictions. */
export function resourceTrends(samples, now, hours=1) {
  if (![1,24].includes(hours) || !Number.isFinite(now)) throw new Error('Invalid observation window');
  const seconds=hours*3600, start=now-seconds;
  const byTime=new Map();
  for(const s of (Array.isArray(samples)?samples:[])){
    if(s?.source==='launchd-sampler-v1'&&Number.isFinite(s.epoch)&&s.epoch>=start&&s.epoch<=now)byTime.set(s.epoch,s);
  }
  const rows=[...byTime.values()].sort((a,b)=>a.epoch-b.epoch);
  const gaps=rows.slice(1).filter((s,i)=>s.epoch-rows[i].epoch>180).length;
  const last=rows.at(-1)?.epoch??null;
  const slots=new Set(rows.map(s=>Math.min(hours*60-1,Math.floor((s.epoch-start)/60))));
  const freshness=last===null?'unavailable':now-last>180?'stale':'recent';
  const rules=[
    ['CPU utilization','percent',s=>s.cpu_busy_percent,0,100,85,'high'],
    ['Memory diagnostic','percent',s=>s.memory_free_percent,0,100,15,'low'],
    ['Swap used','bytes',s=>s.swap_used_bytes,0,Number.MAX_SAFE_INTEGER,null,null],
    ['Disk free','bytes',s=>s.disk_free,0,Number.MAX_SAFE_INTEGER,null,null],
    ['Disk used','percent',s=>Number.isFinite(s.disk_total)&&s.disk_total>0&&Number.isFinite(s.disk_free)&&s.disk_free>=0&&s.disk_free<=s.disk_total?100*(s.disk_total-s.disk_free)/s.disk_total:null,0,100,90,'high'],
    ['Collection duration','milliseconds',s=>s.elapsed_ms,0,Number.MAX_SAFE_INTEGER,null,null]
  ];
  const metrics=rules.map(([label,unit,get,min,max,threshold,direction])=>{
    const valid=rows.map(s=>({epoch:s.epoch,value:get(s)})).filter(x=>Number.isFinite(x.value)&&x.value>=min&&x.value<=max);
    const sorted=valid.map(x=>x.value).sort((a,b)=>a-b);
    const latest=valid.at(-1)??null;
    return {label,unit,observations:valid.length,missing:rows.length-valid.length,latest,
      min:sorted[0]??null,max:sorted.at(-1)??null,p95:sorted.length?sorted[Math.ceil(sorted.length*.95)-1]:null,
      threshold,direction,thresholdObservations:threshold===null?null:valid.filter(x=>direction==='high'?x.value>=threshold:x.value<=threshold).length,
      freshness:latest===null?'unavailable':now-latest.epoch>180?'stale':'recent'};
  });
  return {hours,samples:rows.length,occupiedMinuteSlots:slots.size,expectedMinuteSlots:hours*60,gaps,last,freshness,metrics};
}
