import assert from 'node:assert/strict';
import {readPending,writePending,clearPending,withJournal,STORAGE_KEY} from '../src/submission-journal.js';
import {lookupSubmission} from '../src/command-api.js';
const a='12345678-1234-4321-8123-123456789abc',b='12345678-1234-4321-8123-123456789abd',run='87654321-1234-4321-8123-123456789abc';
const map=new Map(),storage={getItem:k=>map.get(k)??null,setItem:(k,v)=>map.set(k,v),removeItem:k=>map.delete(k)};
assert.equal(readPending(storage),null);writePending(a,storage);assert.deepEqual([...map],[[STORAGE_KEY,a]]);
assert.equal(readPending(storage),a);assert.throws(()=>writePending(b,storage));assert.equal(clearPending(b,storage),false);
assert.throws(()=>writePending('private prompt',storage));assert.equal(readPending(storage),a);
let requested;
globalThis.fetch=async (path,opts)=>{requested={path,opts};return new Response(JSON.stringify({run_id:run}),{headers:{'content-type':'application/json'}})};
assert.deepEqual(await lookupSubmission(a),{status:'committed',run_id:run});assert.equal(requested.path,'/api/v2/workflow-runs/by-key?idempotency_key='+a);assert.equal(requested.opts.method,'GET');assert.equal(requested.opts.cache,'no-store');assert.equal(requested.opts.credentials,'same-origin');
for(const status of [401,403,404,503]){globalThis.fetch=async()=>new Response('{}',{status,headers:{'content-type':'application/json'}});await assert.rejects(lookupSubmission(a));assert.equal(readPending(storage),a)}
globalThis.fetch=async()=>new Response(JSON.stringify({status:'not_found'}),{headers:{'content-type':'application/json'}});
assert.deepEqual(await lookupSubmission(a),{status:'not_found'});assert.equal(readPending(storage),a);
globalThis.fetch=async()=>new Response(JSON.stringify({run_id:'bad'}),{headers:{'content-type':'application/json'}});await assert.rejects(lookupSubmission(a));assert.equal(readPending(storage),a);
assert.equal(clearPending(a,storage),true);assert.equal(readPending(storage),null);
assert.throws(()=>withJournal(()=>{},{}));let lock;assert.equal(await withJournal(()=>42,{request:(name,opts,fn)=>{lock=opts.mode;return Promise.resolve(fn())}}),42);assert.equal(lock,'exclusive');
map.set(STORAGE_KEY,'invalid key!');assert.throws(()=>readPending(storage));assert.throws(()=>writePending(a,storage));
console.log('PASS opaque journal, cross-tab lock boundary, same-origin no-store GET, committed lookup, unknown/denied retention and invalid response');
