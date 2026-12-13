"""Resume only the proven pre-install NameError, without editing frozen cycle code or clearing markers."""
import argparse
import json
from pathlib import Path
import traceback
import importlib.util
import sys
HERE=Path(__file__).resolve().parent
def module(file,name):
    s=importlib.util.spec_from_file_location(name,HERE/file);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
cmod=module('cycle.py','resume_cycle')
def patch_valid(base,fixed):
    old='    def setup(self):\n        self.render()\n'
    return base.count(old)==1 and fixed==base.replace(old,old+"        identities=load(self.run/'image-identities.json')\n")
def main():
    p=argparse.ArgumentParser();p.add_argument('--approval',required=True);a=p.parse_args();phase='guard';c=None
    report={'status':'BLOCKED','frozen_cycle_modified':False,'prior_failure':'NameError before remote.prepare argument evaluation','resumed':False}
    try:
        review=cmod.load(HERE/'results/Cycle-Approval-Review.json');run=Path(review['run']);ctx=cmod.load(run/'context.json');c=cmod.Cycle(Path(ctx['root']),run);c.check_sources();c.check_final_backup();cmod.require_hash(a.approval,c.phase['new_host_keys_sha256'])
        if not c.phase.get('new_apply_done') or not c.phase.get('service_restore_attempted') or c.phase.get('resume_identities_attempted') or c.phase.get('services_recovered'):raise ValueError('EXACT_FIRST_PREINSTALL_RESUME_REQUIRED')
        old=cmod.load(HERE/'results/Cycle-Last-Action.json')
        if old.get('action')!='restore' or old.get('reason')!='NameError' or old.get('run')!=str(run):raise ValueError('EXPECTED_ORIGINAL_NAMEERROR_REVIEW_REQUIRED')
        if any((run/'services/logs').iterdir()):raise ValueError('REMOTE_PHASE_LOGS_PRESENT_INSPECT_BEFORE_RESUME')
        # setup always re-reads all six real guests before any remote preparation.
        # Prior diagnostic files are not accepted as authorization or fresh runtime evidence.
        if cmod.sha(run/'new-known-hosts')!=c.phase['new_host_keys_sha256'] or cmod.sha(run/'new-inventory.json')!=c.phase['new_inventory_sha256']:raise ValueError('APPROVED_NEW_HOSTS_CHANGED')
        if not patch_valid((HERE/'recover-cycle.py').read_text('utf-8'),(HERE/'recover-cycle-identities-fix.py').read_text('utf-8')):raise ValueError('PATCH_DIFF_MUST_BE_ONLY_IDENTITIES_RELOAD')
        c.phase['resume_identities_attempted']=True;c.phase['resume_patch_sha256']=cmod.sha(HERE/'recover-cycle-identities-fix.py');c.persist()
        fixed=module('recover-cycle-identities-fix.py','resume_fixed');s=fixed.Services(c);report['resumed']=True
        for phase,action in [('setup',s.setup),('database_restore',s.database),('replication',s.replication),('ops_backup_monitoring',s.ops),('https_final_validation',s.finish)]:
            c.event('RESUME_RESTORE_PHASE_START',phase=phase);action()
        report.update(status='RESTORE_RESUME_COMPLETE_FINAL_AUDIT_PENDING',run=str(run),patch_sha256=c.phase['resume_patch_sha256']);return 0
    except Exception as e:
        report['failed_phase']=phase;message=str(e);report['reason']=message if message.replace('_','').isalnum() else type(e).__name__
        if c:(c.run/'restore-resume-error.private.log').write_text(traceback.format_exc(),'utf-8')
        return 2
    finally:
        cmod.save(HERE/'results/Restore-Resume-Review.json',report)
        print(json.dumps({'status':report['status'],'reason':report.get('reason'),'failed_phase':report.get('failed_phase'),'return_only':str(HERE/'results/Restore-Resume-Review.json')}))
if __name__=='__main__':sys.exit(main())
