"""Bounded owned-service S2 measurement. No server configuration or Terraform mutation."""
import argparse
from concurrent.futures import ThreadPoolExecutor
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
NODES=('db1','db2','app1','app2','ops1','edge1')
def now(): return dt.datetime.now(dt.timezone.utc).isoformat()
def load(p): return json.loads(Path(p).read_text('utf-8-sig'))
def save(p,v):
    Path(p).parent.mkdir(parents=True,exist_ok=True)
    Path(p).write_text(json.dumps(v,ensure_ascii=False,indent=2),'utf-8')
def matrix():
    return [('baseline20',20,60),('ramp40',40,30),('ramp100',100,30),*[(f'peak200-trial{i}',200,300) for i in range(1,4)]]
def invariant_ok(v):
    i=v.get('invariants',{})
    return v.get('status')=='PASS' and all(i.get(k)==0 for k in ('negative_accounts','unbalanced_transfers','bad_ledger_direction','balance_mismatch','missing_request','bad_request')) and i.get('users')==20 and i.get('accounts')==40 and i.get('total_balance')==i.get('total_opening')=='40000000000' and v.get('missing_acknowledged')==0 and v.get('database',{}).get('sync') is True and v['database']['synchronous_commit']=='on'
def safe(v):
    return v.get('status')=='PASS' and not any(x['used_fraction']>=.9 for x in v.get('disks',{}).values()) and not any(x.get('oom_killed') for x in v.get('containers',[])) and (v['node']!='db1' or (v.get('database',{}).get('sync') is True and v['database']['synchronous_commit']=='on'))
class Remote:
    def __init__(self,root):
        self.root=root
        self.private=root/'local-private/T05/services-a832d26f5cb0'
        self.spec=load(self.private/'deployment.json')
        if self.spec['deployment_id']!='vb-t05-a832d26f5cb0' or self.spec['origin']!='https://192.0.2.9':raise ValueError('OWNED_DEPLOYMENT_REQUIRED')
        if load(self.private/'T05-Stage8-Completion-Review.json')['status']!='STAGE8_COMPLETE':raise ValueError('STAGE8_PROOF_REQUIRED')
        key=Path(os.environ['USERPROFILE'])/'.ssh/finsh_bastion'
        known=root/'local-private/T05/full-known-hosts'
        if not key.is_file() or not known.is_file():raise ValueError('PRESERVED_IDENTITY_REQUIRED')
        self.options=['-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=4','-o','ConnectionAttempts=1','-o','ServerAliveInterval=3','-o','ServerAliveCountMax=1','-o','UserKnownHostsFile='+str(known),'-i',str(key)]
    def call(self,node,action='sample',payload=None):
        body=(HERE/'guest-read.py').read_text('utf-8')+'\nmain('+repr(node)+','+repr(action)+','+repr(payload or {})+')\n'
        try:
            r=subprocess.run(['ssh',*self.options,'vbadmin@'+self.spec['nodes'][node]['ip'],'sudo -n python3 -'],input=body.encode(),capture_output=True,timeout=30)
            if r.returncode:return {'node':node,'status':'BLOCKED','reason':'SSH_OR_GUEST_READ_FAILED','exit_code':r.returncode}
            v=json.loads(r.stdout.decode('utf-8-sig'));v['status']='PASS';return v
        except Exception as e:return {'node':node,'status':'BLOCKED','reason':type(e).__name__}

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--project-root',type=Path,default=Path('D:/College/Uni.3-2/[Infra]_Final_Task'))
    ap.add_argument('--execute',action='store_true')
    ap.add_argument('--label',choices=('before','after'),default='before')
    ap.add_argument('--change-note',default='')
    a=ap.parse_args()
    if a.label=='after' and not a.change_note.strip():ap.error('After requires a factual --change-note; server changes are separate reviewed actions.')
    token='t09-'+dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S')+'-'+a.label
    public=HERE/'results'/token;public.mkdir(parents=True,exist_ok=False)
    start=time.monotonic();deadline=start+2100
    report={'stage':'T09','status':'BLOCKED','token':token,'label':a.label,'started_at_utc':now(),'change_note':a.change_note,'server_changes_by_this_tool':False,'terraform_changes_by_this_tool':False,'runs':[],
        'limitations':['20 unique customers/40 accounts, up to 200 concurrent requests; not 200 unique customers.','50/30/20 scheduled account/history/transfer mix; drops may alter actual mix.','Rolling database without reset; report changing history size and cache warmth.','CPU is a 200ms sample at about 10s intervals, not continuous saturation evidence.','Before and after server comparison remains pending until a measured intervention is reviewed and rerun.','Short tests do not prove the 30-minute SLO.','Solid price unknown: unchanged allocation has zero incremental allocated resources, not proven zero actual bill.']}
    child=None;r=None;private=None;events=[];before=None
    sql=(HERE/'invariants.sql').read_text('utf-8')
    def event(name,**kw):
        v={'at_utc':now(),'event':name,**kw};events.append(v)
        with (public/'timeline.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(v)+'\n')
        print(json.dumps(v),flush=True)
    def sample(full=False):
        with ThreadPoolExecutor(max_workers=6) as ex:
            return list(ex.map(lambda n:r.call(n,'invariants' if full and n in ('db1','ops1') else 'sample',{'sql':sql}),NODES))
    def verify_acks(run):
        p=private/(run+'-acks.jsonl');ids=[json.loads(x)['transfer_id'] for x in p.read_text('utf-8').splitlines()] if p.exists() else []
        v=r.call('db1','invariants',{'sql':sql,'acks':ids})
        save(public/run/'final-invariants.json',v)
        if not invariant_ok(v) or len(ids)!=len(set(ids)):raise RuntimeError('FINAL_INVARIANTS_OR_ACKS_FAILED')
        return v
    try:
        root=a.project_root.resolve(strict=True);r=Remote(root)
        before=sample(True);save(public/'preflight.json',before)
        if not all(safe(v) for v in before):raise RuntimeError('SSH_OR_RESOURCE_PREFLIGHT_BLOCKED_NO_LOAD')
        db=next(v for v in before if v['node']=='db1');ops=next(v for v in before if v['node']=='ops1')
        if not invariant_ok(db):raise RuntimeError('PREFLIGHT_INVARIANTS_FAILED')
        age=time.time()-dt.datetime.fromisoformat(ops['backup']['completed_at_utc']).timestamp()
        if ops['backup']['status']!='PASS' or not ops['backup']['file_hash_verified'] or not 0<=age<=1800:raise RuntimeError('FRESH_VERIFIED_BACKUP_REQUIRED')
        if not Path('C:/workspace/virtualbank-stage9-20261212/local-private/T06-ops/keys/backup-decryption-private.pem').is_file():raise RuntimeError('PRESERVED_BACKUP_KEY_REQUIRED')
        report['preflight']='PASS'
        if not a.execute:report['status']='PREFLIGHT_PASS_NO_LOAD';return 0
        module=root/'scripts/solid/Deploy-Stage8Services.py'
        spec=importlib.util.spec_from_file_location('existing_deploy',module);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
        private=HERE/'local-private'/token;m.secure_folder(private)
        manifest={'stage':'T09','token':token,'label':a.label,'concurrency':200,'max_sockets':200,'unique_customers':20,'warmup_s':10,'matrix':matrix(),'change_note':a.change_note,'base_database':db['database'],'base_invariants':db['invariants'],'node_version':subprocess.check_output(['node','--version'],text=True).strip(),'source_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in HERE.iterdir() if p.suffix in ('.py','.mjs','.ps1','.sql')},'terraform_source_sha256':{str(p.relative_to(root)).replace('\\','/'):hashlib.sha256(p.read_bytes()).hexdigest() for p in (root/'terraform').rglob('*.tf') if '.terraform' not in p.parts},'limitations':report['limitations']}
        save(public/'manifest.json',manifest)
        for run,rate,seconds in matrix():
            if time.monotonic()+seconds+120>deadline:raise RuntimeError('BOUNDED_EXECUTION_TIMEOUT')
            folder=public/run;folder.mkdir()
            cfg={'run_id':run,'private_dir':str(r.private),'ack_dir':str(private),'rate':rate,'mode':'business','warmup_s':10,'measurement_s':seconds,'concurrency':200}
            conf=private/(run+'.json');save(conf,cfg)
            event('RUN_START',run_id=run,rate=rate,measurement_s=seconds)
            child=subprocess.Popen(['node',str(HERE/'s2-load.mjs'),str(conf),str(folder)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            run_deadline=time.monotonic()+seconds+180;next_sample=0;sample_count=0
            while child.poll() is None:
                if time.monotonic()>min(deadline,run_deadline):raise RuntimeError('RUN_TIMEOUT')
                if time.monotonic()>=next_sample:
                    values=sample();sample_count+=1;next_sample=time.monotonic()+10
                    with (folder/'resources.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'at_utc':now(),'nodes':values})+'\n')
                    if not all(safe(v) for v in values):raise RuntimeError('RESOURCE_REPLICATION_OR_MONITORING_STOP')
                time.sleep(.2)
            if not (folder/'summary.json').is_file():raise RuntimeError('AUTH_OR_LOAD_FAILURE_NO_SUMMARY')
            s=load(folder/'summary.json')
            resource_rows=[json.loads(x) for x in (folder/'resources.jsonl').read_text('utf-8').splitlines()]
            s['resource_summary_by_node']={}
            for n in NODES:
                vals=[v for row in resource_rows for v in row['nodes'] if v['node']==n and v.get('status')=='PASS']
                cpu=[v['cpu_pct'] for v in vals if v['cpu_pct'] is not None]
                s['resource_summary_by_node'][n]={'samples':len(vals),'sampled_cpu_peak_pct':max(cpu) if cpu else None,'sampled_cpu_mean_pct':sum(cpu)/len(cpu) if cpu else None,'memory_peak_bytes':max((v['memory_used_bytes'] for v in vals),default=None)}
            databases=[v['database'] for row in resource_rows for v in row['nodes'] if v['node']=='db1' and v.get('status')=='PASS']
            s['database_summary']={'samples':len(databases),'connections_peak':max((v['connections'] for v in databases),default=None),'waiting_locks_peak':max((v['waiting_locks'] for v in databases),default=None),'lag_peak_bytes':max((int(v['lag_bytes']) for v in databases),default=None),'sync_all_samples':bool(databases) and all(v['sync'] for v in databases),'wait_event_samples':[v.get('wait_events') for v in databases]}
            s['resource_scope']='Includes authentication/warmup/drain samples, not steady-state-only.'
            report['runs'].append(s)
            save(folder/'controller-summary.json',s)
            final=verify_acks(run)
            event('RUN_VERIFIED',run_id=run,started_rps=s['started_rps'],success_rps=s['achieved_rps'],transfer_tps=s['transfer_tps'],dropped=s['dropped_iterations'],success_ratio=s['success_ratio'],invariants='PASS',db_transfers=final['invariants']['transfers'])
            if child.returncode or s['aborted']:raise RuntimeError('CLIENT_OR_RECONCILIATION_SAFETY_STOP')
            if sample_count<2:raise RuntimeError('RESOURCE_EVIDENCE_INCOMPLETE')
            if not all(s['app_requests'].get(n,0)>0 for n in ('app1','app2')):raise RuntimeError('BOTH_APPS_NOT_OBSERVED')
        final_samples=sample(True);save(public/'final-state.json',final_samples)
        if not all(safe(v) for v in final_samples) or not invariant_ok(next(v for v in final_samples if v['node']=='db1')):raise RuntimeError('FINAL_STATE_FAILED')
        if any(v.get('config_sha256')!=next(x for x in before if x['node']==v['node']).get('config_sha256') for v in final_samples):raise RuntimeError('UNEXPECTED_SERVER_CONFIG_CHANGE')
        verified=subprocess.run(['node',str(HERE/'verify-final.mjs'),str(r.private),str(public/'final-https.json')],capture_output=True,timeout=90)
        if verified.returncode:raise RuntimeError('FINAL_HTTPS_NOT_VERIFIED')
        report['final_service_state']='HTTPS_AND_BOTH_APPS_AND_CONFIG_HASH_PASS'
        report['status']='MEASUREMENT_SET_COMPLETE_REVIEW_REQUIRED'
        report['next']='Review per-run raw, generator limits, sampled CPU, DB locks/connections and p95; choose one evidenced improvement, review any server diff/plan, then execute After with the same matrix. T09 is not DONE yet.'
        return 0
    except KeyboardInterrupt:
        report['reason']='USER_INTERRUPT';return 2
    except Exception as e:
        report['reason']=str(e) if re.fullmatch('[A-Z0-9_]+',str(e)) else type(e).__name__
        return 2
    finally:
        if child and child.poll() is None:child.kill();child.wait(timeout=5);report['partial_transfer_reconciliation']='REQUIRED_BEFORE_RESUME_SEE_PRIVATE_REQUEST_JOURNAL'
        if private and r and report['status']=='BLOCKED':
            try:
                values=sample(True);save(public/'stopped-state.json',values)
                report['stopped_state_invariants_pass']=invariant_ok(next(v for v in values if v['node']=='db1'))
                check=subprocess.run(['node',str(HERE/'verify-final.mjs'),str(r.private),str(public/'stopped-https.json')],capture_output=True,timeout=90)
                report['stopped_https_pass']=check.returncode==0
            except Exception:report['stopped_state_check']='BLOCKED'
        # A killed client may have committed in-flight transactions: never call those requests failed/absent.
        if report['status']=='BLOCKED':report.setdefault('next','Preserve partial results/private request journal. Resolve the safe reason without exposing secrets. Configuration changes require their own review.')
        report['finished_at_utc']=now();report['elapsed_seconds']=round(time.monotonic()-start,3)
        report['results_directory']=str(public)
        save(public/'Stage12-Execution-Review.json',report)
        save(HERE/'results/latest.json',{'token':token,'review':str(public/'Stage12-Execution-Review.json'),'status':report['status']})
        lines=['# Stage12 S2 measurement set','',f"Status: {report['status']}",'','T09 is not complete until reviewed before/after evidence and postmortem exist.','', '| Run | Target RPS | Started RPS | Successful RPS | New transfer TPS | Success ratio | Dropped |','|---|---:|---:|---:|---:|---:|---:|']
        for v in report['runs']:lines.append(f"|{v['run_id']}|{v['rate']}|{v['started_rps']:.3f}|{v['achieved_rps']:.3f}|{v['transfer_tps']:.3f}|{v['success_ratio']}|{v['dropped_iterations']}|")
        lines+=['','Reason: '+report.get('reason','none'),'','## Limits',*['- '+x for x in report['limitations']]]
        (public/'Stage12-Report.md').write_text('\n'.join(lines)+'\n','utf-8')
        localtz=dt.timezone(dt.timedelta(hours=9))
        timeline=['# Actual timeline (KST)','', '| Time | Event | Run |','|---|---|---|']
        for v in events:timeline.append(f"|{dt.datetime.fromisoformat(v['at_utc']).astimezone(localtz).isoformat()}|{v['event']}|{v.get('run_id','')}|")
        (public/'timeline.md').write_text('\n'.join(timeline)+'\n','utf-8')
        print(json.dumps({'status':report['status'],'reason':report.get('reason'),'elapsed_seconds':report['elapsed_seconds'],'return_only':str(public/'Stage12-Execution-Review.json')}),flush=True)
if __name__=='__main__':sys.exit(main())
