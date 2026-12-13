import importlib.util
from pathlib import Path
import unittest
HERE=Path(__file__).resolve().parent
def module(file,name):
    spec=importlib.util.spec_from_file_location(name,HERE/file);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
controller=module('run-stage13.py','t10');guest=module('guest13.py','guest13');planner=module('prepare-recreation.py','planner')
rebuild=module('prepare-rebuild.py','rebuild')
reclaim=module('check-reclaim.py','reclaim')
class SafetyTests(unittest.TestCase):
    def test_missing_capability_is_unknown(self):
        self.assertIsNone(reclaim.capability({'capability':{}})['user_expunge_recover_allowed'])
        self.assertIsNone(reclaim.capability({'capability':{'allowuserexpungerecovervm':'true'}})['user_expunge_recover_allowed'])
    def test_capability_boolean_is_not_execution_proof(self):
        result=reclaim.capability({'capability':[{'allowuserexpungerecovervm':True}]})
        self.assertTrue(result['user_expunge_recover_allowed']);self.assertFalse(result['permission_is_execution_test'])
    def test_rebuild_api_cannot_mutate(self):
        with self.assertRaisesRegex(ValueError,'ALLOWLIST'):rebuild.api('destroyVirtualMachine',id='dummy')
    def test_unlimited_or_conflicting_quota_rejected(self):
        with self.assertRaises(ValueError):rebuild.quota({'accounttype':0,'vmlimit':'Unlimited'})
        with self.assertRaisesRegex(ValueError,'CONFLICT'):rebuild.quota({'accounttype':0,'vmlimit':12,'vmtotal':10,'vmavailable':9})
    def test_creation_rehearsal_must_be_complete_and_create_only(self):
        with self.assertRaisesRegex(ValueError,'INCOMPLETE'):rebuild.create_audit({'resource_changes':[]})
        with self.assertRaisesRegex(ValueError,'CREATE_ONLY'):rebuild.create_audit({'resource_changes':[{'type':'cloudstack_instance','change':{'actions':['delete']}}]})
    def test_valid_full_creation_rehearsal(self):
        changes=[{'type':'cloudstack_instance','index':n,'address':'vm.'+n,'change':{'actions':['create'],'after':{'expunge':False}}} for n in rebuild.NODES]
        changes += [{'type':'cloudstack_disk','index':n,'change':{'actions':['create'],'after':{'size':20}}} for n in ('db1','db2','ops1')]
        changes += [{'type':'terraform_data','name':n,'change':{'actions':['create']}} for n in ('capacity_gate','bootstrap_gate','security_contract')]
        self.assertEqual(rebuild.create_audit({'resource_changes':changes})['vm_count'],6)
    def test_temporary_init_server_never_ready(self):
        self.assertFalse(guest.final_ready('docker-entrypoi',0));self.assertFalse(guest.final_ready('bash',0))
        self.assertFalse(guest.final_ready('postgres',1));self.assertTrue(guest.final_ready('postgres\n',0))
    def test_error_classification_does_not_reveal_raw_sql_or_secrets(self):
        self.assertEqual(controller.classify_error(b'pg_restore: server closed the connection unexpectedly\nsecret',1),'RESTORE_CONNECTION_CLOSED')
        self.assertEqual(controller.classify_error(b'vbadmin@ip: Permission denied (publickey).',255),'SSH_AUTHENTICATION_DENIED')
        self.assertEqual(controller.classify_error(b'COPY contains fixture password',1),'SSH_OR_GUEST_COMMAND_FAILED')
    def test_missing_and_unexpected_ids_are_independent(self):
        result=controller.metrics({'transfer_ids':['a','b'],'fingerprints':{}},{'transfer_ids':['b','c'],'fingerprints':{}},{'snapshot':{'snapshot_at_utc':'2026-12-12T15:00:00+00:00'}},'2026-12-12T15:15:00+00:00')
        self.assertEqual(result['missing_reference_transfers'],1);self.assertEqual(result['unexpected_restored_transfers'],1)
        self.assertEqual(result['backup_snapshot_age_at_cutoff_seconds'],900);self.assertIsNone(result['service_rto_seconds']);self.assertIsNone(result['rpo_time_of_missing_commits_seconds'])
    def test_duplicate_reference_rejected(self):
        with self.assertRaisesRegex(ValueError,'DUPLICATE'):controller.metrics({'transfer_ids':['a','a']},{'transfer_ids':[]},{},'')
    def test_clock_reversal_rejected(self):
        with self.assertRaisesRegex(ValueError,'CLOCK'):controller.metrics({'transfer_ids':[]},{'transfer_ids':[]},{'snapshot':{'snapshot_at_utc':'2026-12-12T15:00:00+00:00'}},'2026-12-12T14:00:00+00:00')
    def test_target_does_not_accept_production_or_path_injection(self):
        for token in ['db1','../db1','t10-20261212t155219916688z;rm','t10-20261212t1552z']:
            with self.assertRaises(ValueError):guest.target(token)
        self.assertEqual(guest.target('t10-20261212t155219916688z')[0],'vb-t10-20261212t155219916688z')
    def test_foreign_state_not_accepted(self):
        with self.assertRaises(ValueError):planner.validate_state({'resources':[{'type':'cloudstack_network','instances':[]}]})
    def test_partial_state_not_full_recreation(self):
        with self.assertRaisesRegex(ValueError,'EXPECTED_FULL'):planner.validate_state({'resources':[]})
    def test_changed_provider_identity_rejected(self):
        ids={('cloudstack_instance','node','app1'):'owned'}
        plan={'resource_changes':[{'type':'cloudstack_instance','name':'node','index':'app1','address':'node.app1','change':{'actions':['delete'],'before':{'id':'foreign'}}}]}
        with self.assertRaisesRegex(ValueError,'IDENTITY'):planner.validate_plan(plan,ids)
    def test_replacement_and_missing_target_rejected(self):
        for changes in [[],[{'type':'cloudstack_instance','change':{'actions':['delete','create']}}]]:
            with self.assertRaises(ValueError):planner.validate_plan({'resource_changes':changes},{('cloudstack_instance','node','app1'):'owned'})
    def test_valid_delete_plan(self):
        ids={('cloudstack_disk','data','ops1'):'owned'}
        rows=planner.validate_plan({'resource_changes':[{'type':'cloudstack_disk','name':'data','index':'ops1','address':'disk.ops1','change':{'actions':['delete'],'before':{'id':'owned'}}}]},ids)
        self.assertTrue(rows[0]['data_loss'])
if __name__=='__main__':unittest.main()
