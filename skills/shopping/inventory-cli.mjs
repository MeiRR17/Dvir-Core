import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { randomUUID } from 'node:crypto';
import { emptyInventory, validateInventory, upsert, assess, applyFeedback } from './inventory.mjs';

const dir=path.join(os.homedir(),'.dvir-shopping-private');
const file=path.join(dir,'inventory.json');
function privateDirectory(){
  fs.mkdirSync(dir,{mode:0o700});
}
function ensureDirectory(){
  try{privateDirectory()}catch(e){if(e.code!=='EEXIST')throw e}
  const info=fs.lstatSync(dir);
  if(!info.isDirectory()||info.isSymbolicLink()||(info.mode&0o077)!==0||info.uid!==process.getuid())throw Error('Private directory is not owner-only; inspect permissions before proceeding');
}
function read(){
  ensureDirectory();
  let fd;
  try{fd=fs.openSync(file,fs.constants.O_RDONLY|fs.constants.O_NOFOLLOW)}
  catch(e){if(e.code==='ENOENT')return emptyInventory();throw e}
  try{
    const info=fs.fstatSync(fd);
    if(!info.isFile()||(info.mode&0o077)!==0||info.uid!==process.getuid())throw Error('Inventory file is not owner-only');
    return validateInventory(JSON.parse(fs.readFileSync(fd,'utf8')));
  }finally{fs.closeSync(fd)}
}
function write(state){
  validateInventory(state);
  const tmp=path.join(dir,'.inventory-'+randomUUID()+'.tmp');
  try{
    fs.writeFileSync(tmp,JSON.stringify(state,null,2)+'\n',{mode:0o600,flag:'wx'});
    fs.renameSync(tmp,file);
  }finally{try{fs.unlinkSync(tmp)}catch(e){if(e.code!=='ENOENT')throw e}}
}
function transaction(transform){
  ensureDirectory();
  const lock=path.join(dir,'.write-lock');
  fs.mkdirSync(lock,{mode:0o700});
  try{const result=transform(read());write(result.state);return result}
  finally{fs.rmdirSync(lock)}
}
try{
  if(typeof process.getuid!=='function'||typeof fs.constants.O_NOFOLLOW!=='number')throw Error('This CLI requires macOS or Linux');
  const [action,key,status,...args]=process.argv.slice(2);
  if(action==='set'&&key&&status&&!args.length){transaction(state=>({state:upsert(state,key,status,new Date().toISOString())}));console.log('Saved privately.')}
  else if(action==='feedback'&&!key){const events=JSON.parse(fs.readFileSync(0,'utf8'));const result=transaction(state=>applyFeedback(state,events));console.log(JSON.stringify({outcomes:result.outcomes}));}
  else if(action==='list'&&!key){console.log(JSON.stringify(read(),null,2))}
  else if(action==='assess-product'&&key&&status&&['confirmed','unconfirmed'].includes(args[0])){console.log(JSON.stringify(assess(read(),{capability:key,productKey:status,prerequisites:args.slice(1),incrementalBenefitConfirmed:args[0]==='confirmed'}),null,2))}
  else if(action==='assess'&&key&&(status==='confirmed'||status==='unconfirmed')){console.log(JSON.stringify(assess(read(),{capability:key,prerequisites:args,incrementalBenefitConfirmed:status==='confirmed'}),null,2))}
  else throw Error('Usage: node inventory-cli.mjs set KEY STATUS | feedback (JSON array on stdin) | list | assess KEY confirmed|unconfirmed [PREREQUISITE ...] | assess-product KEY PRODUCT_KEY confirmed|unconfirmed [PREREQUISITE ...]');
}catch(e){console.error(e.message);process.exitCode=1}
