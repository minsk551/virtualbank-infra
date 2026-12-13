-- Expose one boolean, without granting broad statistics visibility to the app.
BEGIN;
CREATE FUNCTION virtualbank.synchronous_replica_ready()
RETURNS boolean
LANGUAGE sql
STABLE
SECURITY DEFINER
SET search_path = pg_catalog
AS $$
  SELECT NOT pg_catalog.pg_is_in_recovery()
     AND EXISTS (
       SELECT 1 FROM pg_catalog.pg_stat_replication
       WHERE application_name = 'db2'
         AND state = 'streaming'
         AND sync_state IN ('sync', 'quorum')
     );
$$;
ALTER FUNCTION virtualbank.synchronous_replica_ready() OWNER TO vb_owner;
REVOKE ALL ON FUNCTION virtualbank.synchronous_replica_ready() FROM PUBLIC;
GRANT EXECUTE ON FUNCTION virtualbank.synchronous_replica_ready() TO vb_runtime;
COMMIT;
