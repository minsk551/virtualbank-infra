BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL search_path=virtualbank,pg_catalog;
SELECT json_build_object('users',(SELECT count(*) FROM users),'accounts',(SELECT count(*) FROM accounts),
 'transfers',(SELECT count(*) FROM transfers),'ledger_entries',(SELECT count(*) FROM ledger_entries),
 'total_balance',(SELECT coalesce(sum(balance::numeric),0)::text FROM accounts),
 'total_opening',(SELECT coalesce(sum(opening_balance::numeric),0)::text FROM accounts),
 'negative_accounts',(SELECT count(*) FROM accounts WHERE balance<0),
 'unbalanced_transfers',(SELECT count(*) FROM transfers t LEFT JOIN (SELECT transfer_id,count(*) n,sum(delta::numeric) s FROM ledger_entries GROUP BY transfer_id) l ON l.transfer_id=t.id WHERE l.n IS DISTINCT FROM 2 OR l.s IS DISTINCT FROM 0),
 'bad_ledger_direction',(SELECT count(*) FROM ledger_entries l JOIN transfers t ON t.id=l.transfer_id WHERE NOT ((l.account_id=t.from_account_id AND l.delta=-t.amount) OR (l.account_id=t.to_account_id AND l.delta=t.amount))),
 'balance_mismatch',(SELECT count(*) FROM accounts a LEFT JOIN (SELECT account_id,sum(delta::numeric) s FROM ledger_entries GROUP BY account_id) l ON l.account_id=a.id WHERE a.balance::numeric<>a.opening_balance::numeric+coalesce(l.s,0)),
 'missing_request',(SELECT count(*) FROM transfers t LEFT JOIN transfer_requests r ON r.transfer_id=t.id AND r.actor_id=t.actor_id AND r.outcome='SUCCEEDED' WHERE r.transfer_id IS NULL),
 'bad_request',(SELECT count(*) FROM transfer_requests r LEFT JOIN transfers t ON t.id=r.transfer_id WHERE r.outcome IS NULL OR r.response_json IS NULL OR (r.outcome='SUCCEEDED' AND (t.id IS NULL OR t.actor_id<>r.actor_id)) OR (r.outcome='REJECTED' AND (r.transfer_id IS NOT NULL OR r.error_code IS NULL))));
COMMIT;