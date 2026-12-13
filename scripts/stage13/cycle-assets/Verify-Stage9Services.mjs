import {readFileSync,writeFileSync,existsSync} from 'node:fs';
import {join} from 'node:path';
import {request} from 'node:https';
import {randomUUID} from 'node:crypto';

const run=process.argv[2],cfg=JSON.parse(readFileSync(join(run,'deployment.json'),'utf8'));
const fixture=JSON.parse(readFileSync(join(run,'fixture.json'),'utf8'));
const ca=readFileSync(join(run,'pki/ca.crt')),origin=cfg.origin,url=new URL(origin);
const jar={},checks=[],nodes=new Set();let csrf='';
const assert=(ok,name)=>{if(!ok)throw Error(name);checks.push(name);};
async function call(path,method='GET',body,key,operations=false){
  const input=body===undefined?undefined:JSON.stringify(body);
  return await new Promise((resolve,reject)=>{
    const req=request({hostname:url.hostname,port:443,path,method,ca,rejectUnauthorized:true,
      headers:{Origin:origin,Cookie:Object.entries(jar).map(([k,v])=>k+'='+v).join('; '),'X-CSRF-Token':csrf,
        ...(input?{'Content-Type':'application/json','Content-Length':String(Buffer.byteLength(input))}:{}),
        ...(key?{'Idempotency-Key':key}:{}),...(operations?{Authorization:'Bearer '+readFileSync(join(run,'operations-token'),'utf8').trim()}:{})}},res=>{
        let text='';res.on('data',x=>text+=x);res.on('end',()=>{
          for(const item of res.headers['set-cookie']??[]){const pair=item.split(';')[0],at=pair.indexOf('=');jar[pair.slice(0,at)]=pair.slice(at+1);}
          const node=res.headers['x-virtualbank-node'];if(node==='app1'||node==='app2')nodes.add(node);
          let value;try{value=JSON.parse(text);}catch{}
          resolve({status:res.statusCode,body:value,text,headers:res.headers});
        });
      });
    req.on('error',reject);req.setTimeout(12000,()=>req.destroy(Error('HTTPS_TIMEOUT')));if(input)req.write(input);req.end();
  });
}
const report={stage:'T06',status:'FAIL',checked_at_utc:new Date().toISOString(),checks,tls_ca_verified:true,full_deployment_complete:false,raw_secrets_included:false};
try{
  const index=await call('/');assert(index.status===200&&index.text.includes('login-form'),'https_web_page');
  assert((await call('/web/app.js')).status===200,'web_javascript');
  assert((await call('/health/ready')).status===200,'database_read_ready');
  const write=await call('/health/write-ready');assert(write.status===200&&write.body.profile==='synchronous-required','synchronous_write_ready');
  for(let i=0;i<6;i++)assert((await call('/api/v1/products')).status===200,'products_'+i);
  assert(nodes.has('app1')&&nodes.has('app2'),'both_app_instances_served');
  const cached=await call('/api/v1/products'),bypass=await call('/api/v1/products?cache=off');
  assert(cached.headers['x-product-cache']==='HIT'&&bypass.headers['x-product-cache']==='BYPASS','shared_public_cache_and_bypass');
  assert((await call('/api/v1/accounts')).status===401,'unauthenticated_accounts_denied');
  csrf=(await call('/api/v1/auth/csrf')).body.csrf_token;
  const user=fixture.users[0],recipient=fixture.users[1];
  const login=await call('/api/v1/auth/login','POST',{login_id:user.login_id,password:user.password});
  assert(login.status===200,'login');csrf=login.body.csrf_token;
  const cookies=login.headers['set-cookie']??[];
  assert(cookies.some(x=>x.startsWith('__Host-vb_auth=')&&x.includes('Secure')&&x.includes('HttpOnly')&&x.includes('SameSite=Strict')),'secure_auth_cookie');
  const list=await call('/api/v1/accounts');assert(list.status===200&&list.body.accounts.length===2,'accounts_and_balances');
  assert((await call('/api/v1/accounts/'+recipient.accounts[0].id+'/transactions')).status===404,'account_ownership_denied');
  const journal=join(run,'smoke-transfer-private.json');let tx;
  if(existsSync(journal))tx=JSON.parse(readFileSync(journal,'utf8'));
  else{
    tx={key:randomUUID(),input:{from_account_id:user.accounts[0].id,to_account_number:recipient.accounts[0].account_number,amount:'37'},
        balance_before:list.body.accounts.find(a=>a.id===user.accounts[0].id).balance};
    writeFileSync(journal,JSON.stringify(tx),{mode:0o600,flag:'wx'});
  }
  const first=await call('/api/v1/transfers','POST',tx.input,tx.key);
  const second=await call('/api/v1/transfers','POST',tx.input,tx.key);
  assert([200,201].includes(first.status)&&second.status===200&&first.body.transfer_id===second.body.transfer_id,'same_key_one_transfer');
  assert(second.headers['idempotency-replayed']==='true','idempotency_replayed');
  const transferNodes=new Set([first.headers['x-virtualbank-node'],second.headers['x-virtualbank-node']]);
  for(let i=0;i<4&&transferNodes.size<2;i++){
    const replay=await call('/api/v1/transfers','POST',tx.input,tx.key);
    assert(replay.status===200&&replay.body.transfer_id===first.body.transfer_id,'same_key_replay_'+i);
    transferNodes.add(replay.headers['x-virtualbank-node']);
  }
  assert(transferNodes.has('app1')&&transferNodes.has('app2'),'idempotency_across_both_apps');
  const looked=await call('/api/v1/transfers/by-key/'+tx.key);assert(looked.status===200&&looked.body.transfer_id===first.body.transfer_id,'transfer_by_key');
  const history=await call('/api/v1/accounts/'+user.accounts[0].id+'/transactions');
  assert(history.status===200&&history.body.items.some(x=>x.transfer_id===first.body.transfer_id),'transaction_history');
  const after=await call('/api/v1/accounts');
  assert(BigInt(after.body.accounts.find(a=>a.id===user.accounts[0].id).balance)===BigInt(tx.balance_before)-37n,'balance_debited_once');
  assert((await call('/metrics')).status===404&&(await call('/metrics','GET',undefined,undefined,true)).text.includes('vb_http_requests_total'),'metrics_token_required');
  assert((await call('/api/v1/auth/logout','POST')).status===204,'logout');
  writeFileSync(join(run,'acknowledged.json'),JSON.stringify([first.body.transfer_id]),{mode:0o600});
  report.status='PASS';report.app_instances=[...nodes].sort();report.acknowledged_transfers=1;
}catch{report.failure='HTTPS_BUSINESS_CHECK_FAILED';process.exitCode=1;}
writeFileSync(join(run,'https-business-review.json'),JSON.stringify(report,null,2));console.log(JSON.stringify(report));
