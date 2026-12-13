import pg from 'pg';
import {ApiError} from './common.js';
export const {Pool}=pg;
export type {Pool as PgPool, PoolClient} from 'pg';
export async function requirePrimary(pool:pg.Pool){
  const r=await pool.query('SELECT pg_is_in_recovery() AS standby');
  if(r.rows[0].standby)throw new ApiError(503,'DB_NOT_PRIMARY');
}
export function createPool(connectionString:string, max=10) {
  const pool=new Pool({connectionString,max,connectionTimeoutMillis:500,idleTimeoutMillis:10000,
    options:'-c search_path=virtualbank,pg_catalog -c timezone=UTC -c lock_timeout=1000 -c statement_timeout=3000 -c idle_in_transaction_session_timeout=5000 -c transaction_timeout=4000'});
  // Driver errors must never become unhandled events or leak connection strings.
  pool.on('error',()=>{});
  return pool;
}
