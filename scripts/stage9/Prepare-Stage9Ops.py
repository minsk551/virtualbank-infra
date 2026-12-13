"""Review-gated T06 ops deploy, authenticated sample decrypt, isolated restore and checks."""
import argparse
import base64
import datetime as dt
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import struct
import subprocess
import sys
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import padding,rsa
from cryptography.hazmat.primitives.ciphers import Cipher,algorithms,modes

HERE=Path(__file__).resolve().parent
def module(file,name):
    s=importlib.util.spec_from_file_location(name,file);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def load(p):return json.loads(Path(p).read_text('utf-8-sig'))
def save(p,v):Path(p).write_text(json.dumps(v,indent=2),encoding='utf-8')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
SOURCES=['Stage9Ops.py','Guest-Stage9Ops.py','Guest-Stage9Replication.py','Prepare-Stage9Ops.py','Verify-Stage9Services.mjs']

def open_envelope(path,keyfile,max_plaintext=512*1024**2):
    size=Path(path).stat().st_size
    if size<24 or size>max_plaintext+65560:raise ValueError('BACKUP_SIZE_LIMIT')
    with Path(path).open('rb') as f:
        prefix=f.read(8)
        if prefix[:4]!=b'VBK1':raise ValueError('BACKUP_FORMAT')
        length=struct.unpack('>I',prefix[4:])[0]
        if not 1<=length<=65536 or size<8+length+16:raise ValueError('BACKUP_HEADER_LENGTH')
        header=f.read(length);metadata=json.loads(header)
        if metadata.get('cipher')!='AES-256-GCM' or metadata.get('key_wrap')!='RSA-OAEP-SHA256':raise ValueError('BACKUP_ALGORITHM')
        key=serialization.load_pem_private_key(Path(keyfile).read_bytes(),password=None)
        aes=key.decrypt(base64.b64decode(metadata['wrapped_key'],validate=True),padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),algorithm=hashes.SHA256(),label=None))
        nonce=base64.b64decode(metadata['nonce'],validate=True)
        if len(aes)!=32 or len(nonce)!=12:raise ValueError('BACKUP_KEY_LENGTH')
        f.seek(-16,2);tag=f.read(16);f.seek(8+length)
        decryptor=Cipher(algorithms.AES(aes),modes.GCM(nonce,tag)).decryptor();decryptor.authenticate_additional_data(prefix+header)
        remaining=size-(8+length)-16;out=io.BytesIO();h=hashlib.sha256()
        while remaining:
            b=f.read(min(1048576,remaining));remaining-=len(b)
            if not b:raise ValueError('BACKUP_TRUNCATED')
            plain=decryptor.update(b);out.write(plain);h.update(plain)
            if out.tell()>max_plaintext:raise ValueError('RESTORE_MEMORY_LIMIT')
        tail=decryptor.finalize();out.write(tail);h.update(tail)
        # Only release plaintext AFTER authentication succeeds; never send unauthenticated bytes to pg_restore.
        plain=out.getvalue()
        if not plain.startswith(b'PGDMP'):raise ValueError('DECRYPTED_ARCHIVE_FORMAT')
        return plain,metadata,h.hexdigest()

def prepare(root,run):
    replication=load(HERE/'results/Stage9-Replication-Execution-Review.json')
    if replication['status']!='REPLICATION_CONFIGURED_T06_REMAINS_IN_PROGRESS':raise ValueError('REPLICATION_PROOF_REQUIRED')
    m=module(HERE/'Prepare-Stage9Replication.py','replication_controller')
    old=root/'local-private/T05/services-a832d26f5cb0';spec=load(old/'deployment.json')
    review=load(HERE/'results/Stage9-Preflight-Review.json');state=load(root/'local-private/T04/state/full/terraform.tfstate')
    disk=m.own_disk(state,'ops1',spec);diskproof=m.preflight_disk(review,'ops1',disk['id'])
    runtime=m.old_module(root);runtime.secure_folder(run);(run/'logs').mkdir(exist_ok=True)
    keys=run/'keys';keys.mkdir(exist_ok=True)
    keyfile=keys/'backup-decryption-private.pem'
    if not keyfile.exists():
        key=rsa.generate_private_key(public_exponent=65537,key_size=3072)
        keyfile.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    key=serialization.load_pem_private_key(keyfile.read_bytes(),password=None)
    public=key.public_key().public_bytes(serialization.Encoding.PEM,serialization.PublicFormat.SubjectPublicKeyInfo)
    (run/'backup-public.pem').write_bytes(public)
    uuidfile=run/'ops1-filesystem-uuid'
    if not uuidfile.exists():
        import uuid
        uuidfile.write_text(str(uuid.uuid4()),encoding='ascii')
    for role in ['vb_backup','vb_monitor']:
        if not (run/(role+'-password')).exists():(run/(role+'-password')).write_text(secrets.token_hex(32),encoding='ascii')
    image=load(old/'image-identities.json')['postgres']
    if sha(old/'images'/image['archive'])!=image['archive_sha256']:raise ValueError('POSTGRES_ARCHIVE_HASH')
    for node in ['db1','ops1']:
        payload={'node':node,'nodes':spec['nodes'],'postgres_image':image['id'],
          'image_archive':image['archive'],'image_archive_sha256':image['archive_sha256'],
          'data_disk':{'volume_id':disk['id'],'filesystem_uuid':uuidfile.read_text(),'device_id':1},
          'operations_token':(old/'operations-token').read_text().strip(),
          **{role+'_password':(run/(role+'-password')).read_text() for role in ['vb_backup','vb_monitor']}}
        save(run/(node+'-spec.json'),payload)
    shutil.copyfile(old/'pki/ca.crt',run/'ca.crt')
    safe={'stage':'T06_OPS','status':'PREPARED_NOT_APPLIED','prepared_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
      'targets':['ops1','db1 roles only'],'new_cloud_resources':0,'terraform_apply':False,'ops1_volume_id':disk['id'],
      'ops1_filesystem_uuid':uuidfile.read_text(),'disk_evidence':diskproof,'public_key_sha256':hashlib.sha256(public).hexdigest(),
      'postgres_image':image['id'],'source_sha256':{n:sha(HERE/n) for n in SOURCES},
      'change_order':['verify ops1 owned blank data disk; initialize only verified target; preserve existing cache',
        'install Python cryptography if absent; load same PostgreSQL image',
        'create read-only vb_backup and vb_monitor roles with existing ops1-only TLS HBA',
        'snapshot-consistent schema backup encrypted on ops1 using public key; 15-minute systemd timer',
        '30-second app/DB/ops collector + loopback dashboard',
        '5-second scheduled backup smoke and controlled alarm firing/resolution; no service fault',
        'download encrypted sample, authenticate/decrypt only on PC; stream to network-none restore DB',
        'snapshot row counts/total/ledger invariants; stop sample container and preserve sample data',
        'HTTPS login/read/one synthetic 37-KRW transfer/idempotency/history/logout + primary invariants'],
      'key_policy':'RSA private key remains only in protected PC directory, never uploaded. Ops1 stores only public key and wrapped per-backup AES key.',
      'retention':'Preserve all backups this project; 10% data disk free alert; no automatic deletion. Size/growth policy is a documented limitation.',
      'dashboard':'127.0.0.1:9090 on ops1 via SSH tunnel; no public ingress or firewall widening',
      'alerts':'Local persistent event log, systemd journal and dashboard; no email/Slack sent',
      'restore':'Separate 512MiB/0.5CPU network=none PostgreSQL container on ops1; no db1/db2 overwrite; data preserved',
      'rollback':'Stop/disable vb-t06 timers and dashboard if needed; preserve backups/key/volume. No automatic role/volume deletion. Replication and apps remain T06.',
      'limits':['Single ops1 backup VM is not disaster recovery; private key recovery copy must be preserved separately outside submission.',
        '15-minute cadence configured; short scheduled smoke is measured, a full 15-minute interval may not yet have elapsed.',
        'Sample restore counts/invariants are validated, not formal service RPO/RTO; measured in stage13.',
        'Collector includes app process, DB replication/connection and ops CPU/RAM/disk; all-VM OS utilization is stage10 work.'],
      'secret_values_included':False}
    save(HERE/'Stage9-Ops-Change-Review.json',safe)
    proof={'review_sha256':sha(HERE/'Stage9-Ops-Change-Review.json'),'spec_sha256':sha(old/'deployment.json'),
      'state_sha256':sha(root/'local-private/T04/state/full/terraform.tfstate'),
      'payload_sha256':{n:sha(run/n) for n in ['db1-spec.json','ops1-spec.json','ca.crt','backup-public.pem']}}
    save(run/'prepared-identities.json',proof)
    return {'status':'PREPARED_NOT_APPLIED','review_file':str(HERE/'Stage9-Ops-Change-Review.json'),'review_sha256':proof['review_sha256'],'guest_changes':False,'cloud_changes':False}

def apply(root,run,approval,resume_review=False):
    reviewfile=HERE/('Stage9-Ops-Repair-Review.json' if resume_review else 'Stage9-Ops-Change-Review.json')
    review=load(reviewfile);proof=load(run/'prepared-identities.json')
    if not re.fullmatch('[0-9a-f]{64}',approval) or sha(reviewfile)!=approval or (not resume_review and proof['review_sha256']!=approval):raise ValueError('EXACT_REVIEW_REQUIRED')
    if any(sha(HERE/n)!=h for n,h in review['source_sha256'].items()):raise ValueError('SOURCE_CHANGED_REPREPARE')
    if any(sha(run/n)!=h for n,h in proof['payload_sha256'].items()):raise ValueError('PAYLOAD_CHANGED_REPREPARE')
    old=root/'local-private/T05/services-a832d26f5cb0'
    if sha(old/'deployment.json')!=proof['spec_sha256'] or sha(root/'local-private/T04/state/full/terraform.tfstate')!=proof['state_sha256']:raise ValueError('STATE_CHANGED_REPREPARE')
    if not 0<=(dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(review['prepared_at_utc'])).total_seconds()<=7200:raise ValueError('REVIEW_EXPIRED')
    m=module(HERE/'Prepare-Stage9Replication.py','replication_controller');t05=m.old_module(root)
    remote=t05.Remote(root,run,load(old/'deployment.json'));incoming='/var/tmp/vb-t06-ops-v1'
    result={'stage':'T06','status':'IN_PROGRESS','approved_review_sha256':approval,'started_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),
        'events':[],'replication_proof_sha256':sha(HERE/'results/Stage9-Replication-Execution-Review.json'),'new_cloud_resources':0}
    if resume_review:
        result=load(HERE/'results/Stage9-Ops-Execution-Review.json')
        result.update(status='IN_PROGRESS',resumed_after='guarded runtime replication-statistics repair',repair_review_sha256=approval)
        result.pop('failed_phase',None);result.pop('error_class',None)
    phase='upload'
    def save_result():save(HERE/'results/Stage9-Ops-Execution-Review.json',result)
    def guest(node,action,backup_id=None):
        nonlocal phase
        phase=node+'/'+action;print('Running '+phase,flush=True)
        cmd='sudo -n python3 '+incoming+'/guest.py --incoming '+incoming+' --phase '+action
        if backup_id:
            if not re.fullmatch('[0-9TZ]+',backup_id):raise ValueError('BACKUP_ID_FORMAT')
            cmd+=' --backup-id '+backup_id
        raw=remote.ssh(node,cmd,'ops-'+action,timeout=600)
        item=json.loads(raw.decode().strip().splitlines()[-1])
        if item.get('status')!='PASS':raise ValueError('GUEST_PHASE_FAILED')
        result['events'].append({'at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),**item});save_result()
        return item['result']
    try:
        for node in ['db1','ops1']:
            remote.ssh(node,'sudo -n install -d -m 700 -o vbadmin -g vbadmin '+incoming,'ops-incoming')
            for source,target in [('Guest-Stage9Ops.py','guest.py'),('Guest-Stage9Replication.py','replication-guest.py'),('Stage9Ops.py','Stage9Ops.py')]:
                remote.scp(node,HERE/source,incoming+'/'+target,'ops-copy-'+target)
            remote.scp(node,run/(node+'-spec.json'),incoming+'/spec.json','ops-copy-spec')
        for n in ['ca.crt','backup-public.pem']:remote.scp('ops1',run/n,incoming+'/'+n,'ops-copy-'+n)
        if not resume_review:
            image=load(old/'image-identities.json')['postgres']
            remote.scp('ops1',old/'images'/image['archive'],incoming+'/'+image['archive'],'ops-copy-postgres')
            guest('ops1','install');guest('db1','roles')
        start=guest('ops1','start')
        guest('ops1','timer-test');guest('ops1','alert-test')
        receipt=start['first_backup'];filename=receipt['filename']
        if not re.fullmatch(r'vb-[0-9TZ]+\.vbk',filename):raise ValueError('ENCRYPTED_BACKUP_FILENAME')
        phase='fetch-encrypted-backup';print('Authenticating encrypted backup on PC; private key stays local.',flush=True)
        encrypted=remote.ssh('ops1','sudo -n cat /srv/virtualbank/data/t06-ops/backups/'+filename,'ops-fetch-ciphertext',timeout=180)
        archive=run/'encrypted-sample.vbk';archive.write_bytes(encrypted)
        if sha(archive)!=receipt['encrypted_sha256']:raise ValueError('ENCRYPTED_BACKUP_HASH')
        plain,meta,plainsha=open_envelope(archive,run/'keys/backup-decryption-private.pem')
        if plainsha!=receipt['plaintext_sha256'] or meta['snapshot']!=receipt['snapshot']:raise ValueError('AUTHENTICATED_SNAPSHOT_MISMATCH')
        result['authenticated_decryption']={'status':'PASS','encrypted_sha256':sha(archive),'plaintext_sha256':plainsha,
            'private_key_uploaded':False,'plaintext_file_created':False}
        target=guest('ops1','restore-prepare',receipt['backup_id']);phase='restore-stream'
        name=target['name']
        if not re.fullmatch('vb-t06-restore-[0-9tz]+',name):raise ValueError('RESTORE_TARGET_FORMAT')
        command='sudo -n docker exec -i -u 999:999 '+name+' pg_restore --exit-on-error --no-owner --no-acl -U vb_restore -d virtualbank_restore'
        response=subprocess.run(['ssh',*remote.options,'vbadmin@'+remote.spec['nodes']['ops1']['ip'],command],input=plain,capture_output=True,timeout=180)
        (run/'logs/restore-private.log').write_bytes(response.stdout+response.stderr);del plain
        if response.returncode:raise ValueError('SAMPLE_RESTORE_COMMAND_FAILED')
        guest('ops1','restore-verify')
        phase='HTTPS-business-smoke'
        smoke=run/'business-smoke';smoke.mkdir(exist_ok=True);(smoke/'pki').mkdir(exist_ok=True)
        for n in ['deployment.json','fixture.json','operations-token']:shutil.copyfile(old/n,smoke/n)
        shutil.copyfile(old/'pki/ca.crt',smoke/'pki/ca.crt')
        t05.capture(['node',HERE/'Verify-Stage9Services.mjs',smoke],run/'logs/https-smoke-private.log',timeout=150)
        business=load(smoke/'https-business-review.json')
        if business['status']!='PASS':raise ValueError('HTTPS_BUSINESS_CHECK_FAILED')
        result['https_business']=business
        live=guest('db1','live-verify');observed=guest('ops1','evidence')
        peers=live['synchronous_replication']['peers']
        if not any(p['application_name']=='db2' and p['state']=='streaming' and p['sync_state']=='sync' for p in peers):raise ValueError('FINAL_REPLICATION_NOT_SYNC')
        if not all(observed['services'].values()) or observed['monitoring']['alerts']:raise ValueError('FINAL_MONITORING_REQUIRES_REVIEW')
        result['status']='STAGE9_COMPLETE';result['completed_at_utc']=dt.datetime.now(dt.timezone.utc).isoformat()
        result['limitations']=review['limits'];result['source_sha256']=review['source_sha256'];save_result()
        print(json.dumps({'status':result['status'],'return_only_this_file':str(HERE/'results/Stage9-Ops-Execution-Review.json')}));return 0
    except Exception as e:
        result.update(status='BLOCKED_OR_PARTIALLY_APPLIED',failed_phase=phase,error_class=type(e).__name__)
        save_result();print(json.dumps({'status':result['status'],'failed_phase':phase,'return_only_this_file':str(HERE/'results/Stage9-Ops-Execution-Review.json'),
           'action':'Preserve all data and keys; no reformat, role deletion or blind rerun.'}));return 2

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--project-root',type=Path,default=Path('D:/College/Uni.3-2/[Infra]_Final_Task'))
    p.add_argument('--apply-reviewed-sha256');a=p.parse_args();run=HERE/'local-private/T06-ops'
    try:
        if a.apply_reviewed_sha256:return apply(a.project_root.resolve(strict=True),run,a.apply_reviewed_sha256)
        print(json.dumps(prepare(a.project_root.resolve(strict=True),run)));return 0
    except Exception as e:
        print(json.dumps({'status':'BLOCKED','error_class':type(e).__name__,'reason':str(e) if re.fullmatch('[A-Z0-9_]+',str(e)) else 'CHECK_PROTECTED_LOCAL_PREREQUISITES'}));return 2

if __name__=='__main__':sys.exit(main())
