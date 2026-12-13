import importlib.util
from pathlib import Path
import unittest
s=importlib.util.spec_from_file_location('runner',Path(__file__).with_name('run-stage10.py'))
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class ControllerTests(unittest.TestCase):
    def test_short_profile_reserves_time_and_repeats(self):
        a=m.matrix(10)
        self.assertEqual(len(a),9)
        self.assertLess(sum(seconds+10 for _,_,seconds in a),420)
        self.assertEqual({mode:sum(v[0]==mode for v in a) for mode in ('business','cache-off','cache-on')},{'business':3,'cache-off':3,'cache-on':3})
    def test_ack_loss_or_sync_loss_cannot_pass(self):
        self.assertFalse(m.good_invariants({}))
        v={'invariants':dict.fromkeys(('negative_accounts','unbalanced_transfers','bad_ledger_direction','balance_mismatch','missing_request','bad_request'),0),'missing_acknowledged':0,'database':{'sync':True,'synchronous_commit':'on'}}
        v['invariants'].update(total_balance='40000000000',total_opening='40000000000')
        self.assertTrue(m.good_invariants(v));v['missing_acknowledged']=1
        self.assertFalse(m.good_invariants(v));v['missing_acknowledged']=0;v['database']['sync']=False
        self.assertFalse(m.good_invariants(v))
if __name__=='__main__':unittest.main()
