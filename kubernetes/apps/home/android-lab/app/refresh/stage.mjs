import gp from 'google-play-scraper';
import fs from 'node:fs/promises';
import {setTimeout as wait} from 'node:timers/promises';
import assert from 'node:assert/strict';
const dir='/candidates';
const captured=new Date().toISOString();
const data={captured,market:'US',collection:'TOP_FREE',source:'Google Play',charts:{},versions:{}};
const ids=new Set();
for(const category of ['APPLICATION','GAME']){
 const list=await gp.list({category,country:'us',lang:'en',num:200,collection:'TOP_FREE'});
 assert.equal(list.length,200);
 data.charts[category]=list.map(({appId,title,developer,free})=>{
  assert(free===true&&title&&developer&&/^\w+(\.\w+)+$/.test(appId)&&!ids.has(appId));
  ids.add(appId);
  return [appId,title,developer,free];
 });
 await wait(2000);
}
const watch=JSON.parse(await fs.readFile('/watch/watch.json','utf8'));
for(const appId of watch.slice(0,30)){
 assert(/^\w+(\.\w+)+$/.test(appId));
 try{
  const app=await gp.app({appId,country:'us',lang:'en'});
  data.versions[appId]={version:app.version,updated:app.updated,publisher:app.developer};
 }catch{data.versions[appId]={unavailable:true}}
 await wait(2000);
}
const file=captured.replace(/[:.]/g,'-')+'.json';
await fs.writeFile(dir+'/'+file,JSON.stringify(data),{flag:'wx'});
await fs.writeFile(dir+'/latest.tmp',JSON.stringify(data));
await fs.rename(dir+'/latest.tmp',dir+'/latest.json');
console.log('Staged',file,ids.size,'packages for review');
