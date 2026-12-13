import type {PgPool,PoolClient} from '../db.js';
import {requirePrimary} from '../db.js';
import {ApiError,newId,payloadHash,masked,transferInput,uuid,type TransferInput} from '../common.js';
export type Success={transfer_id:string;status:'SUCCEEDED';amount:string;currency:'KRW';from_account_id:string;masked_to_account_number:string;recorded_at:string};
export type Rejected={status:'REJECTED';error_code:string};
export type Result={http:number;body:Success|Rejected;replayed:boolean};
export interface TestHooks {beforeCommit?:()=>Promise<void>;afterCommit?:()=>Promise<void>}
export class Transfers {
  constructor(private pool:PgPool, private requireSync=true, private hooks:TestHooks={}){}
  async admit(client:PoolClient){
    const probe={text:`SELECT pg_is_in_recovery() AS standby, current_setting('transaction_read_only') AS readonly,
      current_setting('synchronous_commit') AS durability, current_setting('synchronous_standby_names') AS partners,
      virtualbank.synchronous_replica_ready() AS synced`,query_timeout:500};
    const r=await client.query(probe);
    const s=r.rows[0];
    if(s.standby || s.readonly!=='off' || s.durability!=='on' || (this.requireSync && (!s.partners||!s.synced)))throw new ApiError(503,'DB_NOT_WRITE_READY');
  }
  async byKey(actor:string,key:string):Promise<Success|Rejected>{
    await requirePrimary(this.pool);
    const r=await this.pool.query('SELECT response_json FROM transfer_requests WHERE actor_id=$1 AND idempotency_key=$2',[uuid(actor),uuid(key)]);
    if(!r.rowCount)throw new ApiError(404,'NOT_FOUND');
    return r.rows[0].response_json;
  }
  async execute(actor:string,key:string,raw:unknown):Promise<Result>{
    actor=uuid(actor);key=uuid(key);const input=transferInput(raw);
    for(let attempt=0;;attempt++){
      let c:PoolClient;
      try{c=await this.pool.connect();}catch{throw new ApiError(503,'DB_UNAVAILABLE');}
      let began=false,committing=false,broken=false;
      try{
        await this.admit(c);
        await c.query('BEGIN ISOLATION LEVEL READ COMMITTED');began=true;
        const claim=await c.query(`INSERT INTO transfer_requests(actor_id,idempotency_key,request_hash)
          VALUES($1,$2,$3) ON CONFLICT DO NOTHING RETURNING actor_id`,[actor,key,payloadHash(input)]);
        let result:Result;
        if(!claim.rowCount){
          // A new statement sees the result after INSERT waited on the unique index.
          const r=await c.query('SELECT request_hash,outcome,response_json FROM transfer_requests WHERE actor_id=$1 AND idempotency_key=$2',[actor,key]);
          if(!r.rowCount)throw new ApiError(503,'RESULT_UNKNOWN');
          const old=r.rows[0];
          if(old.request_hash!==payloadHash(input))throw new ApiError(409,'IDEMPOTENCY_CONFLICT');
          result={http:old.outcome==='SUCCEEDED'?200:409,body:old.response_json,replayed:true};
        }else result=await this.create(c,actor,key,input);
        await this.hooks.beforeCommit?.();
        committing=true;
        await c.query('COMMIT');began=false;
        await this.hooks.afterCommit?.();
        return result;
      }catch(e){
        const code=(e as {code?:string}).code;
        if(!began&&!(e instanceof ApiError))broken=true;
        let confirmedRollback=false;
        if(began&&!committing){
          try{await c.query('ROLLBACK');confirmedRollback=true;}catch{broken=true;}
        }else if(committing){broken=true;}
        if(!committing && confirmedRollback && (code==='40P01'||code==='40001') && attempt<2){
          // Only PostgreSQL-confirmed transaction aborts may be retried automatically.
          continue;
        }
        if(e instanceof ApiError && !committing)throw e;
        if(!began && !committing)throw new ApiError(503,'DB_UNAVAILABLE');
        throw new ApiError(503,'RESULT_UNKNOWN');
      }finally{c.release(broken);}
    }
  }
  private async create(c:PoolClient,actor:string,key:string,p:TransferInput):Promise<Result>{
    const a=await c.query('SELECT id FROM accounts WHERE id=$1 AND user_id=$2',[p.from_account_id,actor]);
    const b=await c.query('SELECT id FROM accounts WHERE account_number=$1',[p.to_account_number]);
    if(!a.rowCount||!b.rowCount)throw new ApiError(404,'NOT_FOUND');
    const dest:string=b.rows[0].id;
    if(dest===p.from_account_id)throw new ApiError(400,'SAME_ACCOUNT');
    const locked=await c.query('SELECT id,user_id,balance FROM accounts WHERE id=ANY($1::uuid[]) ORDER BY id FOR UPDATE',[[p.from_account_id,dest]]);
    const from=locked.rows.find(r=>r.id===p.from_account_id), to=locked.rows.find(r=>r.id===dest);
    if(!from||!to||from.user_id!==actor)throw new ApiError(404,'NOT_FOUND');
    const amount=BigInt(p.amount), debit=BigInt(from.balance)-amount,credit=BigInt(to.balance)+amount;
    const error=debit<0n?'INSUFFICIENT_FUNDS':credit>9000000000000000n?'RECIPIENT_BALANCE_LIMIT':undefined;
    if(error){
      const body:Rejected={status:'REJECTED',error_code:error};
      await c.query(`UPDATE transfer_requests SET outcome='REJECTED',error_code=$3,response_json=$4::jsonb WHERE actor_id=$1 AND idempotency_key=$2`,[actor,key,error,JSON.stringify(body)]);
      return {http:409,body,replayed:false};
    }
    const id=newId();
    await c.query('UPDATE accounts SET balance=$2::bigint WHERE id=$1',[p.from_account_id,debit.toString()]);
    await c.query('UPDATE accounts SET balance=$2::bigint WHERE id=$1',[dest,credit.toString()]);
    const t=await c.query(`INSERT INTO transfers(id,actor_id,from_account_id,to_account_id,amount) VALUES($1,$2,$3,$4,$5::bigint)
      RETURNING to_char(recorded_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"') AS recorded_at`,[id,actor,p.from_account_id,dest,p.amount]);
    const recorded:string=t.rows[0].recorded_at;
    await c.query(`INSERT INTO ledger_entries(transfer_id,account_id,delta,balance_after,recorded_at)
      VALUES($1,$2,$3::bigint,$4::bigint,$8::timestamptz),($1,$5,$6::bigint,$7::bigint,$8::timestamptz)`,
      [id,p.from_account_id,(-amount).toString(),debit.toString(),dest,amount.toString(),credit.toString(),recorded]);
    const body:Success={transfer_id:id,status:'SUCCEEDED',amount:p.amount,currency:'KRW',from_account_id:p.from_account_id,masked_to_account_number:masked(p.to_account_number),recorded_at:recorded};
    await c.query(`UPDATE transfer_requests SET outcome='SUCCEEDED',transfer_id=$3,response_json=$4::jsonb WHERE actor_id=$1 AND idempotency_key=$2`,[actor,key,id,JSON.stringify(body)]);
    return {http:201,body,replayed:false};
  }
}
