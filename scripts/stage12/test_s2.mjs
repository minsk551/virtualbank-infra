import test from 'node:test';
import assert from 'node:assert/strict';
import https from 'node:https';
import {EventEmitter} from 'node:events';
import {mkdtempSync,mkdirSync,writeFileSync,readFileSync,rmSync} from 'node:fs';
import {tmpdir} from 'node:os';
import {join} from 'node:path';
import {randomUUID} from 'node:crypto';
import {main,percentile,summarize,operation} from './s2-load.mjs';

test('HTTP semantic failures count as errors and failures remain in latency percentiles',()=>{
  const s=summarize([{operation:'accounts',ok:false,duration_ms:100,app:'app1'},{operation:'transfer',ok:true,duration_ms:10,app:'app2'}],2);
  assert.equal(s.success_ratio,.5);assert.equal(s.achieved_rps,.5);assert.equal(s.transfer_tps,.5);assert.equal(s.operations.accounts.p95_ms,100);assert.equal(percentile([],.95),null);
});
test('scheduled workload preserves mix and reaches all 20 transfer actors',()=>{
  const counts={accounts:0,history:0,transfer:0},actors=new Set();
  for(let i=0;i<60000;i++){const op=operation(Math.floor(i/20),'business');counts[op]++;if(op==='transfer')actors.add(i%20);}
  assert.deepEqual(counts,{accounts:30000,history:18000,transfer:12000});assert.equal(actors.size,20);
});
test('offline transport exercises 200RPS concurrency, uncertain commit reconciliation and same-key replay',async()=>{
  // All transport is mocked in-process. No network, deployment or real authentication.
  const root=mkdtempSync(join(tmpdir(),'vb-s2-test-')),out=join(root,'out'),acks=join(root,'acks');
  mkdirSync(out);mkdirSync(acks);mkdirSync(join(root,'pki'));writeFileSync(join(root,'pki/ca.crt'),'TEST-ONLY');
  const users=Array.from({length:20},(_,i)=>({login_id:'synthetic-'+i,password:'test-only',accounts:[{id:randomUUID(),account_number:'A'+i},{id:randomUUID(),account_number:'B'+i}]}));
  writeFileSync(join(root,'fixture.json'),JSON.stringify({users}));writeFileSync(join(root,'deployment.json'),JSON.stringify({origin:'https://192.0.2.9'}));
  const config=join(root,'config.json');writeFileSync(config,JSON.stringify({private_dir:root,ack_dir:acks,run_id:'offline',mode:'business',rate:200,concurrency:200,warmup_s:10,measurement_s:10}));
  const oldRequest=https.request,oldGet=https.get,argv=[...process.argv],oldExit=process.exitCode;
  const committed=new Map();let lost=false,seq=0,loginIndex=0,active=0,peak=0,seenCap=0;
  const accountRows=users.flatMap(u=>u.accounts.map(a=>({...a,balance:'1000000',currency:'KRW'})));
  function fake(url,options,callback){
    const req=new EventEmitter();let input='',done=false;
    req.write=b=>{input+=b;};req.setTimeout=()=>req;req.destroy=()=>{req.emit('error',Error('mock transport'));};
    req.end=()=>{
      if(done)return;done=true;active++;peak=Math.max(peak,active);seenCap=Math.max(seenCap,options.agent?.maxSockets??0);
      setTimeout(()=>{
        const path=new URL(url).pathname;let status=200,body={},headers={'x-virtualbank-node':++seq%2?'app1':'app2'};
        if(path==='/health/write-ready')body={profile:'synchronous-required'};
        else if(path.endsWith('/auth/csrf'))body={csrf_token:'test-csrf'};
        else if(path.endsWith('/auth/login')){body={csrf_token:'test-csrf'};headers['set-cookie']=['session='+loginIndex+++'; Secure'];}
        else if(path==='/api/v1/accounts'){
          const i=Number((options.headers?.Cookie??'').match(/session=(\d+)/)?.[1]??0)%20;
          body={accounts:accountRows.slice(i*2,i*2+2)};
        }else if(path.endsWith('/transactions'))body={items:[]};
        else if(path.includes('/transfers/by-key/')){body=committed.get(path.split('/').pop());if(!body)status=404;}
        else if(path==='/api/v1/transfers'){
          const key=options.headers['Idempotency-Key'];body=committed.get(key);
          if(!body){const b=JSON.parse(input);body={status:'SUCCEEDED',amount:'1',currency:'KRW',from_account_id:b.from_account_id,transfer_id:randomUUID()};committed.set(key,body);status=201;}
          if(!lost){lost=true;active--;req.emit('error',Error('simulated lost response after commit'));return;}
        }else throw Error('UNEXPECTED_ROUTE');
        const res=new EventEmitter();res.statusCode=status;res.headers=headers;callback(res);res.emit('data',JSON.stringify(body));res.emit('end');active--;
      },120); // overlapping requests exceed the old 20-request ceiling
    };return req;
  }
  https.request=fake;https.get=(url,options,cb)=>{const r=fake(url,options,cb);r.end();return r;};
  try{
    process.argv=['node','offline-test',config,out];await main();
    const s=JSON.parse(readFileSync(join(out,'summary.json'))),r=JSON.parse(readFileSync(join(out,'reconciliation.json')));
    assert.ok(s.started_rps>=195);assert.equal(s.rate,200);assert.equal(seenCap,200);assert.ok(peak>20);assert.equal(s.aborted,false);
    assert.equal(r.uncertain,1);assert.equal(r.recovered_success,1);assert.equal(r.lookup_failed,0);assert.equal(r.replay_checked,1);assert.equal(r.replay_failed,0);
    const journal=readFileSync(join(acks,'offline-requests.jsonl'),'utf8').trim().split('\n').map(JSON.parse);
    assert.equal(new Set(journal.map(x=>x.key)).size,journal.length);assert.equal(committed.size,journal.length);
    const acknowledged=readFileSync(join(acks,'offline-acks.jsonl'),'utf8').trim().split('\n').map(JSON.parse);
    assert.equal(acknowledged.length,committed.size);assert.equal(new Set(acknowledged.map(x=>x.transfer_id)).size,committed.size);
    // Foreign targets must be rejected before any transport call.
    writeFileSync(join(root,'deployment.json'),JSON.stringify({origin:'https://example.invalid'}));
    const prev=seq;await assert.rejects(main(),/OWNED_ORIGIN_AND_RATE_REQUIRED/);assert.equal(seq,prev);
  }finally{https.request=oldRequest;https.get=oldGet;process.argv=argv;process.exitCode=oldExit;rmSync(root,{recursive:true,force:true});}
});
