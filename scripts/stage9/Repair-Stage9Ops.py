"""Guarded fix for runtime-hidden replication stats, then resume only unfinished T06 phases."""
import argparse
import datetime as dt
import gzip
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

HERE=Path(__file__).resolve().parent
OLD_PROBE="EXISTS(SELECT 1 FROM pg_stat_replication WHERE state='streaming' AND sync_state IN ('sync','quorum'))"
NEW_PROBE='virtualbank.synchronous_replica_ready()'
FILES=['Repair-Stage9Ops.py','Guest-RepairStage9Ops.py','003_sync_ready.sql','Stage9Ops.py','Prepare-Stage9Ops.py','Guest-Stage9Ops.py','Guest-Stage9Replication.py','Verify-Stage9Services.mjs']

def module(file,name):
    s=importlib.util.spec_from_file_location(name,file);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def load(p):return json.loads(Path(p).read_text('utf-8-sig'))
def save(p,v):Path(p).write_text(json.dumps(v,indent=2),encoding='utf-8')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

RUNTIME_PROBE=r'''
import {readFileSync} from 'node:fs';
import {createPool} from '/workspace/dist/app/src/db.js';
const config=JSON.parse(readFileSync('/etc/vb/app.json','utf8')),pool=createPool(config.database_url);
try{
 const r=await pool.query("SELECT current_setting('synchronous_commit') AS durability,current_setting('synchronous_standby_names') AS partners,pg_is_in_recovery() AS standby,pg_has_role(current_user,'pg_read_all_stats','MEMBER') AS broad_stats,EXISTS(SELECT 1 FROM pg_stat_replication WHERE state='streaming' AND sync_state IN ('sync','quorum')) AS direct_sync,(SELECT count(*)::int FROM pg_stat_replication WHERE state IS NOT NULL) AS visible_state_rows");
 console.log(JSON.stringify({status:'PASS',require_sync:config.require_sync,deployment_phase:config.deployment_phase,...r.rows[0]}));
}catch(e){console.log(JSON.stringify({status:'FAIL',error_class:e.name,sqlstate:e.code??null}));process.exitCode=2;}
finally{await pool.end();}
'''

def prepare(root):
    ops=module(HERE/'Prepare-Stage9Ops.py','ops_control');run=HERE/'local-private/T06-ops'
    oldreview=load(HERE/'Stage9-Ops-Change-Review.json')
    failure=load(HERE/'results/Stage9-Ops-Execution-Review.json');diag=load(HERE/'results/Stage9-Ops-Diagnosis-Review.json')
    if failure.get('failed_phase')!='ops1/start' or not diag['state.json']['database']['sync']:raise ValueError('EXPECTED_FAILURE_AND_SYNC_REQUIRED')
    state=diag['state.json']
    if not all(x.get('error_class')=='HTTPError' for x in state['apps'].values()):raise ValueError('EXPECTED_HTTP_FAILURE_REQUIRED')
    old=root/'local-private/T05/services-a832d26f5cb0';base=load(old/'image-identities.json')['app']['id']
    source=root/'app/src/transfers/service.ts';text=source.read_text('utf-8')
    if text.count(OLD_PROBE)!=1:raise ValueError('SOURCE_PROBE_NOT_UNIQUE')
    public=HERE/'source-fix/app/src/transfers';public.mkdir(parents=True,exist_ok=True)
    (public/'service.ts').write_text(text.replace(OLD_PROBE,NEW_PROBE,1),encoding='utf-8')
    review={'stage':'T06_NARROW_REPAIR_AND_RESUME','status':'PREPARED_NOT_APPLIED','prepared_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
      'source_sha256':{n:sha(HERE/n) for n in FILES},
      'payload_sha256':load(run/'prepared-identities.json')['payload_sha256'],
      'old_image':base,'original_ts_sha256':sha(source),'patched_ts_sha256':sha(public/'service.ts'),
      'diagnosis_sha256':sha(HERE/'results/Stage9-Ops-Diagnosis-Review.json'),
      'precondition':'Owner sees db2 streaming/sync; both runtime accounts see direct_sync=false and have no broad stats membership. Confirm on actual nodes before SQL/image changes.',
      'changes':['create one no-argument SECURITY DEFINER boolean function with fixed pg_catalog search_path; PUBLIC execute revoked; only vb_runtime granted execute',
        'derive app image from exact existing image, replace only one replication probe SQL expression; do not rebuild dependencies',
        'load and switch app1 then app2 to reviewed derived image; verify /health/write-ready=200 synchronous-required',
        'collect readiness and metrics independently and keep HTTP status codes; refresh collector only',
        'resume at ops1/start, skipping install/roles/format; finish scheduled backup, alert, isolated restore, HTTPS and invariants'],
      'unchanged':['disks/filesystems','database contents','backup private key','backup credentials','replication settings','require_sync=true','firewalls'],
      'source_sync':'D source stays read-only. Patched TS and SQL migration included in handoff; final merge must preserve current source baseline.',
      'rollback':'Before app image switch preserve compose. Failed node readiness stops next app switch. Preserve original image, DB data, helper and all backups. Do not weaken sync or rerun disk setup.',
      'limits':oldreview['limits'],'new_cloud_resources':0,'secret_values_included':False}
    save(HERE/'Stage9-Ops-Repair-Review.json',review)
    return {'status':'REPAIR_PREPARED_NOT_APPLIED','review_sha256':sha(HERE/'Stage9-Ops-Repair-Review.json'),'guest_changes':False}

def build_patch(root,run,m,base):
    logs=run/'logs';context=run/'app-repair-context';context.mkdir(exist_ok=True)
    # Read code from the actual pinned image, rather than assuming D:/dist is current.
    raw=m.capture(['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL','--entrypoint','cat',base,
        '/workspace/dist/app/src/transfers/service.js'],logs/'repair-extract-code.log',timeout=60)
    text=raw.decode()
    if text.count(OLD_PROBE)!=1:raise ValueError('ACTUAL_IMAGE_PROBE_NOT_UNIQUE')
    patched=text.replace(OLD_PROBE,NEW_PROBE,1);(context/'service.js').write_text(patched,encoding='utf-8')
    m.capture(['node','--check',context/'service.js'],logs/'repair-node-check.log')
    basetag='virtualbank-t06-repair-base:'+base[7:23];tag='virtualbank-t06-runtime-probe:'+hashlib.sha256(patched.encode()).hexdigest()[:16]
    m.capture(['docker','tag',base,basetag],logs/'repair-base-tag.log')
    (context/'Dockerfile').write_text('FROM '+basetag+'\nCOPY --chown=node:node service.js /workspace/dist/app/src/transfers/service.js\n',encoding='utf-8')
    m.capture(['docker','build','--pull=false','--network=none','--tag',tag,'.'],logs/'repair-build-private.log',cwd=context,timeout=180)
    info=json.loads(m.capture(['docker','image','inspect',tag],logs/'repair-image-info-private.json'))[0]
    image=info['Id']
    if not re.fullmatch('sha256:[0-9a-f]{64}',image) or info['Os']!='linux' or info['Architecture']!='amd64':raise ValueError('PATCH_IMAGE_IDENTITY')
    rawtar=run/'patched-app.tar';archive=run/'patched-app.tar.gz'
    m.capture(['docker','save','-o',rawtar,image],logs/'repair-image-save.log',timeout=180)
    with rawtar.open('rb') as source,gzip.open(archive,'wb',compresslevel=1) as dest:shutil.copyfileobj(source,dest,1048576)
    # Keep owned archive artifacts for recovery; no broad cleanup.
    return {'old_image':base,'new_image':image,'archive_sha256':sha(archive),
        'original_service_js_sha256':hashlib.sha256(raw).hexdigest(),'patched_service_js_sha256':hashlib.sha256(patched.encode()).hexdigest(),
        'sql_sha256':sha(HERE/'003_sync_ready.sql'),'collector_sha256':sha(HERE/'Stage9Ops.py')}

def repair(root,approval):
    review=load(HERE/'Stage9-Ops-Repair-Review.json')
    if not re.fullmatch('[0-9a-f]{64}',approval) or sha(HERE/'Stage9-Ops-Repair-Review.json')!=approval:raise ValueError('EXACT_REPAIR_REVIEW_REQUIRED')
    if any(sha(HERE/n)!=h for n,h in review['source_sha256'].items()):raise ValueError('REPAIR_SOURCES_CHANGED')
    if not 0<=(dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(review['prepared_at_utc'])).total_seconds()<=7200:raise ValueError('REPAIR_REVIEW_EXPIRED')
    ops=module(HERE/'Prepare-Stage9Ops.py','ops_control');rep=module(HERE/'Prepare-Stage9Replication.py','rep_control')
    old=root/'local-private/T05/services-a832d26f5cb0';run=HERE/'local-private/T06-ops';m=rep.old_module(root)
    if any(sha(run/n)!=h for n,h in review['payload_sha256'].items()):raise ValueError('PAYLOAD_CHANGED')
    if sha(root/'app/src/transfers/service.ts')!=review['original_ts_sha256']:raise ValueError('SOURCE_BASELINE_CHANGED')
    remote=m.Remote(root,run,load(old/'deployment.json'))
    evidence={'status':'IN_PROGRESS','stage':'T06_RUNTIME_PROBE_REPAIR','review_sha256':approval,'events':[],'started_at_utc':dt.datetime.now(dt.timezone.utc).isoformat()}
    output=HERE/'results/Stage9-Ops-Repair-Execution-Review.json';phase='runtime-precondition'
    try:
        for node in ['app1','app2']:
            compose='/opt/virtualbank/t05/vb-t05-a832d26f5cb0/'+node+'/compose.yaml'
            command='sudo -n docker compose -f '+compose+' exec -T app node --input-type=module -'
            r=subprocess.run(['ssh',*remote.options,'vbadmin@'+remote.spec['nodes'][node]['ip'],command],input=RUNTIME_PROBE.encode(),capture_output=True,timeout=45)
            if r.returncode:raise ValueError('RUNTIME_PROBE_FAILED')
            value=json.loads(r.stdout.decode().strip().splitlines()[-1]);evidence['events'].append({'node':node,'runtime_before':value})
            if value['status']!='PASS' or value['direct_sync'] or value['broad_stats'] or value['standby'] or value['durability']!='on' or not value['partners'] or value['require_sync'] is not True:
                raise ValueError('CAUSE_PRECONDITION_NOT_CONFIRMED')
        raw=remote.ssh('db1','sudo -n python3 /var/tmp/vb-t06-replication-v1/guest.py --incoming /var/tmp/vb-t06-replication-v1 --phase verify','repair-owner-before')
        owner=json.loads(raw.decode().strip().splitlines()[-1])['result'];evidence['owner_before']=owner
        if not any(x['application_name']=='db2' and x['state']=='streaming' and x['sync_state']=='sync' for x in owner['peers']):raise ValueError('OWNER_SYNC_NOT_CONFIRMED')
        evidence['root_cause_confirmed']='Runtime statistics visibility hides replication state; owner sees sync.';save(output,evidence)
        phase='build-pinned-app-patch';print('Confirmed runtime visibility problem. Preparing minimal app image patch.',flush=True)
        manifest=build_patch(root,run,m,review['old_image']);save(run/'repair-manifest.json',manifest);evidence['image_patch']=manifest
        incoming='/var/tmp/vb-t06-repair-v1'
        for node in ['db1','app1','app2','ops1']:
            remote.ssh(node,'sudo -n install -d -m 700 -o vbadmin -g vbadmin '+incoming,'repair-incoming')
            for source,target in [(HERE/'Guest-RepairStage9Ops.py','guest.py'),(HERE/'Guest-Stage9Replication.py','replication-guest.py'),(run/'repair-manifest.json','manifest.json')]:
                remote.scp(node,source,incoming+'/'+target,'repair-copy-'+target)
        remote.scp('db1',HERE/'003_sync_ready.sql',incoming+'/003_sync_ready.sql','repair-copy-sql')
        remote.scp('ops1',HERE/'Stage9Ops.py',incoming+'/Stage9Ops.py','repair-copy-collector')
        for node in ['app1','app2']:remote.scp(node,run/'patched-app.tar.gz',incoming+'/patched-app.tar.gz','repair-copy-app')
        for node in ['db1','app1','app2','ops1']:
            phase='repair-'+node;print('Repairing '+node,flush=True)
            raw=remote.ssh(node,'sudo -n python3 '+incoming+'/guest.py --incoming '+incoming+' --node '+node,'repair-execute',timeout=360)
            item=json.loads(raw.decode().strip().splitlines()[-1])
            if item.get('status')!='PASS':raise ValueError('REPAIR_GUEST_FAILED')
            evidence['events'].append(item);save(output,evidence)
        evidence.update(status='REPAIR_COMPLETE_RESUMING_T06',completed_at_utc=dt.datetime.now(dt.timezone.utc).isoformat());save(output,evidence)
        print('Resuming unfinished backup/restore/monitoring checks; disk setup and roles are skipped.',flush=True)
        return ops.apply(root,run,approval,resume_review=True)
    except Exception as e:
        evidence.update(status='STOPPED_PRESERVE_CURRENT_STATE',failed_phase=phase,error_class=type(e).__name__,
          reason=str(e) if re.fullmatch('[A-Z0-9_]+',str(e)) else 'CHECK_PROTECTED_LOCAL_LOG')
        save(output,evidence);print(json.dumps({'status':evidence['status'],'failed_phase':phase,'return_only_this_file':str(output)}));return 2

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--project-root',type=Path,default=Path('D:/College/Uni.3-2/[Infra]_Final_Task'));p.add_argument('--reviewed-sha256');a=p.parse_args()
    try:
        if a.reviewed_sha256:return repair(a.project_root.resolve(strict=True),a.reviewed_sha256)
        print(json.dumps(prepare(a.project_root.resolve(strict=True))));return 0
    except Exception as e:print(json.dumps({'status':'BLOCKED','error_class':type(e).__name__,'reason':str(e) if re.fullmatch('[A-Z0-9_]+',str(e)) else 'CHECK_LOCAL_PREREQUISITES'}));return 2
if __name__=='__main__':sys.exit(main())
