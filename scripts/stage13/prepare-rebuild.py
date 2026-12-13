"""Read-only creation rehearsal, current quota and local recovery asset verification."""
import argparse
import base64
import datetime as dt
from decimal import Decimal
import hashlib
import hmac
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
HERE=Path(__file__).resolve().parent
NODES={'app1','app2','db1','db2','edge1','ops1'}
def load(p):return json.loads(Path(p).read_text('utf-8-sig'))
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def save(p,v):Path(p).parent.mkdir(parents=True,exist_ok=True);Path(p).write_text(json.dumps(v,ensure_ascii=False,indent=2),'utf-8')
def module(path,name):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def api(command,**args):
    if command not in ('listAccounts','listVirtualMachines','listVolumes','listCapabilities'):raise ValueError('READ_ONLY_API_ALLOWLIST')
    endpoint=os.environ['CLOUDSTACK_API_URL']
    if not endpoint.startswith('https://'):raise ValueError('HTTPS_REQUIRED')
    params={'command':command,'response':'json','apikey':os.environ['CLOUDSTACK_API_KEY'],**{k:str(v) for k,v in args.items()}}
    encoded='&'.join(k+'='+urllib.parse.quote_plus(v) for k,v in sorted(params.items(),key=lambda x:x[0].lower()))
    signature=base64.b64encode(hmac.new(os.environ['CLOUDSTACK_SECRET_KEY'].encode(),encoded.lower().replace('+','%20').encode(),hashlib.sha1).digest()).decode()
    req=urllib.request.Request(endpoint,data=(encoded+'&signature='+urllib.parse.quote_plus(signature)).encode(),method='POST')
    with urllib.request.urlopen(req,timeout=45) as response:body=json.load(response)[command.lower()+'response']
    if body.get('errorcode'):raise ValueError('READ_ONLY_API_DENIED')
    return body
def quota(account):
    if account.get('accounttype')!=0:raise ValueError('PERSONAL_ACCOUNT_REQUIRED')
    out={}
    for key,prefix in [('vm','vm'),('vcpu','cpu'),('ram_mib','memory'),('volumes','volume'),('primary_gib','primarystorage')]:
        values={}
        for suffix in ('limit','total','available'):
            text=str(account.get(prefix+suffix))
            if not re.fullmatch(r'\d+(?:\.\d+)?',text):raise ValueError('FINITE_NUMERIC_QUOTA_REQUIRED')
            values[suffix]=Decimal(text)
        if values['available']>values['limit']-values['total']:raise ValueError('QUOTA_CONFLICT')
        out[key]={k:int(v) if v==int(v) else float(v) for k,v in values.items()}
    return out
def create_audit(plan):
    seen={};disks=set();gates=set()
    for r in plan.get('resource_changes',[]):
        actions=r['change']['actions'];typ=r['type'];after=r['change'].get('after') or {}
        if actions!=['create']:raise ValueError('CREATE_ONLY_REHEARSAL_REQUIRED')
        if typ=='cloudstack_instance':
            n=r.get('index')
            if n not in NODES or n in seen or after.get('expunge') is not False:raise ValueError('CREATION_VM_SCOPE')
            seen[n]=r['address']
        elif typ=='cloudstack_disk':
            n=r.get('index')
            if n not in {'db1','db2','ops1'} or n in disks or after.get('size')!=20:raise ValueError('CREATION_DISK_SCOPE')
            disks.add(n)
        elif typ=='terraform_data':
            if r['name'] not in {'capacity_gate','bootstrap_gate','security_contract'}:raise ValueError('UNEXPECTED_CREATION_GATE')
            gates.add(r['name'])
        else:raise ValueError('UNEXPECTED_CREATION_RESOURCE')
    if set(seen)!=NODES or disks!={'db1','db2','ops1'} or len(gates)!=3:raise ValueError('INCOMPLETE_CREATION_REHEARSAL')
    return {'vm_count':6,'data_disk_count':3,'local_gate_count':3,'addresses':sorted(seen.values())}
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--project-root',type=Path,default=Path('D:/College/Uni.3-2/[Infra]_Final_Task'));a=ap.parse_args()
    public=HERE/'results/Rebuild-Preparation-Review.json';report={'stage':'T10','status':'BLOCKED','cloud_changes':False,'delete_approval_requested':False,'destroy_apply_executed':False};phase='preflight'
    try:
        root=a.project_root.resolve(strict=True);prior=load(HERE/'results/Recreation-Plan-Review.json')
        if prior.get('status')!='DESTROY_PLAN_PREPARED_EXECUTION_BLOCKED_PENDING_REBUILD_RUNBOOK':raise ValueError('REVIEWED_DESTROY_PLAN_REQUIRED')
        if any(os.environ.get(k) for k in os.environ if k.startswith(('TF_CLI_ARGS','TF_LOG')) or k in ('TF_DATA_DIR','TF_WORKSPACE')):raise ValueError('CLEAR_TERRAFORM_ENVIRONMENT_OVERRIDES')
        if any(not os.environ.get(k) for k in ('CLOUDSTACK_API_URL','CLOUDSTACK_API_KEY','CLOUDSTACK_SECRET_KEY')):raise ValueError('EXISTING_CREDENTIALLED_POWERSHELL_REQUIRED')
        state=root/'local-private/T04/state/full/terraform.tfstate'
        if sha(state)!=prior['live_state_sha256'] or sha(prior['private_plan_path'])!=prior['destroy_plan_sha256']:raise ValueError('STATE_OR_REVIEW_PLAN_CHANGED')
        if any(sha(root/'terraform'/name)!=value for name,value in prior['terraform_sources_sha256'].items()):raise ValueError('TERRAFORM_SOURCE_CHANGED')
        run=HERE/'local-private'/('rebuild-'+dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));module(root/'scripts/solid/Deploy-Stage8Services.py','s8').secure_folder(run)
        original=load(state);planner=module(HERE/'prepare-recreation.py','planner');owned=planner.validate_state(original)
        phase='live-quota-and-owned-resource-read'
        body=api('listAccounts',details='resource',listall='false',page=1,pagesize=2);accounts=body.get('account',[])
        if len(accounts)!=1 or body.get('count')!=1:raise ValueError('EXACTLY_ONE_PERSONAL_ACCOUNT_REQUIRED')
        current_quota=quota(accounts[0]);report['quota']=current_quota
        state_instances={i['index_key']:i['attributes'] for r in original['resources'] if r['type']=='cloudstack_instance' for i in r['instances']}
        state_disks={i['index_key']:i['attributes'] for r in original['resources'] if r['type']=='cloudstack_disk' for i in r['instances']}
        observed={};actual={'vm':0,'vcpu':0,'ram_mib':0,'volumes':0,'primary_gib':0}
        for node,expected in state_instances.items():
            rows=api('listVirtualMachines',id=expected['id'],listall='false').get('virtualmachine',[])
            if len(rows)!=1 or rows[0]['id']!=expected['id'] or rows[0].get('state')!='Running':raise ValueError('EXPECTED_OWN_VM_NOT_RUNNING')
            vm=rows[0];tags={v['key']:v['value'] for v in vm.get('tags',[])}
            if tags.get('node')!=node or tags.get('managed_by')!='terraform':raise ValueError('LIVE_OWNERSHIP_MISMATCH')
            actual['vm']+=1;actual['vcpu']+=int(vm['cpunumber']);actual['ram_mib']+=int(vm['memory'])
            vols=api('listVolumes',virtualmachineid=vm['id'],listall='false',page=1,pagesize=100).get('volume',[])
            if any(v.get('virtualmachineid')!=vm['id'] for v in vols):raise ValueError('LIVE_VOLUME_ATTACHMENT_MISMATCH')
            rootvol=[v for v in vols if v.get('type')=='ROOT']
            if len(rootvol)!=1:raise ValueError('ONE_ROOT_VOLUME_REQUIRED')
            if node in state_disks and not any(v['id']==state_disks[node]['id'] for v in vols):raise ValueError('EXPECTED_DATA_DISK_MISSING')
            if len(vols)!=(2 if node in state_disks else 1):raise ValueError('UNEXPECTED_ATTACHED_VOLUME')
            actual['volumes']+=len(vols);actual['primary_gib']+=sum(int(v['size']) for v in vols)//(1024**3)
            observed[node]={'vm_id':vm['id'],'state':vm['state'],'root_volume_id':rootvol[0]['id'],'data_volume_id':state_disks.get(node,{}).get('id')}
        report.update(owned_live_resources=observed,owned_live_capacity=actual)
        phase='local-recovery-assets'
        success=load(HERE/'results/t10-20261212t160506522570z/Stage13-Execution-Review.json');old=root/'local-private/T05/services-a832d26f5cb0'
        backup=HERE/'local-private'/success['token']/'recovery.vbk'
        key=Path('C:/workspace/virtualbank-stage9-20261212/local-private/T06-ops/keys/backup-decryption-private.pem')
        if sha(backup)!=success['encrypted_backup_sha256']:raise ValueError('PRESERVED_PC_BACKUP_HASH_CHANGED')
        plain,meta,plainsha=module(HERE/'backup-envelope.py','envelope').open_envelope(backup,key)
        receipt=load(backup.parent/'backup-receipt.json')
        if plainsha!=receipt['plaintext_sha256'] or meta['snapshot']!=receipt['snapshot']:raise ValueError('PC_BACKUP_AUTHENTICATION_FAILED')
        del plain
        assets=['deployment.json','fixture.json','image-identities.json','owner-password','runtime-password','operations-token','signing-key','pki/ca.crt','pki/ca.key']
        # CA key filename is verified below against the existing local artifact layout.
        assetproof={}
        for name in assets:
            f=old/name
            if not f.is_file():raise ValueError('REQUIRED_LOCAL_RECOVERY_ASSET_MISSING')
            assetproof[name]={'sha256':sha(f),'bytes':f.stat().st_size}
        imageproof={}
        for name,v in load(old/'image-identities.json').items():
            f=old/'images'/v['archive']
            if not f.is_file() or sha(f)!=v['archive_sha256']:raise ValueError('PINNED_IMAGE_ARCHIVE_NOT_PRESERVED')
            imageproof[name]={'id':v['id'],'archive_sha256':v['archive_sha256'],'bytes':f.stat().st_size}
        save(run/'local-assets-private.json',assetproof);shutil.copyfile(state,run/'original-full-state.json')
        report['recovery_assets']={'authenticated_pc_backup':True,'decryption_key_local':True,'pki_credentials_fixture_present':True,'pinned_images':imageproof,'source_service_manifest_preserved':True,'local_assets_private_manifest_sha256':sha(run/'local-assets-private.json')}
        phase='creation-plan-rehearsal'
        code=run/'terraform';code.mkdir()
        for f in (root/'terraform').iterdir():
            if f.suffix=='.tf' or f.name=='.terraform.lock.hcl':shutil.copyfile(f,code/f.name)
        # A scenario input is explicitly projected. It must NEVER be applied as a current quota fact.
        available={k:int(v['available']) for k,v in current_quota.items()}
        projected={k:available[k]+actual[k] for k in actual}
        scenario=run/'post-destroy-projection.tfvars.json';save(scenario,{'remaining':projected,'existing_owned_capacity':{k:0 for k in actual}})
        variables=root/'local-private/T04/full-inputs/20261212T072643053Z/actual-full.tfvars.json';bootstrap=root/'local-private/T04/bootstrap/full-standalone/bootstrap.auto.tfvars.json'
        plan=run/'creation-rehearsal.tfplan'
        def tf(args,label,ok=(0,)):
            r=subprocess.run(['terraform','-chdir='+str(code),*args],capture_output=True,timeout=600)
            (run/(label+'.private.log')).write_bytes(r.stdout+r.stderr)
            if r.returncode not in ok:raise ValueError('CREATION_REHEARSAL_'+label.upper()+'_FAILED')
            return r
        tf(['init','-reconfigure','-input=false','-no-color','-lockfile=readonly','-backend-config=path='+str(run/'empty-state.tfstate')],'init')
        tf(['validate','-no-color'],'validate')
        tf(['plan','-refresh=false','-input=false','-no-color','-detailed-exitcode','-var-file='+str(variables),'-var-file='+str(bootstrap),'-var-file='+str(scenario),'-out='+str(plan)],'plan',(0,2))
        raw=json.loads(tf(['show','-json',str(plan)],'show').stdout);audited=create_audit(raw)
        if sha(state)!=prior['live_state_sha256']:raise ValueError('LIVE_STATE_CHANGED_DURING_PREPARATION')
        reserve=int(load(variables).get('storage_reserve_gib',40))
        fits=all(available[k]>=actual[k]+(reserve if k=='primary_gib' else 0) for k in actual)
        report.update(status='CREATION_REHEARSAL_AND_ASSET_VERIFICATION_COMPLETE_EXECUTION_PENDING',current_available=available,post_destroy_quota_projection=projected,quota_projection_is_actual=False,second_full_stack_fits_current_numeric_quota=fits,creation_plan=audited,creation_plan_sha256=sha(plan),terraform_sources_unchanged=True,rebuild_runbook_status='DESIGN_PENDING_FINALIZE_WITH_CURRENT_QUOTA_AND_IP_BEHAVIOR',required_before_delete=['Freeze writes and refresh final PC backup; latest backup here is a verified historical recovery checkpoint.','Confirm expunge=false reclamation/quota behavior or choose an isolated reproduction after explicit scope decision.','Finalize executable creation/runtime/new host-key/IP/PKI/firewall/DB restore/replication checks.','Prepare actual backend destroy plan, explicit target/backup/recovery review, then user approval.'],important='Creation plan is a rehearsal using hypothetical fully reclaimed quota. Never apply this empty-state rehearsal plan. No original infrastructure changed.')
        return 0
    except Exception as e:
        report['failed_phase']=phase;message=str(e);report['reason']=message if re.fullmatch('[A-Z0-9_]+',message) else type(e).__name__;return 2
    finally:
        report['checked_at_utc']=dt.datetime.now(dt.timezone.utc).isoformat();save(public,report)
        print(json.dumps({'status':report['status'],'reason':report.get('reason'),'return_only':str(public)}))
if __name__=='__main__':sys.exit(main())
