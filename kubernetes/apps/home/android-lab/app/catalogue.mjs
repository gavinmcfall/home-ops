import fs from 'node:fs/promises';
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
const exec=promisify(execFile);
export const validPackage=id=>typeof id==='string' && /^[a-zA-Z][\w]*(?:\.[a-zA-Z][\w]*)+$/.test(id);

export async function adb(...args){
  return (await exec('adb',['shell',...args],{timeout:20000,maxBuffer:8*1024*1024})).stdout.trim();
}
export function validate(apps){
  if(!Array.isArray(apps))throw Error('Expected app list');
  const ids=new Set();
  for(const app of apps){
    if(!validPackage(app.id)||ids.has(app.id)||![app.title,app.publisher].every(s=>typeof s==='string'&&s.trim()))
      throw Error('Invalid or duplicate approved app');
    ids.add(app.id);
  }
  return apps;
}
export async function discover(apps,shell=adb){
  validate(apps);
  const rows=(await shell('pm','list','packages','-3','-i','--show-versioncode')).split(/\r?\n/);
  const installed=new Map();
  for(const row of rows){
    const id=row.match(/^package:(\S+)/)?.[1];
    if(!validPackage(id))continue;
    const version=row.match(/\bversionCode:(\d+)/)?.[1];
    const play=/\binstaller=com\.android\.vending(?:\s|$)/.test(row);
    if(play||apps.some(a=>a.id===id))installed.set(id,{version,play});
  }
  const ids=new Set(apps.map(a=>a.id));
  return [...new Set([...ids,...installed.keys()])].map(id=>{
    const info=installed.get(id);
    const status=!ids.has(id)?'review':!info?'missing':info.play&&info.version?'ready':'verify_installer';
    return {id,status,version_code:info?.version};
  });
}
export async function saveJson(file,value){
  const temp=file+'.'+process.pid+'.tmp';
  await fs.writeFile(temp,JSON.stringify(value,null,2)+'\n',{mode:0o600});
  await fs.rename(temp,file);
}
