"""Replication gates: real flat lsblk layout, ownership, identity and encryption."""
import ast
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.exceptions import InvalidTag

HERE=Path(__file__).parent
def module(name,file):
    s=importlib.util.spec_from_file_location(name,HERE/file);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
g=module('guest','Guest-Stage9Replication.py');c=module('controller','Prepare-Stage9Replication.py')
VOLUME='11524afc-c71d-45c9-ae92-b10cc26eb2e6'
serial=VOLUME.replace('-','')[:20]

class ReplicationSafety(unittest.TestCase):
    def test_sources_compile(self):
        for n in ['Guest-Stage9Replication.py','Prepare-Stage9Replication.py']:ast.parse((HERE/n).read_text())
    def test_serial_hash_matches_virtio_truncation(self):
        review={'nodes':[{'node':'db2','disks':[{'type':'disk','size_bytes':21474836480,'serial_sha256':hashlib.sha256(serial.encode()).hexdigest(),'fstype':None,'children':[],'mountpoints':[None]}]}]}
        self.assertTrue(c.preflight_disk(review,'db2',VOLUME)['uuid_serial_hash_matches'])
    def test_wrong_volume_serial_is_rejected(self):
        with self.assertRaises(ValueError):c.preflight_disk({'nodes':[{'node':'db2','disks':[]}]},'db2',VOLUME)
    def test_populated_volume_is_rejected(self):
        b={'type':'disk','size_bytes':21474836480,'serial_sha256':hashlib.sha256(serial.encode()).hexdigest(),'fstype':'ext4','children':[],'mountpoints':[None]}
        with self.assertRaises(ValueError):c.preflight_disk({'nodes':[{'node':'db2','disks':[b]}]},'db2',VOLUME)
    def test_wrong_attachment_is_rejected(self):
        state={'resources':[{'type':'cloudstack_disk','instances':[{'index_key':'db2','attributes':{'virtual_machine_id':'other','device_id':1}}]}]}
        with self.assertRaises(ValueError):c.own_disk(state,'db2',{'nodes':{'db2':{'vm_id':'owned'}}})
    def test_flat_lsblk_root_ancestry_blocks_format(self):
        block={'path':'/dev/vda','type':'disk','size':21474836480,'fstype':None,'mountpoints':[None],'serial':serial,'pkname':None}
        def fake(args,**kwargs):
            if args[0]=='lsblk' and '-J' in args:return subprocess.CompletedProcess(args,0,json.dumps({'blockdevices':[block]}).encode(),b'')
            if args[0]=='findmnt':return subprocess.CompletedProcess(args,0,b'/dev/vda1\n',b'')
            if args[0]=='lsblk' and '-s' in args:return subprocess.CompletedProcess(args,0,b'/dev/vda1\n/dev/vda\n',b'')
            raise AssertionError('must refuse before inspecting/writing target')
        with patch.object(g,'call',side_effect=fake):
            with self.assertRaisesRegex(ValueError,'ROOT_DEVICE_REFUSED'):g.disk_check({'volume_id':VOLUME})
    def test_partitioned_target_is_rejected_even_when_json_flat(self):
        blocks=[{'path':'/dev/vdb','type':'disk','size':21474836480,'fstype':None,'mountpoints':[None],'serial':serial,'pkname':None},
                {'path':'/dev/vdb1','type':'part','size':1234,'pkname':'/dev/vdb','serial':None}]
        def fake(args,**kwargs):
            if args[0]=='lsblk' and '-J' in args:return subprocess.CompletedProcess(args,0,json.dumps({'blockdevices':blocks}).encode(),b'')
            if args[0]=='findmnt':return subprocess.CompletedProcess(args,0,b'/dev/vda1\n',b'')
            if args[0]=='lsblk':return subprocess.CompletedProcess(args,0,b'/dev/vda1\n/dev/vda\n',b'')
            raise AssertionError('must refuse before write')
        with patch.object(g,'call',side_effect=fake):
            with self.assertRaisesRegex(ValueError,'PARTITIONED_TARGET_REFUSED'):g.disk_check({'volume_id':VOLUME})
    def test_backup_authenticated_encryption_detects_corruption(self):
        key=AESGCM.generate_key(bit_length=256);nonce=bytes(range(12));aad=b'VirtualBank-T06-safety-pgdump-v1'
        encrypted=AESGCM(key).encrypt(nonce,b'PGDMP-test',aad)
        self.assertEqual(AESGCM(key).decrypt(nonce,encrypted,aad),b'PGDMP-test')
        with self.assertRaises(InvalidTag):AESGCM(key).decrypt(nonce,encrypted[:-1]+bytes([encrypted[-1]^1]),aad)
    def test_missing_review_digest_prevents_any_remote_work(self):
        with patch.object(c,'load',return_value={}),patch.object(c,'sha',return_value='a'*64),patch.object(c,'old_module') as remote:
            with self.assertRaisesRegex(ValueError,'REVIEW_SHA256_REQUIRED'):c.apply(Path('.'),Path('.'),'b'*64)
            remote.assert_not_called()

if __name__=='__main__':unittest.main()
