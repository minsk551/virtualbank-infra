import {readFileSync} from 'node:fs';
import {pathToFileURL} from 'node:url';
import {createPool,type PgPool} from '../src/db.js';
import {adminUrl} from './migrate.js';
export async function grantRuntime(owner:PgPool,password:string){
  // Generated base64url only; never accept identifiers or SQL fragments from configuration.
  if(!/^[A-Za-z0-9_-]{32,128}$/.test(password))throw new Error('A generated 32+ character runtime password is required');
  const c=await owner.connect();
  try{
    await c.query('BEGIN');
    if((await c.query("SELECT 1 FROM pg_roles WHERE rolname='vb_runtime'")).rowCount)throw new Error('Role exists; no automatic password or privilege overwrite');
    await c.query(`CREATE ROLE vb_runtime LOGIN PASSWORD '${password}' NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION`);
    await c.query(`REVOKE ALL ON SCHEMA virtualbank FROM PUBLIC; REVOKE CREATE ON SCHEMA public FROM PUBLIC;
      GRANT USAGE ON SCHEMA virtualbank TO vb_runtime;
      GRANT SELECT ON virtualbank.users,virtualbank.accounts,virtualbank.transfers,virtualbank.transfer_requests,virtualbank.ledger_entries,virtualbank.products TO vb_runtime;
      GRANT UPDATE(balance) ON virtualbank.accounts TO vb_runtime;
      GRANT INSERT ON virtualbank.transfers,virtualbank.transfer_requests,virtualbank.ledger_entries TO vb_runtime;
      GRANT UPDATE(outcome,transfer_id,error_code,response_json) ON virtualbank.transfer_requests TO vb_runtime;
      GRANT USAGE ON ALL SEQUENCES IN SCHEMA virtualbank TO vb_runtime;`);
    await c.query('COMMIT');
  }catch(e){await c.query('ROLLBACK');throw e;}finally{c.release();}
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  if(!process.env.VB_RUNTIME_PASSWORD_FILE)throw new Error('VB_RUNTIME_PASSWORD_FILE is required');
  const pool=createPool(adminUrl());
  grantRuntime(pool,readFileSync(process.env.VB_RUNTIME_PASSWORD_FILE,'utf8').trim()).then(()=>console.log(JSON.stringify({runtime_role:'CREATED'})))
    .catch(()=>{console.error('Runtime role was not changed; inspect protected configuration');process.exitCode=1;}).finally(()=>pool.end());
}
