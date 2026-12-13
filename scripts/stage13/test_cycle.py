import importlib.util
from pathlib import Path
from unittest.mock import Mock
import unittest
HERE=Path(__file__).resolve().parent
def module(file,name):
    s=importlib.util.spec_from_file_location(name,HERE/file);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
cycle=module('cycle.py','cycle_tests');recovery=module('recover-cycle.py','recovery_tests')
quiesce=module('quiesce-delete.py','quiesce_tests')
class CycleSafety(unittest.TestCase):
    def test_quiesce_never_accepts_unowned_containers(self):
        self.assertFalse(quiesce.owned_container({'Config':{'Labels':None}}))
        self.assertFalse(quiesce.owned_container({'Config':{'Labels':{'com.docker.compose.project':'unrelated'}}}))
        self.assertTrue(quiesce.owned_container({'Config':{'Labels':{'com.docker.compose.project':'vb-db1'}}}))
        self.assertTrue(quiesce.owned_container({'Config':{'Labels':{'virtualbank.stage':'T10'}}}))
    def test_approval_requires_exact_sha256(self):
        for value in ('','yes','0'*64):
            with self.assertRaises(ValueError):cycle.require_hash(value,'a'*64)
        cycle.require_hash('a'*64,'a'*64)
    def test_expunge_rejects_running_foreign_or_pre_destroy_ids(self):
        cases=[('old',[{'id':'old','state':'Running'}],['old'],True),('foreign',[{'id':'foreign','state':'Destroyed'}],['old'],True),('old',[{'id':'old','state':'Destroyed'}],['old'],False),('old',[{'id':'other','state':'Destroyed'}],['old'],True)]
        for args in cases:
            with self.assertRaises(ValueError):cycle.allow_expunge(*args)
    def test_expunge_handles_already_removed_and_exact_old_destroyed(self):
        self.assertFalse(cycle.allow_expunge('old',[],['old'],True))
        self.assertTrue(cycle.allow_expunge('old',[{'id':'old','state':'Destroyed'}],['old'],True))
    def test_runtime_password_cannot_inject_sql(self):
        with self.assertRaises(ValueError):cycle.grant_sql("x'; DROP DATABASE virtualbank;--")
        sql=cycle.grant_sql('a'*40);self.assertIn('REVOKE ALL ON FUNCTION virtualbank.synchronous_replica_ready() FROM PUBLIC',sql)
        self.assertNotIn('GRANT pg_monitor',sql)
    def test_abort_never_restarts_after_destroy_attempt(self):
        c=object.__new__(cycle.Cycle);c.phase={'destroy_attempted':True};c.remote=Mock()
        with self.assertRaises(ValueError):c.abort()
        c.remote.assert_not_called()
    def test_new_ids_cannot_reuse_old_resource_proof(self):
        ids={n:'new-'+n for n in recovery.ROLES};recovery.validate_new_ids(ids,['old'])
        with self.assertRaises(ValueError):recovery.validate_new_ids(ids,['new-app1'])
        with self.assertRaises(ValueError):recovery.validate_new_ids({'app1':'one'},['old'])
    def test_keyscan_rejects_foreign_host_and_other_algorithms(self):
        for raw in (b'192.0.2.4 ssh-ed25519 YWJj',b'192.0.2.3 ssh-rsa YWJj',b'192.0.2.3 ssh-ed25519 invalid-key!'):
            with self.assertRaises(ValueError):recovery.keylines(raw,'192.0.2.3')
        self.assertEqual(recovery.keylines(b'192.0.2.3 ssh-ed25519 YWJj\n','192.0.2.3'),'192.0.2.3 ssh-ed25519 YWJj')
    def test_restore_mismatch_blocks_before_delete(self):
        c=object.__new__(cycle.Cycle)
        values={'users':20,'accounts':40,'transfers':4,'ledger_entries':8,'total_balance':'100','total_opening':'100',**{k:0 for k in ('negative_accounts','unbalanced_transfers','bad_ledger_direction','balance_mismatch','missing_request','bad_request')}}
        snap={k:values[k] for k in ('users','accounts','transfers','ledger_entries','total_balance','total_opening')}
        restored={'invariants':values,'transfer_ids':['id'],'fingerprints':{'a':'hash'}};reference={'transfer_ids':['id'],'fingerprints':{'a':'hash'}}
        c.validate_restored(restored,{'snapshot':snap},reference)
        reference['transfer_ids']=[]
        with self.assertRaisesRegex(ValueError,'MISMATCH'):c.validate_restored(restored,{'snapshot':snap},reference)
    def test_snapshot_count_corruption_rejected(self):
        c=object.__new__(cycle.Cycle)
        with self.assertRaises(ValueError):c.validate_restored({'invariants':{'negative_accounts':1,'total_balance':'100','total_opening':'100'}},{}, {})
if __name__=='__main__':unittest.main()
