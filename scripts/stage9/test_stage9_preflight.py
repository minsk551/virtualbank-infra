"""Safety gates: preserve populated, ambiguous and system disks."""
import ast
import unittest
from unittest.mock import patch
import importlib.util
from pathlib import Path
s=importlib.util.spec_from_file_location('preflight',Path(__file__).with_name('Inspect-Stage9.py'))
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)

def disk(fs=None,mounts=None,children=None):
    return {'type':'disk','size_bytes':20*1024**3,'fstype':fs,'mountpoints':mounts or [],'children':children or []}

class Safety(unittest.TestCase):
    def test_root_and_boot_are_excluded(self):
        root=disk(children=[disk('ext4',['/'])])
        self.assertEqual(m.classify_disks([root]),'MANUAL_REVIEW_DISK_COUNT')
    def test_blank_is_not_format_authorization(self):
        self.assertEqual(m.classify_disks([disk()]),'BLANK_APPEARANCE_REQUIRES_VOLUME_UUID_AND_SIGNATURE_CHECK')
    def test_populated_is_preserved(self):
        self.assertEqual(m.classify_disks([disk('ext4')]),'EXISTING_DATA_PRESERVE')
    def test_partition_table_is_preserved(self):
        self.assertEqual(m.classify_disks([disk(children=[disk()])]),'EXISTING_DATA_PRESERVE')
    def test_two_candidates_are_ambiguous(self):
        self.assertEqual(m.classify_disks([disk(),disk()]),'MANUAL_REVIEW_DISK_COUNT')
    def test_mount_is_preserved(self):
        self.assertEqual(m.classify_disks([disk(mounts=['/srv/virtualbank/data'])]),'EXISTING_DATA_PRESERVE')
    def test_guest_script_compiles(self):
        ast.parse(m.GUEST)
    def test_transport_error_never_exports_stderr(self):
        import subprocess
        with patch.object(m.subprocess,'run',return_value=subprocess.CompletedProcess([],255,b'',b'Permission denied SECRET_TEST_VALUE')):
            result=m.inspect_node('db1',{'nodes':{'db1':{'ip':'192.0.2.11'}}},[])
        self.assertEqual(result['reason'],'TRANSPORT_PERMISSION_DENIED')
        self.assertNotIn('SECRET_TEST_VALUE',str(result))
    def test_missing_auth_does_not_prompt_for_secrets(self):
        with patch.dict(m.os.environ,{},clear=True):
            self.assertEqual(m.quota()['status'],'NOT_QUERIED')

if __name__=='__main__':unittest.main()
