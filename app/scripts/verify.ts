import {readFileSync} from 'node:fs';
import {createPool} from '../src/db.js';
import {loadConfig} from '../src/config.js';
import {invariants} from './invariants.js';
async function main(){
  if(!process.env.VB_SEED_FIXTURE)throw new Error('VB_SEED_FIXTURE required');
  const fixture=JSON.parse(readFileSync(process.env.VB_SEED_FIXTURE,'utf8'));
  const ids=process.env.VB_ACK_FILE?JSON.parse(readFileSync(process.env.VB_ACK_FILE,'utf8')):[];
  const pool=createPool(loadConfig().databaseUrl);
  try{const result=await invariants(pool,fixture.expectedTotal,ids);console.log(JSON.stringify(result));if(result.status!=='PASS')process.exitCode=1;}finally{await pool.end();}
}
main().catch(()=>{console.error('Invariant verification failed');process.exitCode=1;});
