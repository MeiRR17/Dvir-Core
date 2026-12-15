import {defineConfig} from 'vite';
import {deflateSync} from 'node:zlib';
import {createHash} from 'node:crypto';
import {readFileSync} from 'node:fs';
function icon(n){
 const u32=x=>{const b=Buffer.alloc(4);b.writeUInt32BE(x>>>0);return b};
 const crc=b=>{let c=0xffffffff;for(const x of b){c^=x;for(let i=0;i<8;i++)c=(c>>>1)^((c&1)?0xedb88320:0)}return (c^0xffffffff)>>>0};
 const chunk=(name,data)=>{const p=Buffer.concat([Buffer.from(name),data]);return Buffer.concat([u32(data.length),p,u32(crc(p))])};
 const rows=Buffer.alloc(n*(1+n*3));for(let y=0;y<n;y++)for(let x=0;x<n;x++){const a=x/n,b=y/n;const mark=(a>.28&&a<.37&&b>.25&&b<.75)||(a>.37&&a<.61&&((b>.25&&b<.34)||(b>.66&&b<.75)))||(a>.61&&a<.70&&b>.34&&b<.66);const p=y*(1+n*3)+1+x*3;rows.set(mark?[236,250,248]:[25,48,67],p)}
 return Buffer.concat([Buffer.from([137,80,78,71,13,10,26,10]),chunk('IHDR',Buffer.concat([u32(n),u32(n),Buffer.from([8,2,0,0,0])])),chunk('IDAT',deflateSync(rows)),chunk('IEND',Buffer.alloc(0))]);
}
export default defineConfig({base:'/refine/',server:{proxy:{'/api':{target:'http://127.0.0.1:8766',changeOrigin:false}}},build:{sourcemap:false},plugins:[{name:'dvir-pwa-release',generateBundle(_,bundle){
 const hash=createHash('sha256');for(const name of ['manifest.webmanifest','sw.js','icon.svg']){hash.update(name);hash.update(readFileSync(new URL('./public/'+name,import.meta.url)))}for(const key of Object.keys(bundle).sort()){const entry=bundle[key];hash.update(key);hash.update(entry.type==='chunk'?entry.code:entry.source)}
 for(const n of [192,512])this.emitFile({type:'asset',fileName:'icon-'+n+'.png',source:icon(n)});
 this.emitFile({type:'asset',fileName:'version.json',source:JSON.stringify({version:hash.digest('hex').slice(0,16)})});
}}]});
