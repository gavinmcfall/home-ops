import {readFileSync,statSync,unlinkSync} from 'node:fs';
import {readFile} from 'node:fs/promises';
import {randomBytes} from 'node:crypto';
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
const run=promisify(execFile);
const host=process.env.LAB_HOST||'playlab.example.invalid';
const login='/tmp/android-runtime/login';
const cookie='__Host-playlab';
const sessions=new Map();
const streams=new Set();
export function track(ws){
  streams.add(ws);
  ws.once('close',()=>streams.delete(ws));
  const timer=setTimeout(()=>ws.terminate(),Math.max(0,[...sessions.values()][0]-Date.now()));
  ws.once('close',()=>clearTimeout(timer));
}
function logout(){
  sessions.clear();
  for(const ws of streams)ws.terminate();
}
export const remote=req=>req.socket.localPort===8090;
export const origin=req=>remote(req)?'https://'+host:'http://'+req.headers.host;
export function valid(req){
  if(!remote(req))return /^127\.0\.0\.1:\d+$/.test(req.headers.host||'');
  if(req.headers.host!==host)return false;
  const key=req.headers.cookie?.split(/; */).find(v=>v.startsWith(cookie+'='))?.slice(cookie.length+1);
  return sessions.get(key)>Date.now();
}
export async function gate(req,res){
  res.setHeader('Cache-Control','no-store');
  res.setHeader('Referrer-Policy','no-referrer');
  res.setHeader('X-Content-Type-Options','nosniff');
  res.setHeader('Content-Security-Policy',"default-src 'none'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'");
  if(remote(req)&&req.headers.host===host){
    if(req.method==='GET'&&(req.url==='/catalogue'||(req.url==='/login'&&valid(req)))){
      return res.writeHead(303,{Location:'/catalogue/'}).end();
    }
    if(req.url==='/login'&&req.method==='POST'){
      if(req.headers.origin!==origin(req))return res.writeHead(403).end('Reopen the Play Lab sign-in page and try again.');
      let body='';
      try{
        for await(const chunk of req){
          body+=chunk;
          if(body.length>64)return res.writeHead(413).end();
        }
        const code=readFileSync(login,'utf8');
        if(/^[a-f0-9]{32}$/.test(code)&&body==='code='+code&&Date.now()-statSync(login).mtimeMs<300000){
          unlinkSync(login);
          const key=randomBytes(32).toString('hex');
          logout();
          sessions.set(key,Date.now()+28800000);
          return res.writeHead(303,{'Set-Cookie':cookie+'='+key+'; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age=28800',Location:'/catalogue/'}).end();
        }
      }catch{}
      return res.writeHead(403).end('Invalid or expired code. Go back and request another code.');
    }
    if(!valid(req)&&req.method==='GET'&&['/','/catalogue/','/login'].includes(req.url)){
      // Chromium sends Origin: null for form POSTs under no-referrer.
      res.setHeader('Referrer-Policy','same-origin');
      return res.writeHead(200,{'Content-Type':'text/html; charset=utf-8'}).end('<title>Play Lab</title><h1>Play Lab</h1><form action="/login" method="post"><label>One-time code <input name="code" type="password" autocomplete="off" required></label> <button>Sign in</button></form>');
    }
  }
  if(!valid(req))return res.writeHead(403).end();
  if(req.url==='/api/lab'){
    if(!remote(req)||req.headers['x-play-lab']!=='dashboard')return res.writeHead(403).end();
    let action='state',id='-';
    if(req.method==='POST'){
      if(req.headers.origin!==origin(req)||req.headers['content-type']!=='application/json')return res.writeHead(403).end();
      let body='';
      try{
        for await(const chunk of req){
          body+=chunk;
          if(body.length>2048)return res.writeHead(413).end();
        }
        ({action,id}=JSON.parse(body));
        if(['pause','resume','logout','jobs'].includes(action))id='-';
        else if(!['approve','install','revoke','cancel','history'].includes(action)||typeof id!=='string'||id.split(',').length>5||!id.split(',').every(x=>/^\w+(\.\w+)+$/.test(x)))throw Error();
      }catch{return res.writeHead(400).end()}
    }else if(req.method!=='GET')return res.writeHead(405).end();
    res.setHeader('Content-Type','application/json');
    if(action==='logout'){
      logout();
      res.setHeader('Set-Cookie',cookie+'=; Secure; HttpOnly; SameSite=Strict; Path=/; Max-Age=0');
      return res.end('{}');
    }
    try{
      const result=await run('python3',['/lab/manager.py','dashboard',action,id,'browser-owner'],{timeout:12000,maxBuffer:4194304});
      return res.end(result.stdout);
    }catch(e){
      const message=e.stderr?.trim();
      return res.writeHead(409).end(JSON.stringify({error:message&&!message.includes('\n')&&message.length<100?message:'Lab unavailable. Refresh and check the queue.'}));
    }
  }
  if(req.method==='GET'&&['/catalogue/','/reports/','/history/'].some(prefix=>req.url.startsWith(prefix))){
    const path=req.url==='/catalogue/'?'/catalogue/index.html':req.url;
    if(!/^\/(catalogue\/(index\.html|master\.json|[a-z0-9-]+\.csv)|reports\/[a-zA-Z0-9_.]+-\d+\.json|history\/[a-zA-Z0-9_.]+-\d+-[a-f0-9]{64}\.json)$/.test(path))return res.writeHead(404).end();
    try{
      const data=await readFile('/state'+path);
      const type=path.endsWith('.html')?'text/html':path.endsWith('.csv')?'text/csv':'application/json';
      res.setHeader('Referrer-Policy','same-origin');
      res.setHeader('Content-Security-Policy',"default-src 'none'; connect-src 'self'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'");
      return res.writeHead(200,{'Content-Type':type+'; charset=utf-8'}).end(data);
    }catch{return res.writeHead(404).end()}
  }
  return false;
}
