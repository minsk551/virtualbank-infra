import {readFileSync,writeFileSync,existsSync} from 'node:fs';
import {createPool} from '../src/db.js';
import {migrate,adminUrl} from './migrate.js';
import {grantRuntime} from './grant-runtime.js';
import {seed} from './seed.js';
import {verifyPassword} from '../src/auth/password.js';
import {invariants} from './invariants.js';

let phase='configuration';
async function main(){
  const fixturePath=process.env.VB_SEED_FIXTURE;
  if(!fixturePath||!fixturePath.includes('/local-private/'))throw new Error('Private fixture path required');
  const owner=createPool(adminUrl());
  try{
    phase='owner_connection';
    const state=(await owner.query("SELECT current_setting('server_version_num')::int version,pg_is_in_recovery() standby,current_setting('synchronous_commit') durability,current_setting('fsync') fsync,current_setting('full_page_writes') full_page_writes")).rows[0];
    if(state.version<180000||state.version>=190000||state.standby||state.durability!=='on'||state.fsync!=='on'||state.full_page_writes!=='on')throw new Error('PostgreSQL 18 primary with durable WAL required');
    phase='migrations';await migrate(owner);
    phase='runtime_role';
    if(!(await owner.query("SELECT 1 FROM pg_roles WHERE rolname='vb_runtime'")).rowCount){
      await grantRuntime(owner,readFileSync(process.env.VB_RUNTIME_PASSWORD_FILE!,'utf8').trim());
    }
    // Runtime HBA allows App nodes only. Its real credentials/privileges are tested by
    // the HTTPS account/product/transfer checks from those nodes, never from db1.
    phase='seed_or_fixture';
    const count=(await owner.query('SELECT count(*)::int n FROM users')).rows[0].n;
    let fixture;
    if(count===0){
      if(existsSync(fixturePath))throw new Error('An existing fixture prevents automatic reseed');
      fixture=await seed(owner);writeFileSync(fixturePath,JSON.stringify(fixture),{flag:'wx',mode:0o600});
    }else{
      if(!existsSync(fixturePath))throw new Error('Existing database requires its original seed fixture');
      fixture=JSON.parse(readFileSync(fixturePath,'utf8'));
      const user=(await owner.query('SELECT password_hash FROM users WHERE id=$1',[fixture.users[0].id])).rows[0];
      if(!user||!await verifyPassword(user.password_hash,fixture.users[0].password))throw new Error('Existing fixture mismatch');
    }
    phase='invariants';
    const acknowledged=process.env.VB_ACK_FILE?JSON.parse(readFileSync(process.env.VB_ACK_FILE,'utf8')):[];
    const checked=await invariants(owner,fixture.expectedTotal,acknowledged);
    if(checked.status!=='PASS')throw new Error('Database invariants failed');
    console.log(JSON.stringify({status:'DATABASE_READY',stage:'T05',postgres_major:18,durability:'primary-WAL-on',replication:'T06_PENDING',invariants:'PASS',runtime_connection_check:'FROM_APP_NODES_DURING_HTTPS_VERIFICATION',automatic_reseed:false}));
  }finally{await owner.end();}
}
main().catch((error:unknown)=>{
  const code=(error as {code?:unknown})?.code;
  console.error(JSON.stringify({status:'DATABASE_INIT_FAILED',stage:'T05',phase,error_code:typeof code==='string'&&/^[A-Za-z0-9_]{1,64}$/.test(code)?code:'UNCLASSIFIED',details:'Inspect protected phase logs; database is not cleared and existing roles are not overwritten.'}));
  process.exitCode=1;
});
