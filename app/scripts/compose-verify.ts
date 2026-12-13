// Read-only invariant verification in the owned local Compose DB.
import {readFileSync} from 'node:fs';
import {createPool} from '../src/db.js';
import {invariants} from './invariants.js';
const cfg=JSON.parse(readFileSync('/run/vb/admin.json','utf8'));
const fixture=JSON.parse(readFileSync('/workspace/local-private/compose-results/fixture.json','utf8'));
const pool=createPool(cfg.database_url);
try{const result=await invariants(pool,fixture.expectedTotal);console.log(JSON.stringify(result));if(result.status!=='PASS')process.exitCode=1;}finally{await pool.end();}
