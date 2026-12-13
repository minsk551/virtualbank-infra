import {test,before,after,afterEach} from 'node:test';
import assert from 'node:assert/strict';
import {createServer,request,type Server} from 'node:https';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
import {join} from 'node:path';
import {randomUUID} from 'node:crypto';
import {spawn} from 'node:child_process';
import {createPool,type PgPool} from '../app/src/db.js';
import {migrate} from '../app/scripts/migrate.js';
import {grantRuntime} from '../app/scripts/grant-runtime.js';
import {seed,seedId,type Fixture} from '../app/scripts/seed.js';
import {invariants} from '../app/scripts/invariants.js';
import {handler,AUTH,CSRF,type SafeLog} from '../app/src/http.js';
import {Transfers,type Success} from '../app/src/transfers/service.js';
import {payloadHash} from '../app/src/common.js';
import type {Config} from '../app/src/config.js';
import {Tokens} from '../app/src/auth/tokens.js';
if(!process.env.VB_TEST_CONFIG)throw new Error('Run npm run test:local; an isolated DB configuration is required');
const privateConfig=JSON.parse(readFileSync(process.env.VB_TEST_CONFIG,'utf8'));
const config:Config={profile:'local',origin:'https://bank.test',signingKey:readFileSync(privateConfig.signingKey),keyId:'test-v1',databaseUrl:privateConfig.appUrl,requireSync:false,port:0};
const tls={cert:readFileSync(privateConfig.tlsCert),key:readFileSync(privateConfig.tlsKey),minVersion:'TLSv1.2' as const};
let owner:PgPool,app:PgPool,fixture:Fixture,servers:Server[]=[],ports:number[]=[];
let alice:Browser,bob:Browser,service:Transfers;
const logs:SafeLog[]=[],acknowledged:string[]=[],seenSecrets:string[]=[];
interface Browser {jar:Record<string,string>;csrf:string;actor:string}
interface Reply {status:number;body:any;headers:Record<string,any>}
async function call(method:string,path:string,browser?:Browser,data?:unknown,headers:Record<string,string>={},index=0):Promise<Reply>{
  const input=data===undefined?undefined:Buffer.from(typeof data==='string'?data:JSON.stringify(data));
  return new Promise((yes,no)=>{
    const req=request({hostname:'127.0.0.1',port:ports[index],path,method,ca:tls.cert,rejectUnauthorized:true,minVersion:'TLSv1.2',headers:{...(input?{'Content-Type':'application/json','Content-Length':String(input.length)}:{}),...(browser?{Cookie:Object.entries(browser.jar).map(([k,v])=>k+'='+v).join('; '),'X-CSRF-Token':browser.csrf,Origin:config.origin}:{}),...headers}},res=>{
      let output='';res.on('data',b=>output+=b);res.on('end',()=>{
        if(browser)for(const cookie of res.headers['set-cookie']??[]){const pair=cookie.split(';')[0]!,at=pair.indexOf('=');browser.jar[pair.slice(0,at)]=pair.slice(at+1);}
        try{yes({status:res.statusCode!,headers:res.headers,body:output?JSON.parse(output):null});}catch{no(new Error('Non-JSON API reply'));}
      });
    });req.on('error',no);req.setTimeout(10000,()=>req.destroy(new Error('Test request timeout')));if(input)req.write(input);req.end();
  });
}
async function login(index:number,serverIndex=0){
  const b:Browser={jar:{},csrf:'',actor:fixture.users[index]!.id};
  const c=await call('GET','/api/v1/auth/csrf',b,undefined,{},serverIndex);assert.equal(c.status,200);b.csrf=c.body.csrf_token;
  const user=fixture.users[index]!;
  const r=await call('POST','/api/v1/auth/login',b,{login_id:user.login_id,password:user.password},{},serverIndex);
  assert.equal(r.status,200);b.csrf=r.body.csrf_token;
  seenSecrets.push(user.password,b.jar[AUTH]!,b.csrf);
  return b;
}
const input=(i=0,j=1,amount='100')=>({from_account_id:fixture.users[i]!.accounts[0]!.id,to_account_number:fixture.users[j]!.accounts[0]!.account_number,amount});
async function post(browser:Browser,key:string,data:unknown,serverIndex=0){seenSecrets.push(key);const r=await call('POST','/api/v1/transfers',browser,data,{'Idempotency-Key':key},serverIndex);if([200,201].includes(r.status))acknowledged.push(r.body.transfer_id);return r;}
async function assertInvariants(){const r=await invariants(owner,fixture.expectedTotal,[...new Set(acknowledged)]);assert.equal(r.status,'PASS');return r;}
before(async()=>{
  owner=createPool(privateConfig.ownerUrl);app=createPool(privateConfig.appUrl);
  await migrate(owner);await migrate(owner);
  const p=new URL(privateConfig.appUrl).password;
  await grantRuntime(owner,p);
  await assert.rejects(()=>grantRuntime(owner,p));
  fixture=await seed(owner);writeFileSync(join(privateConfig.run,'fixture.json'),JSON.stringify(fixture),{mode:0o600});
  mkdirSync(join(privateConfig.root,'evidence/T03'),{recursive:true});
  writeFileSync(join(privateConfig.root,'evidence/T03/seed-manifest.json'),JSON.stringify({generator:'v1',seed:fixture.seed,size:fixture.size,users:20,accounts:40,transfers:200,ledger_entries:400,initial_total:fixture.expectedTotal,financial_sha256:fixture.financial_sha256,elapsed_ms:fixture.elapsed_ms,database_bytes:fixture.database_bytes,credentials:'random; private; excluded from package',full_seed_status:'NOT_RUN'},null,2));
  for(let i=0;i<2;i++){
    const server=createServer(tls,await handler(app,config,event=>logs.push(event)));
    await new Promise<void>((yes,no)=>{server.once('error',no);server.listen(0,'127.0.0.1',yes);});
    servers.push(server);ports.push((server.address() as {port:number}).port);
  }
  alice=await login(0);bob=await login(1);service=new Transfers(app,false);
});
afterEach(async()=>{if(fixture)await assertInvariants();});
after(async()=>{
  try{
    if(fixture){
      const result=await assertInvariants();mkdirSync(join(privateConfig.root,'evidence/T03'),{recursive:true});
      writeFileSync(join(privateConfig.root,'evidence/T03/invariants.json'),JSON.stringify(result,null,2));
      writeFileSync(join(privateConfig.run,'acknowledged.json'),JSON.stringify(acknowledged),{mode:0o600});
    }
  }finally{await Promise.all(servers.map(s=>new Promise<void>(yes=>s.close(()=>yes()))));await app?.end();await owner?.end();}
});
test('V-INV reproducible small seed, guarded migration and seed overwrite refusal',async()=>{
  const r=await assertInvariants();assert.equal(r.counts.users,'20');assert.equal(r.counts.accounts,'40');assert.equal(r.counts.transfers,'200');assert.equal(r.counts.ledger_entries,'400');
  assert.equal(fixture.seed,20261211);assert.equal(fixture.expectedTotal,'40000000000');assert.equal(fixture.users[0]!.id,seedId('user:0'));
  await assert.rejects(()=>seed(owner));
});
test('V-SEC02 runtime database role has no DDL, delete, user-write or opening-balance privileges',async()=>{
  for(const sql of ['CREATE TABLE virtualbank.forbidden(id int)','DELETE FROM accounts','UPDATE users SET login_id=login_id','UPDATE accounts SET opening_balance=opening_balance'])await assert.rejects(()=>app.query(sql),{code:'42501'});
  const r=(await app.query('SELECT rolsuper,rolcreatedb,rolcreaterole,rolreplication FROM pg_roles WHERE rolname=current_user')).rows[0];
  assert.deepEqual(Object.values(r),[false,false,false,false]);
});
test('V-F01 authentication, Secure cookies, incorrect password, CSRF rotation and logout',async()=>{
  assert.equal((await call('GET','/api/v1/accounts')).status,401);
  const b:Browser={jar:{},csrf:'',actor:''};const c=await call('GET','/api/v1/auth/csrf',b);b.csrf=c.body.csrf_token;
  const user=fixture.users[2]!;
  assert.equal((await call('POST','/api/v1/auth/login',b,{login_id:user.login_id,password:'wrong'})).status,401);
  assert.equal((await call('POST','/api/v1/auth/login',b,{login_id:user.login_id,password:user.password},{Origin:'https://other.test'})).status,403);
  const r=await call('POST','/api/v1/auth/login',b,{login_id:user.login_id,password:user.password});assert.equal(r.status,200);
  const auth=r.headers['set-cookie'].find((x:string)=>x.startsWith(AUTH+'='));assert.ok(auth.includes('HttpOnly'));assert.ok(auth.includes('Secure'));assert.ok(auth.includes('SameSite=Strict'));assert.ok(auth.includes('Path=/'));
  assert.equal(r.headers['cache-control'],'no-store');
  assert.equal((await call('POST','/api/v1/auth/logout',b)).status,403);b.csrf=r.body.csrf_token;
  assert.equal((await call('POST','/api/v1/auth/logout',b)).status,204);
  assert.equal((await call('GET','/api/v1/accounts',b)).status,401);
});
test('V-F01 HTTP rejects expired auth, signed tokens with wrong audience and missing CSRF',async()=>{
  const tokens=new Tokens(config);const expired=await tokens.sign('virtualbank-api',{sub:alice.actor,jti:randomUUID()},-1);
  const bad={...alice,jar:{...alice.jar,[AUTH]:expired}};
  assert.equal((await call('GET','/api/v1/accounts',bad)).status,401);
  const r=await call('POST','/api/v1/transfers',alice,input(),{'Idempotency-Key':randomUUID(),'X-CSRF-Token':''});assert.equal(r.status,403);
  assert.equal((await call('GET','/api/v1/auth/csrf',undefined,undefined,{'Sec-Fetch-Site':'cross-site'})).status,403);
});
test('V-F01 per-login hashed rate limit returns 429 on the sixth attempt',async()=>{
  const b:Browser={jar:{},csrf:'',actor:''};const c=await call('GET','/api/v1/auth/csrf',b);b.csrf=c.body.csrf_token;
  for(let i=0;i<5;i++)assert.equal((await call('POST','/api/v1/auth/login',b,{login_id:fixture.users[19]!.login_id,password:'wrong'})).status,401);
  const r=await call('POST','/api/v1/auth/login',b,{login_id:fixture.users[19]!.login_id,password:'wrong'});assert.equal(r.status,429);assert.equal(r.headers['retry-after'],'60');
});
test('V-F02 account, history and result ownership is enforced with 404',async()=>{
  const listed=await call('GET','/api/v1/accounts',alice);assert.equal(listed.status,200);assert.equal(listed.body.accounts.length,2);
  for(const account of listed.body.accounts){assert.equal(typeof account.balance,'string');assert.ok(fixture.users[0]!.accounts.some(a=>a.id===account.id));}
  assert.equal((await call('GET',`/api/v1/accounts/${fixture.users[1]!.accounts[0]!.id}/transactions`,alice)).status,404);
  const key=randomUUID();assert.equal((await post(alice,key,input(1,0))).status,404);
  assert.equal((await call('GET',`/api/v1/transfers/by-key/${key}`,alice)).status,404);
  const ownKey=randomUUID();assert.equal((await post(alice,ownKey,input())).status,201);
  assert.equal((await call('GET',`/api/v1/transfers/by-key/${ownKey}`,bob)).status,404);
});
test('V-F03 atomic transfer updates both balances with exactly two ledger entries',async()=>{
  const payload=input(),before=(await owner.query('SELECT id,balance FROM accounts WHERE id=ANY($1::uuid[]) ORDER BY id',[[payload.from_account_id,fixture.users[1]!.accounts[0]!.id]])).rows;
  const key=randomUUID(),r=await post(alice,key,payload);assert.equal(r.status,201);assert.equal(r.body.status,'SUCCEEDED');assert.equal(r.body.amount,'100');
  const ledger=(await owner.query('SELECT account_id,delta::text FROM ledger_entries WHERE transfer_id=$1',[r.body.transfer_id])).rows;
  assert.equal(ledger.length,2);assert.equal(ledger.reduce((n,l)=>n+BigInt(l.delta),0n),0n);
  const after=(await owner.query('SELECT id,balance FROM accounts WHERE id=ANY($1::uuid[]) ORDER BY id',[[payload.from_account_id,fixture.users[1]!.accounts[0]!.id]])).rows;
  for(let i=0;i<2;i++)assert.equal(BigInt(after[i].balance)-BigInt(before[i].balance),after[i].id===payload.from_account_id?-100n:100n);
  const replay=await post(alice,key,payload);assert.equal(replay.status,200);assert.deepEqual(replay.body,r.body);assert.equal(replay.headers['idempotency-replayed'],'true');
});
test('V-F04 insufficient funds rejection is durable even after the account is refilled',async()=>{
  const account=input().from_account_id,old=(await owner.query('SELECT balance FROM accounts WHERE id=$1',[account])).rows[0].balance;
  const key=randomUUID();
  try{
    await owner.query('UPDATE accounts SET balance=0 WHERE id=$1',[account]);
    const r=await post(alice,key,input());assert.equal(r.status,409);assert.equal(r.body.error.code,'INSUFFICIENT_FUNDS');
  }finally{await owner.query('UPDATE accounts SET balance=$2 WHERE id=$1',[account,old]);}
  const replay=await post(alice,key,input());assert.equal(replay.status,409);assert.equal(replay.headers['idempotency-replayed'],'true');
  const found=await call('GET',`/api/v1/transfers/by-key/${key}`,alice);assert.equal(found.body.status,'REJECTED');
});
test('V-F04 recipient balance ceiling rejects without financial mutation',async()=>{
  const account=fixture.users[1]!.accounts[0]!.id,old=(await owner.query('SELECT balance FROM accounts WHERE id=$1',[account])).rows[0].balance;
  try{
    await owner.query('UPDATE accounts SET balance=9000000000000000 WHERE id=$1',[account]);
    const r=await post(alice,randomUUID(),input());assert.equal(r.status,409);assert.equal(r.body.error.code,'RECIPIENT_BALANCE_LIMIT');
    assert.equal((await owner.query('SELECT balance FROM accounts WHERE id=$1',[account])).rows[0].balance,'9000000000000000');
  }finally{await owner.query('UPDATE accounts SET balance=$2 WHERE id=$1',[account,old]);}
});
test('V-F05 100 concurrent identical requests across two app instances commit one transfer',async()=>{
  const key=randomUUID();const results=await Promise.all(Array.from({length:100},(_,i)=>post(alice,key,input(),i%2)));
  assert.equal(results.filter(r=>r.status===201).length,1);assert.equal(results.filter(r=>r.status===200).length,99);
  assert.equal(new Set(results.map(r=>r.body.transfer_id)).size,1);
  assert.equal((await owner.query('SELECT count(*)::int AS n FROM transfer_requests WHERE actor_id=$1 AND idempotency_key=$2',[alice.actor,key])).rows[0].n,1);
});
test('V-F06 conflicting payload is 409 while different actors may reuse a key',async()=>{
  const key=randomUUID(),first=await post(alice,key,input());assert.equal(first.status,201);
  const conflict=await post(alice,key,input(0,1,'101'));assert.equal(conflict.status,409);assert.equal(conflict.body.error.code,'IDEMPOTENCY_CONFLICT');
  const other=await post(bob,key,input(1,0));assert.equal(other.status,201);assert.notEqual(other.body.transfer_id,first.body.transfer_id);
});
test('V-F07 concurrent reverse-direction and hot-account transfers preserve invariants',async()=>{
  const results=await Promise.all(Array.from({length:60},(_,i)=>post(i%2?bob:alice,randomUUID(),i%2?input(1,0):input())));
  assert.equal(results.filter(r=>r.status===201).length,60);await assertInvariants();
});
test('V-F08 held duplicate claim times out as RESULT_UNKNOWN then same-key recovery succeeds',async()=>{
  const c=await owner.connect(),key=randomUUID();
  try{
    await c.query('BEGIN');await c.query('INSERT INTO transfer_requests(actor_id,idempotency_key,request_hash) VALUES($1,$2,$3)',[alice.actor,key,payloadHash(input())]);
    const r=await post(alice,key,input());assert.equal(r.status,503);assert.equal(r.body.error.code,'RESULT_UNKNOWN');
    assert.equal((await call('GET',`/api/v1/transfers/by-key/${key}`,alice)).status,404);
  }finally{await c.query('ROLLBACK');c.release();}
  assert.equal((await post(alice,key,input())).status,201);
});
async function crash(point:'before'|'after',key:string){
  const job=join(privateConfig.run,`crash-${point}.json`);writeFileSync(job,JSON.stringify({point,key,actor:alice.actor,input:input()}),{mode:0o600});
  const child=spawn(process.execPath,['--import','tsx','tests/crash-worker.ts'],{cwd:privateConfig.root,env:{...process.env,VB_CRASH_JOB:job},windowsHide:true,stdio:'ignore'});
  return new Promise((yes,no)=>{child.once('error',no);child.once('exit',yes);});
}
test('V-F08 subprocess exit before COMMIT rolls back all financial and key changes',async()=>{
  const key=randomUUID(),before=(await owner.query('SELECT count(*)::text AS n FROM transfers')).rows[0].n;
  assert.equal(await crash('before',key),71);
  assert.equal((await owner.query('SELECT count(*)::text AS n FROM transfers')).rows[0].n,before);
  await assert.rejects(()=>service.byKey(alice.actor,key),{status:404});
  assert.equal((await post(alice,key,input())).status,201);
});
test('V-F08 subprocess exit after COMMIT but before response recovers the original transfer',async()=>{
  const key=randomUUID();assert.equal(await crash('after',key),72);
  const result=await service.byKey(alice.actor,key) as Success;
  assert.equal(result.status,'SUCCEEDED');const replay=await post(alice,key,input());assert.equal(replay.status,200);assert.equal(replay.body.transfer_id,result.transfer_id);
});
test('V-F09 invalid schema, amount, key and oversized bodies never create a request',async()=>{
  const before=(await owner.query('SELECT count(*)::text AS n FROM transfer_requests')).rows[0].n;
  for(const amount of ['0','-1','0.1','1e3','1000000001',123])assert.equal((await post(alice,randomUUID(),{...input(),amount})).status,400);
  assert.equal((await post(alice,randomUUID(),{...input(),actor_id:bob.actor})).status,400);
  assert.equal((await post(alice,'bad-key',input())).status,400);
  assert.equal((await post(alice,randomUUID(),input(0,0))).status,400);
  assert.equal((await post(alice,randomUUID(),{...input(),to_account_number:'VB-MISSING'})).status,404);
  assert.equal((await call('POST','/api/v1/transfers',alice,'{',{'Idempotency-Key':randomUUID()})).status,400);
  assert.equal((await call('POST','/api/v1/transfers',alice,JSON.stringify({junk:'x'.repeat(17000)}),{'Idempotency-Key':randomUUID()})).status,400);
  assert.equal((await owner.query('SELECT count(*)::text AS n FROM transfer_requests')).rows[0].n,before);
});
test('V-DB deferred trigger refuses unfinished and malformed results at COMMIT',async()=>{
  for(const mutate of [false,true]){
    const c=await owner.connect(),key=randomUUID();
    try{
      await c.query('BEGIN');await c.query('INSERT INTO transfer_requests(actor_id,idempotency_key,request_hash) VALUES($1,$2,$3)',[alice.actor,key,payloadHash(input())]);
      if(mutate)await c.query("UPDATE transfer_requests SET outcome='REJECTED',error_code='TEST',response_json='{}' WHERE actor_id=$1 AND idempotency_key=$2",[alice.actor,key]);
      await assert.rejects(()=>c.query('COMMIT'),{code:'23514'});
    }finally{await c.query('ROLLBACK');c.release();}
    await assert.rejects(()=>service.byKey(alice.actor,key),{status:404});
  }
});
test('V-DB deferred trigger sees final UPDATE after a temporary NULL claim',async()=>{
  const c=await owner.connect(),key=randomUUID();
  try{
    await c.query('BEGIN');await c.query('INSERT INTO transfer_requests(actor_id,idempotency_key,request_hash) VALUES($1,$2,$3)',[alice.actor,key,payloadHash(input())]);
    await c.query(`UPDATE transfer_requests SET outcome='REJECTED',error_code='TEST_ONLY',response_json='{"status":"REJECTED","error_code":"TEST_ONLY"}' WHERE actor_id=$1 AND idempotency_key=$2`,[alice.actor,key]);
    await c.query('COMMIT');
  }finally{c.release();}
  assert.equal((await service.byKey(alice.actor,key)).status,'REJECTED');
});
test('V-PAGE tied microsecond timestamps paginate without gaps or duplicates and bind the cursor',async()=>{
  const account=fixture.users[0]!.accounts[0]!.id;
  const ids=(await owner.query('SELECT id::text FROM ledger_entries WHERE account_id=$1 ORDER BY id LIMIT 12',[account])).rows.map(r=>r.id);
  await owner.query("UPDATE ledger_entries SET recorded_at='2026-12-02T00:00:00.123456Z' WHERE id=ANY($1::bigint[])",[ids.slice(0,6)]);
  await owner.query("UPDATE ledger_entries SET recorded_at='2026-12-02T00:00:00.123455Z' WHERE id=ANY($1::bigint[])",[ids.slice(6)]);
  const expected=(await owner.query('SELECT id::text FROM ledger_entries WHERE account_id=$1 ORDER BY recorded_at DESC,id DESC',[account])).rows.map(r=>r.id);
  let cursor:string|null=null;const actual:string[]=[];let firstCursor='';
  do{
    const r=await call('GET',`/api/v1/accounts/${account}/transactions?limit=7${cursor?'&cursor='+encodeURIComponent(cursor):''}`,alice);
    assert.equal(r.status,200);actual.push(...r.body.items.map((x:{id:string})=>x.id));cursor=r.body.next_cursor;if(!firstCursor&&cursor)firstCursor=cursor;
  }while(cursor);
  assert.deepEqual(actual,expected);assert.equal(new Set(actual).size,actual.length);
  const another=fixture.users[0]!.accounts[1]!.id;
  assert.equal((await call('GET',`/api/v1/accounts/${another}/transactions?cursor=${firstCursor}`,alice)).status,400);
  assert.equal((await call('GET',`/api/v1/accounts/${account}/transactions?cursor=${firstCursor}x`,alice)).status,400);
  for(const suffix of ['limit=101','limit=0','limit=-1','limit=1.5','limit=7&limit=8','extra=true'])assert.equal((await call('GET',`/api/v1/accounts/${account}/transactions?${suffix}`,alice)).status,400);
});
test('V-SEC01 synchronous mode refuses writes on a standalone database',async()=>{
  const safe=new Transfers(app,true);await assert.rejects(()=>safe.execute(alice.actor,randomUUID(),input()),{status:503,code:'DB_NOT_WRITE_READY'});
});
test('V-DB unavailable database produces sanitized 503 without secret or stack',async()=>{
  const fake=createPool('postgresql://unused:unused@127.0.0.1:1/unused');const h=await handler(fake,config);
  const server=createServer(tls,h);await new Promise<void>(yes=>server.listen(0,'127.0.0.1',yes));servers.push(server);ports.push((server.address() as {port:number}).port);
  try{const r=await call('GET','/api/v1/accounts',alice,undefined,{},ports.length-1);assert.equal(r.status,503);assert.equal(r.body.error.code,'DB_UNAVAILABLE');assert.ok(!JSON.stringify(r.body).includes('postgresql'));}finally{await fake.end();}
});
test('V-F10 HTTP and DB logs exclude raw authentication data, account numbers, keys and bodies',async()=>{
  const marker='PRIVATE_BODY_MARKER';await call('POST','/api/v1/transfers',alice,{...input(),marker},{'Idempotency-Key':randomUUID()});
  const text=JSON.stringify(logs),dbLog=readFileSync(privateConfig.log,'utf8');
  const forbidden=[...seenSecrets,marker,...fixture.users.flatMap(u=>[u.password,...u.accounts.map(a=>a.account_number)])];
  for(const secret of forbidden.filter(Boolean)){assert.ok(!text.includes(secret),'HTTP log sensitive field check');assert.ok(!dbLog.includes(secret),'DB log sensitive field check');}
  for(const event of logs)assert.deepEqual(Object.keys(event).sort(),['duration_ms','method','request_id','route','status']);
  const r=await call('GET','/api/v1/accounts',alice,undefined,{'X-Request-Id':'untrusted-client-id'});assert.notEqual(r.headers['x-request-id'],'untrusted-client-id');
  assert.ok(logs.length>100);
});
test('V-INV independent repeatable-read checks match every acknowledged success',async()=>{const r=await assertInvariants();assert.ok(r.acknowledged_count>0);for(const n of Object.values(r.violations))assert.equal(n,'0');});
test('V-INV independent verifier detects an acknowledged id missing from the database',async()=>{
  const r=await invariants(owner,fixture.expectedTotal,[randomUUID()]);assert.equal(r.status,'FAIL');assert.equal(r.violations.i07,'1');
});
