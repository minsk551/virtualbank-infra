-- Additive upgrade for an existing Stage4 runtime role. New installs grant it later.
DO $$ BEGIN
 IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname='vb_runtime') THEN
   GRANT SELECT ON virtualbank.products TO vb_runtime;
 END IF;
END $$;
