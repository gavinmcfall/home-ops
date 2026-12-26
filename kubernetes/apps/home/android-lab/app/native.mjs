import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
const run=promisify(execFile);
const page=await readFile(new URL('./lab.html',import.meta.url),'utf8');
const closeMenu=new URL('./close-menu.py',import.meta.url).pathname;
const actions=new Map([['back',4],['home',3],['wake',224]]);
import http from 'node:http';
import net from 'node:net';
import {createRequire} from 'node:module';
import {readFile} from 'node:fs/promises';
import {randomBytes} from 'node:crypto';
const root='/state/native-v1';
const {WebSocketServer,createWebSocketStream}=createRequire(import.meta.url)(root+'/usr/share/nodejs/ws');
const clients=new WebSocketServer({noServer:true, maxPayload:2**20,perMessageDeflate:false});
const token=randomBytes(32).toString('hex');
import {gate,valid,origin,remote,track} from './access.mjs';
const handle=async(req,res)=>{
  const fail=code=>res.writeHead(code).end();
  if(await gate(req,res))return;
  if(req.method==='POST'){
    if(req.headers.origin!==origin(req)||req.headers['x-lab']!==token)return fail(403);
    const name=req.url.slice('/action/'.length);
    if(!req.url.startsWith('/action/'))return fail(404);
    try{
      if(name==='close')await run('python3',[closeMenu],{timeout:5000});
      else if(actions.has(name))await run('/state/sdk/platform-tools/adb',['shell','input','keyevent',String(actions.get(name))],{timeout:6000});
      else return fail(404);
      return res.end('ok');
    }catch{return fail(503)}
  }
  if(req.method!=='GET')return fail(403);
  res.setHeader('Cache-Control','no-store');
  res.setHeader('Referrer-Policy','no-referrer');
  res.setHeader('Content-Security-Policy',`default-src 'none'; script-src 'self' 'nonce-${token}'; style-src 'unsafe-inline'; img-src data: blob:; connect-src 'self' ${remote(req)?"wss":"ws"}://${req.headers.host}; frame-ancestors 'none'; base-uri 'none'`);
  if(req.url==='/health')return res.end('ok');
  if(req.url==='/'){
    res.writeHead(200,{'Content-Type':'text/html; charset=utf-8'});
    return res.end(page.replaceAll('TOKEN',token));
  }
  if(!/^\/(core|vendor)\/[-a-zA-Z0-9_./]+\.js$/.test(req.url)||req.url.includes('..'))return fail(404);
  try{
    const script=await readFile(root+'/novnc'+req.url);
    res.writeHead(200,{'Content-Type':'text/javascript'}).end(script);
  }catch{fail(404)}
};
const upgrade=(req,socket,head)=>{
  if(!valid(req)||req.headers.origin!==origin(req)||req.url!=='/display/'+token)return socket.destroy();
  clients.handleUpgrade(req,socket,head,ws=>{
    if(remote(req))track(ws);
    const desktop=net.connect('/tmp/android-runtime/vnc.sock');
    const stream=createWebSocketStream(ws);
    desktop.on('error',()=>stream.destroy());
    stream.on('error',()=>desktop.destroy());
    ws.on('close',()=>desktop.destroy());
    desktop.on('close',()=>ws.close());
    desktop.pipe(stream).pipe(desktop);
  });
};
http.createServer(handle).on('upgrade',upgrade).listen(8090,'0.0.0.0');
http.createServer(async(req,res)=>{
  if(req.url!=='/metrics'||req.method!=='GET')return res.writeHead(404).end();
  try{
    const {stdout}=await run('python3',['/lab/manager.py','metrics'],{timeout:5000});
    res.writeHead(200,{'Content-Type':'text/plain; version=0.0.4'}).end(stdout);
  }catch{res.writeHead(503).end()}
}).listen(8091,'0.0.0.0');
http.createServer(handle).on('upgrade',upgrade).listen(Number(process.env.LAB_PORT||8080),'127.0.0.1');
