import fs from 'node:fs/promises';
import {createHash} from 'node:crypto';
import {dirname,join} from 'node:path';
import {execFile,spawn} from 'node:child_process';
import {promisify} from 'node:util';
import {setTimeout as delay} from 'node:timers/promises';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {realpathSync} from 'node:fs';

const exec = promisify(execFile);
import {adb,validPackage,discover,saveJson} from './catalogue.mjs';

const revision=3;
const isMain=process.argv[1] && pathToFileURL(realpathSync(process.argv[1])).href===import.meta.url;
// A mounted ConfigMap rotates its real directory whenever the app list changes.
const helper=fileURLToPath(new URL('./split_info.py',isMain?pathToFileURL(process.argv[1]):import.meta.url));
export async function classifyPart(file,result,bytes){
  const part={...result,file};
  if(!/^split_config\.[a-zA-Z0-9_+-]+\.apk$/.test(file)||result.dex_count!==0||
      result.classification!=='incomplete'||result.warnings?.length!==1||
      result.warnings[0]!=='No DEX inspected')return part;
  const info=await new Promise((resolve,reject)=>{
    const child=spawn(process.platform==='win32'?'python':'python3',
      [helper],{timeout:15000});
    let out='';
    child.on('error',reject);
    child.stdout.on('data',chunk=>out+=chunk);
    child.stdin.on('error',reject);
    child.on('close',code=>{
      if(code!==0)return reject(Error('Cannot inspect split'));
      try{resolve(JSON.parse(out))}catch(e){reject(e)}
    });
    child.stdin.end(bytes);
  });
  if(!info)return part;
  return {...part,...info,classification:'no_dex_config',warnings:info.native_libraries?['Native libraries not inspected']:[]};
}
export function summarize(parts) {
  if (!parts.length) throw Error('No installed APKs');
  if (parts.some(p=>p.classification==='integrity_indicators_found')) return 'integrity_indicators_found';
  if(!parts.some(p=>p.file==='base.apk' && p.dex_count>0))return 'incomplete';
  return parts.every(p=>['no_static_integrity_indicators','no_dex_config'].includes(p.classification))?
    'no_static_integrity_indicators':'incomplete';
}
export async function inventory(pkg,dir,scan,shell=adb,read=readApk) {
  if(!validPackage(pkg)) throw Error('Invalid package ID');
  async function snapshot(){
    const paths=(await shell('pm','path',pkg)).split(/\r?\n/).map(s=>s.replace(/^package:/,'')).sort();
    if(paths.length>128||paths.some(p=>!/^\/data\/app\/[A-Za-z0-9_.=~+\/-]+\.apk$/.test(p)||p.includes('..'))) throw Error('Expected installed user application');
    const row=(await shell('pm','list','packages','-i','--show-versioncode',pkg)).split(/\r?\n/).find(l=>l.startsWith('package:'+pkg+' '));
    if(!row||!/(?:^|\s)installer=com\.android\.vending(?:\s|$)/.test(row))throw Error('Unverified Play installer');
    const version=row.match(/versionCode:(\d+)/)?.[1];
    if(!version) throw Error('Missing version');
    return {paths,version};
  }
  const {paths,version}=await snapshot();
  const filename=dir+'/'+pkg+'-'+version+'.json';
  const names=paths.map(p=>p.split('/').pop());
  try {
    const prior=JSON.parse(await fs.readFile(filename,'utf8'));
    const retry=prior.parts.some(p=>!p.limits_mib&&p.warnings?.some(w=>w.startsWith('Skipped unsupported or oversized DEX:')));
    if(!retry&&prior.revision===revision&&JSON.stringify(prior.parts.map(p=>p.file))===JSON.stringify(names))return false;
  }catch(e){if(e.code!=='ENOENT')throw e}
  const parts=[];
  for(const [i,path] of paths.entries()){
    const bytes=await read(path);
    parts.push(await classifyPart(names[i],scan(bytes),bytes));
  }
  const after=await snapshot();
  if(after.version!==version||JSON.stringify(paths)!==JSON.stringify(after.paths)) throw Error('Installation changed during scan');
  const coverage={
    scope:'installed_root_dex_only',
    dex_files:parts.reduce((n,p)=>n+p.dex_count,0),
    config_splits_without_dex:parts.filter(p=>p.classification==='no_dex_config').length,
    native_libraries_in_config_splits:parts.reduce((n,p)=>n+(p.native_libraries||0),0),
    incomplete_parts:parts.filter(p=>p.classification==='incomplete'||p.warnings?.some(w=>w.startsWith('Skipped'))).map(p=>p.file)
  };
  const report={revision,coverage,installer:'com.android.vending',package:pkg,version_code:version,source:'installed_apks',scanned_at:new Date().toISOString(),classification:summarize(parts),enforcement:'unknown',parts};
  report.artifact_set_sha256=createHash('sha256').update(JSON.stringify(parts.map(p=>[p.file,p.sha256]))).digest('hex');
  try{
    const old=await fs.readFile(filename);
    const archive=join(dirname(dir),'history');
    await fs.mkdir(archive,{recursive:true});
    await fs.writeFile(join(archive,pkg+'-'+version+'-'+createHash('sha256').update(old).digest('hex')+'.json'),old,{mode:0o600});
  }catch(e){if(e.code!=='ENOENT')throw e}
  await saveJson(filename,report);
  return true;
}
async function readApk(path){
  return (await exec('adb',['exec-out','cat',path],{encoding:'buffer',timeout:120000,maxBuffer:384*1024*1024})).stdout;
}
export async function cycle(){
  const {scanInstalled:scan}=await import('/scanner/scan.mjs');
  if(typeof scan!=='function')throw Error('Waiting for updated installed APK scanner');
  const dir='/state/reports';
  await fs.mkdir(dir,{recursive:true});
  const apps=JSON.parse((await exec('python3',['/lab/manager.py','approved'])).stdout);
  const devices=await discover(apps);
  let prior={apps:[]};
  try{prior=JSON.parse(await fs.readFile('/state/discovery.json','utf8'))}
  catch(e){if(e.code!=='ENOENT')throw e}
  const previous=new Map(prior.apps.map(a=>[a.id,a]));
  let failures=0;
  for(const item of devices){
    if(item.status!=='ready')continue;
    const last=previous.get(item.id);
    if(last?.version_code===item.version_code)item.version_name=last.version_name;
    if(!item.version_name){
      try{
        const pkg=await adb('dumpsys','package',item.id);
        item.version_name=pkg.match(/^\s*versionName=([^\r\n]{1,160})$/m)?.[1]?.trim();
      }catch{ /* A display name is optional. Always collect evidence by version code. */ }
    }
    try{item.scan=await inventory(item.id,dir,scan)?'scanned':'unchanged'}
    catch(e){item.scan='failed';failures++;console.error('Scan incomplete',item.id,e.code||e.message)}
  }
  const summary={checked_at:new Date().toISOString(),apps:devices};
  await saveJson('/state/discovery.json',summary);
  console.log(JSON.stringify({checked:apps.length,failures}));
  return failures;
}
async function main(){
  if(process.argv.includes('--once')){
    process.exitCode=await cycle()?1:0;
    return;
  }
  while(true){
    try{
      if(await adb('getprop','sys.boot_completed')==='1'){
        await cycle();
        await delay(15*60*1000);
        continue;
      }
    }catch(e){console.error('Collector retry',e.code||e.message)}
    await delay(30000);
  }
}
if(isMain)await main();
