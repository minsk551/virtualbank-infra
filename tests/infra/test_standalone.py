import importlib.util,json,pathlib,tempfile,unittest,yaml
R=pathlib.Path(__file__).resolve().parents[2]
s=importlib.util.spec_from_file_location('standalone_prep',R/'scripts/Prepare-SolidPilot.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class StandaloneTests(unittest.TestCase):
 def test_provenance_and_security(self):
  with tempfile.TemporaryDirectory() as t:
   p=pathlib.Path(t)
   r=m.prepare(R,p,R/'terraform/tests/fixtures/pilot/synthetic.pub',['198.51.100.10/32'],'SYNTHETIC_OFFLINE_ONLY',standalone=True)
   c=yaml.safe_load((p/'merged-userdata.txt').read_text())
   self.assertFalse(r['original_preserved']);self.assertIsNone(r['original_sha256']);self.assertTrue(r['linked_userdata_overridden']);self.assertFalse(r['runtime_verified'])
   self.assertFalse(c['ssh_pwauth']);self.assertTrue(c['disable_root']);self.assertTrue(r['limitations'])
   self.assertIn('nftables',c['packages']);self.assertIn(['/usr/local/sbin/vb-bootstrap-finalize'],c['runcmd'])
 def test_no_original_file_needed_or_claimed(self):
  with tempfile.TemporaryDirectory() as t:
   p=pathlib.Path(t);r=m.prepare(R,p,R/'terraform/tests/fixtures/pilot/synthetic.pub',[],'SYNTHETIC_OFFLINE_ONLY',standalone=True)
   self.assertFalse((p/'original-userdata.txt').exists());self.assertEqual(r['bootstrap_strategy'],'standalone')
   c=yaml.safe_load((p/'merged-userdata.txt').read_text());fw=next(x['content'] for x in c['write_files'] if x['path']=='/etc/virtualbank/firewall.nft')
   self.assertIn('policy drop;',fw);self.assertNotIn('tcp dport 22 accept',fw)
