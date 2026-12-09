const el=id=>document.getElementById(id), gib=n=>n==null?"Unavailable":(n/1073741824).toFixed(1)+" GiB";
const esc=x=>String(x??"Unknown").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
let data=null;
function metric(label,value,detail){return '<div class="col-sm-6 col-lg-3"><div class="card"><div class="card-body"><div class="subheader">'+esc(label)+'</div><div class="h1 mt-2 mb-1">'+esc(value)+'</div><div class="text-secondary">'+esc(detail)+'</div></div></div></div>';}
function badge(status){let c={healthy:"green",available:"blue",partial:"yellow",planned:"secondary",unknown:"secondary",unverified:"secondary",detected:"green","not detected":"secondary","not checked":"secondary"}[status]||"secondary";return '<span class="badge bg-'+c+'-lt">'+esc(status)+'</span>';}
function renderTools(){if(!data)return;let q=el("search").value.toLowerCase();el("tools").innerHTML=data.registry.filter(r=>[r.name,r.role,r.stage].join(" ").toLowerCase().includes(q)).map(r=>'<tr><td>'+esc(r.rank)+'</td><td class="fw-medium">'+esc(r.name)+'</td><td>'+esc(r.stage)+'</td><td>'+badge(r.detected===null?"not checked":r.detected?"detected":"not detected")+(r.evidence?'<div class="small text-secondary">'+esc(r.evidence.status)+' · '+esc(r.evidence.version??"")+'<br>'+esc(r.evidence.detail)+'</div>':r.pending_reason?'<div class="small text-secondary">'+esc(r.pending_reason)+'</div>':"")+'</td><td>'+esc(r.role)+'</td></tr>').join("");}
function render(d){data=d;let used=(100*d.disk.used/d.disk.total).toFixed(1),w=d.workspace,s=d.storage;
el("updated").textContent="Live sample: "+new Date(d.at).toLocaleString();
el("metrics").innerHTML=metric("Disk free",gib(d.disk.free),used+"% used")+metric("Unified memory",gib(d.memory_bytes),"Physical capacity")+metric("Managed Chrome windows",w.windows,w.connected===true?"External monitor connected":"Saved display state")+metric("Workspace runs",w.runs,"Last exit: "+(w.last_exit??"Unknown"));
let h=d.hardware||{}, vm=h.vm||{};
el("hardware").innerHTML=(h.displays||[]).map(t=>metric(t.builtin?"Built-in display":"External display",t.hz==null?"Unknown":t.hz+" Hz",t.resolution+" · rotation "+t.rotation+"°")).join("")+metric("Wired memory",gib(vm.wired),"Non-pageable memory")+metric("Compressed memory",gib(vm.compressed),"Physical compressor pages")+metric("CPU load average",h.cpu_load??"Unavailable","1 / 5 / 15 min; not CPU percent");
el("models").innerHTML=h.models===null||h.models===undefined?"Ollama unavailable":'<p class="text-secondary">'+esc(h.models.length)+' installed models · '+esc(h.loaded_models===null?"Unknown":h.loaded_models.length)+' loaded. Individual sizes can share files.</p><div class="table-responsive"><table class="table"><thead><tr><th>Model</th><th>Reported size</th><th>Modified</th></tr></thead><tbody>'+h.models.map(m=>'<tr><td>'+esc(m.name)+'</td><td>'+esc(m.size)+'</td><td>'+esc(m.modified)+'</td></tr>').join("")+'</tbody></table></div>';
let gw=d.gateway;
el("gateway").innerHTML=gw?metric("Recent gateway records",gw.sampled,"Last 100 records at most")+Object.entries(gw.status_counts).map(([k,v])=>metric(k,v,"Recorded state; not live process status")).join(""):metric("Agent Gateway","Unavailable","No readable task metadata");
let ad=d.agent_deck;
el("agent-deck").innerHTML=ad?metric("Registered sessions",ad.total,"Agent Deck only")+metric("Running",ad.running,"Managed sessions")+metric("Waiting",ad.waiting,"Managed sessions")+metric("Errors",ad.error,"Managed sessions"):metric("Agent Deck","Unavailable","No confirmed local status");
renderServices(d);
el("knowledge").innerHTML=d.knowledge?metric("Indexed text chunks",d.knowledge.chunks,"Local lexical search; explicit file ingestion"):metric("Knowledge engine","Unavailable","Index not initialized");
let wf=d.workflow;
el("workflow").innerHTML=wf?metric(wf.name,wf.status,"Finished: "+(wf.finished_at??"Pending")):metric("Maintenance workflow","Not run","On-demand local Dagu");
el("modules").innerHTML=d.modules.map(m=>'<div class="col-md-6 col-xl-4"><div class="card h-100"><div class="card-body"><div class="d-flex justify-content-between gap-2"><h3 class="card-title">'+esc(m.name)+'</h3>'+badge(m.status)+'</div><p class="text-secondary mb-0">'+esc(m.detail)+'</p></div></div></div>').join("");
let max=Math.max(1,...s.targets.map(t=>t.bytes));el("storage").innerHTML='<p class="text-secondary">Latest scan: '+esc(s.at??"No scan")+' · '+esc(d.swap??"Swap unavailable")+'</p>'+s.targets.map(t=>'<div class="mb-3"><div class="d-flex justify-content-between"><span>'+esc(t.name)+' · '+esc(t.policy)+' · '+esc(t.at??"Unknown date")+'</span><strong>'+esc(gib(t.bytes))+(t.complete?"":" (partial)")+'</strong></div><div class="progress progress-sm mt-1"><div class="progress-bar" style="width:'+Math.max(0,Math.min(100,t.bytes/max*100))+'%"></div></div></div>').join("")+(s.duplicates?'<div class="alert alert-info mb-0">'+esc(s.duplicates.group_count)+' exact duplicate groups · '+esc(gib(s.duplicates.logical_duplicate_bytes))+' logical copies · '+(s.duplicates.partial?"Partial scan; ":"")+'physical reclaimable bytes unknown. Scanned: '+esc(s.duplicates.at??"Unknown")+'</div>':'');
let queue=d.cleanup_review||[];
el("cleanup-review").innerHTML='<p class="text-secondary">Review only. Observed sizes can overlap. Actual reclaimable bytes are unknown; no automatic deletion.</p><div class="table-responsive"><table class="table"><thead><tr><th>Candidate</th><th>Observed size</th><th>Required review</th></tr></thead><tbody>'+queue.map(t=>'<tr><td>'+esc(t.name)+'</td><td>'+esc(gib(t.observed_bytes))+(t.complete?"":" (partial)")+'</td><td>'+esc(t.action)+'</td></tr>').join("")+'</tbody></table></div>';
renderTools();}
let busy=false;async function refresh(){if(busy)return;busy=true;try{let r=await fetch("/api/status",{cache:"no-store"});if(!r.ok)throw Error("HTTP "+r.status);render(await r.json());el("error").classList.add("d-none");}catch(e){el("error").textContent="Refresh failed. Existing data, if shown, is stale. "+e.message;el("error").classList.remove("d-none");}finally{busy=false;}}


let actionBusy=false;
function renderServices(d){
 const active=(d.local_services||[]).some(x=>x.status==="running");
 el("local-services").innerHTML=metric("Container engine",d.container_engine??"Unavailable","Dedicated Colima profile; no auto-start")+(d.local_services||[]).map(x=>{
 const allowed=x.verified_at&&d.container_engine, running=x.status==="running";
 const action=running?"stop":"start";
 const disabled=actionBusy||(!running&&active);
 const port=Number(x.port);
 return '<div class="col-sm-6 col-lg-3"><div class="card"><div class="card-body"><div class="subheader">'+esc(x.name)+'</div><div class="h2 mt-2">'+esc(x.status)+'</div><p class="text-secondary small">'+esc(x.verified_at?"Verified: "+x.verified_at:"Commissioning pending")+'</p><div class="d-flex gap-2">'+(running&&Number.isInteger(port)?'<a class="btn btn-outline-primary btn-sm" target="_blank" rel="noopener noreferrer" href="http://127.0.0.1:'+port+'/">Open</a>':'')+(allowed?'<button class="btn btn-outline-secondary btn-sm" data-service="'+esc(x.key)+'" data-action="'+action+'" '+(disabled?'disabled':'')+'>'+ (running?'Stop':'Start')+'</button>':'')+'</div></div></div></div>';
 }).join("");
}
el("local-services").addEventListener("click",async event=>{
 const b=event.target.closest("button[data-service]");
 if(!b||actionBusy)return;
 const action=b.dataset.action, service=b.dataset.service;
 if(!confirm(action+" "+service+"?"))return;
 actionBusy=true;renderServices(data);
 el("service-message").textContent="Applying local service action…";
 try {
  const auth=await fetch("/api/control-token",{cache:"no-store"});
  if(!auth.ok)throw Error("Control token unavailable");
  const token=(await auth.json()).token;
  const res=await fetch("/api/service-action",{method:"POST",headers:{"Content-Type":"application/json","X-Dvir-Control":token},body:JSON.stringify({action,service})});
  const result=await res.json();
  el("service-message").textContent=result.message;
 }catch(e){el("service-message").textContent="Action result unavailable. Refresh status.";}
 finally{actionBusy=false;if(data)renderServices(data);refresh();}
});
el("refresh").addEventListener("click",refresh);el("search").addEventListener("input",renderTools);refresh();setInterval(refresh,30000);
