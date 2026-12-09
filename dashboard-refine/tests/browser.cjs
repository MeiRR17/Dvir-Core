const assert=require('node:assert/strict');
const {chromium}=require('../../integrations/mcp/node_modules/playwright');
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1440,height:900}});
  const errors=[],external=[];page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{if(!r.url().startsWith('http://127.0.0.1:8766/'))external.push(r.url().split('?')[0])});
  await page.goto('http://127.0.0.1:8766/refine/');
  await page.getByText('Core systems',{exact:true}).waitFor({timeout:30000});
  async function nav(name){await page.locator('nav').getByRole('link',{name,exact:false}).click();await page.getByRole('heading',{name,exact:true,level:1}).waitFor();await page.locator('.panel').first().waitFor();}
  for(const name of ['Projects','AI Agents','AI Models','Desktop & Displays','Applications','MCP Servers','Containers','Automations','Knowledge Engine','Storage & Backups','System Health','Settings','Overview']){
    await nav(name);console.log('PASS',name);
  }
  await nav('Projects');assert.ok(await page.locator('tbody tr').count()>1);
  await nav('Applications');assert.equal(await page.locator('tbody tr').count(),50);
  await page.getByLabel('Find application',{exact:true}).fill('Peekaboo');assert.equal(await page.locator('tbody tr').count(),1);
  await page.getByRole('link',{name:'Peekaboo',exact:true}).click();
  await page.getByText('Full integration',{exact:true}).waitFor();console.log('PASS application filtering and detail');
  await nav('Containers');
  const startCount=await page.getByRole('button',{name:'Start',exact:true}).count(),stopCount=await page.getByRole('button',{name:'Stop',exact:true}).count();
  assert.ok(startCount+stopCount>0);
  // Validate the actual Refine mutation request shape without stopping a user's service.
  const stop=page.getByRole('button',{name:'Stop',exact:true}).first();
  if(await stop.count()){
    let captured;
    await page.route('**/api/service-action',async route=>{captured=route.request().postDataJSON();await route.fulfill({status:200,contentType:'application/json',body:JSON.stringify({ok:true,message:'Fixture action acknowledged'})})});
    page.once('dialog',d=>d.accept());
    await stop.click();await page.getByText('Service action completed',{exact:true}).waitFor();
    assert.equal(captured.action,'stop');assert.ok(['uptime-kuma','activepieces','paperless','searxng','open-webui'].includes(captured.service));
    console.log('PASS Refine mutation request (intercepted fixture, no live service stopped)');
  }
  await page.setViewportSize({width:390,height:844});await page.getByRole('button',{name:'Menu',exact:true}).click();await nav('Overview');
  console.log('PASS mobile navigation');
  assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
  console.log('PASS no page errors and no external network requests');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
