import assert from 'node:assert/strict';
import {loadPortfolio,selectPortfolio} from '../src/portfolio-client.js';
const base=process.argv[2];
assert.match(base,/^http:\/\/127\.0\.0\.1:[0-9]+$/);
function request(identity){return async(url,options)=>{
 const r=await fetch(base+url,{...options,headers:{'X-Fixture-Identity':identity}});
 assert.match(r.headers.get('Cache-Control')||'',/no-store/);
 return r;
}}
const owner=request('fixture-owner'),limited=request('fixture-limited');
const all=await loadPortfolio(undefined,owner);
assert.equal(all.count,2);assert.equal(all.edges.length,1);
const one=await loadPortfolio(undefined,limited);
assert.equal(one.count,1);assert.equal(one.edges.length,0);
const choice=await selectPortfolio('gh:1',one,undefined,limited);
assert.equal(choice.project.project_id,'gh:1');assert.equal(choice.edges.length,0);
assert.equal(choice.execution_authorized,false);
await assert.rejects(()=>selectPortfolio('gh:2',all,undefined,limited),/denied/);
await assert.rejects(()=>loadPortfolio(undefined,request('unknown')),/denied/);
console.log('PASS real loopback HTTP: project selection, cross-scope denial, no-store');
