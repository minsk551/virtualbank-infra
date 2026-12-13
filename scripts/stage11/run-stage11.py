"""T08 S1: explicit approval required for bounded app-container interruption."""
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
from analyze import analyze,stamp

HERE=Path(__file__).resolve().parent
NODES=('db1','db2','app1','app2','ops1','edge1')
APPROVAL='S1-APP-CONTAINERS-ONLY'
def now():return dt.datetime.now(dt.timezone.utc).isoformat()
def load(p):return json.loads(Path(p).read_text('utf-8-sig'))
def save(p,v):
    Path(p).parent.mkdir(parents=True,exist_ok=True)
    Path(p).write_text(json.dumps(v,ensure_ascii=False,indent=2),'utf-8')
def invariants_ok(v):
    i=v.get('invariants',{})
    return v.get('status')=='PASS' and all(i.get(k)==0 for k in ('negative_accounts','unbalanced_transfers','bad_ledger_direction','balance_mismatch','missing_request','bad_request')) and i.get('total_balance')==i.get('total_opening')=='40000000000' and v.get('missing_acknowledged')==0 and v.get('database',{}).get('sync') is True and v['database']['synchronous_commit']=='on'
class Remote:
    def __init__(self,root):
        self.root=root;self.old=root/'local-private/T05/services-a832d26f5cb0'
        self.spec=load(self.old/'deployment.json')
        assert self.spec['deployment_id']=='vb-t05-a832d26f5cb0' and self.spec['origin']=='https://192.0.2.9'
        assert load(self.old/'T05-Stage8-Completion-Review.json')['status']=='STAGE8_COMPLETE'
        key=Path(os.environ['USERPROFILE'])/'.ssh/finsh_bastion';known=root/'local-private/T05/full-known-hosts'
        assert key.is_file() and known.is_file()
        self.options=['-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=4','-o','ConnectionAttempts=1','-o','ServerAliveInterval=3','-o','ServerAliveCountMax=1','-o','UserKnownHostsFile='+str(known),'-i',str(key)]
    def call(self,node,action='sample',payload=None,control=False):
        source=(HERE/('guest-control.py' if control else 'guest-read.py')).read_text('utf-8')
        body=source+'\nmain('+repr(node)+','+repr(action)+','+repr(payload or {})+')\n'
        try:
            r=subprocess.run(['ssh',*self.options,'vbadmin@'+self.spec['nodes'][node]['ip'],'sudo -n python3 -'],input=body.encode(),capture_output=True,timeout=40)
            if r.returncode:return {'node':node,'status':'BLOCKED','reason':'SSH_OR_GUEST_COMMAND_FAILED','exit_code':r.returncode}
            v=json.loads(r.stdout.decode('utf-8-sig'));v['status']='PASS';return v
        except Exception as e:return {'node':node,'status':'BLOCKED','reason':type(e).__name__}
def must(v):
    if v.get('status')!='PASS':raise RuntimeError('REMOTE_CHECK_OR_ACTION_FAILED')
    return v
def safe_resources(v):
    return v.get('status')=='PASS' and not any(d['used_fraction']>=.9 for d in v.get('disks',{}).values()) and not any(c.get('oom_killed') for c in v.get('containers',[]))
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--project-root',type=Path,default=Path('D:/College/Uni.3-2/[Infra]_Final_Task'))
    ap.add_argument('--execute',action='store_true');ap.add_argument('--approval',default='')
    ap.add_argument('--recover-only',action='store_true');ap.add_argument('--token',default='')
    args=ap.parse_args()
    if args.execute and args.approval!=APPROVAL:ap.error('Read README-Stage11.md and explicitly approve '+APPROVAL)
    if args.recover_only and not re.fullmatch('t08-[0-9]{8}T[0-9]{6}',args.token):ap.error('Recovery requires the recorded run token')
    token=args.token if args.recover_only else 't08-'+dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S')
    public=HERE/'results'/token;public.mkdir(parents=True,exist_ok=False) if not args.recover_only else None
    report={'stage':'T08','status':'BLOCKED','started_at_utc':now(),'token':token,'experiment':'single-serving-app vs dual-app; abrupt container stop, NOT VM power-off','terraform_changes':False,'runs':[],'approval_received':bool(args.execute and args.approval==APPROVAL),'automatic_recovery_timer_seconds':600}
    events=[];r=None;child=None;armed=set();touched=set();cleanup=[]
    sql=(HERE/'invariants.sql').read_text('utf-8')
    def event(name,**v):
        e={'at_utc':now(),'event':name,**v};events.append(e)
        with (public/'timeline.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(e)+'\n')
        print(json.dumps(e),flush=True)
    def control(node,action):return r.call(node,action,{'token':token},True)
    def sample():
        with ThreadPoolExecutor(max_workers=6) as ex:
            values=list(ex.map(lambda n:r.call(n,'invariants' if n in ('db1','ops1') else 'sample',{'sql':sql}),NODES))
        return values
    try:
        r=Remote(args.project_root.resolve(strict=True))
        if args.recover_only:
            # Recovery never stops a container or changes configuration.
            values=[control(n,'restore') for n in ('app1','app2')]
            save(HERE/'results'/(token+'-manual-recovery.json'),values)
            return 0 if all(v['status']=='PASS' and v['running'] for v in values) else 2
        before=sample();save(public/'preflight.json',before)
        if not all(safe_resources(v) for v in before):raise RuntimeError('SSH_OR_RESOURCE_PREFLIGHT_BLOCKED_NO_MUTATION')
        db=next(v for v in before if v['node']=='db1');ops=next(v for v in before if v['node']=='ops1')
        assert invariants_ok(db),'INVARIANTS_OR_SYNC_REQUIRED'
        age=time.time()-stamp(ops['backup']['completed_at_utc'])
        assert ops['backup']['status']=='PASS' and ops['backup']['file_hash_verified'] and 0<=age<=1800,'FRESH_VERIFIED_BACKUP_REQUIRED'
        assert (Path('C:/workspace/virtualbank-stage9-20261212/local-private/T06-ops/keys/backup-decryption-private.pem')).is_file(),'PRESERVED_RECOVERY_KEY_REQUIRED'
        identities={n:must(control(n,'inspect')) for n in ('app1','app2','edge1')}
        assert all(identities[n]['running'] for n in ('app1','app2')),'BOTH_APPS_MUST_START_RUNNING'
        save(public/'identity-before.json',identities)
        report['preflight']='PASS'
        if not args.execute:report['status']='PREFLIGHT_PASS_AWAITING_APPROVAL';return 0
        module=args.project_root/'scripts/solid/Deploy-Stage8Services.py'
        s=importlib.util.spec_from_file_location('existing_deploy',module);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
        private=HERE/'local-private'/token;m.secure_folder(private)
        report['source_sha256']={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in HERE.iterdir() if p.is_file() and p.suffix in ('.py','.mjs','.ps1','.sql')}
        deadline=time.monotonic()+900
        for condition in ('single','dual'):
            folder=public/condition;folder.mkdir()
            event('CONDITION_START',condition=condition)
            # Each timer is newly armed immediately before its condition.
            for n in ('app1','app2'):
                must(control(n,'arm'));armed.add(n)
            if condition=='single':
                touched.add('app2');event('REMOVE_STANDBY_APP',condition=condition,node='app2');assert not must(control('app2','stop'))['running'];time.sleep(4)
            cfg={'run_id':condition,'private_dir':str(r.old),'ack_dir':str(private),'rate':20,'mode':'business','warmup_s':0,'measurement_s':240,'fault_experiment':True}
            conf=private/(condition+'.json');save(conf,cfg)
            child=subprocess.Popen(['node',str(HERE/'s1-load.mjs'),str(conf),str(folder)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            auth_deadline=time.monotonic()+100
            while not (folder/'started.json').exists():
                if child.poll() is not None or time.monotonic()>auth_deadline:raise RuntimeError('AUTH_OR_LOAD_START_FAILED')
                time.sleep(.2)
            run_start=time.monotonic();injected=False;restored=False;next_sample=run_start
            condition_events=[];fault_mono=None
            while child.poll() is None:
                elapsed=time.monotonic()-run_start
                if time.monotonic()>deadline:raise RuntimeError('BOUNDED_EXECUTION_TIMEOUT')
                if elapsed>=60 and not injected:
                    touched.add('app1');event('INJECT_REQUESTED',condition=condition,node='app1');condition_events.append(events[-1]);fault_mono=time.monotonic()
                    result=must(control('app1','crash'));assert not result['running'];event('INJECT_CONFIRMED',condition=condition,guest_completed_at_utc=result['stop_completed_at_utc']);injected=True
                if injected and time.monotonic()-fault_mono>=120 and not restored:
                    event('RESTORE_REQUESTED',condition=condition,node='app1');condition_events.append(events[-1]);must(control('app1','restore'));event('RESTORE_CONFIRMED',condition=condition);restored=True
                if time.monotonic()>=next_sample:
                    values=sample();next_sample=time.monotonic()+10
                    with (folder/'resources.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps({'at_utc':now(),'nodes':values})+'\n')
                    if not all(safe_resources(v) for v in values) or not invariants_ok(next(v for v in values if v['node']=='db1')):raise RuntimeError('MONITORING_OR_INVARIANT_SAFETY_STOP')
                time.sleep(.1)
            if child.returncode or not restored:raise RuntimeError('LOAD_OR_RECONCILIATION_FAILED')
            for n in ('app1','app2'):must(control(n,'restore'))
            verified=subprocess.run(['node',str(HERE/'verify-final.mjs'),str(r.old),str(folder/'restored-https.json')],capture_output=True,timeout=90)
            if verified.returncode:raise RuntimeError('BOTH_APPS_HTTPS_RECOVERY_NOT_VERIFIED')
            ids=[]
            for line in (private/(condition+'-acks.jsonl')).read_text('utf-8').splitlines():ids.append(json.loads(line)['transfer_id'])
            final=must(r.call('db1','invariants',{'sql':sql,'acks':ids}));save(folder/'final-invariants.json',final)
            assert invariants_ok(final) and len(set(ids))==len(ids),'FINAL_INVARIANTS_OR_ACKS_FAILED'
            result=analyze(folder,condition_events,condition);report['runs'].append(result);save(folder/'analysis.json',result)
            if condition=='single' and result['windows']['before']['success']<1000:raise RuntimeError('SINGLE_BASELINE_INSUFFICIENT')
            raw=[json.loads(line) for line in (folder/'requests.jsonl').read_text('utf-8').splitlines()]
            fault_at=stamp(next(e['at_utc'] for e in condition_events if e['event']=='INJECT_REQUESTED'))
            baseline_apps={x['app'] for x in raw if x['ok'] and stamp(x['sent_at_utc'])<fault_at}
            if baseline_apps!=({'app1'} if condition=='single' else {'app1','app2'}):raise RuntimeError('BASELINE_APP_CONDITION_NOT_OBSERVED')
            for n in ('app1','app2'):must(control(n,'disarm'));armed.discard(n)
            event('CONDITION_VERIFIED',condition=condition)
            time.sleep(4)
        after={n:must(control(n,'inspect')) for n in ('app1','app2','edge1')}
        assert all(after[n]['config_sha256']==identities[n]['config_sha256'] for n in after),'CONFIG_CHANGED'
        save(public/'identity-after.json',after)
        dual=report['runs'][1];single=report['runs'][0]
        assert 'app2' in dual['post_fault_apps'] and 'app1' not in dual['post_fault_apps'],'SURVIVING_APP_NOT_OBSERVED'
        assert single['fault_window_probe_failures']>0,'NEGATIVE_CONTROL_NOT_OBSERVED'
        report['status']='STAGE11_MEASUREMENT_COMPLETE'
        t=dual['recovery']['ten_consecutive_complete_seconds'];report['dual_failover_target_30s_met']=t is not None and t<=30
        report['note']='One pair of 240-second trials; rolling 20-customer dataset. Container interruption, not VM or physical-host failure. 404 reconciliation means no final result visible at lookup, not guaranteed never committed.'
        return 0
    except KeyboardInterrupt:report['reason']='USER_INTERRUPT';return 2
    except Exception as e:
        message=str(e);report['reason']=message if re.fullmatch('[A-Z0-9_]+',message) else type(e).__name__
        return 2
    finally:
        if child and child.poll() is None:
            child.terminate()
            try:child.wait(timeout=5)
            except subprocess.TimeoutExpired:child.kill();child.wait(timeout=5)
        if r and (armed or touched):
            for n in ('app1','app2'):
                value=control(n,'restore');cleanup.append(value)
                # Leave independent timer armed if immediate restoration cannot be confirmed.
                if value.get('status')=='PASS' and value.get('running'):control(n,'disarm')
            report['cleanup']=cleanup
            if not all(v.get('status')=='PASS' and v.get('running') for v in cleanup):report['status']='RECOVERY_REQUIRED_TIMER_LEFT_ARMED'
        report['finished_at_utc']=now()
        if not args.recover_only:
            save(public/'Stage11-Execution-Review.json',report)
            save(HERE/'results/latest.json',{'token':token,'report':str(public/'Stage11-Execution-Review.json'),'status':report['status']})
            # Actual events only, grouped into KST minute labels for the report.
            timeline=['# S1 actual timeline (KST)','','| KST minute | Exact UTC | Event | Condition |','|---|---|---|---|']
            for e in events:timeline.append('|'+dt.datetime.fromtimestamp(stamp(e['at_utc']),dt.timezone(dt.timedelta(hours=9))).strftime('%Y-%m-%d %H:%M')+'|'+e['at_utc']+'|'+e['event']+'|'+e.get('condition','')+'|')
            (public/'timeline.md').write_text('\n'.join(timeline)+'\n','utf-8')
            print(json.dumps({'status':report['status'],'report':str(public/'Stage11-Execution-Review.json'),'token':token}),flush=True)
        if report['status']=='RECOVERY_REQUIRED_TIMER_LEFT_ARMED':return 2
if __name__=='__main__':sys.exit(main())
