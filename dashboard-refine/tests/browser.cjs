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
  for(const name of ['Roadmap','Projects','AI Agents','AI Models','Desktop & Displays','Applications','MCP Servers','Containers','Automations','Knowledge Engine','Storage & Backups','System Health','Settings','Overview']){
    await nav(name);console.log('PASS',name);
  }
  await nav('Roadmap');assert.equal(await page.locator('tbody tr').count(),71);
  await page.getByLabel('Task status',{exact:true}).selectOption('blocked');assert.equal(await page.locator('tbody tr').count(),8);
  await page.getByLabel('Task status',{exact:true}).selectOption('all');
  const roadmapData=await page.request.get('http://127.0.0.1:8766/api/status');
  const acceptedCount=(await roadmapData.json()).roadmap.tasks.filter(t=>t.status==='accepted').length;
  await page.getByLabel('Task status',{exact:true}).selectOption('accepted');
  assert.equal(await page.locator('tbody tr').count(),acceptedCount);
  await page.getByLabel('Evidence filter',{exact:true}).selectOption('missing');
  assert.equal(await page.locator('tbody tr details.task-evidence').count(),0);
  await page.getByLabel('Evidence filter',{exact:true}).selectOption('documented');
  assert.equal(await page.locator('tbody tr').count(),acceptedCount);
  await page.locator('details.task-evidence summary').first().click();
  await page.locator('details.task-evidence[open]').getByText('Remaining limits:',{exact:true}).waitFor();
  await page.getByLabel('Evidence filter',{exact:true}).selectOption('all');
  await page.getByLabel('Task status',{exact:true}).selectOption('all');
  console.log('PASS accepted task evidence and commit links');
  await nav('Knowledge Engine');
  const benchmark=page.locator('.panel').filter({has:page.getByRole('heading',{name:'Hebrew retrieval benchmark',exact:true})});
  assert.equal(await benchmark.locator('tbody tr').count(),2);
  console.log('PASS Hebrew semantic benchmark view');
  const pdf=page.locator('.panel').filter({has:page.getByRole('heading',{name:'PDF extraction and OCR',exact:true})});
  assert.equal(await pdf.locator('tbody tr').count(),2);
  await pdf.getByText('Tesseract OCR',{exact:true}).waitFor();
  console.log('PASS PDF extraction evidence');
  const asr=page.locator('.panel').filter({has:page.getByRole('heading',{name:'Local Hebrew transcription',exact:true})});
  assert.equal(await asr.locator('tbody tr').count(),1);
  await asr.getByText('mlx-whisper 0.4.3',{exact:true}).waitFor();
  console.log('PASS local Hebrew transcription evidence');
  await page.getByRole('heading',{name:'Interactive local knowledge search',exact:true}).waitFor();
  await page.getByRole('button',{name:'Index selected file',exact:true}).waitFor();
  assert.equal(await page.getByRole('button',{name:'Index selected file',exact:true}).isDisabled(),true);
  console.log('PASS explicit knowledge input controls');
  const source=page.getByLabel('Knowledge source type',{exact:true});
  await source.selectOption('zotero-csl');
  assert.equal(await page.getByLabel('Knowledge document').getAttribute('accept'),'.json');
  await source.selectOption('logseq-page');
  assert.equal(await page.getByLabel('Knowledge document').getAttribute('accept'),'.md');
  await source.selectOption('document');
  const research=page.locator('.panel').filter({has:page.getByRole('heading',{name:'Research import and restore',exact:true})});
  assert.equal(await research.locator('tbody tr').count(),2);
  console.log('PASS research source selection and restore evidence');


  await nav('AI Models');
  const lifecycle=page.locator('.panel').filter({has:page.getByRole('heading',{name:'Bounded model lifecycle',exact:true})});
  assert.equal(await lifecycle.locator('tbody tr').count(),1);
  await lifecycle.getByText('released',{exact:true}).waitFor();
  console.log('PASS local model lifecycle evidence');



  await nav('Automations');
  const ops=page.locator('.panel').filter({has:page.getByRole('heading',{name:'Approved workflow operations',exact:true})});
  await ops.getByRole('button',{name:'Run health check',exact:true}).click();
  await ops.getByText('Workflow succeeded',{exact:true}).waitFor({timeout:100000});
  console.log('PASS real fixed health workflow from Refine');
  await nav('System Health');
  await page.getByRole('heading',{name:'Top processes by CPU',exact:true}).waitFor();
  const cpuPanel=page.locator('.panel').filter({has:page.getByRole('heading',{name:'Top processes by CPU',exact:true})});
  assert.ok(await cpuPanel.locator('tbody tr').count()>1);
  await page.getByRole('heading',{name:'Resource incidents',exact:true}).waitFor();
  console.log('PASS process diagnostics and incident panel');
  await nav('Storage & Backups');
  await page.getByRole('heading',{name:'Protected storage',exact:true}).waitFor();
  await page.getByRole('heading',{name:'Backup and restore evidence',exact:true}).waitFor();
  await page.getByLabel('Cleanup category',{exact:true}).selectOption('production');
  const cleanup=page.locator('.panel').filter({has:page.getByRole('heading',{name:'Cleanup review',exact:true})});
  assert.equal(await cleanup.locator('tbody tr').count(),3);
  await page.getByLabel('Cleanup category',{exact:true}).selectOption('all');
  console.log('PASS cleanup scope, protected inventory and restore evidence');
  await nav('MCP Servers');
  await page.getByRole('heading',{name:'Scoped MCP operations',exact:true}).waitFor();
  const scoped=page.locator('.panel').filter({has:page.getByRole('heading',{name:'Scoped MCP operations',exact:true})});
  assert.equal(await scoped.locator('tbody tr').count(),4);
  console.log('PASS scoped MCP evidence view');
  const browserPanel=page.locator('.panel').filter({has:page.getByRole('heading',{name:'Isolated browser acceptance',exact:true})});
  assert.equal(await browserPanel.locator('tbody tr').count(),2);
  assert.equal(await browserPanel.getByText('functional test passed',{exact:true}).count(),2);
  console.log('PASS isolated browser acceptance evidence');
  const codePanel=page.locator('.panel').filter({has:page.getByRole('heading',{name:'Scoped code and documentation acceptance',exact:true})});
  assert.equal(await codePanel.locator('tbody tr').count(),3);
  assert.equal(await codePanel.getByText('functional test passed',{exact:true}).count(),3);
  console.log('PASS scoped code and public documentation evidence');


  await nav('AI Agents');
  await page.getByRole('heading',{name:'Plan execution ledger',exact:true}).waitFor();
  const ledger=page.locator('.panel').filter({has:page.getByRole('heading',{name:'Plan execution ledger',exact:true})});
  const planResponse=await page.request.get('http://127.0.0.1:8766/api/status');
  const observedPlans=(await planResponse.json()).plan_overview.recent;
  const initialRows=await ledger.locator('tbody tr').count();
  assert.equal(initialRows,Math.max(1,observedPlans.length));
  await page.getByLabel('Plan state',{exact:true}).selectOption('draft');
  assert.equal(await ledger.locator('tbody tr').count(),Math.max(1,observedPlans.filter(r=>r.status==='draft').length));
  await page.getByLabel('Plan state',{exact:true}).selectOption('all');
  console.log('PASS private plan ledger and recovery review');
  const assignments=page.locator('.panel').filter({has:page.getByRole('heading',{name:'Workstream assignment readiness',exact:true})});
  assert.equal(await assignments.locator('tbody tr').count(),10);
  await assignments.getByText('Disabled',{exact:true}).waitFor();
  console.log('PASS workstream assignment readiness');

  await nav('Projects');assert.ok(await page.locator('tbody tr').count()>1);
  await page.getByLabel('Search projects',{exact:true}).fill('Dvir-Core-maintenance');
  await page.getByRole('link',{name:'Dvir-Core-maintenance',exact:true}).click();
  await page.getByText('Workstream ownership',{exact:true}).waitFor();
  assert.equal(await page.locator('.panel').filter({has:page.getByText('Workstream ownership',{exact:true})}).locator('tbody tr').count(),10);
  await page.getByRole('link',{name:'← All projects',exact:true}).click();
  await page.getByLabel('Search projects',{exact:true}).waitFor();
  console.log('PASS project detail and verified workstream mapping');
  let refreshBody;
  await page.route('**/api/project-refresh',async route=>{refreshBody=route.request().postDataJSON();await route.fulfill({status:409,contentType:'application/json',body:JSON.stringify({ok:false,message:'Fixture: prior snapshot retained'})})});
  await page.getByRole('button',{name:'Refresh inventory',exact:true}).click();
  await page.getByText('Fixture: prior snapshot retained',{exact:true}).waitFor();
  assert.deepEqual(refreshBody,{action:'refresh'});
  await page.unroute('**/api/project-refresh');
  console.log('PASS project refresh refusal UI (intercepted fixture)');


  await nav('Applications');assert.equal(await page.locator('tbody tr').count(),50);
  await page.getByLabel('Find application',{exact:true}).fill('Peekaboo');assert.equal(await page.locator('tbody tr').count(),1);
  await page.getByRole('link',{name:'Peekaboo',exact:true}).click();
  await page.getByText('Full integration',{exact:true}).waitFor();console.log('PASS application filtering and detail');
  await nav('Containers');
  const diagnostics=page.locator('.panel').filter({has:page.getByRole('heading',{name:'Live container diagnostics',exact:true})});
  await diagnostics.getByText('paperless / app',{exact:true}).waitFor();
  await diagnostics.getByText('paperless / broker',{exact:true}).waitFor();
  await page.getByRole('heading',{name:'Bounded log diagnostics',exact:true}).waitFor();
  console.log('PASS observed container diagnostics');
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
  for(const width of [3440,1728,1440,1024,768,390]){
    await page.setViewportSize({width,height:900});
    const layout=await page.evaluate(()=>({scroll:document.documentElement.scrollWidth,kpis:document.querySelectorAll('.overview-kpis .card').length,nav:document.querySelectorAll('nav a').length}));
    assert.ok(layout.scroll<=width+1,JSON.stringify(layout));assert.equal(layout.kpis,4);assert.equal(layout.nav,14);
    console.log('PASS responsive layout',width);
  }
  await page.setViewportSize({width:1440,height:900});
  await page.getByRole('button',{name:'Switch to dark theme'}).click();
  assert.equal(await page.locator('html').getAttribute('data-theme'),'dark');
  await page.reload();await page.getByRole('button',{name:'Switch to light theme'}).waitFor();
  assert.equal(await page.locator('html').getAttribute('data-theme'),'dark');
  await page.getByRole('button',{name:'Switch to light theme'}).click();
  assert.equal(await page.locator('html').getAttribute('data-theme'),'light');
  await page.keyboard.press('Control+k');await page.getByLabel('Global application search').fill('Peekaboo');
  await page.locator('.results').getByRole('link',{name:'Peekaboo',exact:true}).click();
  await page.getByText('Full integration',{exact:true}).waitFor();
  console.log('PASS persistent theme and command search');

  assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
  console.log('PASS no page errors and no external network requests');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exit(1)});
