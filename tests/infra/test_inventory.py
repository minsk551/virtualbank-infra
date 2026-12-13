import contextlib,importlib.util,io,json,os,pathlib,tempfile,unittest,urllib.parse
from unittest.mock import patch
R=pathlib.Path(__file__).resolve().parents[2]
s=importlib.util.spec_from_file_location('inventory67',R/'scripts/Get-SolidInventory.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class InventoryTests(unittest.TestCase):
 def test_allowlist_excludes_credentials_userdata_nics(self):
  row={'id':'fixture-id','name':'fixture','memory':4096,'apikey':'never-share','secretkey':'never-share','userdata':'never-share','nic':[{'ipaddress':'never-share'}]}
  result=m.review_rows('listVirtualMachines',[row])[0]
  self.assertEqual(set(result),{'id','name','memory'})
 def test_queries_only_allowlist_and_exports_no_key(self):
  key='synthetic-api-'+str(os.getpid());secret='synthetic-secret-'+str(os.getpid());seen=[]
  class Response:
   def __init__(self,data):self.data=data
   def __enter__(self):return io.BytesIO(json.dumps(self.data).encode())
   def __exit__(self,*args):pass
  def urlopen(request,timeout):
   self.assertEqual(request.method,'POST');q=urllib.parse.parse_qs(request.data.decode());command=q['command'][0];seen.append(command)
   return Response({command.lower()+'response':{'count':1,'items':[{'id':'fixture','name':'fixture','apikey':key,'secretkey':secret,'userdata':secret,'resourcetype':'8','max':24,'count':0}]}})
  with tempfile.TemporaryDirectory() as t:
   root=pathlib.Path(t);(root/'AGENTS.md').write_text('fixture');out=io.StringIO()
   with patch.dict(os.environ,{'CLOUDSTACK_API_URL':'https://fixture.invalid/client/api','CLOUDSTACK_API_KEY':key,'CLOUDSTACK_SECRET_KEY':secret}),patch('sys.argv',['Get-SolidInventory.py','--project-root',t]),patch.object(m.urllib.request,'urlopen',urlopen),contextlib.redirect_stdout(out):
    self.assertEqual(m.main(),0)
   self.assertEqual(seen,m.COMMANDS)
   p=next(root.rglob('Solid-Inventory-For-Review.json'));text=p.read_text()
   self.assertNotIn(key,text);self.assertNotIn(secret,text);self.assertNotIn('userdata',text);self.assertNotIn('signature',text);self.assertNotIn(key,out.getvalue());self.assertNotIn(secret,out.getvalue())
