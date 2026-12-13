// Runs only against the explicitly named local Compose project; no cloud/Git actions.
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join,resolve} from 'node:path';
import {request} from 'node:https';
import {randomUUID} from 'node:crypto';
import {spawn,execFile} from 'node:child_process';
import {promisify} from 'node:util';
const root=resolve(import.meta.dirname,'..'),privateRoot=join(root,'local-private/compose'),resultRoot=join(root,'local-private/compose-results');
const fixture=JSON.parse(readFileSync(join(resultRoot,'fixture.json'),'utf8')),cert=readFileSync(join(privateRoot,'tls.crt')),ops=readFileSync(join(privateRoot,'ops-token'),'utf8');
const jar={},checks=[];let csrf='';
async function call(path,method='GET',body,key,index=0,token=false){
 const origin='https://localhost:'+(index?8444:8443);const input=body===undefined?undefined:JSON.stringify(body);
 return new Promise((yes,no)=>{const req=request({hostname:'127.0.0.1',port:index?8444:8443,path,method,ca:cert,rejectUnauthorized:true,headers:{Origin:origin,Cookie:Object.entries(jar).map(([k,v])=>k+'='+v).join('; '),'X-CSRF-Token':csrf,...(input?{'Content-Type':'application/json','Content-Length':String(Buffer.byteLength(input))}:{}),...(key?{'Idempotency-Key':key}:{}),...(token?{Authorization:'Bearer '+ops}:{})}},res=>{let out='';res.on('data',b=>out+=b);res.on('end',()=>{for(const c of res.headers['set-cookie']??[]){const [k,v]=c.split(';')[0].split('=');jar[k]=v;}let data;try{data=JSON.parse(out);}catch{}yes({status:res.statusCode,body:data,headers:res.headers,text:out});});});req.on('error',no);req.setTimeout(10000,()=>req.destroy(Error('Timeout')));if(input)req.write(input);req.end();});
}
const assert=(condition,label)=>{if(!condition)throw Error(label);checks.push(label);};
const report={tested_at:new Date().toISOString(),scope:'local Compose only',status:'FAIL',checks};
try{
 for(let i=0;i<2;i++){assert((await call('/health/live','GET',undefined,undefined,i)).status===200,'app'+i+'_live');assert((await call('/health/ready','GET',undefined,undefined,i)).status===200,'app'+i+'_ready');}
 const p=await call('/api/v1/products');const q=await call('/api/v1/products','GET',undefined,undefined,1);assert(p.status===200&&q.status===200&&q.headers['x-product-cache']==='HIT','cross_app_public_cache');
 const off=await call('/api/v1/products?cache=off');assert(off.headers['x-product-cache']==='BYPASS','public_cache_bypass');
 csrf=(await call('/api/v1/auth/csrf')).body.csrf_token;
 const u=fixture.users[17],login=await call('/api/v1/auth/login','POST',{login_id:u.login_id,password:u.password});assert(login.status===200,'login');csrf=login.body.csrf_token;
 const accounts=await call('/api/v1/accounts');assert(accounts.status===200&&accounts.body.accounts.length===2&&accounts.headers['cache-control']==='no-store','private_accounts');
 const body={from_account_id:u.accounts[0].id,to_account_number:fixture.users[16].accounts[0].account_number,amount:'1'},key=randomUUID();
 const sent=await call('/api/v1/transfers','POST',body,key),replay=await call('/api/v1/transfers','POST',body,key,1);
 assert(sent.status===201&&replay.status===200&&sent.body.transfer_id===replay.body.transfer_id,'cross_app_same_key_one_transfer');
 assert((await call('/api/v1/transfers/by-key/'+key)).body.transfer_id===sent.body.transfer_id,'by_key');
 assert((await call('/api/v1/accounts/'+u.accounts[0].id+'/transactions')).status===200,'history');
 assert((await call('/metrics')).status===404&&(await call('/metrics','GET',undefined,undefined,0,true)).text.includes('vb_http_requests_total'),'protected_metrics');
 assert((await call('/api/v1/auth/logout','POST')).status===204,'logout');
 const browserConfig=join(resultRoot,'browser-config.json');writeFileSync(browserConfig,JSON.stringify({root,run:resultRoot}),{mode:0o600});
 const {stdout}=await promisify(execFile)(process.env.VB_PYTHON??'python',[join(root,'scripts/browser-stage5.py')],{cwd:root,env:{...process.env,VB_TEST_CONFIG:browserConfig,VB_BROWSER_URL:'https://localhost:8443'},windowsHide:true,timeout:90000});report.browser=JSON.parse(stdout.trim());assert(report.browser.status==='PASS','real_browser');
 const child=spawn('docker',['compose','-f','compose.local.yaml','run','--rm','--no-deps','init','node','dist/app/scripts/compose-verify.js'],{cwd:root,windowsHide:true,stdio:['ignore','pipe','pipe']});let out='';child.stdout.on('data',b=>out+=b);child.stderr.on('data',()=>{});const exit=await new Promise((y,n)=>{child.once('error',n);child.once('close',y);});
 const result=out.trim().split(/\r?\n/).map(line=>{try{return JSON.parse(line);}catch{return null;}}).find(x=>x?.violations);
 assert(exit===0&&result?.status==='PASS','database_invariants');report.invariants=result;
 report.status='PASS';
}catch(e){report.error_code='LOCAL_COMPOSE_VERIFICATION_FAILED';process.exitCode=1;}
mkdirSync(join(root,'evidence/T03-stage5'),{recursive:true});writeFileSync(join(root,'evidence/T03-stage5/compose-runtime.json'),JSON.stringify(report,null,2));console.log(JSON.stringify(report));
