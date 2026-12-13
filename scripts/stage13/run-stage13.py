"""T10 isolated restore measurement; never runs Terraform apply/destroy."""
import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time
HERE=Path(__file__).resolve().parent
def load(p):return json.loads(Path(p).read_text('utf-8-sig'))
def save(p,v):Path(p).parent.mkdir(parents=True,exist_ok=True);Path(p).write_text(json.dumps(v,indent=2,ensure_ascii=False),'utf-8')
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def module(p,name):
    s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def now():return dt.datetime.now(dt.timezone.utc).isoformat()
def classify_error(stderr,code):
    if b'Permission denied' in stderr and code==255:return 'SSH_AUTHENTICATION_DENIED'
    message=stderr.lower()
    signatures=[(b'server closed the connection unexpectedly','RESTORE_CONNECTION_CLOSED'),(b'no such file or directory','REMOTE_FILE_OR_SOCKET_MISSING'),(b'role "','RESTORE_ROLE_ERROR'),(b'already exists','RESTORE_OBJECT_ALREADY_EXISTS'),(b'unsupported version','RESTORE_ARCHIVE_VERSION_UNSUPPORTED'),(b'out of memory','REMOTE_OUT_OF_MEMORY'),(b'no space left on device','REMOTE_DISK_FULL')]
    for needle,label in signatures:
        if needle in message:return label
    return 'SSH_OR_GUEST_COMMAND_FAILED'
def metrics(live,restored,receipt,cutoff):
    if len(live['transfer_ids'])!=len(set(live['transfer_ids'])) or len(restored['transfer_ids'])!=len(set(restored['transfer_ids'])):raise ValueError('DUPLICATE_TRANSFER_IDS')
    a=set(live['transfer_ids']);b=set(restored['transfer_ids'])
    age=(dt.datetime.fromisoformat(cutoff)-dt.datetime.fromisoformat(receipt['snapshot']['snapshot_at_utc'])).total_seconds()
    if age<0:raise ValueError('SNAPSHOT_CLOCK_ORDER')
    return {'backup_snapshot_age_at_cutoff_seconds':age,'reference_transfer_count':len(a),'restored_transfer_count':len(b),'missing_reference_transfers':len(a-b),'unexpected_restored_transfers':len(b-a),'table_fingerprints_equal':live['fingerprints']==restored['fingerprints'],'service_rto_seconds':None,'rpo_time_of_missing_commits_seconds':None,'rpo_limit':'Snapshot freshness is not commit loss duration. No production disaster or service recovery injected.'}
class Remote:
    def __init__(self,root):
        self.root=root;self.diagnostic_dir=None;self.error_detail=None;self.private=root/'local-private/T05/services-a832d26f5cb0';self.spec=load(self.private/'deployment.json')
        if self.spec.get('deployment_id')!='vb-t05-a832d26f5cb0' or self.spec.get('origin')!='https://192.0.2.9':raise ValueError('OWNED_DEPLOYMENT_REQUIRED')
        key=Path(os.environ['USERPROFILE'])/'.ssh/finsh_bastion';known=root/'local-private/T05/full-known-hosts'
        if not key.is_file() or not known.is_file():raise ValueError('PRESERVED_SSH_IDENTITY_REQUIRED')
        self.opts=['-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=4','-o','ConnectionAttempts=1','-o','ServerAliveInterval=3','-o','ServerAliveCountMax=2','-o','UserKnownHostsFile='+str(known),'-i',str(key)]
    def raw(self,node,command,data=None,timeout=180):
        r=subprocess.run(['ssh',*self.opts,'vbadmin@'+self.spec['nodes'][node]['ip'],command],input=data,capture_output=True,timeout=timeout)
        if r.returncode:
            reason=classify_error(r.stderr,r.returncode)
            self.error_detail={'node':node,'exit_code':r.returncode,'classification':reason,'private_diagnostic_preserved':self.diagnostic_dir is not None}
            if self.diagnostic_dir:
                (self.diagnostic_dir/('error-'+str(time.time_ns())+'.log')).write_bytes(r.stdout+b'\n'+r.stderr)
            raise RuntimeError(reason)
        return r.stdout
    def guest(self,node,action,p=None,file='guest13.py'):
        body=(HERE/file).read_text('utf-8')+'\nmain('+repr(node)+','+repr(action)+','+repr(p or {})+')\n'
        return json.loads(self.raw(node,'sudo -n python3 -',body.encode()))
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--project-root',type=Path,default=Path('D:/College/Uni.3-2/[Infra]_Final_Task'));ap.add_argument('--execute-restore',action='store_true');a=ap.parse_args()
    prior=load(HERE/'results/latest.json') if (HERE/'results/latest.json').is_file() else None
    token='t10-'+dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dt%H%M%S%fz')
    pub=HERE/'results'/token;pub.mkdir(parents=True,exist_ok=False)
    review={'stage':'T10','status':'BLOCKED','started_at_utc':now(),'token':token,'production_overwritten':False,'cloud_changes':False,'destroy_apply':'NOT_EXECUTED','service_rto_seconds':None}
    started=None;r=None;target_started=False;phase='preflight'
    def event(name,**kw):
        v={'at_utc':now(),'event':name,**kw}
        with (pub/'timeline.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(v)+'\n')
        print(json.dumps(v),flush=True)
    try:
        root=a.project_root.resolve(strict=True);r=Remote(root)
        state=root/'local-private/T04/state/full/terraform.tfstate'
        if not state.is_file():raise ValueError('PRESERVED_FULL_STATE_REQUIRED')
        key=Path('C:/workspace/virtualbank-stage9-20261212/local-private/T06-ops/keys/backup-decryption-private.pem')
        if not key.is_file():raise ValueError('BACKUP_DECRYPTION_KEY_REQUIRED')
        sql=(HERE/'invariants.sql').read_text('utf-8')
        samples={n:r.guest(n,'invariants',{'sql':sql},'guest-read.py') for n in ('db1','ops1')}
        iv=samples['db1']['invariants'];errors=('negative_accounts','unbalanced_transfers','bad_ledger_direction','balance_mismatch','missing_request','bad_request')
        if any(iv.get(k)!=0 for k in errors) or iv['total_balance']!=iv['total_opening'] or not samples['db1']['database']['sync']:raise ValueError('PRODUCTION_PREFLIGHT_FAILED')
        if any(d['used_fraction']>=.85 for v in samples.values() for d in v['disks'].values()):raise ValueError('DISK_HEADROOM_REQUIRED')
        save(pub/'preflight.json',samples);event('PREFLIGHT_PASS')
        if not a.execute_restore:review['status']='PREFLIGHT_PASS_NO_RESTORE';return 0
        secure=module(root/'scripts/solid/Deploy-Stage8Services.py','secure_deploy');private=HERE/'local-private'/token;secure.secure_folder(private);r.diagnostic_dir=private
        if prior and Path(prior['review']).is_file():
            old=load(prior['review'])
            if isinstance(old.get('cleanup'),dict) and old['cleanup'].get('stopped') and re.fullmatch(r't10-[0-9]{8}t[0-9]{12}z',old.get('token','')):
                phase='prior-stopped-target-diagnostic'
                diagnostic=r.guest('ops1','diagnose',{'token':old['token']})
                oldtimeline=Path(prior['review']).parent/'timeline.jsonl'
                if oldtimeline.is_file():
                    observed=[json.loads(line) for line in oldtimeline.read_text('utf-8').splitlines() if line.strip()]
                    ready=next((v['at_utc'] for v in observed if v.get('event')=='ISOLATED_DATABASE_READY'),None)
                    diagnostic['controller_ready_at_utc']=ready
                    after=[v for v in diagnostic['lifecycle_events'] if v['event']=='init_complete' and v['at_utc'] and ready and dt.datetime.fromisoformat(v['at_utc'].replace('Z','+00:00'))>dt.datetime.fromisoformat(ready)]
                    diagnostic['init_completed_after_controller_ready']=bool(after)
                    diagnostic['original_pg_restore_stderr']='NOT_RETAINED_CAUSE_NOT_CONFIRMED'
                save(pub/'Prior-Restore-Diagnostic.json',diagnostic)
                review['prior_restore_diagnostic']=diagnostic
                event('PRIOR_STOPPED_TARGET_DIAGNOSED')
        phase='backup-selection'
        started=time.monotonic();event('RESTORE_MEASUREMENT_START')
        picked=r.guest('ops1','backup');receipt=picked['receipt'];save(private/'backup-receipt.json',receipt)
        if receipt.get('status')!='PASS' or (dt.datetime.fromisoformat(picked['cutoff_utc'])-dt.datetime.fromisoformat(receipt['completed_at_utc'])).total_seconds()>1800:raise ValueError('FRESH_BACKUP_REQUIRED')
        phase='live-reference';baseline=r.guest('db1','live');save(private/'live-reference.json',baseline)
        name=receipt['filename']
        if not re.fullmatch(r'vb-[0-9TZ]+\.vbk',name):raise ValueError('BACKUP_NAME')
        phase='backup-download';cipher=private/'recovery.vbk';cipher.write_bytes(r.raw('ops1','sudo -n cat /srv/virtualbank/data/t06-ops/backups/'+name))
        if sha(cipher)!=receipt['encrypted_sha256']:raise ValueError('DOWNLOADED_BACKUP_HASH')
        envelope=module(HERE/'backup-envelope.py','backup_envelope');plain,meta,plainsha=envelope.open_envelope(cipher,key)
        if plainsha!=receipt['plaintext_sha256'] or meta['snapshot']!=receipt['snapshot']:raise ValueError('AUTHENTICATED_BACKUP_MISMATCH')
        save(private/'full-state-preserved.tfstate.json',load(state))
        event('PC_ENCRYPTED_BACKUP_AUTHENTICATED',encrypted_bytes=cipher.stat().st_size)
        phase='isolated-db-prepare';target_started=True;target=r.guest('ops1','prepare',{'token':token});event('ISOLATED_DATABASE_READY',final_postgres_pid1=target.get('final_postgres_pid1'),sql_readiness=target.get('sql_readiness'))
        expected='vb-'+token
        if target['name']!=expected or target['network']!='none' or target['published_ports']:raise ValueError('RESTORE_TARGET_MISMATCH')
        phase='pg-restore';r.raw('ops1','sudo -n docker exec -i -u 999:999 '+expected+' pg_restore --exit-on-error --no-owner --no-acl -U vb_restore -d virtualbank_restore',plain,timeout=240);del plain
        event('PG_RESTORE_COMMAND_PASS');phase='restored-data-verification'
        restored=r.guest('ops1','verify',{'token':token,'sql':sql});save(private/'restored-reference.json',restored)
        vi=restored['invariants'];snap=receipt['snapshot']
        if any(str(vi[k])!=str(snap[k]) for k in ('users','accounts','transfers','ledger_entries','total_balance','total_opening')) or any(vi.get(k)!=0 for k in errors) or vi['total_balance']!=vi['total_opening']:raise ValueError('RESTORED_INVARIANTS_OR_SNAPSHOT_MISMATCH')
        elapsed=time.monotonic()-started
        comparison=metrics(baseline,restored,receipt,baseline['at_utc'])
        final=r.guest('db1','live');save(private/'live-after.json',final)
        stable=baseline['fingerprints']==final['fingerprints']
        review.update(status='ISOLATED_RESTORE_COMPLETE_RECREATION_PENDING',restore_elapsed_seconds=elapsed,restore_rto_scope='Backup selection/download/authentication/container initialization/pg_restore/invariant validation; excludes production service failover.',rpo_observation=comparison,reference_stable_during_restore=stable,restored_invariants=vi,backup_id=receipt['backup_id'],encrypted_backup_sha256=sha(cipher),backup_pc_preserved=True,state_pc_preserved=True,private_key_uploaded=False,plaintext_file_created=False,restored_snapshot_match=True)
        event('ISOLATED_RESTORE_VERIFIED',restore_elapsed_seconds=elapsed,missing_transfers=comparison['missing_reference_transfers'])
        stop=r.guest('ops1','stop',{'token':token});target_started=False;review['isolated_container']=stop
        service=subprocess.run(['node',str(HERE/'verify-final.mjs'),str(r.private),str(pub/'final-https.json')],capture_output=True,timeout=90)
        if service.returncode:raise ValueError('PRODUCTION_HTTPS_POSTCHECK_FAILED')
        review['production_https']='PASS';event('PRODUCTION_HTTPS_PASS')
        return 0
    except Exception as e:
        review['status']='BLOCKED_OR_PARTIAL';review['failed_phase']=phase;review['reason']=str(e) if re.fullmatch('[A-Z0-9_]+',str(e)) else type(e).__name__
        if r and r.error_detail:review['error_detail']=dict(r.error_detail)
        return 2
    finally:
        if target_started and r:
            try:review['cleanup']=r.guest('ops1','stop',{'token':token})
            except Exception:review['cleanup']='MANUAL_CHECK_REQUIRED_PRESERVE_DATA'
        review['finished_at_utc']=now();review['stage13_complete']=False
        save(pub/'Stage13-Execution-Review.json',review);save(HERE/'results/latest.json',{'status':review['status'],'review':str(pub/'Stage13-Execution-Review.json')})
        print(json.dumps({'status':review['status'],'reason':review.get('reason'),'return_only':str(pub/'Stage13-Execution-Review.json')}),flush=True)
if __name__=='__main__':sys.exit(main())
