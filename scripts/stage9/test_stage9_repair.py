import ast
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import unittest
import urllib.error

HERE=Path(__file__).parent
def mod(name,file):
    s=importlib.util.spec_from_file_location(name,HERE/file);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
ops=mod('ops_repair','Stage9Ops.py');repair=mod('repair','Repair-Stage9Ops.py')

class RepairTests(unittest.TestCase):
    def test_collector_keeps_metrics_when_ready_is_503(self):
        class Response:
            status=200
            def __enter__(self):return self
            def __exit__(self,*args):pass
            def read(self):return b'vb_process_rss_bytes 1000\n'
        class Opener:
            def open(self,request,timeout):
                if isinstance(request,str):raise urllib.error.HTTPError(request,503,'Unavailable',None,None)
                return Response()
        result=ops.app_observation(Opener(),'https://example.test:8443','dummy-test-token')
        self.assertFalse(result['ready']);self.assertEqual(result['ready_http_status'],503)
        self.assertTrue(result['metrics_ok']);self.assertEqual(result['metrics_http_status'],200)
    def test_helper_is_narrow_and_fixed_search_path(self):
        text=(HERE/'003_sync_ready.sql').read_text('utf-8')
        self.assertIn('RETURNS boolean',text);self.assertIn('SECURITY DEFINER',text)
        self.assertIn('SET search_path = pg_catalog',text)
        self.assertIn('REVOKE ALL ON FUNCTION virtualbank.synchronous_replica_ready() FROM PUBLIC',text)
        self.assertIn("application_name = 'db2'",text)
        self.assertNotIn('GRANT pg_read_all_stats',text);self.assertNotIn('GRANT pg_monitor',text)
    def test_sources_and_embedded_probe_compile(self):
        ast.parse((HERE/'Repair-Stage9Ops.py').read_text('utf-8'))
        ast.parse((HERE/'Guest-RepairStage9Ops.py').read_text('utf-8'))
    def test_patched_admit_preserves_fail_closed_guards(self):
        source=Path('D:/College/Uni.3-2/[Infra]_Final_Task/dist/app/src/transfers/service.js').read_text('utf-8')
        self.assertEqual(source.count(repair.OLD_PROBE),1)
        source=source.replace(repair.OLD_PROBE,repair.NEW_PROBE,1)
        source=re.sub(r'^import .*\n','',source,flags=re.M)
        source='class ApiError extends Error {constructor(status,code){super(code);this.status=status}}\n'+source
        script='''
import assert from 'node:assert/strict';
const source=JSON.parse(process.argv[1]);
const {Transfers}=await import('data:text/javascript;base64,'+Buffer.from(source).toString('base64'));
const good={standby:false,readonly:'off',durability:'on',partners:'FIRST 1 (db2)',synced:true};
const call=async row=>new Transfers({},true).admit({query:async p=>{assert(p.text.includes('virtualbank.synchronous_replica_ready() AS synced'));return {rows:[row]}}});
await call(good);
for(const bad of [{synced:false},{standby:true},{readonly:'on'},{durability:'off'},{partners:''}])await assert.rejects(()=>call({...good,...bad}),/DB_NOT_WRITE_READY/);
console.log('admission guards PASS: ready and five refusal cases');
'''
        r=subprocess.run(['node','--input-type=module','-e',script,json.dumps(source)],capture_output=True,text=True,timeout=20)
        self.assertEqual(r.returncode,0,r.stderr)

if __name__=='__main__':unittest.main()
