"""Authenticated snapshot envelope and operational safety contract tests."""
import ast
import io
import importlib.util
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.exceptions import InvalidTag

HERE=Path(__file__).parent
def mod(name,file):
    s=importlib.util.spec_from_file_location(name,HERE/file);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
ops=mod('ops','Stage9Ops.py');control=mod('opscontrol','Prepare-Stage9Ops.py');guest=mod('opsguest','Guest-Stage9Ops.py')

class OpsSafety(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.archive=self.root/'sample.vbk';self.keyfile=self.root/'private.pem'
        self.keyfile.write_bytes(self.key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
        self.public=self.key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo)
        self.data=b'PGDMP-'+(b'no-plaintext-on-backup-disk-'*100000)
        self.meta={'snapshot':'00001-A00-1','snapshot_at_utc':'2026-12-12T12:00:00+00:00','transfers':204,'total_balance':'123456789'}
        self.proof=ops.seal_stream(io.BytesIO(self.data),self.archive,self.public,self.meta)
    def tearDown(self):self.tmp.cleanup()
    def test_stream_round_trip_and_authenticated_counts(self):
        plain,meta,digest=control.open_envelope(self.archive,self.keyfile)
        self.assertEqual(plain,self.data);self.assertEqual(meta['snapshot'],self.meta)
        self.assertEqual(digest,self.proof['plaintext_sha256'])
    def test_plaintext_not_written(self):self.assertNotIn(b'no-plaintext-on-backup-disk-',self.archive.read_bytes())
    def test_ciphertext_tamper_is_rejected(self):
        b=bytearray(self.archive.read_bytes());b[-20]^=1;self.archive.write_bytes(b)
        with self.assertRaises(InvalidTag):control.open_envelope(self.archive,self.keyfile)
    def test_snapshot_metadata_tamper_is_rejected(self):
        b=self.archive.read_bytes().replace(b'123456789',b'923456789');self.archive.write_bytes(b)
        with self.assertRaises(InvalidTag):control.open_envelope(self.archive,self.keyfile)
    def test_truncated_ciphertext_rejected(self):
        self.archive.write_bytes(self.archive.read_bytes()[:-9])
        with self.assertRaises(InvalidTag):control.open_envelope(self.archive,self.keyfile)
    def test_wrong_key_rejected(self):
        wrong=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        self.keyfile.write_bytes(wrong.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
        with self.assertRaises(ValueError):control.open_envelope(self.archive,self.keyfile)
    def test_unbounded_header_rejected(self):
        b=self.archive.read_bytes();self.archive.write_bytes(b[:4]+struct.pack('>I',0xffffffff)+b[8:])
        with self.assertRaisesRegex(ValueError,'BACKUP_HEADER_LENGTH'):control.open_envelope(self.archive,self.keyfile)
    def test_plaintext_memory_limit(self):
        with self.assertRaises(ValueError):control.open_envelope(self.archive,self.keyfile,max_plaintext=1024)
    def test_existing_backup_is_not_overwritten(self):
        with self.assertRaises(FileExistsError):ops.seal_stream(io.BytesIO(self.data),self.archive,self.public,self.meta)
    def test_healthy_state_and_controlled_alert(self):
        state={'apps':{'app1':{'ready':True,'metrics_ok':True},'app2':{'ready':True,'metrics_ok':True}},
          'database':{'sync':True,'lag_bytes':0,'slot_lost':False},'backup_age_seconds':0,
          'ops':{'data_free_fraction':0.9,'memory_used_fraction':0.2}}
        self.assertEqual(ops.conditions(state),[])
        self.assertEqual(ops.conditions(state,True),['CONTROLLED_ALERT_TEST'])
        state['database']['sync']=False;self.assertIn('DB_SYNC_NOT_READY',ops.conditions(state))
        state['backup_age_seconds']=None;self.assertIn('BACKUP_STALE',ops.conditions(state))
    def test_metrics_parser_accepts_counters_and_gauges(self):
        values=ops.metrics('# TYPE vb_process_rss_bytes gauge\nvb_process_rss_bytes 1234\nvb_http_requests_total{route="ops.ready",status="200"} 5\ninvalid junk\n')
        self.assertEqual(values['vb_process_rss_bytes'],1234)
        self.assertEqual(len(values),2)
    def test_pgtools_are_readonly_and_verify_tls(self):
        with patch.object(ops,'load',return_value={'nodes':{'db1':{'ip':'192.0.2.11'}},'postgres_image':'sha256:test'}):cmd=ops.pgcmd('vb_backup','pg_dump','-Fc')
        self.assertIn('--read-only',cmd);self.assertIn('PGSSLMODE=verify-full',cmd)
        self.assertNotIn('password',str(cmd).lower());self.assertNotIn('--privileged',cmd)
    def test_restore_never_accepts_noncanonical_backup_id(self):
        with self.assertRaisesRegex(ValueError,'BACKUP_ID_FORMAT'):guest.restore_prepare({},None,'../../primary')
    def test_all_sources_compile(self):
        for n in ['Stage9Ops.py','Guest-Stage9Ops.py','Prepare-Stage9Ops.py']:ast.parse((HERE/n).read_text('utf-8'))

if __name__=='__main__':unittest.main()
