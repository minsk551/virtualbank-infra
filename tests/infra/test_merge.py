import hashlib,importlib.util,json,pathlib,tempfile,unittest
R=pathlib.Path(__file__).resolve().parents[2]
s=importlib.util.spec_from_file_location('merge67',R/'scripts/Merge-Stage67.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
def sha(b):return hashlib.sha256(b).hexdigest()
class MergeTests(unittest.TestCase):
 def test_preview_apply_repeat_backup_conflict(self):
  with tempfile.TemporaryDirectory() as t:
   p=pathlib.Path(t);source=p/'source';target=p/'target';source.mkdir();target.mkdir()
   (source/'new.txt').write_bytes(b'new');(source/'old.txt').write_bytes(b'after');(target/'old.txt').write_bytes(b'before')
   (source/'stage67-manifest.json').write_text(json.dumps({'files':[
    {'path':'new.txt','sha256':sha(b'new'),'d_baseline_sha256':None},
    {'path':'old.txt','sha256':sha(b'after'),'d_baseline_sha256':sha(b'before')}]}))
   self.assertEqual(m.merge(source,target)['files_to_change'],2);self.assertFalse((target/'new.txt').exists());self.assertFalse((target/'local-private').exists())
   result=m.merge(source,target,True);self.assertEqual((target/'old.txt').read_bytes(),b'after')
   self.assertEqual((pathlib.Path(result['backup_directory'])/'old.txt').read_bytes(),b'before')
   self.assertEqual(m.merge(source,target,True)['status'],'NO_CHANGES')
   (target/'old.txt').write_bytes(b'user-new-edit')
   with self.assertRaises(ValueError):m.merge(source,target,True)
   self.assertEqual((target/'old.txt').read_bytes(),b'user-new-edit')
 def test_traversal_refused(self):
  with tempfile.TemporaryDirectory() as t:self.assertRaises(ValueError,m.safe,pathlib.Path(t),'../escape')
