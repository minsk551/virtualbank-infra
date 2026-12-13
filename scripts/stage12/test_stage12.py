import importlib.util
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

HERE=Path(__file__).parent
s=importlib.util.spec_from_file_location('s2',HERE/'run-stage12.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class SafetyTests(unittest.TestCase):
    def test_matrix_three_five_minute_peak_trials(self):
        peak=[x for x in m.matrix() if x[1]==200]
        self.assertEqual(len(peak),3);self.assertTrue(all(x[2]==300 for x in peak));self.assertEqual(m.matrix()[0][1],20)
    def test_missing_ack_or_replication_cannot_pass(self):
        v={'node':'db1','status':'PASS','invariants':dict.fromkeys(('negative_accounts','unbalanced_transfers','bad_ledger_direction','balance_mismatch','missing_request','bad_request'),0),'database':{'sync':True,'synchronous_commit':'on'},'missing_acknowledged':0}
        v['invariants'].update(users=20,accounts=40,total_balance='40000000000',total_opening='40000000000')
        self.assertTrue(m.invariant_ok(v));v['missing_acknowledged']=1;self.assertFalse(m.invariant_ok(v));v['missing_acknowledged']=0;v['database']['sync']=False;self.assertFalse(m.invariant_ok(v))
    def test_after_requires_recorded_change_before_remote(self):
        with patch.object(sys,'argv',['run-stage12.py','--label','after','--execute']),patch.object(m,'Remote') as remote:
            with self.assertRaises(SystemExit):m.main()
            remote.assert_not_called()
    def test_lost_monitoring_oom_disk_replication_stop(self):
        v={'node':'app1','status':'PASS','disks':{'/':{'used_fraction':.4}},'containers':[{'oom_killed':False}]}
        self.assertTrue(m.safe(v));v['containers'][0]['oom_killed']=True;self.assertFalse(m.safe(v));v['containers']=[];v['disks']['/']['used_fraction']=.9;self.assertFalse(m.safe(v));v['status']='BLOCKED';self.assertFalse(m.safe(v))
if __name__=='__main__':unittest.main()
