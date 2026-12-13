"""Read-only full destroy plan from a private state copy. Never applies a plan."""
import argparse
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
HERE=Path(__file__).resolve().parent
def load(p):return json.loads(Path(p).read_text('utf-8-sig'))
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,v):Path(p).parent.mkdir(parents=True,exist_ok=True);Path(p).write_text(json.dumps(v,indent=2,ensure_ascii=False),'utf-8')
def validate_state(state):
    expected={'cloudstack_instance':{'app1','app2','db1','db2','edge1','ops1'},'cloudstack_disk':{'db1','db2','ops1'}}
    seen={k:set() for k in expected};identities={}
    for resource in state['resources']:
        typ=resource['type']
        if typ=='terraform_data':continue
        if typ not in expected:raise ValueError('UNEXPECTED_STATE_RESOURCE')
        for instance in resource['instances']:
            node=instance.get('index_key');attr=instance['attributes'];tags=attr.get('tags',{})
            if node not in expected[typ] or tags.get('node')!=node or tags.get('managed_by')!='terraform' or tags.get('purpose')!='synthetic-bank-lab':raise ValueError('OWNERSHIP_TAGS_REQUIRED')
            seen[typ].add(node);identities[(typ,resource['name'],node)]=attr['id']
    if seen!=expected:raise ValueError('EXPECTED_FULL_STATE_REQUIRED')
    return identities
def validate_plan(plan,ids):
    rows=[];seen=set()
    for r in plan.get('resource_changes',[]):
        actions=r['change']['actions']
        if actions==['no-op']:continue
        if actions!=['delete']:raise ValueError('DESTROY_ONLY_PLAN_REQUIRED')
        typ=r['type']
        if typ=='terraform_data':continue
        key=(typ,r['name'],r.get('index'));before=r['change'].get('before',{})
        if key not in ids or before.get('id')!=ids[key]:raise ValueError('PLAN_IDENTITY_CHANGED')
        seen.add(key);rows.append({'address':r['address'],'action':'delete','id':before['id'],'data_loss':typ=='cloudstack_disk'})
    if seen!=set(ids):raise ValueError('MISSING_FULL_DESTROY_TARGETS')
    return rows
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--project-root',type=Path,default=Path('D:/College/Uni.3-2/[Infra]_Final_Task'));p.add_argument('--restore-review',type=Path,required=True);a=p.parse_args()
    run=HERE/'local-private'/('plan-'+dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));run.mkdir(parents=True,exist_ok=False)
    report={'stage':'T10','status':'BLOCKED','cloud_changes':False,'destroy_apply_executed':False}
    public=HERE/'results/Recreation-Plan-Review.json'
    try:
        restore=load(a.restore_review)
        if restore.get('status')!='ISOLATED_RESTORE_COMPLETE_RECREATION_PENDING' or not restore.get('backup_pc_preserved') or not restore.get('restored_snapshot_match') or restore.get('production_https')!='PASS':raise ValueError('SUCCESSFUL_RESTORE_REVIEW_REQUIRED')
        if any(os.environ.get(k) for k in os.environ if k.startswith('TF_CLI_ARGS') or k.startswith('TF_LOG')):raise ValueError('CLEAR_TERRAFORM_INJECTION_AND_DEBUG_ENV')
        if any(not os.environ.get(k) for k in ('CLOUDSTACK_API_URL','CLOUDSTACK_API_KEY','CLOUDSTACK_SECRET_KEY')):raise ValueError('EXISTING_CREDENTIALLED_POWERSHELL_REQUIRED')
        root=a.project_root.resolve(strict=True)
        protect=importlib.util.spec_from_file_location('s8',root/'scripts/solid/Deploy-Stage8Services.py');m=importlib.util.module_from_spec(protect);protect.loader.exec_module(m);m.secure_folder(run)
        state=root/'local-private/T04/state/full/terraform.tfstate';state_hash=sha(state);ids=validate_state(load(state))
        code=run/'terraform';code.mkdir()
        for f in (root/'terraform').iterdir():
            if f.suffix=='.tf' or f.name=='.terraform.lock.hcl':shutil.copyfile(f,code/f.name)
        statecopy=run/'terraform.tfstate';shutil.copyfile(state,statecopy)
        varfile=root/'local-private/T04/full-inputs/20261212T072643053Z/actual-full.tfvars.json'
        override=root/'local-private/T04/bootstrap/full-standalone/bootstrap.auto.tfvars.json'
        inputs=['-var-file='+str(varfile),'-var-file='+str(override)]
        def tf(args,label,ok=(0,)):
            result=subprocess.run(['terraform','-chdir='+str(code),*args],capture_output=True,timeout=600)
            (run/(label+'.private.log')).write_bytes(result.stdout+result.stderr)
            if result.returncode not in ok:raise ValueError('TERRAFORM_'+label.upper()+'_FAILED')
            return result
        tf(['init','-reconfigure','-input=false','-no-color','-lockfile=readonly','-backend-config=path='+str(statecopy)],'init')
        tf(['validate','-no-color'],'validate')
        normal=run/'normal.tfplan';tf(['plan','-input=false','-no-color','-lock-timeout=15s','-detailed-exitcode',*inputs,'-out='+str(normal)],'normal_plan',(0,2))
        normaljson=json.loads(tf(['show','-json',str(normal)],'normal_show').stdout)
        drift=[{'address':r['address'],'actions':r['change']['actions']} for r in normaljson.get('resource_changes',[]) if r['change']['actions']!=['no-op']]
        if drift:report['normal_plan_changes']=drift;raise ValueError('RESOLVE_NORMAL_PLAN_DRIFT_BEFORE_DESTROY')
        plan=run/'destroy-review.tfplan';tf(['plan','-destroy','-input=false','-no-color','-lock-timeout=15s','-detailed-exitcode',*inputs,'-out='+str(plan)],'destroy_plan',(0,2))
        raw=json.loads(tf(['show','-json',str(plan)],'destroy_show').stdout)
        rows=validate_plan(raw,ids)
        if sha(state)!=state_hash:raise ValueError('LIVE_STATE_CHANGED_REPREPARE')
        report.update(status='DESTROY_PLAN_PREPARED_EXECUTION_BLOCKED_PENDING_REBUILD_RUNBOOK',targets=rows,destroy_plan_sha256=sha(plan),live_state_sha256=state_hash,restore_review_sha256=sha(a.restore_review),terraform_sources_sha256={f.name:sha(f) for f in code.glob('*.tf')},normal_plan_changes=[],private_plan_path=str(plan),full_scope='6 service VMs + 3 data volumes + local terraform_data gates; pilot state untouched',limitations=['Plan uses a state copy for read-only review; never apply this plan directly against the production backend.','Full destroy deletes primary/standby data and ops backups. Authenticated PC ciphertext/key must survive.','expunge=false may leave destroyed VMs consuming quota; reclaim/recreate feasibility unverified.','New VM IPs/host keys/CA SANs/role firewall and db replication endpoints require reviewed regeneration.','Fresh empty volumes need explicit guarded initialization. Existing deployment markers must not falsely skip installation.','Before deletion: freeze business writes, take final fresh authenticated PC backup, validate restore and prepare complete redeployment/data-restore/reconciliation runbook.','No delete approval requested yet: full recovery runbook and creation plan remain to be prepared.'])
        return 0
    except Exception as e:
        report['reason']=str(e) if str(e).replace('_','').isalnum() else type(e).__name__;return 2
    finally:
        save(public,report);print(json.dumps({'status':report['status'],'reason':report.get('reason'),'return_only':str(public)}))
if __name__=='__main__':sys.exit(main())
