"""Prepare a reviewed replication change; apply ONLY with the exact reviewed SHA256."""
import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import uuid
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

HERE=Path(__file__).resolve().parent
DEPLOY='vb-t05-a832d26f5cb0'

def load(p):return json.loads(Path(p).read_text('utf-8-sig'))
def save(p,o):Path(p).write_text(json.dumps(o,indent=2),encoding='utf-8')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def old_module(root):
    path=root/'scripts/solid/Deploy-Stage8Services.py'
    s=importlib.util.spec_from_file_location('t05_control',path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m

def own_disk(state,node,spec):
    rows=[i['attributes'] for r in state['resources'] if r['type']=='cloudstack_disk' for i in r['instances'] if i.get('index_key')==node]
    if len(rows)!=1:raise ValueError('EXACTLY_ONE_OWNED_VOLUME_REQUIRED')
    disk=rows[0]
    if disk['virtual_machine_id']!=spec['nodes'][node]['vm_id'] or disk['device_id']!=1:raise ValueError('VOLUME_ATTACHMENT_CHANGED')
    return disk

def preflight_disk(review,node,volume):
    observed=next(n for n in review['nodes'] if n['node']==node)
    compact=volume.replace('-','')
    hashes={hashlib.sha256(compact[:n].encode()).hexdigest() for n in range(16,33)}
    matched=[d for d in observed['disks'] if d['type']=='disk' and d['serial_sha256'] in hashes]
    if len(matched)!=1 or matched[0]['size_bytes']!=21474836480:raise ValueError('DISK_SERIAL_PROOF_MISMATCH')
    b=matched[0]
    if b.get('fstype') or b.get('children') or any(b.get('mountpoints',[])):raise ValueError('TARGET_IS_NOT_OBSERVED_BLANK')
    return {'uuid_serial_hash_matches':True,'size_bytes':b['size_bytes'],'observed_blank':True}

def prepare(root,run):
    old=root/'local-private/T05/services-a832d26f5cb0'
    spec=load(old/'deployment.json');review=load(HERE/'results/Stage9-Preflight-Review.json')
    if spec['deployment_id']!=DEPLOY or review['status']!='INSPECTION_COMPLETE':raise ValueError('INSPECTION_REQUIRED')
    age=(dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(review['checked_at_utc'])).total_seconds()
    if not 0<=age<=7200:raise ValueError('REFRESH_INSPECTION_OLDER_THAN_2_HOURS')
    state=load(root/'local-private/T04/state/full/terraform.tfstate');disk=own_disk(state,'db2',spec)
    diskproof=preflight_disk(review,'db2',disk['id'])
    m=old_module(root);m.secure_folder(run)
    (run/'logs').mkdir(exist_ok=True)
    keyfile=run/'replication-password'
    if not keyfile.exists():keyfile.write_text(secrets.token_hex(32),encoding='ascii')
    uuidfile=run/'db2-filesystem-uuid'
    if not uuidfile.exists():uuidfile.write_text(str(uuid.uuid4()),encoding='ascii')
    identities=load(old/'image-identities.json');image=identities['postgres']
    archive=old/'images'/image['archive']
    if sha(archive)!=image['archive_sha256']:raise ValueError('POSTGRES_ARCHIVE_HASH_CHANGED')
    source=HERE/'Guest-Stage9Replication.py'
    safe={'stage':'T06_REPLICATION','status':'PREPARED_NOT_APPLIED','prepared_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
      'nodes':['db1','db2','app1','app2'],'new_vms':0,'new_volumes':0,'terraform_apply':False,
      'db2_volume_id':disk['id'],'db2_filesystem_uuid':uuidfile.read_text(),
      'db2_disk_evidence':diskproof,'postgres_image':image['id'],
      'preflight_sha256':sha(HERE/'results/Stage9-Preflight-Review.json'),
      'controller_sha256':sha(Path(__file__)),'guest_sha256':sha(source),
      'data_preserved':['db1 PGDATA','existing seed','ops1 cache','old pilots','Terraform state'],
      'change_order':['encrypted local safety pg_dump + decrypt/hash verification','db2 disk signature/root check',
        'db1 replication role and existing narrow HBA check','db2 Docker install and exact image load',
        'format ONLY verified blank db2 owned volume; pg_basebackup and bounded slot',
        'standby streaming verification','db1 FIRST 1 (db2) and sync verification',
        'app1 T06 require_sync=true and ready','app2 T06 require_sync=true and ready','primary final read-only sync verification'],
      'write_policy':'Reject new transfers when no synchronous standby; no automatic async fallback or promotion.',
      'rollback':'Preserve guest originals under /opt/virtualbank/t06/replication-v1/rollback. If rollback needed, restore app T05 configs first, then primary synchronous_standby_names previous value and reload. Preserve db2 volume and partial basebackup. No automated deletion/slot drop/role drop.',
      'limits':['This pass configures replication only. Scheduled off-host encrypted backup, sample restore and monitoring remain T06 pending.',
        'Initial safety backup uses existing vb_owner over SSH-local Unix socket; no new public database access.',
        'No failure injection or DB promotion. No RPO/RTO success claim. No automatic rollback that weakens durability.'],
      'source':'Current user-PC T05 proof + state + actual read-only T06 inspection','secrets_included':False}
    save(HERE/'Stage9-Replication-Change-Review.json',safe)
    for node in ['db1','db2','app1','app2']:
        payload={'node':node,'nodes':spec['nodes'],'replication_password':keyfile.read_text(),
          'postgres_image':image['id'],'image_archive':image['archive'],'image_archive_sha256':image['archive_sha256'],
          'data_disk':{'volume_id':disk['id'],'device_id':1,'filesystem_uuid':uuidfile.read_text()}}
        save(run/(node+'-spec.json'),payload)
    for n,target in [('ca.crt','ca.crt'),('db2.crt','tls.crt'),('db2.key','tls.key')]:shutil.copyfile(old/'pki'/n,run/target)
    save(run/'prepared-identities.json',{'spec_sha256':sha(old/'deployment.json'),'state_sha256':sha(root/'local-private/T04/state/full/terraform.tfstate'),
      'review_sha256':sha(HERE/'Stage9-Replication-Change-Review.json'),
      'payload_sha256':{n:sha(run/n) for n in ['db1-spec.json','db2-spec.json','app1-spec.json','app2-spec.json','ca.crt','tls.crt','tls.key']}})
    return {'status':'PREPARED_NOT_APPLIED','review_file':str(HERE/'Stage9-Replication-Change-Review.json'),
      'review_sha256':sha(HERE/'Stage9-Replication-Change-Review.json'),'cloud_changes':False,'guest_changes':False}

def safety_backup(remote,run,old):
    folder=run/'encrypted-safety-backups';folder.mkdir(exist_ok=True)
    keys=run/'keys';keys.mkdir(exist_ok=True)
    receipt=run/'Safety-Backup-Review.json'
    if receipt.exists():
        proof=load(receipt)
        enc=(folder/proof['filename']).read_bytes();key=(keys/'safety-backup.key').read_bytes()
        plain=AESGCM(key).decrypt(enc[:12],enc[12:],b'VirtualBank-T06-safety-pgdump-v1')
        if hashlib.sha256(plain).hexdigest()!=proof['plaintext_sha256']:raise ValueError('PRIOR_SAFETY_BACKUP_INTEGRITY')
        return proof
    # Never write plaintext or command output into a log.
    compose='/opt/virtualbank/t05/'+DEPLOY+'/db1/compose.yaml'
    idraw=remote.ssh('db1','sudo -n docker compose -f '+compose+' ps -q db','backup-cid').decode().strip()
    if not re.fullmatch('[0-9a-f]{12,64}',idraw):raise ValueError('PRIMARY_CONTAINER_ID')
    cmd='sudo -n docker exec -u 999:999 '+idraw+' pg_dump -U vb_owner -d virtualbank -Fc --no-owner --no-acl'
    started=dt.datetime.now(dt.timezone.utc).isoformat()
    r=subprocess.run(['ssh','-n',*remote.options,'vbadmin@'+remote.spec['nodes']['db1']['ip'],cmd],capture_output=True,timeout=180)
    if r.returncode or not r.stdout.startswith(b'PGDMP'):raise ValueError('SAFETY_DUMP_FAILED')
    if len(r.stdout)>512*1024**2:raise ValueError('SAFETY_DUMP_TOO_LARGE_FOR_MEMORY_ENCRYPTION')
    keypath=keys/'safety-backup.key'
    if not keypath.exists():keypath.write_bytes(AESGCM.generate_key(bit_length=256))
    nonce=os.urandom(12);aad=b'VirtualBank-T06-safety-pgdump-v1'
    cipher=nonce+AESGCM(keypath.read_bytes()).encrypt(nonce,r.stdout,aad)
    dest=folder/'before-replication.pgdump.aesgcm';dest.write_bytes(cipher)
    verified=AESGCM(keypath.read_bytes()).decrypt(cipher[:12],cipher[12:],aad)
    if verified!=r.stdout:raise ValueError('SAFETY_BACKUP_DECRYPT_MISMATCH')
    proof={'status':'PASS','filename':dest.name,'started_at_utc':started,'completed_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
      'plaintext_sha256':hashlib.sha256(r.stdout).hexdigest(),'encrypted_sha256':sha(dest),'encrypted_bytes':len(cipher),
      'encryption':'AES-256-GCM','transport':'SSH strict host verification','key_location':'separate private keys directory; never exported',
      'decrypted_hash_verified':True,'database_restore_test':'NOT_YET_RUN','scope':'Initial PC safety copy; scheduled off-host backup is a later T06 substep'}
    save(receipt,proof);return proof

def apply(root,run,approval):
    reviewfile=HERE/'Stage9-Replication-Change-Review.json';review=load(reviewfile)
    if approval!=sha(reviewfile) or not re.fullmatch('[0-9a-f]{64}',approval):raise ValueError('REVIEW_SHA256_REQUIRED')
    if sha(HERE/'Guest-Stage9Replication.py')!=review['guest_sha256'] or sha(__file__)!=review['controller_sha256']:
        raise ValueError('SOURCE_CHANGED_REPREPARE_REQUIRED')
    proof=load(run/'prepared-identities.json')
    if proof['review_sha256']!=approval:raise ValueError('PREPARED_REVIEW_DIFFERS')
    for n,h in proof['payload_sha256'].items():
        if sha(run/n)!=h:raise ValueError('PRIVATE_PAYLOAD_CHANGED')
    old=root/'local-private/T05/services-a832d26f5cb0'
    if sha(old/'deployment.json')!=proof['spec_sha256'] or sha(root/'local-private/T04/state/full/terraform.tfstate')!=proof['state_sha256']:
        raise ValueError('INFRASTRUCTURE_CHANGED_REPREPARE_REQUIRED')
    if (dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(review['prepared_at_utc'])).total_seconds()>7200:
        raise ValueError('REVIEW_EXPIRED_REPREPARE_REQUIRED')
    m=old_module(root);remote=m.Remote(root,run,load(old/'deployment.json'));incoming='/var/tmp/vb-t06-replication-v1'
    results={'stage':'T06_REPLICATION','status':'IN_PROGRESS','approved_review_sha256':approval,
      'started_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'events':[],'new_cloud_resources':0,
      'backup_monitoring_restore':'T06_PENDING_NEXT_SUBSTEP'}
    phase='safety-backup'
    try:
        print('Creating and verifying encrypted pre-change safety backup.',flush=True)
        results['safety_backup']=safety_backup(remote,run,old)
        identities=load(old/'image-identities.json')['postgres']
        for node in ['db1','db2','app1','app2']:
            phase='upload-'+node
            remote.ssh(node,'sudo -n install -d -m 700 -o vbadmin -g vbadmin '+incoming,'t06-incoming')
            remote.scp(node,HERE/'Guest-Stage9Replication.py',incoming+'/guest.py','t06-copy-guest')
            remote.scp(node,run/(node+'-spec.json'),incoming+'/spec.json','t06-copy-spec')
        for n in ['ca.crt','tls.crt','tls.key']:
            remote.scp('db2',run/n,incoming+'/'+n,'t06-copy-'+n)
        remote.scp('db2',old/'images'/identities['archive'],incoming+'/'+identities['archive'],'t06-copy-postgres')
        steps=[('db2','disk-inspect'),('db1','primary-prepare'),('db2','standby'),('db1','enable-sync'),
               ('app1','app-sync'),('app2','app-sync'),('db1','verify')]
        for node,phase in steps:
            print('Running '+node+' / '+phase,flush=True)
            raw=remote.ssh(node,'sudo -n python3 '+incoming+'/guest.py --incoming '+incoming+' --phase '+phase,'t06-'+phase,timeout=1200)
            item=json.loads(raw.decode('utf-8-sig').strip().splitlines()[-1])
            if item.get('status')!='PASS':raise ValueError('GUEST_PHASE_FAILED')
            results['events'].append({'at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),**item})
            save(HERE/'results/Stage9-Replication-Execution-Review.json',results)
        final=results['events'][-1]['result']
        if final['standby'] or final['synchronous_commit']!='on' or not any(p['application_name']=='db2' and p['state']=='streaming' and p['sync_state']=='sync' for p in final['peers']):
            raise ValueError('FINAL_SYNC_VALIDATION_FAILED')
        results['status']='REPLICATION_CONFIGURED_T06_REMAINS_IN_PROGRESS'
        results['completed_at_utc']=dt.datetime.now(dt.timezone.utc).isoformat()
        save(HERE/'results/Stage9-Replication-Execution-Review.json',results)
        print(json.dumps({'status':results['status'],'return_only_this_file':str(HERE/'results/Stage9-Replication-Execution-Review.json')}));return 0
    except Exception as e:
        results.update(status='BLOCKED_OR_PARTIALLY_APPLIED',failed_phase=phase,error_class=type(e).__name__)
        save(HERE/'results/Stage9-Replication-Execution-Review.json',results)
        print(json.dumps({'status':results['status'],'failed_phase':phase,'return_only_this_file':str(HERE/'results/Stage9-Replication-Execution-Review.json'),
          'action':'Preserve all state/data. No format retry, restore, destroy or auto rollback. Return safe review.'}));return 2

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--project-root',type=Path,default=Path('D:/College/Uni.3-2/[Infra]_Final_Task'))
    p.add_argument('--apply-reviewed-sha256');a=p.parse_args()
    run=HERE/'local-private/T06-replication'
    try:
        if a.apply_reviewed_sha256:return apply(a.project_root.resolve(strict=True),run,a.apply_reviewed_sha256)
        result=prepare(a.project_root.resolve(strict=True),run);print(json.dumps(result));return 0
    except Exception as e:
        print(json.dumps({'status':'BLOCKED','error_class':type(e).__name__,
         'reason':str(e) if re.fullmatch('[A-Z0-9_]+',str(e)) else 'CHECK_LOCAL_PREREQUISITES','cloud_changes':False}));return 2

if __name__=='__main__':sys.exit(main())
