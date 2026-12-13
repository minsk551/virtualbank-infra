import importlib.util,pathlib,tempfile,unittest
from unittest.mock import patch
R=pathlib.Path(__file__).resolve().parents[2]
s=importlib.util.spec_from_file_location('linux_validator',R/'scripts/Validate-Linux-Stage67.py')
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
class ValidatorNewlineTests(unittest.TestCase):
 def test_windows_default_does_not_add_crlf_to_generated_scripts(self):
  original=pathlib.Path.write_text
  def windows_write(path,data,encoding=None,errors=None,newline=None):
   return original(path,data,encoding=encoding,errors=errors,newline='\r\n' if newline is None else newline)
  with tempfile.TemporaryDirectory() as t:
   out=pathlib.Path(t)
   with patch.object(pathlib.Path,'write_text',windows_write):m.generate(R,out)
   scripts=list((out/'checks').glob('*.sh'))+list((out/'checks').glob('*.py'))+[out/'run.sh']
   self.assertTrue(scripts)
   for p in scripts:
    with self.subTest(file=p.name):self.assertNotIn(b'\r\n',p.read_bytes())
