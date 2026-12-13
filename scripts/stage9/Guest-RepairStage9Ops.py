"""Narrow repair: helper function, pinned app image swap, collector refresh. No disk setup."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

def main():
    p=argparse.ArgumentParser();p.add_argument('--incoming',type=Path,required=True);p.add_argument('--node',choices=['db1','app1','app2','ops1'],required=True);a=p.parse_args()
    try:
        incoming=a.incoming.resolve(strict=True)
        if incoming!=Path('/var/tmp/vb-t06-repair-v1') or Path('/etc/virtualbank-node').read_text().strip()!=a.node:raise ValueError('NODE_IDENTITY')
        s=importlib.util.spec_from_file_location('guesttools',incoming/'replication-guest.py');g=importlib.util.module_from_spec(s);s.loader.exec_module(g)
        g.HOME=Path('/opt/virtualbank/t06/repair-v1');g.HOME.mkdir(parents=True,exist_ok=True);g.HOME.chmod(0o700)
        g.LOG=g.HOME/'execution-private.log';g.LOG.touch(mode=0o600,exist_ok=True)
        manifest=json.loads((incoming/'manifest.json').read_text())
        if a.node=='db1':
            if hashlib.sha256((incoming/'003_sync_ready.sql').read_bytes()).hexdigest()!=manifest['sql_sha256']:raise ValueError('SQL_HASH')
            marker=g.HOME/'helper-created'
            present=g.sql("SELECT to_regprocedure('virtualbank.synchronous_replica_ready()') IS NOT NULL;")
            if present=='t' and not marker.exists():raise ValueError('EXISTING_FUNCTION_REQUIRES_REVIEW')
            if present=='f':
                g.write(marker,'T06 helper creation intent\n')
                g.sql((incoming/'003_sync_ready.sql').read_text())
            result=json.loads(g.sql("SELECT json_build_object('owner_sync',virtualbank.synchronous_replica_ready(),'runtime_execute',has_function_privilege('vb_runtime','virtualbank.synchronous_replica_ready()','EXECUTE'),'runtime_broad_stats',pg_has_role('vb_runtime','pg_read_all_stats','MEMBER'));"))
            if not result['owner_sync'] or not result['runtime_execute'] or result['runtime_broad_stats']:raise ValueError('HELPER_PRIVILEGE_OR_SYNC_CHECK_FAILED')
        elif a.node in ['app1','app2']:
            image=manifest['new_image'];old=manifest['old_image']
            if not re.fullmatch('sha256:[0-9a-f]{64}',image):raise ValueError('IMAGE_ID')
            archive=incoming/'patched-app.tar.gz'
            if hashlib.sha256(archive.read_bytes()).hexdigest()!=manifest['archive_sha256']:raise ValueError('ARCHIVE_HASH')
            g.call(['docker','load','-i',archive],timeout=240)
            actual=json.loads(g.call(['docker','image','inspect',image]).stdout)[0]
            if actual['Id']!=image or actual['Architecture']!='amd64' or actual['Os']!='linux':raise ValueError('IMAGE_IDENTITY')
            compose=Path('/opt/virtualbank/t05/vb-t05-a832d26f5cb0')/a.node/'compose.yaml';before=compose.read_text()
            if before.count('image: '+old)!=1:raise ValueError('APP_BASELINE_CHANGED')
            backup=g.HOME/(a.node+'-compose-before.yaml')
            if not backup.exists():shutil.copyfile(compose,backup);backup.chmod(0o600)
            g.write(compose,before.replace('image: '+old,'image: '+image,1))
            g.call(['docker','compose','-f',compose,'config','--quiet'])
            g.call(['docker','compose','-f',compose,'up','-d','--no-deps','--pull','never','app'],timeout=120)
            probe="const https=require('https'),fs=require('fs');https.get('https://127.0.0.1:8443/health/write-ready',{ca:fs.readFileSync('/run/vb/ca.crt'),servername:'"+a.node+".virtualbank.lab'},r=>{let s='';r.on('data',x=>s+=x);r.on('end',()=>{let p;try{p=JSON.parse(s).profile}catch{}process.exit(r.statusCode===200&&p==='synchronous-required'?0:2)})}).on('error',()=>process.exit(3));"
            end=time.monotonic()+60
            while True:
                ready=g.call(['docker','compose','-f',compose,'exec','-T','app','node','-e',probe],check=False).returncode==0
                if ready:break
                if time.monotonic()>end:raise ValueError('WRITE_READINESS_STILL_FAILED')
                time.sleep(2)
            result={'write_ready':True,'require_sync_unchanged':True,'image_id':image}
        else:
            destination=Path('/opt/virtualbank/t06/ops-v1/Stage9Ops.py')
            if hashlib.sha256((incoming/'Stage9Ops.py').read_bytes()).hexdigest()!=manifest['collector_sha256']:raise ValueError('COLLECTOR_HASH')
            backup=g.HOME/'collector-before.py'
            if not backup.exists():shutil.copyfile(destination,backup)
            g.write(destination,(incoming/'Stage9Ops.py').read_bytes())
            g.call(['systemctl','start','vb-t06-collect.service'],timeout=120)
            state=json.loads(Path('/srv/virtualbank/data/t06-ops/state.json').read_text())
            if not all(v['ready'] and v['metrics_ok'] for v in state['apps'].values()):raise ValueError('COLLECTION_STILL_FAILED')
            result={'apps':state['apps'],'database':state['database'],'alerts':state['alerts']}
        print(json.dumps({'status':'PASS','node':a.node,'result':result}));return 0
    except Exception as e:
        print(json.dumps({'status':'FAILED','node':a.node,'error_class':type(e).__name__,'reason':str(e) if re.fullmatch('[A-Z_]+',str(e)) else 'CHECK_PROTECTED_GUEST_LOG'}));return 2
if __name__=='__main__':sys.exit(main())
