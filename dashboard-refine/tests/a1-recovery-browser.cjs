// Browser-level client contract test. HTTP responses are intercepted deliberately.
const assert=require('node:assert/strict');
const {chromium}=require(process.env.A1_PLAYWRIGHT||'../../integrations/mcp/node_modules/playwright');
const origin=process.env.A1_PREVIEW||'http://127.0.0.1:4173/refine/';
const run='87654321-1234-4321-8123-123456789abc',keyName='dvir-a1-pending-request-v1';
const hex='a'.repeat(64),proj='gh:1';
const bootstrap=()=>({schema_version:'2.0',execution_mode:'synthetic',projects:{schema_version:1,classification:'private',count:1,projects:[{project_id:proj,repository:{id:'1',full_name:'example/fixture'},workflow_refs:[],status:'unverified'}],edges:[]},resources:{schema_version:'1.0',workers:[{id:'fixture-worker',fresh:false,cpu_busy_percent:80}],providers:[]},agents:[{id:'fixture-engine',label:'Synthetic engine',available:true}],workflows:[{id:'P01-fixture',definition_digest:hex,project_ids:[proj],agent_ids:['fixture-engine'],enabled:true}],runs:committed?[{run_id:run,project:'fixture',state:'succeeded'}]:[],approvals:[],approved_submissions:committed?[grant(secondKey,'Other approved synthetic goal')]:[grant(grantKey,'Synthetic test goal')],capabilities:{submit:true,cancel:true,approve:false},csrf_token:'synthetic-csrf-token'});
const grantKey='12345678-1234-4321-8123-123456789abc',secondKey='12345678-1234-4321-8123-123456789abd';
let committed=false,posted=0,lookupCount=0,lookupMode='missing',key;
const grant=(k,g)=>({idempotency_key:k,project_id:proj,agent_id:'fixture-engine',workflow_id:'P01-fixture',definition_digest:hex,goal:g,expires_at:Date.now()/1000+600});
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try{
  const ctx=await browser.newContext({viewport:{width:390,height:844},serviceWorkers:'block'});
  await ctx.route('**/api/**',async route=>{
   const u=new URL(route.request().url()),p=u.pathname;
   const respond=(json,status=200)=>route.fulfill({status,json,headers:{'Cache-Control':'no-store'}});
   if(p==='/api/v2/command-center')return respond(bootstrap());
   if(p==='/api/v2/workflow-runs/by-key'){
    lookupCount++;assert.equal(route.request().method(),'GET');assert.equal(u.searchParams.get('idempotency_key'),key);
    if(lookupMode==='denied')return respond({},403);
    if(lookupMode==='missing')return respond({},404);
    return respond({run_id:run});
   }
   if(p==='/api/v2/workflow-runs'&&route.request().method()==='POST'){
    posted++;key=route.request().postDataJSON().idempotency_key;committed=true;
    assert.equal(key,grantKey);assert.equal(route.request().postDataJSON().inputs.goal,'Synthetic test goal');return route.abort('failed');
   }
   if(p==='/api/v2/workflow-runs/'+run)return respond({schema_version:'1.0',run_id:run,state:'succeeded',last_event_sequence:1,nodes:[]});
   if(p.endsWith('/events')){const after=Number(u.searchParams.get('after'));return respond({items:after?[]:[{seq:1,kind:'submitted',at:100}],next_cursor:1,last_event_sequence:1,has_more:false})}
   if(p.endsWith('/artifacts'))return respond({items:[],next_cursor:0,last_event_sequence:1,has_more:false});
   return respond({},503);
  });
  let p=await ctx.newPage();await p.goto(origin+'#/command/new');
  await p.getByLabel('פרויקט',{exact:true}).selectOption(proj);
  await p.getByLabel('סוכן',{exact:true}).selectOption('fixture-engine');
  await p.getByLabel('תהליך',{exact:true}).selectOption('P01-fixture');
  assert.equal(await p.getByLabel('מטרה',{exact:true}).inputValue(),'Synthetic test goal');assert.equal(await p.getByLabel('מטרה',{exact:true}).getAttribute('readonly'),'');
  await p.getByRole('button',{name:'הגש משימה',exact:true}).click();
  await p.getByText('קיימת הגשה שטרם יושבה מול השרת.').waitFor();
  await p.getByText('תוצאת ההגשה אינה ידועה',{exact:false}).first().waitFor();
  assert.equal(await p.evaluate(k=>localStorage.getItem(k),keyName),key);
  assert.ok(!(await p.evaluate(()=>JSON.stringify(localStorage))).includes('Synthetic test goal'));
  await p.close();p=await ctx.newPage();await p.goto(origin+'#/command/new');
  await p.getByText('קיימת הגשה שטרם יושבה מול השרת.').waitFor();
  await p.getByLabel('פרויקט',{exact:true}).selectOption(proj);
  await p.getByLabel('סוכן',{exact:true}).selectOption('fixture-engine');
  await p.getByLabel('תהליך',{exact:true}).selectOption('P01-fixture');
  assert.equal(await p.getByLabel('מטרה',{exact:true}).inputValue(),'Other approved synthetic goal');
  assert.equal(await p.getByRole('button',{name:'הגש משימה',exact:true}).isDisabled(),true);
  await p.getByText('תוצאת ההגשה אינה ידועה',{exact:false}).first().waitFor();
  lookupMode='denied';await p.getByRole('button',{name:'ברר הגשה קודמת'}).click();await p.getByText('אין הרשאה או שההרשאה פגה',{exact:false}).waitFor();
  assert.equal(await p.evaluate(k=>localStorage.getItem(k),keyName),key);
  lookupMode='found';await p.getByRole('button',{name:'ברר הגשה קודמת'}).click();
  await p.getByRole('button',{name:'פתח הרצה ששוחזרה'}).waitFor();
  await p.getByRole('button',{name:'פתח הרצה ששוחזרה'}).click();
  await p.getByText(run,{exact:true}).waitFor();assert.ok(p.url().endsWith(run));assert.equal(await p.evaluate(k=>localStorage.getItem(k),keyName),null);
  assert.equal(posted,1);assert.ok(lookupCount>=3);
  await p.getByRole('link',{name:'משאבים',exact:true}).click();await p.getByText('fixture-worker',{exact:true}).waitFor();assert.equal(await p.getByText('80%',{exact:true}).count(),0);
  assert.deepEqual(await p.evaluate(()=>caches.keys()),[]);
  console.log('PASS browser lost-ack/close/reopen, blocked new submission, missing/denied lookup retains key, committed lookup opens canonical run, one POST, no private prompt/cache, stale resource hidden (intercepted contract)');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
