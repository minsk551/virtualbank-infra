CREATE SCHEMA IF NOT EXISTS virtualbank;
SET search_path = virtualbank, pg_catalog;
CREATE TABLE users (
 id uuid PRIMARY KEY, login_id text NOT NULL UNIQUE,
 password_hash text NOT NULL CHECK (password_hash LIKE '$argon2id$%'),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE TABLE accounts (
 id uuid PRIMARY KEY, user_id uuid NOT NULL REFERENCES users(id),
 account_number text NOT NULL UNIQUE,
 opening_balance bigint NOT NULL CHECK (opening_balance BETWEEN 0 AND 9000000000000000),
 balance bigint NOT NULL CHECK (balance BETWEEN 0 AND 9000000000000000),
 currency text NOT NULL DEFAULT 'KRW' CHECK (currency = 'KRW'),
 created_at timestamptz NOT NULL DEFAULT clock_timestamp(), UNIQUE (id,user_id)
);
CREATE INDEX accounts_user_idx ON accounts(user_id,id);
CREATE TABLE transfers (
 id uuid PRIMARY KEY, actor_id uuid NOT NULL REFERENCES users(id),
 from_account_id uuid NOT NULL, to_account_id uuid NOT NULL REFERENCES accounts(id),
 amount bigint NOT NULL CHECK (amount BETWEEN 1 AND 1000000000),
 recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 CHECK (from_account_id <> to_account_id),
 FOREIGN KEY (from_account_id,actor_id) REFERENCES accounts(id,user_id)
);
CREATE TABLE transfer_requests (
 actor_id uuid NOT NULL REFERENCES users(id), idempotency_key uuid NOT NULL,
 request_hash text NOT NULL CHECK (request_hash ~ '^[0-9a-f]{64}$'),
 outcome text CHECK (outcome IN ('SUCCEEDED','REJECTED')),
 transfer_id uuid UNIQUE REFERENCES transfers(id), error_code text,
 response_json jsonb, recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY(actor_id,idempotency_key)
);
CREATE TABLE ledger_entries (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 transfer_id uuid NOT NULL REFERENCES transfers(id), account_id uuid NOT NULL REFERENCES accounts(id),
 delta bigint NOT NULL CHECK (delta <> 0),
 balance_after bigint NOT NULL CHECK (balance_after BETWEEN 0 AND 9000000000000000),
 recorded_at timestamptz NOT NULL DEFAULT clock_timestamp(), UNIQUE(transfer_id,account_id)
);
CREATE INDEX ledger_page_idx ON ledger_entries(account_id,recorded_at DESC,id DESC);
CREATE TABLE products (
 id text PRIMARY KEY, kind text NOT NULL, title text NOT NULL,
 description text NOT NULL, version integer NOT NULL CHECK(version>0),
 updated_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
CREATE FUNCTION check_request_final() RETURNS trigger
LANGUAGE plpgsql SET search_path = virtualbank, pg_catalog AS $$
DECLARE r transfer_requests%ROWTYPE; t transfers%ROWTYPE;
BEGIN
 -- Re-read the current row: deferred INSERT events retain the initial NULL NEW values.
 SELECT * INTO r FROM transfer_requests WHERE actor_id=NEW.actor_id AND idempotency_key=NEW.idempotency_key;
 IF NOT FOUND OR r.outcome IS NULL OR r.response_json IS NULL OR jsonb_typeof(r.response_json)<>'object' THEN
   RAISE EXCEPTION 'unfinished request' USING ERRCODE='23514';
 END IF;
 IF r.outcome='SUCCEEDED' THEN
   SELECT * INTO t FROM transfers WHERE id=r.transfer_id;
   IF NOT FOUND OR t.actor_id<>r.actor_id OR r.error_code IS NOT NULL
      OR (r.response_json->>'status') IS DISTINCT FROM 'SUCCEEDED'
      OR (r.response_json->>'transfer_id') IS DISTINCT FROM r.transfer_id::text
      OR (r.response_json->>'amount') IS DISTINCT FROM t.amount::text THEN
     RAISE EXCEPTION 'invalid success result' USING ERRCODE='23514';
   END IF;
 ELSIF r.outcome='REJECTED' THEN
   IF r.transfer_id IS NOT NULL OR r.error_code IS NULL
      OR (r.response_json->>'status') IS DISTINCT FROM 'REJECTED'
      OR (r.response_json->>'error_code') IS DISTINCT FROM r.error_code THEN
     RAISE EXCEPTION 'invalid rejected result' USING ERRCODE='23514';
   END IF;
 ELSE
   RAISE EXCEPTION 'invalid outcome' USING ERRCODE='23514';
 END IF;
 RETURN NULL;
END;
$$;
CREATE CONSTRAINT TRIGGER request_final
AFTER INSERT OR UPDATE ON transfer_requests DEFERRABLE INITIALLY DEFERRED
FOR EACH ROW EXECUTE FUNCTION check_request_final();
