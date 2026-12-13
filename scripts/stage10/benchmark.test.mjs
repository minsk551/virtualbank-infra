import test from 'node:test';
import assert from 'node:assert/strict';
import {operation,percentile,summarize} from './benchmark.mjs';
test('fixed VU assignment covers all twenty users and exact workload mix',()=>{
  const counts={accounts:0,history:0,transfer:0},transferActors=new Set();
  for(let i=200;i<1000;i++){
    const op=operation(Math.floor(i/20),'business');counts[op]++;
    if(op==='transfer')transferActors.add(i%20);
  }
  assert.deepEqual(counts,{accounts:400,history:240,transfer:160});
  assert.equal(transferActors.size,20);
});
test('p95 nearest rank preserves tail and empty data stays null',()=>{
  assert.equal(percentile([], .95),null);
  assert.equal(percentile(Array.from({length:100},(_,i)=>i+1),.95),95);
});
test('semantic failures remain failures even with HTTP200; TPS distinct from RPS',()=>{
  const rows=[{operation:'accounts',ok:true,status:200,duration_ms:10,app:'app1'},
    {operation:'transfer',ok:true,status:201,duration_ms:30,app:'app2'},
    {operation:'accounts',ok:false,status:200,duration_ms:90,app:'app1'}];
  const s=summarize(rows,2);assert.equal(s.success_ratio,2/3);assert.equal(s.achieved_rps,1);assert.equal(s.transfer_tps,.5);assert.equal(s.operations.accounts.p95_ms,90);
});
test('cache misses and bypass cannot be counted as hits',()=>{
  const rows=['HIT','MISS','BYPASS'].map(cache=>({operation:'products',ok:true,duration_ms:4,cache}));
  assert.equal(summarize(rows,1).cache_hit_ratio,1/3);
});
