// Persist only one opaque server-issued request key, never goals, credentials, project IDs or results.
import {requestKey} from './command-api.js';
export const STORAGE_KEY='dvir-a1-pending-request-v1';
const LOCK='dvir-a1-pending-request-lock-v1';
export function readPending(storage=localStorage){
 const value=storage.getItem(STORAGE_KEY);
 if(value!==null&&!requestKey(value))throw Error('invalid journal');
 return value;
}
export function writePending(key,storage=localStorage){
 if(!requestKey(key))throw Error('invalid key');
 const old=readPending(storage);
 if(old!==null&&old!==key)throw Error('unresolved request');
 storage.setItem(STORAGE_KEY,key);
 if(readPending(storage)!==key)throw Error('journal write failed');
}
export function clearPending(key,storage=localStorage){
 if(!requestKey(key)||readPending(storage)!==key)return false;
 storage.removeItem(STORAGE_KEY);
 if(readPending(storage)!==null)throw Error('journal clear failed');
 return true;
}
// Serialized across same-origin tabs. Fail closed if browser cannot provide a lock.
export function withJournal(fn,locks=globalThis.navigator?.locks){
 if(!locks?.request)throw Error('cross-tab lock unavailable');
 return locks.request(LOCK,{mode:'exclusive'},fn);
}
