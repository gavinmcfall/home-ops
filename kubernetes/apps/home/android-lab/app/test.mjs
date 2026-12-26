import test from 'node:test';
import assert from 'node:assert/strict';
import {inventory,summarize} from './collect.mjs';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import {spawn} from 'node:child_process';
import {setTimeout as wait} from 'node:timers/promises';

test('split inventory, deduplication and update',async t=>{
  const dir=await fs.mkdtemp(path.join(os.tmpdir(),'android-lab-'));
  t.after(()=>fs.rm(dir,{recursive:true}));
  let version=1,reads=0;
  const pkg='org.example.demo';
  const shell=async (command,op)=>op==='path'?'package:/data/app/~~foo=/demo/base.apk\npackage:/data/app/~~foo=/demo/split.apk':'package:'+pkg+' versionCode:'+version+' installer=com.android.vending';
  const scan=file=>({classification:file.endsWith('split.apk')?'integrity_indicators_found':'no_static_integrity_indicators'});
  const run=()=>inventory(pkg,dir,scan,shell,async file=>{reads++;return file});
  assert.equal(await run(),true);
  const report=JSON.parse(await fs.readFile(path.join(dir,pkg+'-1.json')));
  assert.equal(report.classification,'integrity_indicators_found');
  assert.equal(report.enforcement,'unknown');
  assert.equal(await run(),false);
  assert.equal(reads,2);
  version++;
  assert.equal(await run(),true);
  assert.equal(reads,4);
  version++;
  await assert.rejects(inventory(pkg,dir,scan,shell,async file=>{version++;return file}),/changed/);
  await assert.rejects(inventory('invalid;pkg',dir,scan,shell),/Invalid/);
  assert.equal((await fs.readdir(dir)).length,2);
  assert.equal(summarize([{classification:'incomplete'}]),'incomplete');
});
test('loopback console rejects cross-origin and arbitrary inputs',async t=>{
  const server=spawn(process.execPath,['console.mjs'],{stdio:'inherit'});
  t.after(()=>server.kill());
  const origin='http://127.0.0.1:8080';
  let page;
  for(let i=0;i<30;i++){
    if(server.exitCode!==null)throw Error('Console failed to start');
    try{page=await (await fetch(origin)).text();break}catch{await wait(100)}
  }
  const token=page.match(/nonce="([0-9a-f]+)"/)[1];
  assert.equal((await fetch(origin+'/screen',{method:'POST'})).status,403);
  const post=o=>fetch(origin+'/input',{method:'POST',headers:{origin:o,'X-Lab':token},body:'["shell",1]'});
  assert.equal((await post('https://example.com')).status,403);
  assert.equal((await post(origin)).status,400);
});

import {discover,validate} from './catalogue.mjs';
import {classifyPart} from './collect.mjs';
import {execFileSync} from 'node:child_process';

test('only recognized DEX-free configurations are neutral',async()=>{
  const base={file:'base.apk',dex_count:6,classification:'no_static_integrity_indicators'};
  const empty={dex_count:0,classification:'incomplete',warnings:['No DEX inspected']};
  const zip=execFileSync(process.platform==='win32'?'python':'python3',['-c',
    "import io,sys,zipfile; b=io.BytesIO();z=zipfile.ZipFile(b,'w');z.writestr('AndroidManifest.xml',b'a');z.writestr('resources.arsc',b'b');z.close();sys.stdout.buffer.write(b.getvalue())"]);
  const config=await classifyPart('split_config.en.apk',empty,zip);
  assert.equal(config.kind,'resource_config');
  assert.equal(summarize([base,config]),base.classification);
  assert.equal(summarize([config]),'incomplete');
  assert.equal(summarize([base,await classifyPart('split_feature.apk',empty,zip)]),'incomplete');
  assert.equal(summarize([base,await classifyPart('split_config.en.apk',empty,Buffer.from('bad'))]),'incomplete');
  assert.equal(summarize([base,await classifyPart('split_config.en.apk',{...empty,warnings:['Skipped DEX','No DEX inspected']},zip)]),'incomplete');
  assert.equal(summarize([config,{...base,classification:'integrity_indicators_found'}]),'integrity_indicators_found');
});
test('discover Play candidates without granting permission',async()=>{
  const apps=['one','two','three'].map(id=>({id:'org.'+id,title:id,publisher:'Lab'}));
  assert.throws(()=>validate([...apps,apps[0]]));
  const result=await discover(apps,async()=>[
    'package:org.one versionCode:123 installer=com.android.vending',
    'package:org.two versionCode:9 installer=other',
    'package:org.four versionCode:3 installer=com.android.vending',
    'package:org.five versionCode:4 installer=other'].join('\n'));
  assert.deepEqual(result.map(r=>r.status),['ready','verify_installer','missing','review']);
});
