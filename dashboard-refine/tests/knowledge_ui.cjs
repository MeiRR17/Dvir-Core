const assert=require('node:assert/strict');
const {chromium}=require('../../integrations/mcp/node_modules/playwright');
const {createHash}=require('node:crypto');
const fs=require('node:fs');
(async()=>{
 const base=process.argv[2],pdf=process.argv[3];
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1440,height:900}});
  const errors=[],external=[];
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{if(!r.url().startsWith(base+'/'))external.push(r.url().split('?')[0])});
  await page.goto(base+'/refine/#/knowledge');
  await page.getByRole('heading',{name:'Interactive local knowledge search',exact:true}).waitFor({timeout:30000});
  const panel=page.locator('.panel').filter({has:page.getByRole('heading',{name:'Interactive local knowledge search',exact:true})});
  const source=Buffer.from('רכבות נוסעים מחברות בין תחנות מרכזיות ומאפשרות נסיעה ללא מכונית.','utf8');
  await panel.getByLabel('Knowledge document').setInputFiles({name:'synthetic-transport.txt',mimeType:'text/plain',buffer:source});
  await panel.getByRole('button',{name:'Index selected file',exact:true}).click();
  await panel.getByText('Selected document indexed locally',{exact:true}).waitFor({timeout:90000});
  await panel.getByRole('button',{name:'Index selected file',exact:true}).click();
  await panel.getByText('Identical source already indexed; original label retained',{exact:true}).waitFor({timeout:90000});
  await panel.getByLabel('Semantic search query').fill('תחבורה מסילתית');
  await panel.getByRole('button',{name:'Search local corpus',exact:true}).click();
  await panel.getByText('synthetic-transport.txt',{exact:true}).waitFor({timeout:90000});
  await panel.getByText('SHA-256 '+createHash('sha256').update(source).digest('hex'),{exact:true}).waitFor();
  await panel.getByLabel('Knowledge document').setInputFiles(pdf);
  await panel.getByRole('button',{name:'Index selected file',exact:true}).click();
  await panel.getByText('Selected document indexed locally',{exact:true}).waitFor({timeout:90000});
  await panel.getByLabel('Semantic search query').fill('לימוד תורה');
  await panel.getByRole('button',{name:'Search local corpus',exact:true}).click();
  await panel.getByText('fixture.pdf',{exact:true}).waitFor({timeout:90000});
  assert.equal(await panel.getByText(/Page 1.*text-layer/).count(),1);
  await panel.getByText('SHA-256 '+createHash('sha256').update(fs.readFileSync(pdf)).digest('hex'),{exact:true}).waitFor();
  assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
  const refusal=await page.evaluate(async()=>{
    const auth=await (await fetch('/api/control-token')).json();
    const h={'Content-Type':'application/json','X-Dvir-Control':auth.token};
    const a=await fetch('/api/knowledge-action',{method:'POST',headers:h,body:JSON.stringify({action:'search',query:'fixture',path:'/private'})});
    const b=await fetch('/api/knowledge-action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({action:'search',query:'fixture'})});
    return [a.status,b.status];
  });
  assert.deepEqual(refusal,[400,403]);
  console.log('PASS real browser TXT ingestion, dedup, semantic Hebrew search, PDF page provenance, rejected path and missing token; no page errors or external requests');
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
