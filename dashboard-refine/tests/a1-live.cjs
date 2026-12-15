const assert=require('node:assert/strict');
const fs=require('node:fs');
const {chromium}=require(process.env.A1_PLAYWRIGHT||'../../integrations/mcp/node_modules/playwright');
const ready=JSON.parse(fs.readFileSync(process.env.A1_READY,'utf8'));
const origin=ready.origin,base=origin+'/refine/#/command/';
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try{
 const ctx=await browser.newContext({viewport:{width:390,height:844},serviceWorkers:'block'});
 await ctx.addCookies([{name:'a1_test',value:ready.cookie,url:origin,httpOnly:true,sameSite:'Strict'}]);
 let p=await ctx.newPage(),errors=[];p.on('pageerror',e=>errors.push(e.message));
 await p.goto(base+'home');await p.getByText('Backend סינתטי אמיתי',{exact:false}).waitFor();
 await p.getByRole('link',{name:'פרויקטים',exact:true}).click();await p.getByText('example/repo1',{exact:true}).waitFor();assert.equal(await p.getByText('example/repo2',{exact:true}).count(),0);
 await p.getByRole('link',{name:'משאבים',exact:true}).click();await p.getByText('fixture-worker',{exact:true}).waitFor();
 async function submit(goal){
  await p.getByRole('link',{name:'משימה חדשה',exact:true}).click();
  await p.getByLabel('פרויקט',{exact:true}).selectOption('gh:1');
  await p.getByLabel('סוכן',{exact:true}).selectOption('fixture-engine');
  await p.getByLabel('תהליך',{exact:true}).selectOption('P01-fixture');
  await p.getByLabel('מטרה',{exact:true}).fill(goal);
  await p.getByRole('button',{name:'הגש משימה',exact:true}).click();
  await p.getByRole('heading',{name:'פרטי סשן'}).waitFor();
  await p.getByText('submitted',{exact:false}).waitFor();
  return p.url();
 }
 const runUrl=await submit('Synthetic report');
 await p.reload();await p.getByText('submitted',{exact:false}).waitFor();
 assert.equal(p.url(),runUrl);
 await ctx.setOffline(true);
 await p.getByText('הנתונים אינם עדכניים; פעולות שינוי מושבתות.').waitFor({timeout:15000});
 assert.equal(await p.getByRole('button',{name:'בקש ביטול'}).isDisabled(),true);
 await ctx.setOffline(false);
 await p.getByText('succeeded',{exact:true}).first().waitFor({timeout:90000});
 // Exact backend terminal state is first item, not an inferred progress mark.
 await p.locator('.dc-panel .dc-item').first().getByText('succeeded',{exact:true}).waitFor({timeout:90000});
 const eventSeq=await p.locator('.dc-events li').allTextContents();assert.ok(eventSeq.length>6);
 assert.equal(new Set(eventSeq.map(x=>x.split(' · ')[0])).size,eventSeq.length);
 assert.equal(await p.locator('details').count(),6);
 await p.locator('details').last().locator('summary').click();assert.ok((await p.locator('details').last().innerText()).includes('SHA-256'));
 await p.close();p=await ctx.newPage();await p.goto(runUrl);
 await p.locator('.dc-panel .dc-item').first().getByText('succeeded',{exact:true}).waitFor();
 assert.deepEqual(await p.locator('.dc-events li').allTextContents(),eventSeq);
 assert.equal(await p.getByText('אישורים אמיתיים אינם זמינים בחוזה שרת זה.').count(),1);
 console.log('PASS actual A8 Dagu workflow, A10 filtered projects, A6 resource view, A2 denied provider, cursor replay, offline reconnect, reload and closed-tab restore, six artifact receipts');
 // Persist first submission at A8, then deliberately drop the HTTP acknowledgment.
 await p.getByRole('link',{name:'משימה חדשה',exact:true}).click();
 await p.getByLabel('פרויקט',{exact:true}).selectOption('gh:1');
 await p.getByLabel('סוכן',{exact:true}).selectOption('fixture-engine');
 await p.getByLabel('תהליך',{exact:true}).selectOption('P01-fixture');
 await p.getByLabel('מטרה',{exact:true}).fill('Synthetic lost acknowledgment');
 const submitted=[];let drop=true;
 await p.route('**/api/v2/workflow-runs',async route=>{
   const payload=route.request().postDataJSON();submitted.push(payload.idempotency_key);
   if(drop){drop=false;const response=await route.fetch();assert.equal(response.status(),200);await route.abort('failed')}else await route.continue();
 });
 await p.getByRole('button',{name:'הגש משימה',exact:true}).click();
 await p.getByText('מצב השליחה אינו ידוע',{exact:false}).waitFor();
 await p.getByRole('button',{name:'הגש משימה',exact:true}).click();
 await p.getByText('submitted',{exact:false}).waitFor();
 assert.equal(submitted.length,2);assert.equal(submitted[0],submitted[1]);
 await p.unroute('**/api/v2/workflow-runs');
 const afterRetry=await ctx.request.get(origin+'/api/v2/command-center');
 assert.equal((await afterRetry.json()).runs.length,2);
 await p.locator('.dc-panel .dc-item').first().getByText('succeeded',{exact:true}).waitFor({timeout:90000});
 console.log('PASS lost HTTP acknowledgment, identical explicit retry, one durable A8 run');
 const cancelUrl=await submit('Synthetic cancellation');
 await p.getByRole('button',{name:'בקש ביטול'}).click();
 await p.locator('.dc-panel .dc-item').first().getByText('canceled',{exact:true}).waitFor({timeout:30000});
 assert.notEqual(cancelUrl,runUrl);console.log('PASS real A8 cancel of queued run');
 await p.getByRole('link',{name:'בית',exact:true}).click();
 await p.getByRole('button',{name:'פתח סביבת בדיקה סינתטית'}).click();
 await p.getByText('נתוני בדיקה בלבד · אין הרצת סוכן').waitFor();
 assert.equal(await p.getByText('example/repo1',{exact:true}).count(),0);
 await p.getByRole('button',{name:'חזרה לנתונים אמיתיים'}).click();
 await p.getByText('Backend סינתטי אמיתי',{exact:false}).waitFor();
 assert.deepEqual(await p.evaluate(async()=>await caches.keys()),[]);
 assert.equal(await p.evaluate(()=>Object.keys(localStorage).some(k=>k.includes('run')||k.includes('token'))),false);
 assert.deepEqual(errors,[]);
 const denied=await browser.newPage();await denied.goto(base+'new');
 await denied.getByText('אין הרשאה או שההרשאה פגה').waitFor();assert.equal(await denied.getByRole('button',{name:'הגש משימה (חסום)'}).isDisabled(),true);
 await denied.close();console.log('PASS fixture isolation, no private cache, unauthorized bootstrap fails closed');
 // Explicit HTTP contract fixture: baseline has no real approval implementation.
 const mock=await browser.newContext({serviceWorkers:'block'});
 await mock.addCookies([{name:'a1_test',value:ready.cookie,url:origin,httpOnly:true,sameSite:'Strict'}]);
 const approvalPage=await mock.newPage(),runId=runUrl.split('/').pop(),actionDigest='a'.repeat(64);
 let approvedBody,approvedToken,expectedToken;
 await mock.route('**/api/v2/command-center',async route=>{
   const res=await route.fetch();const x=await res.json();expectedToken=x.csrf_token;
   x.capabilities.approve=true;
   x.approvals=[{id:'test-approval',run_id:runId,action_digest:actionDigest,summary:'Synthetic contract-only approval',expires_at:Date.now()/1000+60},
     {id:'expired-approval',run_id:runId,action_digest:actionDigest,summary:'Expired contract-only approval',expires_at:1}];
   await route.fulfill({response:res,json:x});
 });
 await mock.route('**/api/v2/workflow-runs/*/approvals/*',async route=>{
   approvedBody=route.request().postDataJSON();approvedToken=route.request().headers()['x-dvir-csrf'];
   await route.fulfill({status:403,contentType:'application/json',body:'{}'});
 });
 await approvalPage.goto(base+'inbox');await approvalPage.getByText('Synthetic contract-only approval').waitFor();
 const expired=approvalPage.locator('.dc-item').filter({hasText:'Expired contract-only approval'});
 assert.equal(await expired.getByRole('button',{name:'אשר',exact:true}).isDisabled(),true);
 await approvalPage.locator('.dc-item').filter({hasText:'Synthetic contract-only approval'}).getByRole('button',{name:'אשר',exact:true}).click();
 await approvalPage.getByText('אין הרשאה או שההרשאה פגה').waitFor();
 assert.deepEqual(approvedBody,{decision:'approve',action_digest:actionDigest});assert.equal(approvedToken,expectedToken);
 await mock.close();console.log('PASS approval HTTP contract fixture: exact digest, CSRF, expired disabled, denied response; no approval effect');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
