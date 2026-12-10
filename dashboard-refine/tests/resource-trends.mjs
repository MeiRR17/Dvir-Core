import assert from 'node:assert/strict';
import {resourceTrends} from '../src/resourceTrends.mjs';
const eq=(a,b)=>assert.deepEqual(a,b);
const sample=(epoch,extra={})=>({epoch,source:'launchd-sampler-v1',cpu_busy_percent:90,memory_free_percent:10,disk_total:100,disk_free:5,swap_used_bytes:100,elapsed_ms:500,...extra});
const scenarios=[
()=>{const a=resourceTrends([],3600);eq(a.samples,0);eq(a.freshness,'unavailable');eq(a.metrics[0].p95,null)},
()=>{const a=resourceTrends([sample(3540),sample(3540),sample(3480,{cpu_busy_percent:20}),sample(3601),sample(0,{source:'old'}),sample(-1)],3600);eq(a.samples,2);eq(a.occupiedMinuteSlots,2);eq(a.metrics[0].thresholdObservations,1);eq(a.metrics[0].p95,90)},
()=>{const a=resourceTrends([sample(3000),sample(3240)],3600);eq(a.gaps,1);eq(a.freshness,'stale')},
()=>{const a=resourceTrends([sample(3540,{cpu_busy_percent:Infinity,memory_free_percent:-1,disk_free:101,elapsed_ms:null})],3600);eq(a.metrics[0].missing,1);eq(a.metrics[1].latest,null);eq(a.metrics[4].latest,null);eq(a.metrics[5].latest,null)},
()=>{const a=resourceTrends([sample(3300),sample(3540,{cpu_busy_percent:null})],3600);eq(a.freshness,'recent');eq(a.metrics[0].freshness,'stale')},
()=>{const a=resourceTrends([sample(0),sample(86340)],86400,24);eq(a.expectedMinuteSlots,1440);eq(a.samples,2)}
];
scenarios.forEach(f=>f());console.log('PASS 6 resource trend scenarios');
