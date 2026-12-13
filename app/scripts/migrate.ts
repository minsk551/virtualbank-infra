import {readFileSync,readdirSync} from 'node:fs';
import {fileURLToPath,pathToFileURL} from 'node:url';
import {createHash} from 'node:crypto';
import {createPool,type PgPool} from '../src/db.js';
export async function migrate(pool:PgPool){
  const c=await pool.connect();
  try{
    await c.query("SELECT pg_advisory_lock(20261211,3)");
    await c.query('CREATE SCHEMA IF NOT EXISTS virtualbank');
    await c.query('CREATE TABLE IF NOT EXISTS virtualbank.schema_migrations(name text PRIMARY KEY,sha256 text NOT NULL,applied_at timestamptz NOT NULL DEFAULT clock_timestamp())');
    const folder=new URL('../db/migrations/',import.meta.url);
    for(const name of readdirSync(folder).filter(x=>/^[0-9]+_.*\.sql$/.test(x)).sort()){
      const sql=readFileSync(new URL(name,folder),'utf8'),hash=createHash('sha256').update(sql).digest('hex');
      const old=await c.query('SELECT sha256 FROM virtualbank.schema_migrations WHERE name=$1',[name]);
      if(old.rowCount){if(old.rows[0].sha256!==hash)throw new Error('Applied migration checksum mismatch');continue;}
      await c.query('BEGIN');
      try{await c.query(sql);await c.query('INSERT INTO virtualbank.schema_migrations(name,sha256) VALUES($1,$2)',[name,hash]);await c.query('COMMIT');}
      catch(e){await c.query('ROLLBACK');throw e;}
    }
  }finally{await c.query('SELECT pg_advisory_unlock(20261211,3)').catch(()=>{});c.release();}
}
export function adminUrl(){
  if(!process.env.VB_ADMIN_CONFIG)throw new Error('VB_ADMIN_CONFIG is required');
  const c=JSON.parse(readFileSync(process.env.VB_ADMIN_CONFIG,'utf8'));
  if(typeof c.database_url!=='string')throw new Error('Invalid admin configuration');return c.database_url as string;
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  const pool=createPool(adminUrl());migrate(pool).then(()=>console.log(JSON.stringify({migration:'PASS'}))).catch(()=>{console.error('Migration failed; inspect local private evidence');process.exitCode=1;}).finally(()=>pool.end());
}
