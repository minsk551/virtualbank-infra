import importlib.util
from pathlib import Path
import subprocess
import sys
import tempfile
import hashlib
import unittest
from unittest.mock import patch
from analyze import recovery,p95

HERE=Path(__file__).parent
spec=importlib.util.spec_from_file_location('controller',HERE/'run-stage11.py');c=importlib.util.module_from_spec(spec);spec.loader.exec_module(c)
spec=importlib.util.spec_from_file_location('guest',HERE/'guest-control.py');g=importlib.util.module_from_spec(spec);spec.loader.exec_module(g)
spec=importlib.util.spec_from_file_location('guestread',HERE/'guest-read.py');gr=importlib.util.module_from_spec(spec);spec.loader.exec_module(gr)
def probe(t,ok=True,app='app2'):
    import datetime as dt
    s=dt.datetime.fromtimestamp(t,dt.timezone.utc).isoformat()
    return {'sent_at_utc':s,'at_utc':s,'ok':ok,'app':app}
class SafetyTests(unittest.TestCase):
    def test_real_backup_receipt_schema_and_subdirectory(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)/'backups';folder.mkdir();(folder/'sample.vbk').write_bytes(b'ciphertext-fixture')
            receipt={'filename':'sample.vbk','encrypted_bytes':18,'encrypted_sha256':hashlib.sha256(b'ciphertext-fixture').hexdigest()}
            self.assertTrue(gr.verify_backup_file(receipt,d))
    def test_corrupt_backup_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)/'backups';folder.mkdir();(folder/'sample.vbk').write_bytes(b'corrupt')
            receipt={'filename':'sample.vbk','encrypted_bytes':7,'encrypted_sha256':'0'*64}
            self.assertFalse(gr.verify_backup_file(receipt,d))
    def test_backup_path_escape_rejected(self):
        with self.assertRaises(ValueError):gr.verify_backup_file({'filename':'../outside.vbk'},HERE)
    def test_probe_failure_resets_streak(self):
        v=[probe(i) for i in range(20)];v[8]['ok']=False
        self.assertEqual(recovery(v,0)['ten_consecutive_complete_seconds'],18)
    def test_missing_probe_does_not_count_as_continuous(self):
        self.assertIsNone(recovery([probe(i*2) for i in range(20)],0)['ten_consecutive_complete_seconds'])
    def test_surviving_node_required(self):
        self.assertIsNone(recovery([probe(i,app='app1') for i in range(20)],0,'app2')['ten_consecutive_complete_seconds'])
    def test_pre_fault_samples_excluded(self):
        self.assertEqual(recovery([probe(i) for i in range(30)],15)['ten_consecutive_complete_seconds'],9)
    def test_failure_latency_and_empty_samples(self):
        self.assertIsNone(p95([]));self.assertEqual(p95(list(range(1,101))),95)
    def test_execute_without_approval_cannot_reach_remote(self):
        with patch.object(sys,'argv',['run-stage11.py','--execute']),patch.object(c,'Remote') as remote:
            with self.assertRaises(SystemExit):c.main()
            remote.assert_not_called()
    def test_wrong_role_rejected_before_commands(self):
        with patch.object(g.Path,'read_text',return_value='db1'),patch.object(g,'call') as command:
            with self.assertRaises(ValueError):g.app_identity('db1')
            command.assert_not_called()
    def test_missing_rollback_timer_prevents_stop(self):
        state={'State':{'Running':True},'Image':g.IMAGE}
        with patch.object(g.Path,'read_text',return_value='app1'),patch.object(g,'app_identity',return_value=('a'*64,state,{})),patch.object(g,'call',side_effect=RuntimeError('TIMER_MISSING')) as command:
            with self.assertRaises(RuntimeError):g.main('app1','crash',{'token':'t08-20261212T150000'})
            self.assertEqual(command.call_count,1)
            self.assertEqual(command.call_args.args[0],['systemctl','is-active','vb-t08-20261212T150000-app1.timer'])
    def test_failed_ack_or_replication_cannot_pass(self):
        v={'status':'PASS','invariants':dict.fromkeys(('negative_accounts','unbalanced_transfers','bad_ledger_direction','balance_mismatch','missing_request','bad_request'),0),'database':{'sync':True,'synchronous_commit':'on'},'missing_acknowledged':0}
        v['invariants'].update(total_balance='40000000000',total_opening='40000000000')
        self.assertTrue(c.invariants_ok(v));v['missing_acknowledged']=1;self.assertFalse(c.invariants_ok(v))
        v['missing_acknowledged']=0;v['database']['sync']=False;self.assertFalse(c.invariants_ok(v))
if __name__=='__main__':unittest.main()
