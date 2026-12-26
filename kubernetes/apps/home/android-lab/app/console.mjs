import http from 'node:http';
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
import {randomBytes} from 'node:crypto';

const exec = promisify(execFile);
const token = randomBytes(24).toString('hex');
const page = `<!doctype html><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Play Lab</title>
<style>
body{margin:0;background:#11191c;color:#effaf5;font:16px system-ui;text-align:center}
header,footer{display:flex;align-items:center;justify-content:center;gap:12px;height:8vh}
span{color:#88e7bf;font-size:14px}img{display:block;height:82vh;max-width:100%;margin:auto;touch-action:none;user-select:none}
button{background:#23363a;color:inherit;border:1px solid #416064;border-radius:8px;padding:9px 16px;cursor:pointer}
</style>
<header><strong>Play Lab</strong><span id="status">Connecting…</span></header>
<img draggable="false" alt="Android display">
<footer><button data-key="4">Back</button><button data-key="3">Home</button><button data-key="187">Recent</button><button data-key="224">Wake</button></footer>
<script nonce="${token}">
const img=document.querySelector('img'), statusEl=document.querySelector('#status');
async function request(path,body){
 const res=await fetch(path,{method:'POST',headers:{'X-Lab':'${token}'},body:JSON.stringify(body)});
 if(!res.ok) throw Error('Device unavailable');
 return res;
}
async function refresh(){
 if(!document.hidden) try{
  const next=URL.createObjectURL(await (await request('/screen')).blob());
  URL.revokeObjectURL(img.src);img.src=next;statusEl.textContent='Connected';
 }catch{statusEl.textContent='Waiting for Android…'}
 setTimeout(refresh,350);
}
refresh();
const point=e=>[Math.floor(e.offsetX*img.naturalWidth/img.width),Math.floor(e.offsetY*img.naturalHeight/img.height)];
let start;
img.onpointerdown=e=>{img.setPointerCapture(e.pointerId);start=[...point(e),Date.now()]};
img.onpointerup=e=>{
 if(!start)return;
 const [x,y,t]=start,[a,b]=point(e),ms=Math.min(2000,Date.now()-t);start=null;
 request('/input',Math.hypot(x-a,y-b)<10&&ms<450?['tap',x,y]:['swipe',x,y,a,b,Math.max(100,ms)]);
};
for(const button of document.querySelectorAll('button')) button.onclick=()=>request('/input',['keyevent',+button.dataset.key]);
</script>`;

http.createServer(async (req,res)=>{
 res.setHeader('Cache-Control','no-store');
 res.setHeader('Content-Security-Policy',`default-src 'none'; script-src 'nonce-${token}'; style-src 'unsafe-inline'; img-src blob:; connect-src 'self'; frame-ancestors 'none'`);
 const fail=code=>res.writeHead(code).end();
 if(!/^127\.0\.0\.1:\d+$/.test(req.headers.host||''))return fail(403);
 if(req.method==='GET'&&req.url==='/health')return res.end('ok');
 if(req.method==='GET'&&req.url==='/')return res.writeHead(200,{'Content-Type':'text/html; charset=utf-8'}).end(page);
 if(req.method!=='POST'||req.headers['x-lab']!==token||req.headers.origin!=='http://'+req.headers.host)return fail(403);
 try{
  if(req.url==='/screen'){
   const {stdout}=await exec('adb',['exec-out','screencap','-p'],{encoding:'buffer',maxBuffer:10*1024*1024,timeout:8000});
   if(stdout.length<8||stdout.readUInt32BE(0)!==0x89504e47)return fail(503);
   return res.writeHead(200,{'Content-Type':'image/png'}).end(stdout);
  }
  if(req.url!=='/input')return fail(404);
  let body='';
  for await(const chunk of req){body+=chunk;if(body.length>128)return fail(413)}
  const [action,...args]=JSON.parse(body);
  if(!['tap','swipe','keyevent'].includes(action)||args.length!==({tap:2,swipe:5,keyevent:1})[action]||
    !args.every(n=>Number.isInteger(n)&&n>=0&&n<=4096)||(action==='keyevent'&&![4,3,187,224].includes(args[0])))return fail(400);
  await exec('adb',['shell','input',action,...args.map(String)],{timeout:6000});
  res.end('ok');
 }catch{return fail(503)}
}).listen(8080,'127.0.0.1');
