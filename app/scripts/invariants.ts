import type {PgPool} from '../src/db.js';
export async function invariants(pool:PgPool,expectedTotal:string,acknowledged:string[]=[]){
  if(!/^[0-9]+$/.test(expectedTotal))throw new Error('Expected initial total is required');
  const c=await pool.connect();
  try{
    await c.query('BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY');
    const counts=(await c.query(`SELECT
      (SELECT count(*) FROM accounts WHERE balance<0 OR balance>9000000000000000)::text AS i01,
      ((SELECT coalesce(sum(balance::numeric),0) FROM accounts)<>$1::numeric)::int::text AS i02,
      (SELECT count(*) FROM transfers t LEFT JOIN (SELECT transfer_id,count(*) n,sum(delta::numeric) s FROM ledger_entries GROUP BY transfer_id) l ON l.transfer_id=t.id WHERE l.n IS DISTINCT FROM 2 OR l.s IS DISTINCT FROM 0)::text AS i03,
      (SELECT count(*) FROM ledger_entries l JOIN transfers t ON t.id=l.transfer_id WHERE NOT ((l.account_id=t.from_account_id AND l.delta=-t.amount) OR (l.account_id=t.to_account_id AND l.delta=t.amount)))::text AS i04,
      ((SELECT count(*) FROM accounts a LEFT JOIN (SELECT account_id,sum(delta::numeric) s FROM ledger_entries GROUP BY account_id) l ON l.account_id=a.id WHERE a.balance::numeric<>a.opening_balance::numeric+coalesce(l.s,0)) +
       (SELECT count(*) FROM ledger_entries l LEFT JOIN accounts a ON a.id=l.account_id LEFT JOIN transfers t ON t.id=l.transfer_id WHERE a.id IS NULL OR t.id IS NULL))::text AS i05,
      ((SELECT count(*) FROM transfers t LEFT JOIN transfer_requests r ON r.transfer_id=t.id AND r.outcome='SUCCEEDED' AND r.actor_id=t.actor_id WHERE r.transfer_id IS NULL) +
       (SELECT count(*) FROM transfer_requests r LEFT JOIN transfers t ON t.id=r.transfer_id WHERE r.outcome='SUCCEEDED' AND (t.id IS NULL OR t.actor_id<>r.actor_id)))::text AS i06,
      (SELECT count(*) FROM unnest($2::uuid[]) AS ack(expected_id) WHERE NOT EXISTS(SELECT 1 FROM transfers t WHERE t.id=ack.expected_id))::text AS i07,
      (SELECT count(*) FROM transfer_requests r WHERE r.outcome IS NULL OR r.response_json IS NULL OR (r.outcome='REJECTED' AND (r.transfer_id IS NOT NULL OR r.error_code IS NULL)))::text AS i08`,[expectedTotal,acknowledged])).rows[0] as Record<string,string>;
    const data=(await c.query(`SELECT (SELECT count(*) FROM users)::text users,(SELECT count(*) FROM accounts)::text accounts,(SELECT count(*) FROM transfers)::text transfers,(SELECT count(*) FROM ledger_entries)::text ledger_entries,(SELECT sum(balance::numeric) FROM accounts)::text total_balance`)).rows[0];
    await c.query('COMMIT');
    return {status:Object.values(counts).every(n=>n==='0')?'PASS':'FAIL',violations:counts,acknowledged_count:acknowledged.length,counts:data};
  }catch(e){await c.query('ROLLBACK');throw e;}finally{c.release();}
}
