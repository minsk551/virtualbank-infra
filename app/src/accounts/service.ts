import type {PgPool} from '../db.js';
import {requirePrimary} from '../db.js';
import {ApiError,uuid} from '../common.js';
import type {Tokens} from '../auth/tokens.js';
export class Accounts {
  constructor(private pool:PgPool,private tokens:Tokens){}
  async list(actor:string){
    await requirePrimary(this.pool);
    return (await this.pool.query('SELECT id,account_number,balance::text,currency FROM accounts WHERE user_id=$1 ORDER BY id',[actor])).rows;
  }
  async transactions(actor:string,account:string,query:URLSearchParams){
    await requirePrimary(this.pool);
    account=uuid(account);
    if([...query.keys()].some(k=>!['limit','cursor'].includes(k))||query.getAll('limit').length>1||query.getAll('cursor').length>1)throw new ApiError(400,'INVALID_QUERY');
    const raw=query.get('limit')??'20';
    if(!/^[1-9][0-9]{0,2}$/.test(raw)||Number(raw)>100)throw new ApiError(400,'INVALID_LIMIT');
    const limit=Number(raw);
    if(!(await this.pool.query('SELECT 1 FROM accounts WHERE id=$1 AND user_id=$2',[account,actor])).rowCount)throw new ApiError(404,'NOT_FOUND');
    let stamp:string|null=null,id:string|null=null;
    const cursor=query.get('cursor');
    if(cursor){
      try{
        if(cursor.length>4096)throw new Error('Length');
        const c=await this.tokens.verify(cursor,'virtualbank-ledger');
        if(c.sub!==actor||c.account!==account||c.v!==1||typeof c.stamp!=='string'||!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z$/.test(c.stamp)||!Number.isFinite(Date.parse(c.stamp))||typeof c.id!=='string'||!/^[1-9][0-9]{0,18}$/.test(c.id)||BigInt(c.id)>9223372036854775807n)throw new Error('Cursor');
        stamp=c.stamp;id=c.id;
      }catch{throw new ApiError(400,'INVALID_CURSOR');}
    }
    const rows=(await this.pool.query(`SELECT id::text,transfer_id,delta::text,balance_after::text,
      to_char(recorded_at AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS.US"Z"') AS recorded_at FROM ledger_entries
      WHERE account_id=$1 AND ($2::timestamptz IS NULL OR (recorded_at,id)<($2::timestamptz,$3::bigint))
      ORDER BY recorded_at DESC,id DESC LIMIT $4`,[account,stamp,id,limit+1])).rows;
    const items=rows.slice(0,limit),last=items.at(-1);
    const next_cursor=rows.length>limit&&last?await this.tokens.sign('virtualbank-ledger',{sub:actor,account,v:1,stamp:last.recorded_at,id:last.id},3600):null;
    return {items,next_cursor};
  }
}
