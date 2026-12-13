"""T10 reviewed full Terraform destroy/recreate, with explicitly reviewed residue expunge.
Prepare is read-only. Every mutating phase requires its exact approval hash.
"""
import argparse
import base64
import datetime as dt
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import uuid
import importlib.util
HERE=Path(__file__).resolve().parent
def mod(file,name):
    s=importlib.util.spec_from_file_location(name,HERE/file);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
rb=mod('prepare-rebuild.py','cycle_rb');old=mod('run-stage13.py','cycle_old');pl=mod('prepare-recreation.py','cycle_pl')
load=rb.load;save=rb.save;sha=rb.sha
NODES={'db1':'db','db2':'db','edge1':'edge','ops1':'ops','app1':'app','app2':'app'}
def now():return dt.datetime.now(dt.timezone.utc).isoformat()
def require_hash(value,actual):
    if not re.fullmatch('[0-9a-f]{64}',value or '') or value!=actual:raise ValueError('EXACT_APPROVAL_HASH_REQUIRED')
def allow_expunge(vmid,rows,old_ids,destroy_done):
    if not destroy_done or vmid not in old_ids:raise ValueError('EXPUNGE_ONLY_REVIEWED_OLD_ID_AFTER_DESTROY')
    if not rows:return False
    if len(rows)!=1 or rows[0]['id']!=vmid or rows[0].get('state')!='Destroyed':raise ValueError('EXPUNGE_ONLY_CAPTURED_DESTROYED_VM')
    return True
def grant_sql(password):
    if not re.fullmatch('[A-Za-z0-9_-]{32,128}',password):raise ValueError('RUNTIME_PASSWORD_FORMAT')
    return "BEGIN; CREATE ROLE vb_runtime LOGIN PASSWORD '"+password+"' NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION; REVOKE ALL ON SCHEMA virtualbank FROM PUBLIC; REVOKE CREATE ON SCHEMA public FROM PUBLIC; GRANT USAGE ON SCHEMA virtualbank TO vb_runtime; GRANT SELECT ON virtualbank.users,virtualbank.accounts,virtualbank.transfers,virtualbank.transfer_requests,virtualbank.ledger_entries,virtualbank.products TO vb_runtime; GRANT UPDATE(balance) ON virtualbank.accounts TO vb_runtime; GRANT INSERT ON virtualbank.transfers,virtualbank.transfer_requests,virtualbank.ledger_entries TO vb_runtime; GRANT UPDATE(outcome,transfer_id,error_code,response_json) ON virtualbank.transfer_requests TO vb_runtime; GRANT USAGE ON ALL SEQUENCES IN SCHEMA virtualbank TO vb_runtime; ALTER FUNCTION virtualbank.synchronous_replica_ready() OWNER TO vb_owner; REVOKE ALL ON FUNCTION virtualbank.synchronous_replica_ready() FROM PUBLIC; GRANT EXECUTE ON FUNCTION virtualbank.synchronous_replica_ready() TO vb_runtime; COMMIT;"
class Cycle:
    def __init__(self,root,run):
        self.root=root;self.run=run;self.code=run/'terraform';self.context=run/'context.json';self.phase=load(self.context) if self.context.is_file() else {};self.state=root/'local-private/T04/state/full/terraform.tfstate'
        self.inputs=['-var-file='+str(root/'local-private/T04/full-inputs/20261212T072643053Z/actual-full.tfvars.json'),'-var-file='+str(root/'local-private/T04/bootstrap/full-standalone/bootstrap.auto.tfvars.json')]
    def event(self,event,**values):
        v={'at_utc':now(),'event':event,**values}
        with (self.run/'timeline.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(v)+'\n')
        print(json.dumps(v),flush=True)
    def persist(self):save(self.context,self.phase)
    def tf(self,args,label,acceptable=(0,)):
        # Raw provider output may include boot material; it stays in the protected run.
        log=self.run/(label+'.private.log')
        with log.open('wb') as f:
            process=subprocess.Popen(['terraform','-chdir='+str(self.code),*args],stdout=f,stderr=subprocess.STDOUT)
            start=time.monotonic();last=0
            while process.poll() is None:
                if time.monotonic()-start>2400:
                    process.terminate();process.wait(timeout=15);raise ValueError('TERRAFORM_PHASE_TIMEOUT_INSPECT_PARTIAL_STATE')
                if time.monotonic()-last>25:self.event('TERRAFORM_RUNNING',phase=label,elapsed_s=round(time.monotonic()-start));last=time.monotonic()
                time.sleep(.2)
        if process.returncode not in acceptable:raise ValueError('TERRAFORM_'+label.upper()+'_FAILED_INSPECT_PRIVATE_LOG')
        return log
    def show(self,plan,label):return load(self.tf(['show','-json',str(plan)],label))
    def check_sources(self):
        identity=hashlib.sha256((os.environ['CLOUDSTACK_API_URL']+'\n'+os.environ['CLOUDSTACK_API_KEY']).encode()).hexdigest()
        if identity!=self.phase['api_identity_sha256']:raise ValueError('API_ACCOUNT_OR_ENDPOINT_CHANGED')
        for name,value in self.phase.get('pilot_state_hashes',{}).items():
            if sha(Path(name))!=value:raise ValueError('PILOT_STATE_CHANGED_OUTSIDE_SCOPE')
        for name,value in self.phase.get('recovery_input_hashes',{}).items():
            if sha(Path(name))!=value:raise ValueError('RECOVERY_INPUT_OR_PINNED_ASSET_CHANGED')
        for name,value in self.phase['source_hashes'].items():
            if sha(self.code/name)!=value or sha(self.root/'terraform'/name)!=value:raise ValueError('CODE_CHANGED_SINCE_REVIEW')
        for name,value in self.phase['tool_hashes'].items():
            if sha(HERE/name)!=value:raise ValueError('CYCLE_TOOL_CHANGED_REPREPARE')
    def prepare(self):
        prior=load(HERE/'results/Reclaim-Capability-Review.json')
        if prior.get('capabilities',{}).get('user_expunge_recover_allowed') is not True or not prior.get('patched_archive_matches_both_live_apps'):raise ValueError('CAPABILITY_AND_CURRENT_IMAGE_PROOF_REQUIRED')
        self.code.mkdir()
        for f in (self.root/'terraform').iterdir():
            if f.suffix=='.tf' or f.name=='.terraform.lock.hcl':shutil.copyfile(f,self.code/f.name)
        identities=pl.validate_state(load(self.state));shutil.copyfile(self.state,self.run/'original-state.json')
        self.phase={'stage':'T10','root':str(self.root),'prepared_at_utc':now(),'api_identity_sha256':hashlib.sha256((os.environ['CLOUDSTACK_API_URL']+'\n'+os.environ['CLOUDSTACK_API_KEY']).encode()).hexdigest(),'source_hashes':{f.name:sha(f) for f in self.code.glob('*.tf')},'tool_hashes':{f.relative_to(HERE).as_posix():sha(f) for f in [*HERE.glob('*.py'),*HERE.glob('*.ps1'),*HERE.glob('*.sql'),*list((HERE/'cycle-assets').glob('*'))] if f.is_file()},'initial_state_sha256':sha(self.state),'destroy_done':False,'new_apply_done':False}
        pilots=[self.root/'local-private/T04/state/pilot/terraform.tfstate',self.root/'local-private/T04/ssh-recovery/project/local-private/T04/state/pilot/terraform.tfstate']
        self.phase['pilot_state_hashes']={str(p):sha(p) for p in pilots if p.is_file()}
        services=self.root/'local-private/T05/services-a832d26f5cb0';ops=Path('C:/workspace/virtualbank-stage9-20261212/local-private/T06-ops')
        paths=[services/n for n in ('deployment.json','fixture.json','image-identities.json','owner-password','runtime-password','operations-token','signing-key','pki/ca.crt','pki/ca.key')]
        paths += [services/'images'/v['archive'] for v in load(services/'image-identities.json').values()]
        patch=load(ops/'repair-manifest.json')
        if sha(ops/'patched-app.tar.gz')!=patch['archive_sha256']:raise ValueError('CURRENT_APP_ARCHIVE_HASH')
        paths += [ops/'repair-manifest.json',ops/'patched-app.tar.gz',ops/'backup-public.pem',ops/'keys/backup-decryption-private.pem']
        paths += [self.root/'scripts/solid'/n for n in ('Deploy-Stage8Services.py','Guest-Stage8Services.py','render.py','deploy-role.sh')]
        paths += [Path(x.split('=',1)[1]) for x in self.inputs]
        override=load(paths[-1])
        paths += [Path(override[n]) for n in ('bootstrap_user_data_file','bootstrap_receipt_file')]
        bootstrap=load(Path(override['bootstrap_receipt_file']));evidence=bootstrap.get('pilot_runtime_evidence',{}).get('evidence_file')
        if evidence:paths.append(Path(evidence))
        self.phase['recovery_input_hashes']={str(p):sha(p) for p in paths}
        self.tf(['init','-reconfigure','-input=false','-no-color','-lockfile=readonly','-backend-config=path='+str(self.state)],'init')
        self.tf(['validate','-no-color'],'validate')
        normal=self.run/'normal.tfplan';self.tf(['plan','-input=false','-no-color','-detailed-exitcode',*self.inputs,'-out='+str(normal)],'normal_plan',(0,2))
        changes=[r for r in self.show(normal,'normal_show').get('resource_changes',[]) if r['change']['actions']!=['no-op']]
        if changes:raise ValueError('NORMAL_PLAN_DRIFT_MUST_BE_RESOLVED')
        plan=self.run/'destroy.tfplan';self.tf(['plan','-destroy','-input=false','-no-color','-detailed-exitcode',*self.inputs,'-out='+str(plan)],'destroy_plan',(0,2))
        targets=pl.validate_plan(self.show(plan,'destroy_show'),identities)
        if sha(self.state)!=self.phase['initial_state_sha256']:raise ValueError('LIVE_STATE_CHANGED')
        self.phase['destroy_plan_sha256']=sha(plan);self.phase['old_vm_ids']=[v['id'] for v in targets if v['address'].startswith('cloudstack_instance')];self.persist()
        review={'status':'CYCLE_PREPARED_FOR_EXPLICIT_REVIEW','run':str(self.run),'approval_hash':sha(plan),'targets':targets,'same_terraform_sources':self.phase['source_hashes'],'backend':'Existing D: full Terraform state; phase execution updates state, original source files remain unchanged.','cloud_changes':False,'freeze_begin_action':'Stops Edge and both apps, then takes authenticated PC backup and performs another isolated restore. No infrastructure deletion in Begin.','destroy_action':'Terraform applies exactly the saved full destroy plan. If old VMs remain Destroyed, explicitly scoped expungeVirtualMachine finalizes ONLY those six captured old IDs.','recovery':'Pinned current patched app + PostgreSQL + HAProxy, preserved original CA/credentials/fixture, fresh data-only restore and runtime grants, regenerate IP-bound TLS/firewalls, synchronous standby, ops backup/monitoring, real HTTPS business checks.','irreversible':'Data volumes and six original VM root volumes are lost after full removal/expunge. PC ciphertext/key are the recovery source; old VM rollback cannot be promised.','creation':'After quota actually returns, create-only plan is generated and presented for a separate exact-hash review. Never apply the projected-quota rehearsal.','host_keys':'New VM IDs/IPs and scanned host-key fingerprints require separate review before trusting new SSH keys.','estimated_duration':'Not measured; quota return, package installation and VM provisioning can delay recovery.','requirements':['No concurrent Terraform/deployment/load writers.','User verifies target IDs and downtime/irreversible removal scope before Begin or Destroy.','Final backup and isolated restore must pass before Destroy.','The exact six sources are used across destroy and create; no expunge flag/source edit.','Partial apply is inspected, never blindly rerun.'],'terraform_data_gates':'Destroy additionally removes the three local terraform_data gates.','unsupported_cleanup_reason':'Terraform instance resource is already removed from state after expunge=false destroy; the user-authorized follow-up expunge finalizes captured residue IDs, creates no manual infrastructure.'}
        save(HERE/'results/Cycle-Approval-Review.json',review);self.event('CYCLE_REVIEW_READY',approval_hash=sha(plan))
    def remote(self):
        r=old.Remote(self.root);r.diagnostic_dir=self.run;return r
    def backup(self):
        r=self.remote();self.event('MAINTENANCE_STARTED');self.phase['maintenance_started_at_utc']=now();self.persist()
        for n in ('edge1','app1','app2'):
            role=NODES[n];r.raw(n,'sudo -n docker compose -f /opt/virtualbank/t05/vb-t05-a832d26f5cb0/'+n+'/compose.yaml stop '+role,timeout=90)
            self.phase.setdefault('stopped_nodes',[]).append(n);self.persist()
        self.phase['writers_stopped']=True;self.persist();self.event('WRITERS_STOPPED')
        # No clients remain writing. DB1 and synchronous DB2 continue running for the final backup.
        raw=r.raw('ops1','sudo -n python3 /opt/virtualbank/t06/ops-v1/Stage9Ops.py backup',timeout=360)
        receipt=json.loads(raw.decode().strip().splitlines()[-1]);save(self.run/'final-backup-receipt.json',receipt)
        if receipt.get('status')!='PASS' or not re.fullmatch(r'vb-[0-9TZ]+\.vbk',receipt.get('filename','')):raise ValueError('FINAL_BACKUP_FAILED')
        cipher=self.run/'final-recovery.vbk';cipher.write_bytes(r.raw('ops1','sudo -n cat /srv/virtualbank/data/t06-ops/backups/'+receipt['filename']))
        if sha(cipher)!=receipt['encrypted_sha256']:raise ValueError('FINAL_BACKUP_HASH')
        plain,meta,plainsha=self.decrypt(cipher)
        if plainsha!=receipt['plaintext_sha256'] or meta['snapshot']!=receipt['snapshot']:raise ValueError('FINAL_AUTHENTICATED_SNAPSHOT')
        reference=r.guest('db1','live');save(self.run/'final-reference.json',reference)
        token='t10-'+dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dt%H%M%S%fz');self.phase['isolated_token']=token;self.persist()
        try:
            r.guest('ops1','prepare',{'token':token})
            r.raw('ops1','sudo -n docker exec -i -u 999:999 vb-'+token+' pg_restore --exit-on-error --no-owner --no-acl -U vb_restore -d virtualbank_restore',plain,timeout=300);del plain
            restored=r.guest('ops1','verify',{'token':token,'sql':(HERE/'invariants.sql').read_text('utf-8')})
            self.validate_restored(restored,receipt,reference)
        finally:
            try:r.guest('ops1','stop',{'token':token});self.phase['isolated_container_stopped']=True
            except Exception:self.phase['isolated_container_stopped']=False
            self.persist()
        if not self.phase['isolated_container_stopped']:raise ValueError('ISOLATED_TARGET_STOP_REQUIRES_INSPECTION')
        self.phase.update(final_backup_verified=True,final_backup_at_utc=now(),final_cipher_sha256=sha(cipher),final_reference_sha256=sha(self.run/'final-reference.json'));self.persist()
        save(HERE/'results/Cycle-Final-Backup-Review.json',{'status':'FROZEN_FINAL_BACKUP_AND_RESTORE_PASS','run':str(self.run),'backup_snapshot':receipt['snapshot'],'invariants':restored['invariants'],'ciphertext_sha256':sha(cipher),'same_table_fingerprints':True,'destroy_executed':False,'maintenance_started_at_utc':self.phase['maintenance_started_at_utc'],'next':'Review final backup. Destroy is a separate explicit action; services are currently stopped. Abort may resume them before deletion.'});self.event('FINAL_BACKUP_RESTORE_PASS')
    def decrypt(self,path):
        key=Path('C:/workspace/virtualbank-stage9-20261212/local-private/T06-ops/keys/backup-decryption-private.pem')
        return mod('backup-envelope.py','cycle_envelope').open_envelope(path,key)
    def validate_restored(self,restored,receipt,reference):
        iv=restored['invariants'];errors=('negative_accounts','unbalanced_transfers','bad_ledger_direction','balance_mismatch','missing_request','bad_request')
        if any(iv.get(k)!=0 for k in errors) or iv['total_balance']!=iv['total_opening']:raise ValueError('RESTORED_INVARIANTS')
        if any(str(iv[k])!=str(receipt['snapshot'][k]) for k in ('users','accounts','transfers','ledger_entries','total_balance','total_opening')):raise ValueError('RESTORED_SNAPSHOT_COUNTS')
        if set(restored['transfer_ids'])!=set(reference['transfer_ids']) or restored['fingerprints']!=reference['fingerprints']:raise ValueError('RESTORED_REFERENCE_DATA_MISMATCH')
    def check_final_backup(self):
        if not self.phase.get('writers_stopped') or not self.phase.get('final_backup_verified'):raise ValueError('FROZEN_FINAL_VERIFIED_BACKUP_REQUIRED')
        if sha(self.run/'final-recovery.vbk')!=self.phase['final_cipher_sha256'] or sha(self.run/'final-reference.json')!=self.phase['final_reference_sha256']:raise ValueError('FINAL_BACKUP_CHANGED')
        self.decrypt(self.run/'final-recovery.vbk')
    def destroy(self):
        self.check_final_backup()
        if self.phase.get('destroy_attempted'):raise ValueError('DESTROY_ALREADY_ATTEMPTED_INSPECT_STATE_NO_BLIND_RETRY')
        if sha(self.state)!=self.phase['initial_state_sha256'] or sha(self.run/'destroy.tfplan')!=self.phase['destroy_plan_sha256']:raise ValueError('EXACT_STATE_AND_PLAN_CHANGED')
        if (dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(self.phase['final_backup_at_utc'])).total_seconds()>1800:raise ValueError('FINAL_BACKUP_REVIEW_EXPIRED_ABORT_AND_REFRESH')
        # Recheck no direct writer resumed since Begin.
        r=self.remote()
        for n in ('edge1','app1','app2'):
            active=r.raw(n,'sudo -n docker compose -f /opt/virtualbank/t05/vb-t05-a832d26f5cb0/'+n+'/compose.yaml ps --status running -q '+NODES[n]).decode().strip()
            if active:raise ValueError('WRITER_RESTARTED_ABORT_DELETE')
        if r.guest('db1','live')['fingerprints']!=load(self.run/'final-reference.json')['fingerprints']:raise ValueError('DATABASE_CHANGED_AFTER_FINAL_BACKUP')
        self.phase['destroy_attempted']=True;self.persist();self.event('PRE_DESTROY_QUIESCE_STARTED')
        for node in ('ops1','db1','db2','app1','app2','edge1'):
            body=(HERE/'quiesce-delete.py').read_text('utf-8')+'\nmain('+repr(node)+')\n'
            proof=json.loads(r.raw(node,'sudo -n python3 -',body.encode(),timeout=180));self.event('OLD_NODE_QUIESCED',**proof)
        self.event('TERRAFORM_DESTROY_STARTED')
        self.tf(['apply','-input=false','-no-color',str(self.run/'destroy.tfplan')],'destroy_apply')
        remaining=[x for x in load(self.state).get('resources',[]) if x.get('mode','managed')=='managed']
        if remaining:raise ValueError('POST_DESTROY_STATE_NOT_EMPTY')
        self.phase['destroy_done']=True;self.persist();self.event('TERRAFORM_DESTROY_COMPLETE')
    def expunge(self):
        if not self.phase.get('destroy_done'):raise ValueError('SUCCESSFUL_TERRAFORM_DESTROY_REQUIRED')
        completed=self.phase.setdefault('expunged_old_ids',[])
        for vmid in self.phase['old_vm_ids']:
            if vmid in completed:continue
            rows=rb.api('listVirtualMachines',id=vmid,listall='false').get('virtualmachine',[])
            if not allow_expunge(vmid,rows,self.phase['old_vm_ids'],self.phase.get('destroy_done')):completed.append(vmid);self.persist();continue
            self.event('CAPTURED_OLD_VM_EXPUNGE_STARTED',vm_id=vmid)
            # This is the sole cloud mutation API. The ID cannot come from arbitrary user input.
            if vmid not in self.phase.get('expunge_jobs',{}):
                params={'command':'expungeVirtualMachine','id':vmid,'response':'json','apikey':os.environ['CLOUDSTACK_API_KEY']}
                encoded='&'.join(k+'='+urllib.parse.quote_plus(v) for k,v in sorted(params.items(),key=lambda x:x[0].lower()))
                sig=base64.b64encode(hmac.new(os.environ['CLOUDSTACK_SECRET_KEY'].encode(),encoded.lower().replace('+','%20').encode(),hashlib.sha1).digest()).decode()
                req=urllib.request.Request(os.environ['CLOUDSTACK_API_URL'],data=(encoded+'&signature='+urllib.parse.quote_plus(sig)).encode(),method='POST')
                with urllib.request.urlopen(req,timeout=60) as response:body=json.load(response)['expungevirtualmachineresponse']
                if body.get('errorcode') or not body.get('jobid'):raise ValueError('EXPUNGE_API_FAILED_INSPECT_RESIDUE')
                self.phase.setdefault('expunge_jobs',{})[vmid]=body['jobid'];self.persist()
            end=time.monotonic()+600
            while rb.api('listVirtualMachines',id=vmid,listall='false').get('virtualmachine',[]):
                if time.monotonic()>end:raise ValueError('EXPUNGE_PENDING_NO_AUTOMATIC_RETRY')
                time.sleep(10)
            completed.append(vmid);self.persist();self.event('CAPTURED_OLD_VM_REMOVED',vm_id=vmid)
    def create_plan(self):
        if not self.phase.get('destroy_done'):raise ValueError('DESTROY_REQUIRED_BEFORE_ACTUAL_CREATE_PLAN')
        body=rb.api('listAccounts',details='resource',listall='false',page=1,pagesize=2);rows=body.get('account',[])
        if len(rows)!=1:raise ValueError('OWN_QUOTA_REQUIRED')
        available={k:int(v['available']) for k,v in rb.quota(rows[0]).items()}
        required={'vm':6,'vcpu':11,'ram_mib':22528,'volumes':9,'primary_gib':200}
        if any(available[k]<n for k,n in required.items()):raise ValueError('ACTUAL_QUOTA_NOT_RETURNED_WAIT_OR_CONTACT_ADMIN')
        inputs=self.run/'actual-create-inputs.tfvars.json';save(inputs,{'remaining':available,'existing_owned_capacity':{k:0 for k in available}})
        plan=self.run/'create.tfplan';self.tf(['plan','-input=false','-no-color','-detailed-exitcode',*self.inputs,'-var-file='+str(inputs),'-out='+str(plan)],'create_plan',(0,2))
        audit=rb.create_audit(self.show(plan,'create_show'));self.phase['create_plan_sha256']=sha(plan);self.persist()
        save(HERE/'results/Cycle-Create-Review.json',{'status':'ACTUAL_CREATE_PLAN_READY_FOR_REVIEW','run':str(self.run),'approval_hash':sha(plan),'actual_remaining':available,'targets':audit,'same_terraform_sources':self.phase['source_hashes'],'apply_executed':False});self.event('ACTUAL_CREATE_PLAN_READY',approval_hash=sha(plan))
    def apply_create(self):
        if self.phase.get('create_attempted'):raise ValueError('CREATE_ALREADY_ATTEMPTED_INSPECT_PARTIAL_STATE')
        if not self.phase.get('destroy_done') or sha(self.run/'create.tfplan')!=self.phase.get('create_plan_sha256'):raise ValueError('ACTUAL_CREATE_PLAN_REQUIRED')
        self.phase['create_attempted']=True;self.persist();self.tf(['apply','-input=false','-no-color',str(self.run/'create.tfplan')],'create_apply');self.phase['new_apply_done']=True;self.persist();self.event('TERRAFORM_CREATE_COMPLETE')
    def abort(self):
        if self.phase.get('destroy_attempted'):raise ValueError('ABORT_RESTART_FORBIDDEN_AFTER_DESTROY_ATTEMPT')
        r=self.remote()
        for n in ('app1','app2','edge1'):r.raw(n,'sudo -n docker compose -f /opt/virtualbank/t05/vb-t05-a832d26f5cb0/'+n+'/compose.yaml start '+NODES[n],timeout=90)
        self.phase['writers_stopped']=False;self.phase['stopped_nodes']=[];self.phase['final_backup_verified']=False;self.persist();self.event('BEFORE_DELETE_ABORT_SERVICES_RESTARTED')
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('action',choices=['prepare','begin','destroy','reclaim-plan','create','inspect','restore','abort']);ap.add_argument('--project-root',type=Path,default=Path('D:/College/Uni.3-2/[Infra]_Final_Task'));ap.add_argument('--approval',default='');ap.add_argument('--run',type=Path);a=ap.parse_args()
    report={'stage':'T10','action':a.action,'status':'BLOCKED','stage13_complete':False};cycle=None;lock=None
    try:
        root=a.project_root.resolve(strict=True)
        if any(os.environ.get(k) for k in os.environ if k.startswith(('TF_LOG','TF_CLI_ARGS')) or k in ('TF_DATA_DIR','TF_WORKSPACE')):raise ValueError('CLEAR_TERRAFORM_ENVIRONMENT_OVERRIDES')
        if any(not os.environ.get(k) for k in ('CLOUDSTACK_API_URL','CLOUDSTACK_API_KEY','CLOUDSTACK_SECRET_KEY')):raise ValueError('EXISTING_CREDENTIALLED_POWERSHELL_REQUIRED')
        if not os.environ['CLOUDSTACK_API_URL'].startswith('https://'):raise ValueError('HTTPS_API_REQUIRED')
        runtime=rb.module(root/'scripts/solid/Deploy-Stage8Services.py','runtime_secure')
        if a.action=='prepare':
            run=HERE/'local-private'/('cycle-'+dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));runtime.secure_folder(run)
        else:run=(a.run or Path(load(HERE/'results/Cycle-Approval-Review.json')['run'])).resolve(strict=True)
        if run.parent!=(HERE/'local-private').resolve() or not run.name.startswith('cycle-'):raise ValueError('OWN_CYCLE_PATH_REQUIRED')
        lock=(run/'cycle.lock').open('a+b');lock.seek(0)
        if os.name=='nt':
            import msvcrt
            if lock.read(1)==b'':lock.write(b'0');lock.flush()
            lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        cycle=Cycle(root,run)
        if a.action=='prepare':cycle.prepare()
        else:
            cycle.check_sources()
            if a.action in ('begin','destroy','reclaim-plan','abort'):require_hash(a.approval,cycle.phase['destroy_plan_sha256'])
            if a.action=='create':require_hash(a.approval,cycle.phase.get('create_plan_sha256'))
            if a.action=='begin':
                if cycle.phase.get('destroy_attempted') or cycle.phase.get('writers_stopped'):raise ValueError('MAINTENANCE_ALREADY_STARTED_INSPECT_OR_ABORT')
                cycle.backup()
            elif a.action=='destroy':cycle.destroy()
            elif a.action=='reclaim-plan':cycle.expunge();cycle.create_plan()
            elif a.action=='create':cycle.apply_create()
            elif a.action=='abort':cycle.abort()
            else:
                recovery=mod('recover-cycle.py','cycle_recovery')
                if a.action=='inspect':recovery.inspect(cycle)
                elif a.action=='restore':require_hash(a.approval,cycle.phase.get('new_host_keys_sha256'));recovery.restore(cycle)
        report.update(status='PHASE_COMPLETE',run=str(run),destroy_done=cycle.phase.get('destroy_done',False),new_apply_done=cycle.phase.get('new_apply_done',False))
        return 0
    except Exception as e:
        report['reason']=str(e) if re.fullmatch('[A-Z0-9_]+',str(e)) else type(e).__name__
        if cycle:report.update(run=str(cycle.run),destroy_attempted=cycle.phase.get('destroy_attempted',False),writers_stopped=cycle.phase.get('writers_stopped',False),stopped_nodes=cycle.phase.get('stopped_nodes',[]))
        return 2
    finally:
        if lock:lock.close()
        save(HERE/'results/Cycle-Last-Action.json',report)
        names={'prepare':'Cycle-Approval-Review.json','begin':'Cycle-Final-Backup-Review.json','reclaim-plan':'Cycle-Create-Review.json','inspect':'Cycle-New-Hosts-Review.json','restore':'Cycle-Service-Review.json'}
        target=HERE/'results'/(names.get(a.action,'Cycle-Last-Action.json') if report['status']=='PHASE_COMPLETE' else 'Cycle-Last-Action.json')
        print(json.dumps({'status':report['status'],'reason':report.get('reason'),'return_only':str(target)}))
if __name__=='__main__':sys.exit(main())
