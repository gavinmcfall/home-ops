import test from 'node:test';
import assert from 'node:assert/strict';
import {gate} from './access.mjs';

async function request(url,method='GET',origin){
  const req={url,method,headers:{host:'playlab.example.invalid',origin},socket:{localPort:8090}};
  const res={headers:{},setHeader(k,v){this.headers[k]=v},writeHead(code,headers){this.code=code;Object.assign(this.headers,headers);return this},end(){return this}};
  await gate(req,res);
  return res;
}
test('Browser form preserves the same-site origin',async()=>{
  for(const path of ['/login','/','/catalogue/']){
    const res=await request(path);
    assert.equal(res.code,200);
    assert.equal(res.headers['Referrer-Policy'],'same-origin');
  }
  assert.equal((await request('/catalogue')).headers.Location,'/catalogue/');
});
test('Reject untrusted form origins and anonymous report reads',async()=>{
  assert.equal((await request('/api/lab')).code,403);
  assert.equal((await request('/api/lab','POST','https://playlab.example.invalid')).code,403);
  for(const origin of ['null',undefined,'https://example.org']){
    assert.equal((await request('/login','POST',origin)).code,403);
  }
  assert.equal((await request('/catalogue/master.json')).code,403);
});
