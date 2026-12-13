import {test,before,after} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync,writeFileSync} from 'node:fs';
import {join} from 'node:path';
import {createServer,request,type Server} from 'node:https';
import {type Server as HttpServer} from 'node:http';
import {execFile} from 'node:child_process';
import {promisify} from 'node:util';
import {createPool,type PgPool} from '../app/src/db.js';
import {handler} from '../app/src/http.js';
import {createCacheServer} from '../app/src/cache-server.js';
import type {Config} from '../app/src/config.js';
import {invariants} from '../app/scripts/invariants.js';
import {ready} from '../app/src/operations.js';
import {loadConfig} from '../app/src/config.js';
const cfg=JSON.parse(readFileSync(process.env.VB_TEST_CONFIG!,'utf8'));
const tls={cert:readFileSync(cfg.tlsCert),key:readFileSync(cfg.tlsKey)};
let owner:PgPool,app:PgPool,cache:HttpServer,servers:Server[]=[],ports:number[]=[],base:Config,cachePort:number;
const ops=readFileSync(cfg.operationsToken,'utf8');
async function listen(s:HttpServer|Server){await new Promise<void>((y,n)=>{s.once('error',n);s.listen(0,'127.0.0.1',y);});return (s.address() as {port:number}).port;}
async function close(s:HttpServer|Server){s.closeAllConnections();await new Promise<void>(y=>s.close(()=>y()));}
async function call(path:string,index=0,headers:Record<string,string>={}){return new Promise<{status:number;headers:Record<string,any>;text:string;json:any}>((y,n)=>{const req=request({hostname:'127.0.0.1',port:ports[index],path,ca:tls.cert,rejectUnauthorized:true,headers},r=>{let text='';r.on('data',b=>text+=b);r.on('end',()=>{let json;try{json=JSON.parse(text);}catch{}y({status:r.statusCode!,headers:r.headers,text,json});});});req.on('error',n);req.end();});}
before(async()=>{
 owner=createPool(cfg.ownerUrl);app=createPool(cfg.appUrl);cache=createCacheServer();cachePort=await listen(cache);
 base={profile:'local',origin:'https://127.0.0.1:0',signingKey:readFileSync(cfg.signingKey),keyId:'stage5',databaseUrl:cfg.appUrl,requireSync:false,port:0,cacheUrl:'http://127.0.0.1:'+cachePort,operationsToken:ops};
 for(let i=0;i<2;i++){const s=createServer(tls,await handler(app,base));servers.push(s);ports.push(await listen(s));}base.origin='https://127.0.0.1:'+ports[0];
});
after(async()=>{try{const f=JSON.parse(readFileSync(join(cfg.run,'fixture.json'),'utf8'));const r=await invariants(owner,f.expectedTotal);assert.equal(r.status,'PASS');writeFileSync(join(cfg.root,'evidence/T03-stage5/final-invariants.json'),JSON.stringify(r,null,2));}finally{await Promise.all(servers.map(close));if(cache.listening)await close(cache);await app.end();await owner.end();}});
test('V5-01 shared public cache miss, cross-App hit, canonical data and bypass',async()=>{
 const first=await call('/api/v1/products');assert.equal(first.status,200);assert.equal(first.headers['x-product-cache'],'MISS');
 assert.equal(first.headers['cache-control'],'no-store');assert.equal(first.json.items.length,2);
 const second=await call('/api/v1/products',1);assert.equal(second.headers['x-product-cache'],'HIT');assert.deepEqual(second.json,first.json);
 const off=await call('/api/v1/products?cache=off');assert.equal(off.headers['x-product-cache'],'BYPASS');assert.deepEqual(off.json,first.json);
 assert.equal((await call('/api/v1/products?cache=off&other=1')).status,400);
});
test('V5-02 public cache expires, rejects financial payload and has fixed key',async()=>{
 const short=createCacheServer(30),p=await listen(short),url='http://127.0.0.1:'+p;
 try{assert.equal((await fetch(url+'/accounts')).status,404);assert.equal((await fetch(url+'/v1/products',{method:'PUT',body:JSON.stringify({accounts:[{balance:'1'}]})})).status,400);
 const data=(await call('/api/v1/products')).json;assert.equal((await fetch(url+'/v1/products',{method:'PUT',body:JSON.stringify(data)})).status,204);assert.equal((await fetch(url+'/v1/products')).status,200);
 await new Promise(y=>setTimeout(y,70));assert.equal((await fetch(url+'/v1/products')).status,404);
 }finally{await close(short);}
});
test('V5-03 health separates live, primary-readiness and synchronous write-admission',async()=>{
 assert.equal((await call('/health/live')).status,200);assert.equal((await call('/health/ready')).status,200);
 assert.equal((await call('/health/write-ready')).json.profile,'local-standalone');assert.equal(await ready(app,true,true),false);
 const offline=createPool('postgresql://invalid:invalid@127.0.0.1:1/postgres');try{const start=performance.now();assert.equal(await ready(offline,false,false),false);assert.ok(performance.now()-start<800);}finally{await offline.end();}
});
test('V5-04 metrics token, bounded labels, financial no-store, unknown-path normalization',async()=>{
 assert.equal((await call('/metrics')).status,404);assert.equal((await call('/metrics',0,{Authorization:'Bearer invalid'})).status,404);
 for(let i=0;i<5;i++)assert.equal((await call('/random-user-path-'+i)).status,404);
 const metrics=await call('/metrics',0,{Authorization:'Bearer '+ops});assert.equal(metrics.status,200);assert.match(metrics.text,/vb_http_requests_total/);assert.match(metrics.text,/vb_product_cache_total/);
 assert.ok(!metrics.text.includes('random-user-path')&&!metrics.text.includes(ops)&&!metrics.text.includes('demo_'));
 const bank=await call('/api/v1/accounts');assert.equal(bank.status,401);assert.equal(bank.headers['cache-control'],'no-store');assert.equal(bank.headers['x-product-cache'],undefined);
});
test('V5-05 static allowlist, security policy and asset path traversal rejection',async()=>{
 const home=await call('/');assert.equal(home.status,200);assert.match(home.text,/가상 인터넷뱅킹/);assert.match(home.headers['content-security-policy'],/script-src 'self'/);assert.ok(!home.text.includes('<script>'));
 assert.equal((await call('/web/app.js')).status,200);assert.equal((await call('/web/style.css')).status,200);assert.equal((await call('/web/%2e%2e/config.ts')).status,404);
});
test('V5-06 real browser cookies, UI, transfer, uncertain-result recovery and mobile',async()=>{
 const {stdout}=await promisify(execFile)(process.env.VB_PYTHON??'python',[join(cfg.root,'scripts/browser-stage5.py')],{cwd:cfg.root,env:{...process.env,VB_BROWSER_URL:base.origin},windowsHide:true,timeout:90000,maxBuffer:1024*1024});
 const report=JSON.parse(stdout.trim());assert.equal(report.status,'PASS');writeFileSync(join(cfg.root,'evidence/T03-stage5/browser.json'),JSON.stringify(report,null,2));
});
test('V5-07 cache outage falls back to DB; private APIs still require auth',async()=>{
 await close(cache);const r=await call('/api/v1/products');assert.equal(r.status,200);assert.equal(r.headers['x-product-cache'],'MISS');assert.equal((await call('/api/v1/accounts')).status,401);assert.equal((await call('/health/ready')).status,200);
});
test('V5-08 local cache profile is separate from Solid TLS requirements',()=>{
 const file=join(cfg.run,'profile-test.json'),prior=process.env.VB_CONFIG;
 const c={profile:'local',origin:base.origin,signing_key_file:cfg.signingKey,key_id:'profile-test',database_url:cfg.appUrl,require_sync:false,cache_url:'http://cache:8081',operations_token_file:cfg.operationsToken};
 process.env.VB_CONFIG=file;
 try{writeFileSync(file,JSON.stringify(c),{mode:0o600});assert.equal(loadConfig().cacheUrl,c.cache_url);
 writeFileSync(file,JSON.stringify({...c,profile:'solid',require_sync:true}),{mode:0o600});assert.throws(()=>loadConfig());
 writeFileSync(file,JSON.stringify({...c,profile:'solid',require_sync:true,cache_url:'https://cache:6380'}),{mode:0o600});assert.equal(loadConfig().cacheUrl,'https://cache:6380');
 }finally{if(prior===undefined)delete process.env.VB_CONFIG;else process.env.VB_CONFIG=prior;}
});
