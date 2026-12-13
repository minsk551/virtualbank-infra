import copy,importlib.util,json,pathlib,tempfile,unittest
R=pathlib.Path(__file__).resolve().parents[2]
def module(name,path):
 s=importlib.util.spec_from_file_location(name,R/path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
renderer=module('render_solid','scripts/solid/render.py')
policies=module('plan_policies','security/check_plan.py')
scanner=module('secret_scanner','security/scan_secrets.py')
class PolicyTests(unittest.TestCase):
 def plan(self):
  def r(name,port,cidrs,groups):return {'type':'cloudstack_security_group_rule','name':name,'change':{'actions':['create'],'after':{'rule':[{'traffic_type':'ingress','protocol':'tcp','ports':[port],'cidr_list':cidrs,'user_security_group_list':groups}]}}}
  return {'resource_changes':[r('ssh','22',['198.51.100.10/32'],[]),r('db','5432',[],['virtualbank-app'])]}
 def test_normal_plan(self):self.assertTrue(all(policies.check(self.plan()).values()))
 def test_public_ssh_rejected(self):
  p=self.plan();p['resource_changes'][0]['change']['after']['rule'][0]['cidr_list']=['0.0.0.0/0'];self.assertFalse(policies.check(p)['P1_ssh_narrow_sources'])
 def test_public_db_rejected(self):
  p=self.plan();p['resource_changes'][1]['change']['after']['rule'][0]['cidr_list']=['0.0.0.0/0'];self.assertFalse(policies.check(p)['P2_db_role_sources'])
 def test_unknown_or_empty_rejected(self):
  self.assertFalse(any(policies.check({}).values()))
  p=self.plan();p['resource_changes'][0]['change']['after']['rule']=None;self.assertFalse(all(policies.check(p).values()))
 def test_unknown_source_rejected(self):
  p=self.plan();p['resource_changes'][1]['change']['after_unknown']={'rule':[{'cidr_list':True}]};self.assertFalse(all(policies.check(p).values()))
 def test_replacement_visible(self):
  p=self.plan();p['resource_changes'][0]['change']['actions']=['delete','create'];self.assertTrue(policies.summary(p)['contains_destroy_or_replace'])
class RenderTests(unittest.TestCase):
 def fixture(self):
  i=json.loads((R/'config/solid/inventory.example.json').read_text());s=json.loads((R/'config/solid/app-secrets.example.json').read_text())
  for k in i['images']:i['images'][k]='fixture/'+k+'@sha256:'+'0'*64
  return i,s
 def test_six_roles_and_tls(self):
  import yaml
  i,s=self.fixture()
  with tempfile.TemporaryDirectory() as t:
   p=pathlib.Path(t);result=renderer.render(i,s,p);self.assertEqual(result['nodes'],6)
   self.assertFalse((p/'db2/compose.yaml').exists())
   for n in ['edge1','app1','app2','db1','ops1']:
    c=yaml.safe_load((p/n/'compose.yaml').read_text())
    for service in c['services'].values():
     self.assertEqual(service['network_mode'],'host');self.assertNotIn('ports',service);self.assertIn('@sha256:',service['image'])
   edge=(p/'edge1/config/haproxy.cfg').read_text();self.assertIn('verify required',edge);self.assertIn('verifyhost app1.virtualbank.lab',edge)
   db=(p/'db1/config/pg_hba.conf').read_text();self.assertIn('hostssl virtualbank vb_runtime 192.0.2.',db);self.assertIn('hostnossl all all 0.0.0.0/0 reject',db)
   tools=yaml.safe_load((p/'db1/compose.yaml').read_text())['services']['owner-tools'];self.assertEqual(tools['profiles'],['owner-tools'])
   self.assertIn('vb_owner postgres vb_owner',(p/'db1/config/pg_ident.conf').read_text())
   app=json.loads((p/'app1/config/app.json').read_text());self.assertTrue(app['require_sync']);self.assertEqual(app['profile'],'solid')
   self.assertIn('https://ops1.',app['cache_url']);self.assertIn('policy drop',(p/'app1/config/firewall.nft').read_text())
 def test_image_without_digest_rejected(self):
  i,s=self.fixture();i['images']['app']='fixture:latest'
  with tempfile.TemporaryDirectory() as t:self.assertRaises(AssertionError,renderer.render,i,s,t)
 def test_insecure_db_rejected(self):
  i,s=self.fixture();s['database_url']=s['database_url'].replace('verify-full','disable')
  with tempfile.TemporaryDirectory() as t:self.assertRaises(AssertionError,renderer.render,i,s,t)
 def test_sync_disabled_rejected(self):
  i,s=self.fixture();i['require_sync']=False
  with tempfile.TemporaryDirectory() as t:self.assertRaises(AssertionError,renderer.render,i,s,t)
 def test_wide_ssh_rejected(self):
  i,s=self.fixture();i['admin_cidrs']=['0.0.0.0/0']
  with tempfile.TemporaryDirectory() as t:self.assertRaises(AssertionError,renderer.render,i,s,t)
 def test_cache_disabled(self):
  i,s=self.fixture();i['cache_enabled']=False
  with tempfile.TemporaryDirectory() as t:
   p=pathlib.Path(t);renderer.render(i,s,p);self.assertNotIn('cache_url',json.loads((p/'app1/config/app.json').read_text()))
class ScannerTests(unittest.TestCase):
 def test_planted_token_and_key_detected_without_echo(self):
  with tempfile.TemporaryDirectory() as t:
   p=pathlib.Path(t);p.joinpath('fixture.txt').write_text('AK'+'IA'+'A'*16+'\n-----BEGIN '+'PRIVATE KEY-----')
   rows=scanner.findings(p);self.assertEqual({r['rule'] for r in rows},{'aws-key','private-key'});self.assertTrue(all(set(r)=={'path','line','rule'} for r in rows))
 def test_documentation_placeholder(self):
  with tempfile.TemporaryDirectory() as t:
   p=pathlib.Path(t);p.joinpath('fixture.txt').write_text('postgresql://vb_app:REPLACE@db1:5432/virtualbank');self.assertEqual(scanner.findings(p),[])
if __name__=='__main__':unittest.main()
