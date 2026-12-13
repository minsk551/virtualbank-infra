import https from 'node:https';
import {readFileSync,writeFileSync,appendFileSync} from 'node:fs';
import {performance} from 'node:perf_hooks';
import {randomUUID,createHash} from 'node:crypto';
import {join} from 'node:path';
import {cpus} from 'node:os';

export function operation(i,mode){return mode==='business'?(i%10<5?'accounts':i%10<8?'history':'transfer'):'products';}
export function percentile(values,p){if(!values.length)return null;const a=[...values].sort((x,y)=>x-y);return a[Math.max(0,Math.ceil(p*a.length)-1)];}
export function summarize(rows,seconds){
  const result={attempted:rows.length,success:rows.filter(x=>x.ok).length};
  result.success_ratio=result.attempted?result.success/result.attempted:null;
  result.achieved_rps=result.success/seconds;
  result.operations={};
  for(const op of ['accounts','history','transfer','products']){
    const a=rows.filter(x=>x.operation===op);if(!a.length)continue;
    result.operations[op]={attempted:a.length,success:a.filter(x=>x.ok).length,p50_ms:percentile(a.map(x=>x.duration_ms),.5),p95_ms:percentile(a.map(x=>x.duration_ms),.95),p99_ms:percentile(a.map(x=>x.duration_ms),.99)};
  }
  result.transfer_tps=(result.operations.transfer?.success??0)/seconds;
  const products=rows.filter(x=>x.operation==='products');
  result.cache_hit_ratio=products.length?products.filter(x=>x.cache==='HIT').length/products.length:null;
  result.cache_states=Object.fromEntries(['HIT','MISS','BYPASS','UNKNOWN'].map(k=>[k,products.filter(x=>x.cache===k).length]));
  result.app_requests=Object.fromEntries(['app1','app2','UNKNOWN'].map(k=>[k,rows.filter(x=>x.app===k).length]));
  return result;
}

export async function main(){
  const cfg=JSON.parse(readFileSync(process.argv[2],'utf8')),out=process.argv[3];
  const deploy=JSON.parse(readFileSync(join(cfg.private_dir,'deployment.json'),'utf8'));
  const fixture=JSON.parse(readFileSync(join(cfg.private_dir,'fixture.json'),'utf8'));
  const origin=new URL(deploy.origin);
  if(origin.protocol!=='https:'||origin.hostname!=='192.0.2.9'||![20,40,100,200].includes(cfg.rate)||![20,200].includes(cfg.concurrency)||!Number.isInteger(cfg.measurement_s)||cfg.measurement_s<10||cfg.measurement_s>300||cfg.warmup_s!==10||cfg.mode!=='business')throw Error('OWNED_ORIGIN_AND_RATE_REQUIRED');
  const agent=new https.Agent({keepAlive:true,maxSockets:cfg.concurrency,maxTotalSockets:cfg.concurrency,ca:readFileSync(join(cfg.private_dir,'pki/ca.crt')),rejectUnauthorized:true});
  const raw=join(out,'requests.jsonl'),acks=join(cfg.ack_dir,cfg.run_id+'-acks.jsonl');
  const overhead=join(out,'auth-overhead.jsonl');
  const attempts=[],probeRows=[]; const rows=[],warm=[],busy=new Map(),users=[],failures=[];let stopped=false,scheduled=0,dropped=0,late=0,serial=0;
  const started=new Date().toISOString();
  async function call(user,path,method='GET',body,key){
    const start=performance.now();const input=body===undefined?undefined:JSON.stringify(body);
    try{return await new Promise(resolve=>{
      const req=https.request(new URL(path,origin),{agent,method,headers:{Origin:origin.origin,Cookie:Object.entries(user.jar).map(([k,v])=>k+'='+v).join('; '),'X-CSRF-Token':user.csrf??'',...(input?{'Content-Type':'application/json','Content-Length':Buffer.byteLength(input)}:{}),...(key?{'Idempotency-Key':key}:{})}},res=>{
        let text='';res.on('data',x=>{text+=x;if(text.length>131072)req.destroy();});res.on('error',()=>resolve({status:0,duration_ms:performance.now()-start}));res.on('end',()=>{
          for(const s of res.headers['set-cookie']??[]){const at=s.indexOf('=');user.jar[s.slice(0,at)]=s.slice(at+1).split(';')[0];}
          let body;try{body=JSON.parse(text);}catch{}
          resolve({status:res.statusCode,body,headers:res.headers,duration_ms:performance.now()-start});
        });
      });req.on('error',()=>resolve({status:0,duration_ms:performance.now()-start}));req.setTimeout(10000,()=>req.destroy());if(input)req.write(input);req.end();
    });}catch{return {status:0,duration_ms:performance.now()-start};}
  }
  async function login(u){
    // A fresh anonymous cookie state avoids reusing an expired authenticated session.
    u.jar={};u.csrf='';const c=await call(u,'/api/v1/auth/csrf');u.csrf=c.body?.csrf_token;
    const r=await call(u,'/api/v1/auth/login','POST',{login_id:u.fixture.login_id,password:u.fixture.password});
    appendFileSync(overhead,JSON.stringify({at_utc:new Date().toISOString(),csrf_status:c.status,login_status:r.status,duration_ms:c.duration_ms+r.duration_ms})+'\n');
    if(c.status!==200||r.status!==200||!r.body?.csrf_token)throw Error('AUTH_FAILED');
    u.csrf=r.body.csrf_token;u.refresh=performance.now()+480000+u.index*4000;
  }
  const probe=await call({jar:{}},'/health/write-ready');
  if(probe.status!==200||probe.body?.profile!=='synchronous-required')throw Error('SYNC_WRITE_READY_REQUIRED');
  if(cfg.mode==='business'){
    if(fixture.users.length<20)throw Error('20_FIXTURE_USERS_REQUIRED');
    for(let i=0;i<20;i++){
      const u={index:i,fixture:fixture.users[i],jar:{},csrf:'',tx:0};
      if(u.fixture.accounts.length!==2)throw Error('TWO_ACCOUNTS_REQUIRED');
      await login(u);const a=await call(u,'/api/v1/accounts');
      if(a.status!==200||a.body?.accounts?.length!==2||!u.fixture.accounts.every(x=>a.body.accounts.some(y=>x.id===y.id&&y.account_number===x.account_number&&BigInt(y.balance)>100000n)))throw Error('FIXTURE_AND_FUNDS_CHECK_FAILED');
      users.push(u);
    }
  }else for(let i=0;i<20;i++)users.push({index:i,jar:{}});
  const base=performance.now(); writeFileSync(join(out,'started.json'),JSON.stringify({at_utc:new Date().toISOString()})); const end=base+(cfg.warmup_s+cfg.measurement_s)*1000;
  let cpu0=process.cpuUsage(),cpuAt=performance.now();const cpuRows=[];
  const cpuTimer=setInterval(()=>{const t=performance.now(),v=process.cpuUsage(cpu0);cpuRows.push({at_utc:new Date().toISOString(),cpu_one_core_pct:(v.user+v.system)/((t-cpuAt)*10),host_cpu_count:cpus().length,rss_bytes:process.memoryUsage().rss});cpu0=process.cpuUsage();cpuAt=t;},5000);
  async function execute(u,index,phase,lag){
    try{
      if(cfg.mode==='business'&&performance.now()>u.refresh)await login(u);
      const sentAt=new Date().toISOString(),sentMs=performance.now()-base; const op=operation(Math.floor(index/20),cfg.mode);let r,expected,attempt;
      if(op==='accounts')r=await call(u,'/api/v1/accounts');
      if(op==='history')r=await call(u,'/api/v1/accounts/'+u.fixture.accounts[0].id+'/transactions?limit=20');
      if(op==='products')r=await call(u,'/api/v1/products'+(cfg.mode==='cache-off'?'?cache=off':''));
      if(op==='transfer'){
        const direction=u.tx++%2,from=u.fixture.accounts[direction],to=u.fixture.accounts[1-direction];
        const key=randomUUID();expected=from.id;
        // Record the recovery key locally BEFORE sending, including uncertain outcomes.
        appendFileSync(join(cfg.ack_dir,cfg.run_id+'-requests.jsonl'),JSON.stringify({key,actor_index:u.index,from:from.id,to:to.account_number,amount:'1'})+'\n');
        attempt={key,user:u,from,to}; attempts.push(attempt); r=await call(u,'/api/v1/transfers','POST',{from_account_id:from.id,to_account_number:to.account_number,amount:'1'},key);
      }
      let ok=r.status===200;
      if(op==='accounts')ok=ok&&r.body?.accounts?.length===2&&u.fixture.accounts.every(x=>r.body.accounts.some(y=>y.id===x.id&&/^\d+$/.test(y.balance)&&y.currency==='KRW'));
      if(op==='history')ok=ok&&Array.isArray(r.body?.items)&&r.body.items.length<=20&&r.body.items.every(x=>typeof x.transfer_id==='string'&&/^-?\d+$/.test(x.delta));
      if(op==='transfer'){
        ok=r.status===201&&r.body?.status==='SUCCEEDED'&&r.body.amount==='1'&&r.body.currency==='KRW'&&r.body.from_account_id===expected&&/^[0-9a-f-]{36}$/.test(r.body.transfer_id);
        attempt.ok=!!ok; attempt.transfer_id=r.body?.transfer_id; if(ok)appendFileSync(acks,JSON.stringify({transfer_id:r.body.transfer_id,phase})+'\n');
      }
      if(op==='products'){
        const b=r.body;
        ok=ok&&Array.isArray(b?.items)&&b.items.length>0&&b.items.every(x=>typeof x.id==='string'&&['PRODUCT','NOTICE'].includes(x.kind)&&Number.isInteger(x.version))&&typeof b.version==='string';
        if(cfg.mode==='cache-off')ok=ok&&r.headers?.['x-product-cache']==='BYPASS';
        if(ok){const digest=createHash('sha256').update(JSON.stringify(b)).digest('hex');if(!globalThis.productSet)globalThis.productSet=digest;ok=digest===globalThis.productSet&&(!cfg.expected_product_hash||digest===cfg.expected_product_hash);}
      }
      const row={sent_at_utc:sentAt,sent_elapsed_ms:sentMs,at_utc:new Date().toISOString(),phase,index,operation:op,status:r.status,ok:!!ok,duration_ms:r.duration_ms,scheduler_lag_ms:lag,app:['app1','app2'].includes(r.headers?.['x-virtualbank-node'])?r.headers['x-virtualbank-node']:'UNKNOWN',cache:['HIT','MISS','BYPASS'].includes(r.headers?.['x-product-cache'])?r.headers['x-product-cache']:'UNKNOWN'};
      appendFileSync(raw,JSON.stringify(row)+'\n');(phase==='steady'?rows:warm).push(row);
      failures.push({at:performance.now(),ok:!!ok});while(failures.length&&failures[0].at<performance.now()-60000)failures.shift();
      if(!cfg.fault_experiment&&performance.now()-base>60000&&failures.length>=cfg.rate*50&&failures.filter(x=>!x.ok).length/failures.length>.10)stopped=true;
    }catch{stopped=true;appendFileSync(join(out,'abort.jsonl'),JSON.stringify({at_utc:new Date().toISOString(),reason:'AUTH_OR_CLIENT_VALIDATION_FAILURE'})+'\n');}
    finally{const n=(busy.get(u.index)??1)-1;if(n)busy.set(u.index,n);else busy.delete(u.index);}
  }
  let probing=false;
  const probeAgent=new https.Agent({keepAlive:true,maxSockets:2,ca:readFileSync(join(cfg.private_dir,'pki/ca.crt')),rejectUnauthorized:true});
  async function independentProbe(){
    if(probing)return; probing=true;
    const sent_at_utc=new Date().toISOString(),at=performance.now();
    const result=await new Promise(resolve=>{
      const req=https.get(new URL('/health/write-ready',origin),{agent:probeAgent},res=>{
        let text='';res.on('data',b=>text+=b);res.on('error',()=>resolve({ok:false,status:0}));res.on('end',()=>{
          let b;try{b=JSON.parse(text)}catch{}
          resolve({ok:res.statusCode===200&&b?.profile==='synchronous-required',status:res.statusCode,app:res.headers['x-virtualbank-node']??'UNKNOWN'});
        });
      });req.on('error',()=>resolve({ok:false,status:0}));req.setTimeout(1500,()=>req.destroy());
    });
    const row={sent_at_utc,at_utc:new Date().toISOString(),elapsed_ms:performance.now()-base,duration_ms:performance.now()-at,...result};
    probeRows.push(row);appendFileSync(join(out,'probes.jsonl'),JSON.stringify(row)+'\n'); probing=false;
  }
  void independentProbe();const probeTimer=setInterval(independentProbe,1000);
  while(performance.now()<end&&!stopped){
    const due=base+serial*1000/cfg.rate,t=performance.now();
    if(t<due){await new Promise(r=>setTimeout(r,Math.min(due-t,20)));continue;}
    const phase=due<base+cfg.warmup_s*1000?'warmup':'steady';
    if(phase==='steady')scheduled++;
    const lag=t-due;
    if(lag>Math.max(50,1000/cfg.rate)){if(phase==='steady'){dropped++;late++;}serial++;continue;}
    // Twenty authenticated customers; up to ten concurrent requests per customer. This is not 200 unique customers.
    const u=users[serial%20];
    if((busy.get(u.index)??0)>=cfg.concurrency/20){if(phase==='steady')dropped++;serial++;continue;}
    busy.set(u.index,(busy.get(u.index)??0)+1);void execute(u,serial,phase,lag);serial++;
  }
  clearInterval(probeTimer); while(probing)await new Promise(r=>setTimeout(r,25)); probeAgent.destroy(); while(busy.size)await new Promise(r=>setTimeout(r,25));clearInterval(cpuTimer);
  const reconciliation={uncertain:0,recovered_success:0,no_final_result_visible:0,lookup_failed:0,replay_checked:0,replay_failed:0};
  for(const a of attempts.filter(x=>!x.ok)){
    reconciliation.uncertain++;
    const r=await call(a.user,'/api/v1/transfers/by-key/'+a.key);
    if(r.status===200&&r.body?.status==='SUCCEEDED'&&r.body.amount==='1'&&r.body.from_account_id===a.from.id&&/^[0-9a-f-]{36}$/.test(r.body.transfer_id)){
      reconciliation.recovered_success++; appendFileSync(acks,JSON.stringify({transfer_id:r.body.transfer_id,phase:'reconciled'})+'\n');
    }else if(r.status===404)reconciliation.no_final_result_visible++;
    else reconciliation.lookup_failed++;
  }
  // A single acknowledged key is replayed after recovery. It must return the same transfer.
  const a=attempts.find(x=>x.ok);
  if(a){const r=await call(a.user,'/api/v1/transfers','POST',{from_account_id:a.from.id,to_account_number:a.to.account_number,amount:'1'},a.key);reconciliation.replay_checked++;if(r.status!==200||r.body?.transfer_id!==a.transfer_id)reconciliation.replay_failed++;}
  writeFileSync(join(out,'reconciliation.json'),JSON.stringify(reconciliation,null,2));agent.destroy();
  writeFileSync(join(out,'generator-resources.json'),JSON.stringify(cpuRows,null,2));
  const elapsed=Math.min(cfg.measurement_s,Math.max(0,(performance.now()-base)/1000-cfg.warmup_s));
  const summary={run_id:cfg.run_id,started_at_utc:started,finished_at_utc:new Date().toISOString(),concurrency:cfg.concurrency,max_sockets:cfg.concurrency,unique_customers:20,engine:'node-https-open-arrival-s2-v2',tls_ca_verified:true,mode:cfg.mode,rate:cfg.rate,warmup_s:cfg.warmup_s,measurement_s:cfg.measurement_s,scheduled,dropped_iterations:dropped,scheduler_late_drops:late,aborted:stopped,...summarize(rows,stopped?Math.max(elapsed,.001):cfg.measurement_s),warmup:summarize(warm,cfg.warmup_s)};
  summary.started_rps=rows.length/cfg.measurement_s;
  summary.success_over_planned=summary.success/(cfg.rate*cfg.measurement_s);
  summary.actual_mix=Object.fromEntries(Object.entries(summary.operations).map(([k,v])=>[k,v.attempted/rows.length]));
  summary.load_delivery_ratio=rows.length/(cfg.rate*cfg.measurement_s);
  summary.public_product_sha256=globalThis.productSet??null;
  summary.scheduler_lag_p95_ms=percentile(rows.map(x=>x.scheduler_lag_ms),.95);
  summary.generator_cpu_one_core_peak_pct=Math.max(0,...cpuRows.map(x=>x.cpu_one_core_pct));
  summary.target_met=!stopped&&dropped===0&&rows.length===cfg.rate*cfg.measurement_s;
  summary.slo={success:summary.success_ratio>=.999,latency:Object.entries(summary.operations).every(([k,v])=>v.p95_ms<=(k==='transfer'?500:300)),cache:cfg.mode!=='cache-on'||summary.cache_hit_ratio>=.8};
  writeFileSync(join(out,'summary.json'),JSON.stringify(summary,null,2));
  if(stopped||reconciliation.lookup_failed||reconciliation.replay_failed||!reconciliation.replay_checked)process.exitCode=2;
}
if(process.argv[1]?.endsWith('s2-load.mjs'))main().catch(()=>{console.error('BENCHMARK_BLOCKED: inspect safe controller report.');process.exitCode=2;});
