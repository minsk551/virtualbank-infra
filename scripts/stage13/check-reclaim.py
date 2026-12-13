"""Read only CloudStack reclamation capability and exact current app recovery artifact."""
import argparse
import datetime as dt
import importlib.util
import json
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
def module(file,name):
    s=importlib.util.spec_from_file_location(name,HERE/file);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
rebuild=module('prepare-rebuild.py','rebuild_check');runtime=module('run-stage13.py','runtime_check')
def capability(body):
    obj=body.get('capability')
    if isinstance(obj,list) and len(obj)==1:obj=obj[0]
    if not isinstance(obj,dict):raise ValueError('CAPABILITY_RESPONSE_SHAPE_UNKNOWN')
    value=obj.get('allowuserexpungerecovervm')
    return {'user_expunge_recover_allowed':value if isinstance(value,bool) else None,'destroyed_vm_visible_to_user':obj.get('allowuserviewdestroyedvm') if isinstance(obj.get('allowuserviewdestroyedvm'),bool) else None,'cloudstack_version':obj.get('cloudstackversion'),'permission_is_execution_test':False}
def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('--project-root',type=Path,default=Path('D:/College/Uni.3-2/[Infra]_Final_Task'));a=ap.parse_args()
    out=HERE/'results/Reclaim-Capability-Review.json'
    report={'stage':'T10','status':'BLOCKED','cloud_changes':False,'guest_changes':False,'destroy_apply_executed':False,'full_recreation_complete':False}
    phase='local-current-app-recovery-artifact'
    try:
        root=a.project_root.resolve(strict=True)
        t06=Path('C:/workspace/virtualbank-stage9-20261212/local-private/T06-ops');manifest=rebuild.load(t06/'repair-manifest.json');archive=t06/'patched-app.tar.gz'
        if rebuild.sha(archive)!=manifest['archive_sha256']:raise ValueError('PATCHED_APP_ARCHIVE_HASH_CHANGED')
        sql=Path('C:/workspace/virtualbank-stage9-20261212/003_sync_ready.sql')
        if rebuild.sha(sql)!=manifest['sql_sha256']:raise ValueError('SYNC_HELPER_DEFINITION_HASH_CHANGED')
        report['current_app_recovery_artifact']={'image_id':manifest['new_image'],'archive_sha256':manifest['archive_sha256'],'bytes':archive.stat().st_size,'sync_helper_sql_sha256':manifest['sql_sha256'],'base_stage8_image_alone_is_insufficient':True,'source':'Preserved T06 repair manifest + patched archive + helper SQL'}
        phase='read-only-capability-query';caps=capability(rebuild.api('listCapabilities'));report['capabilities']=caps
        phase='current-app-identity-query';remote=runtime.Remote(root);samples={node:remote.guest(node,'sample',{},'guest-read.py') for node in ('app1','app2')}
        observed={node:[c['image_id'] for c in value['containers'] if c.get('running')] for node,value in samples.items()}
        report['observed_running_images']=observed
        if any(manifest['new_image'] not in values for values in observed.values()):raise ValueError('OBSERVED_APP_DIFFERS_FROM_PRESERVED_PATCH')
        report['patched_archive_matches_both_live_apps']=True
        if caps['user_expunge_recover_allowed'] is True:
            report.update(status='USER_RECLAMATION_CAPABILITY_TRUE_REBUILD_KIT_STILL_PENDING',next='Prepare a concrete same-code destroy/recreate strategy. Current expunge=false code does not request immediate reclamation. Any expunge=true change or separate expunge action needs an explicit reviewed scope and authorization; capability is not an execution guarantee.')
        else:
            report.update(status='ADMIN_RECLAMATION_TIMING_CONFIRMATION_REQUIRED',next='Before deleting production resources, confirm automatic expunge timing/resource quota return with the Solid Cloud administrator, or confirm a supported alternative. Missing capability is unknown, not false permission proof. No deletion started.')
        return 0
    except Exception as e:
        report['failed_phase']=phase;message=str(e);report['reason']=message if message.replace('_','').isalnum() else type(e).__name__;return 2
    finally:
        report['checked_at_utc']=dt.datetime.now(dt.timezone.utc).isoformat();rebuild.save(out,report)
        print(json.dumps({'status':report['status'],'reason':report.get('reason'),'return_only':str(out)}))
if __name__=='__main__':sys.exit(main())
