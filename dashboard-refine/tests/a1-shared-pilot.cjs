// Run only against A4's authorized, isolated shared server. No server implementation here.
// Supply an ephemeral Playwright storage-state file issued by A4's test setup.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const {chromium}=require(process.env.A1_PLAYWRIGHT||'../../integrations/mcp/node_modules/playwright');
const origin=new URL(process.env.A1_SHARED_ORIGIN||'http://invalid.invalid');
assert.equal(origin.protocol,'http:');assert.ok(['127.0.0.1','localhost'].includes(origin.hostname));
assert.equal(origin.pathname,'/');assert.equal(origin.search,'');assert.equal(origin.hash,'');assert.equal(origin.username,'');assert.equal(origin.password,'');
assert.equal(process.env.A1_SHARED_AUTHORIZED,'synthetic-pilot');
const auth=process.env.A1_SHARED_STORAGE_STATE;assert.ok(auth&&fs.statSync(auth).isFile());
const mode=process.env.A1_SHARED_CASE||'success';assert.ok(['success','cancel'].includes(mode));
const goal=process.env.A1_SHARED_GOAL||'Synthetic report';assert.ok(goal.startsWith('Synthetic')&&goal.length<=200);
let phase='start';
const base=origin.origin+'/refine/#/command/',storageKey='dvir-a1-pending-request-v1';
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try{
  const ctx=await browser.newContext({viewport:{width:390,height:844},storageState:auth,serviceWorkers:'block'});
  phase='authenticated HTTP bootstrap';
 const response=await ctx.request.get(origin.origin+'/api/v2/command-center');
  assert.equal(response.status(),200);assert.match(response.headers()['cache-control']||'',/\bno-store\b/i);
  const initial=await response.json();assert.equal(initial.schema_version,'2.0');assert.equal(initial.execution_mode,'synthetic');assert.equal(initial.capabilities.approve,false);assert.equal(initial.approvals.length,0);assert.equal(initial.projects.projects.length,1);assert.deepEqual(initial.projects.edges,[]);assert.equal(initial.resources.reserved_jobs,0);assert.equal(initial.capabilities.submit,true);
  // Exact built static assets must be served, not routed into the API guard.
  phase='static assets and denied routes';
  const html=await ctx.request.get(origin.origin+'/refine/');assert.equal(html.status(),200);
  const assets=[...(await html.text()).matchAll(/(?:src|href)="(\/refine\/assets\/[A-Za-z0-9_.-]+\.(?:js|css))"/g)].map(m=>m[1]);
  assert.ok(assets.some(a=>a.endsWith('.js'))&&assets.some(a=>a.endsWith('.css')));
  for(const asset of assets){const res=await ctx.request.get(origin.origin+asset);assert.equal(res.status(),200);assert.match(res.headers()['content-type']||'',asset.endsWith('.js')?/javascript/:/text\/css/);assert.ok((await res.body()).length>0)}
  for(const path of ['/refine/assets/bad%2Fname.js','/refine/assets/index.js?alias=1','/api/status','/api/control-token','/api%2Fv2/command-center']){
    const res=await ctx.request.get(origin.origin+path);assert.ok([400,403,404].includes(res.status()),'unexpected allowed route '+path);
  }
  console.log('PASS built JS/CSS and malformed static/legacy route rejection');
  const workflow=initial.workflows.find(w=>w.id==='P01-fixture'&&w.enabled);
  assert.ok(workflow);const project=initial.projects.projects.find(p=>workflow.project_ids.includes(p.project_id));
  const agent=initial.agents.find(a=>a.available&&workflow.agent_ids.includes(a.id));assert.ok(project&&agent);
  let p=await ctx.newPage(),posts=0,canonical,key;
  p.on('response',res=>{const u=new URL(res.url());if(u.origin===origin.origin)console.log('HTTP',res.request().method(),u.pathname.replace(/[0-9a-f]{8}-[0-9a-f-]{27}/g,'RUN'),res.status())});
  p.on('pageerror',e=>console.log('browser error',e.name,String(e.message).slice(0,160)));
  phase='page load and live form';
  await p.goto(base+'new');await p.getByText('Backend סינתטי אמיתי',{exact:false}).waitFor();console.log('PASS actual browser bootstrap');phase='select project';await p.getByLabel('פרויקט',{exact:true}).selectOption(project.project_id);
  phase='select agent';await p.getByLabel('סוכן',{exact:true}).selectOption(agent.id);
  phase='select workflow';await p.getByLabel('תהליך',{exact:true}).selectOption(workflow.id);
  assert.equal(await p.getByLabel('מטרה',{exact:true}).inputValue(),goal);
  const grant=initial.approved_submissions.find(g=>g.goal===goal&&g.project_id===project.project_id&&g.agent_id===agent.id&&g.workflow_id===workflow.id);assert.ok(grant);
  // Chrome sends the original request; intercept only its real response.
  // route.fetch previously returned HTTP 400 before the server accepted a run.
  ctx.on('request',req=>{
   if(req.method()==='POST'&&req.url()===origin.origin+'/api/v2/workflow-runs'){
    posts++;key=req.postDataJSON().idempotency_key;
   }
  });
  const cdp=await ctx.newCDPSession(p);
  let injectionError=null,finishDrop;
  const dropDone=new Promise(resolve=>{finishDrop=resolve});
  await cdp.send('Fetch.enable',{patterns:[{urlPattern:origin.origin+'/api/v2/workflow-runs',requestStage:'Response'}]});
  cdp.on('Fetch.requestPaused',async e=>{
   try{
    if(e.request.method!=='POST'){await cdp.send('Fetch.continueRequest',{requestId:e.requestId});return}
    console.log('Original browser POST status',e.responseStatusCode);
    const response=await cdp.send('Fetch.getResponseBody',{requestId:e.requestId});
    const payload=JSON.parse(response.base64Encoded?Buffer.from(response.body,'base64').toString('utf8'):response.body);
    if(e.responseStatusCode!==200)throw Error('POST denied: '+String(payload.error??'unknown'));
    assert.equal(key,grant.idempotency_key);canonical=payload.run_id;assert.match(canonical,/^[a-f0-9-]{36}$/);
   }catch(err){injectionError=err;console.log('Response interception:',err.message)}
   finally{await cdp.send('Fetch.failRequest',{requestId:e.requestId,errorReason:'Failed'}).catch(err=>{injectionError=err;console.log('Response drop failed:',err.message)});finishDrop()}
  });
  phase='click approved grant';await p.getByRole('button',{name:'הגש משימה',exact:true}).click();phase='await lost acknowledgment recovery';
  await p.getByText('קיימת הגשה שטרם יושבה מול השרת.').waitFor();
  await Promise.race([dropDone,new Promise((_,reject)=>setTimeout(()=>reject(Error('response drop timeout')),15000))]);
  assert.ifError(injectionError);assert.ok(canonical&&key);assert.equal(await p.evaluate(k=>localStorage.getItem(k),storageKey),key);
  phase='close and reopen form';await p.close();p=await ctx.newPage();
  const lookup=p.waitForResponse(res=>new URL(res.url()).pathname==='/api/v2/workflow-runs/by-key'&&res.status()===200);
  await p.goto(base+'new');assert.equal((await (await lookup).json()).run_id,canonical);
  await p.getByRole('button',{name:'פתח הרצה ששוחזרה'}).waitFor({timeout:30000});
  await p.getByRole('button',{name:'פתח הרצה ששוחזרה'}).click();
  await p.getByText(canonical,{exact:true}).waitFor();assert.ok(p.url().endsWith(canonical));
  assert.equal(await p.evaluate(k=>localStorage.getItem(k),storageKey),null);assert.equal(posts,1);console.log('PASS original POST committed, closed form recovered via actual by-key, one POST');
  phase='reload and reconnect';await p.reload();await p.getByText(canonical,{exact:true}).waitFor();
  await ctx.setOffline(true);await p.getByText('הנתונים אינם עדכניים; פעולות שינוי מושבתות.').waitFor({timeout:15000});
  assert.equal(await p.getByRole('button',{name:'בקש ביטול'}).isDisabled(),true);
  const reconnected=p.waitForResponse(res=>new URL(res.url()).pathname==='/api/v2/command-center'&&res.status()===200);
  await ctx.setOffline(false);await reconnected;await p.getByText('הנתונים אינם עדכניים; פעולות שינוי מושבתות.').waitFor({state:'hidden',timeout:15000});console.log('PASS actual disconnect/reconnect');
  phase='terminal '+mode;
  if(mode==='cancel'){
   const b=p.getByRole('button',{name:'בקש ביטול'});await b.waitFor();await b.click({timeout:15000});
   await p.locator('.dc-panel .dc-item').first().getByText('canceled',{exact:true}).waitFor({timeout:90000});
  }else{
   await p.locator('.dc-panel .dc-item').first().getByText('succeeded',{exact:true}).waitFor({timeout:90000});
   await p.locator('details').nth(5).waitFor({timeout:15000});assert.equal(await p.locator('details').count(),6);
   const status=await ctx.request.get(origin.origin+'/api/v2/workflow-runs/'+canonical);assert.equal(status.status(),200);
   const run=await status.json();const receipt=await ctx.request.get(origin.origin+'/api/v2/workflow-runs/'+canonical+'/artifacts?after=0&limit=50');assert.equal(receipt.status(),200);
   const items=(await receipt.json()).items;assert.equal(items.length,6);
   for(const item of items){const node=run.nodes.find(n=>n.id===item.node_id);assert.equal(node.output_digest,item.sha256);const row=p.locator('details').filter({hasText:item.node_id+' · SHA-256'});await row.locator('summary').click();assert.ok((await row.innerText()).includes(item.sha256));assert.notEqual(await row.locator('pre').innerText(),'לא זמין')}
   console.log('PASS six authoritative artifact receipts rendered');
  }
  const events=await p.locator('.dc-events li').allTextContents();assert.ok(events.length>0);assert.equal(new Set(events.map(x=>x.split(' · ')[0])).size,events.length);
  const final=await ctx.request.get(origin.origin+'/api/v2/command-center');assert.equal(final.status(),200);
  const finalData=await final.json();const runs=finalData.runs.filter(r=>r.run_id===canonical);assert.equal(runs.length,1);assert.equal(finalData.runs.length,1);assert.equal(finalData.resources.reserved_jobs,0);
  assert.deepEqual(await p.evaluate(()=>caches.keys()),[]);
  console.log('PASS shared A4 HTTP pilot '+mode+', dropped real acknowledgment, one POST, scoped recovery, reload, reconnect, authoritative event receipts');
 }finally{await browser.close()}
})().catch(e=>{console.error(e.name+': shared pilot test failed at '+phase+'; '+String(e.message).split('\n')[0]);process.exit(1)});
