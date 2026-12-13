import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import yaml

ROOT=Path(__file__).resolve().parents[2]
s=importlib.util.spec_from_file_location('t05_render',ROOT/'scripts/solid/render.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m)

class T05Render(unittest.TestCase):
    def inputs(self):
        inventory=json.loads((ROOT/'config/solid/inventory.example.json').read_text())
        inventory.update({'deployment_phase':'T05','require_sync':False})
        inventory['images']={key:'sha256:'+'a'*64 for key in ('app','postgres','haproxy')}
        secrets={'database_url':'postgresql://vb_runtime:REPLACE_SYNTHETIC_ONLY@db1.virtualbank.lab/virtualbank?sslmode=verify-full&sslrootcert=/run/vb/ca.crt',
            'signing_key_file':'/run/vb/signing-key','operations_token_file':'/run/vb/operations-token','key_id':'fixture'}
        return inventory,secrets
    def test_explicit_phase_durable_profile_and_content_addressed_images(self):
        inventory,secrets=self.inputs()
        with tempfile.TemporaryDirectory() as t:
            m.render(inventory,secrets,t)
            c=json.loads((Path(t)/'app1/config/app.json').read_text())
            self.assertEqual(c['profile'],'solid');self.assertEqual(c['deployment_phase'],'T05');self.assertFalse(c['require_sync'])
            self.assertIn('synchronous_commit = on',(Path(t)/'db1/config/postgresql.conf').read_text())
            hba=(Path(t)/'db1/config/pg_hba.conf').read_text()
            runtime_sources=[line.split()[3] for line in hba.splitlines() if line.startswith('hostssl ') and line.split()[2]=='vb_runtime']
            self.assertEqual(set(runtime_sources),{inventory['nodes']['app1']['ip']+'/32',inventory['nodes']['app2']['ip']+'/32'})
            self.assertNotIn(inventory['nodes']['db1']['ip']+'/32',runtime_sources)
            self.assertIn('X-VirtualBank-Node',(Path(t)/'edge1/config/haproxy.cfg').read_text())
            self.assertFalse((Path(t)/'db2/compose.yaml').exists())
            service=yaml.safe_load((Path(t)/'app1/compose.yaml').read_text())['services']['app']
            self.assertTrue(service['image'].startswith('sha256:'));self.assertEqual(service['network_mode'],'host')
    def test_later_phase_without_sync_or_mutable_image_rejected(self):
        inventory,secrets=self.inputs()
        with tempfile.TemporaryDirectory() as t:
            inventory['deployment_phase']='T06'
            with self.assertRaises(AssertionError):m.render(inventory,secrets,t)
            inventory['deployment_phase']='T05';inventory['images']['app']='fixture:latest'
            with self.assertRaises(AssertionError):m.render(inventory,secrets,t)

if __name__=='__main__':unittest.main()
