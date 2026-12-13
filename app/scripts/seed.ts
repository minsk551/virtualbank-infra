import {createHash,randomBytes} from 'node:crypto';
import {writeFileSync,mkdirSync,readFileSync} from 'node:fs';
import {dirname} from 'node:path';
import {pathToFileURL} from 'node:url';
import {createPool,type PgPool} from '../src/db.js';
import {hashPassword} from '../src/auth/password.js';
import {masked,payloadHash} from '../src/common.js';
import {adminUrl} from './migrate.js';
import {invariants} from './invariants.js';
const tag='20261211:generator-v1:';
export const seedId=(label:string)=>{
  const h=createHash('sha256').update(tag+label).digest('hex');
  return `${h.slice(0,8)}-${h.slice(8,12)}-4${h.slice(13,16)}-8${h.slice(17,20)}-${h.slice(20,32)}`;
};
export interface Fixture {users:{id:string;login_id:string;password:string;accounts:{id:string;account_number:string}[]}[];expectedTotal:string;seed:number;size:string;financial_sha256:string;elapsed_ms:number;database_bytes:string}
export interface SeedCredential {password:string;hash:string}
export async function seed(pool:PgPool,size:'small'|'full'='small',credentials?:SeedCredential[]):Promise<Fixture>{
  const n=size==='small'?20:10000,history=size==='small'?200:200000;
  if(credentials && (credentials.length!==n || credentials.some(c=>typeof c.password!=='string'||!/^\$argon2id\$v=19\$m=19456,t=2,p=1\$[A-Za-z0-9+/]{22}\$[A-Za-z0-9+/]{43}$/.test(c.hash))))throw new Error('Invalid native seed credentials');
  const c=await pool.connect();const started=performance.now();
  const fixture:Fixture={users:[],expectedTotal:(BigInt(n)*2n*1000000000n).toString(),seed:20261211,size,financial_sha256:'',elapsed_ms:0,database_bytes:''};
  const digest=createHash('sha256');
  try{
    await c.query('BEGIN');await c.query("SET LOCAL statement_timeout='0'");await c.query("SET LOCAL transaction_timeout='0'");
    await c.query('LOCK TABLE users,accounts,transfers,transfer_requests,ledger_entries IN ACCESS EXCLUSIVE MODE');
    const count=(await c.query('SELECT (SELECT count(*) FROM users)+(SELECT count(*) FROM accounts)+(SELECT count(*) FROM transfers) AS n')).rows[0].n;
    if(count!=='0')throw new Error('Seed requires empty tables; no overwrite is performed');
    // Passwords/salts are intentionally random. Financial workload IDs and history are deterministic.
    for(let i=0;i<n;i++){
      const password=credentials?.[i]?.password??randomBytes(24).toString('base64url'),id=seedId(`user:${i}`),login_id=`demo_${i.toString().padStart(5,'0')}`;
      await c.query('INSERT INTO users(id,login_id,password_hash) VALUES($1,$2,$3)',[id,login_id,credentials?.[i]?.hash??await hashPassword(password)]);
      const accounts=[];
      for(let j=0;j<2;j++){
        const index=i*2+j,account={id:seedId(`account:${index}`),account_number:`VB-${index.toString().padStart(8,'0')}`};
        await c.query('INSERT INTO accounts(id,user_id,account_number,opening_balance,balance) VALUES($1,$2,$3,1000000000,1000000000)',[account.id,id,account.account_number]);accounts.push(account);
      }
      fixture.users.push({id,login_id,password,accounts});
    }
    const all=fixture.users.flatMap(u=>u.accounts.map(a=>({...a,user_id:u.id,balance:1000000000n})));
    let state=20261211;
    const random=(max:number)=>{state=(Math.imul(state,1664525)+1013904223)>>>0;return state%max;};
    for(let base=0;base<history;base+=500){
      const transfers:unknown[][]=[],ledgers:unknown[][]=[],requests:unknown[][]=[];
      for(let i=base;i<Math.min(base+500,history);i++){
        const source=random(all.length),destination=(source+1+random(all.length-1))%all.length;
        const a=all[source]!,b=all[destination]!,amount=BigInt(1+random(1000)),id=seedId(`transfer:${i}`),key=seedId(`key:${i}`);
        if(a.balance<amount||b.balance+amount>9000000000000000n)throw new Error('Invalid generated transfer');
        a.balance-=amount;b.balance+=amount;
        const stamp=new Date(Date.UTC(2026,11,1)+i*1000).toISOString();
        const input={from_account_id:a.id,to_account_number:b.account_number,amount:amount.toString()};
        const response={transfer_id:id,status:'SUCCEEDED',amount:input.amount,currency:'KRW',from_account_id:a.id,masked_to_account_number:masked(b.account_number),recorded_at:stamp};
        transfers.push([id,a.user_id,a.id,b.id,input.amount,stamp]);
        digest.update(JSON.stringify([id,a.user_id,a.id,b.id,input.amount,stamp,key])+'\n');
        ledgers.push([id,a.id,(-amount).toString(),a.balance.toString(),stamp],[id,b.id,input.amount,b.balance.toString(),stamp]);
        requests.push([a.user_id,key,payloadHash(input),id,JSON.stringify(response),stamp]);
      }
      await c.query(`INSERT INTO transfers(id,actor_id,from_account_id,to_account_id,amount,recorded_at) SELECT (r->>0)::uuid,(r->>1)::uuid,(r->>2)::uuid,(r->>3)::uuid,(r->>4)::bigint,(r->>5)::timestamptz FROM jsonb_array_elements($1::jsonb) r`,[JSON.stringify(transfers)]);
      await c.query(`INSERT INTO ledger_entries(transfer_id,account_id,delta,balance_after,recorded_at) SELECT (r->>0)::uuid,(r->>1)::uuid,(r->>2)::bigint,(r->>3)::bigint,(r->>4)::timestamptz FROM jsonb_array_elements($1::jsonb) r`,[JSON.stringify(ledgers)]);
      await c.query(`INSERT INTO transfer_requests(actor_id,idempotency_key,request_hash,outcome,transfer_id,response_json,recorded_at) SELECT (r->>0)::uuid,(r->>1)::uuid,r->>2,'SUCCEEDED',(r->>3)::uuid,(r->>4)::jsonb,(r->>5)::timestamptz FROM jsonb_array_elements($1::jsonb) r`,[JSON.stringify(requests)]);
    }
    for(const a of all)await c.query('UPDATE accounts SET balance=$2::bigint WHERE id=$1',[a.id,a.balance.toString()]);
    await c.query(`INSERT INTO products(id,kind,title,description,version) VALUES('demo-product','PRODUCT','Synthetic deposit','For testing only',1),('demo-notice','NOTICE','Synthetic notice','For testing only',1)`);
    await c.query('COMMIT');
    const checked=await invariants(pool,fixture.expectedTotal);
    if(checked.status!=='PASS')throw new Error('Seed invariants failed');
    // Aggregate only: no passwords, account numbers or keys in stdout.
    fixture.financial_sha256=digest.digest('hex');fixture.elapsed_ms=Math.round(performance.now()-started);
    fixture.database_bytes=(await pool.query('SELECT pg_database_size(current_database())::text AS n')).rows[0].n;
    console.log(JSON.stringify({event:'seed_complete',generator:'v1',seed:20261211,size,users:n,accounts:n*2,transfers:history,ledger_entries:history*2,elapsed_ms:fixture.elapsed_ms,database_bytes:fixture.database_bytes,financial_sha256:fixture.financial_sha256}));
    return fixture;
  }catch(e){await c.query('ROLLBACK').catch(()=>{});throw e;}finally{c.release();}
}
if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  const output=process.env.VB_SEED_FIXTURE;
  if(!output||!/(^|[\\/])local-private[\\/]/.test(output))throw new Error('VB_SEED_FIXTURE must be inside local-private');
  const pool=createPool(adminUrl());
  seed(pool,process.argv.includes('--full')?'full':'small').then(f=>{mkdirSync(dirname(output),{recursive:true});writeFileSync(output,JSON.stringify(f),{flag:'wx',mode:0o600});})
    .catch(()=>{console.error('Seed failed; existing data is never automatically cleared');process.exitCode=1;}).finally(()=>pool.end());
}
