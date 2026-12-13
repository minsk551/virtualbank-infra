"""Bounded T07: owned-service normal load and public cache comparison, no deployment changes."""
import argparse
import csv
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import statistics
import subprocess
import sys
import threading
import time

HERE=Path(__file__).resolve().parent
NODES=('db1','db2','app1','app2','ops1','edge1')
def now():return dt.datetime.now(dt.timezone.utc).isoformat()
def load(p):return json.loads(Path(p).read_text('utf-8-sig'))
def save(p,v):
    Path(p).parent.mkdir(parents=True,exist_ok=True)
    Path(p).write_text(json.dumps(v,indent=2,ensure_ascii=False),encoding='utf-8')
def good_invariants(v):
    i=v.get('invariants',{})
    return all(i.get(k)==0 for k in ('negative_accounts','unbalanced_transfers','bad_ledger_direction','balance_mismatch','missing_request','bad_request')) and i.get('total_balance')=='40000000000' and i.get('total_balance')==i.get('total_opening') and v.get('missing_acknowledged')==0 and v.get('database',{}).get('sync') is True and v['database']['synchronous_commit']=='on'
def matrix(minutes):
    # 10s warmup is a short probe, not a claim of steady-state equilibrium.
    # The ten-minute profile reserves >2 minutes for auth, SSH checks and cleanup.
    steady=40 if minutes==10 else 60
    cache=30 if minutes==10 else 60
    result=[('business',i,steady) for i in range(1,4)]
    for i in range(1,4):
        for mode in (('cache-off','cache-on') if i%2 else ('cache-on','cache-off')):result.append((mode,i,cache))
    return result
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--project-root',type=Path,default=Path('D:/College/Uni.3-2/[Infra]_Final_Task'))
    parser.add_argument('--minutes',type=int,choices=(10,20),default=10)
    parser.add_argument('--preflight-only',action='store_true')
    parser.add_argument('--worker',action='store_true',help=argparse.SUPPRESS)
    args=parser.parse_args()
    if not args.worker:
        # A separate parent enforces the wall-clock cap even during child SSH/auth setup.
        proc=subprocess.Popen([sys.executable,str(Path(__file__).resolve()),*sys.argv[1:],'--worker'])
        try:return proc.wait(timeout=args.minutes*60-5)
        except (subprocess.TimeoutExpired,KeyboardInterrupt):
            if os.name=='nt':subprocess.run(['taskkill','/PID',str(proc.pid),'/T','/F'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=4)
            else:proc.kill()
            target=HERE/'results/Stage10-Execution-Review.json'
            value=load(target) if target.exists() else {'stage':'T07','runs':[]}
            value.update(status='STOPPED_TIME_LIMIT_OR_USER_INTERRUPT',reason='SUPERVISOR_STOPPED_OWN_PROCESS_TREE',normal_SLO_30min='NOT_MEASURED_USER_TIME_LIMIT',finished_at_utc=now())
            save(target,value);print(json.dumps({'status':value['status'],'return_only':str(target)}),flush=True)
            return 2
    start=time.monotonic();deadline=start+args.minutes*60-20
    output=HERE/'results';output.mkdir(exist_ok=True)
    report={'stage':'T07','status':'BLOCKED','started_at_utc':now(),'hard_cap_seconds':args.minutes*60,'engine':'Node HTTPS CA-verified open arrival','cloud_changes':False,'guest_configuration_changes':False,'normal_SLO_30min':'NOT_MEASURED_USER_TIME_LIMIT','runs':[],'limitations':['Short trials; not a 30-minute or monthly SLO demonstration.','Rolling operational dataset; no reset/restore between trials.','20 customers/40 accounts, intra-customer alternating 1 KRW transfers; not representative of 10000 customers.','Existing two-app route only; single-app comparison deferred to S1.','No deliberate cold-cache invalidation; first observed response and warmup recorded.','No k6: Node engine uses explicit CA without changing Windows certificate trust.']}
    stop=threading.Event();sampler=None;child=None
    try:
        root=args.project_root.resolve(strict=True)
        old=root/'local-private/T05/services-a832d26f5cb0'
        spec=load(old/'deployment.json')
        if spec['deployment_id']!='vb-t05-a832d26f5cb0' or spec['origin']!='https://192.0.2.9':raise ValueError('OWNED_T05_DEPLOYMENT_REQUIRED')
        if load(old/'T05-Stage8-Completion-Review.json')['status']!='STAGE8_COMPLETE':raise ValueError('T05_PROOF_REQUIRED')
        key=Path(os.environ['USERPROFILE'])/'.ssh/finsh_bastion';known=root/'local-private/T05/full-known-hosts'
        if not key.is_file() or not known.is_file():raise ValueError('EXISTING_SSH_IDENTITY_REQUIRED')
        options=['-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=4','-o','ConnectionAttempts=1','-o','ServerAliveInterval=3','-o','ServerAliveCountMax=1','-o','UserKnownHostsFile='+str(known),'-i',str(key)]
        guest=(HERE/'guest-read.py').read_text('utf-8')
        invariant_sql=(HERE/'invariants.sql').read_text('utf-8')
        def remote(node,action='sample',payload=None):
            body=guest+'\nmain('+repr(node)+','+repr(action)+','+repr(payload or {})+')\n'
            try:
                r=subprocess.run(['ssh',*options,'vbadmin@'+spec['nodes'][node]['ip'],'sudo -n python3 -'],input=body.encode(),capture_output=True,timeout=min(14,max(1,deadline-time.monotonic())))
                if r.returncode:return {'node':node,'status':'BLOCKED','reason':'SSH_OR_GUEST_READ_DENIED','exit_code':r.returncode}
                v=json.loads(r.stdout.decode('utf-8-sig'));v['status']='PASS';return v
            except Exception as e:return {'node':node,'status':'BLOCKED','reason':type(e).__name__}
        with ThreadPoolExecutor(max_workers=6) as ex:before=list(ex.map(lambda n:remote(n,'invariants' if n=='db1' else 'sample',{'sql':invariant_sql}),NODES))
        save(output/'preflight.json',before);report['preflight']=before
        if not all(v.get('status')=='PASS' for v in before):raise RuntimeError('SSH_PREFLIGHT_BLOCKED_NO_LOAD_SENT')
        db=next(v for v in before if v['node']=='db1');ops=next(v for v in before if v['node']=='ops1')
        if not good_invariants(db):raise ValueError('PRELOAD_INVARIANTS_OR_SYNC_FAILED')
        backup=ops['backup'];age=(dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(backup['completed_at_utc'])).total_seconds()
        if backup['status']!='PASS' or not 0<=age<=1800:raise ValueError('FRESH_PROTECTED_BACKUP_REQUIRED')
        if any(d['used_fraction']>=.9 for v in before for d in v['disks'].values()):raise ValueError('DISK_SAFETY_STOP')
        if args.preflight_only:
            report['status']='PREFLIGHT_PASS_NO_LOAD';return 0
        # Use the existing deployment helper only for an isolated local secret folder.
        module_path=root/'scripts/solid/Deploy-Stage8Services.py'
        s=importlib.util.spec_from_file_location('existing_deploy',module_path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
        stamp=dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S')
        private=HERE/'local-private'/stamp;m.secure_folder(private)
        public=output/stamp;public.mkdir()
        save(public/'manifest.json',{'stage':'T07','started_at_utc':now(),'profile':'two-app synchronous DB','users':20,'accounts':40,'base_database':db['database'],'node_version':subprocess.check_output(['node','--version'],text=True).strip(),'rate':20,'business_mix':'50/30/20','source_sha256':{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [HERE/'benchmark.mjs',HERE/'run-stage10.py',HERE/'guest-read.py',HERE/'invariants.sql']},'deviations':report['limitations'],'duration_matrix':matrix(args.minutes)})
        samples=[];unsafe=threading.Event()
        def collect():
            while not stop.is_set() and time.monotonic()<deadline:
                with ThreadPoolExecutor(max_workers=6) as ex:values=list(ex.map(remote,NODES))
                item={'at_utc':now(),'nodes':values};samples.append(item)
                with (public/'resources.jsonl').open('a',encoding='utf-8') as f:f.write(json.dumps(item)+'\n')
                # Loss of monitoring stops this bounded experiment rather than hiding missing evidence.
                for v in values:
                    if v.get('status')!='PASS' or any(d['used_fraction']>=.9 for d in v.get('disks',{}).values()) or any(c.get('oom_killed') for c in v.get('containers',[])):unsafe.set()
                stop.wait(10)
        sampler=threading.Thread(target=collect,daemon=True);sampler.start()
        product_hash=None
        for mode,trial,seconds in matrix(args.minutes):
            if unsafe.is_set():raise RuntimeError('MONITORING_OR_RESOURCE_SAFETY_STOP')
            if time.monotonic()+seconds+40>=deadline:raise TimeoutError('TEN_MINUTE_BUDGET_STOP')
            run_id=f'{mode}-trial{trial}';run=public/run_id;run.mkdir()
            cfg={'run_id':run_id,'private_dir':str(old),'ack_dir':str(private),'rate':20,'mode':mode,'warmup_s':10,'measurement_s':seconds,'expected_product_hash':product_hash}
            # Config carries private locations, never credentials; kept outside deliverables.
            conf=private/(run_id+'.json');save(conf,cfg)
            child=subprocess.Popen(['node',str(HERE/'benchmark.mjs'),str(conf),str(run)],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            while child.poll() is None:
                if time.monotonic()>=deadline or unsafe.is_set():child.kill();child.wait(timeout=5);raise TimeoutError('BUDGET_OR_RESOURCE_SAFETY_STOP')
                time.sleep(.2)
            if not (run/'summary.json').is_file():raise RuntimeError('HTTPS_OR_AUTH_BLOCKED')
            summary=load(run/'summary.json');report['runs'].append(summary)
            if mode!='business' and not product_hash:product_hash=summary['public_product_sha256']
            if mode=='business' and not all(summary['app_requests'][n]>0 for n in ('app1','app2')):raise ValueError('BOTH_APPS_NOT_OBSERVED')
            print(json.dumps({'run_id':run_id,'success_ratio':summary['success_ratio'],'rps':summary['achieved_rps'],'dropped':summary['dropped_iterations']}),flush=True)
            if child.returncode or summary['aborted']:raise RuntimeError('FAILED_RUN_PRESERVED_STOPPED')
        stop.set();sampler.join(timeout=14)
        ids=[]
        for p in private.glob('*-acks.jsonl'):
            for line in p.read_text('utf-8').splitlines():ids.append(json.loads(line)['transfer_id'])
        final=remote('db1','invariants',{'sql':invariant_sql,'acks':ids})
        save(public/'final-invariants.json',final);report['final_invariants']=final
        if not good_invariants(final) or len(set(ids))!=len(ids):raise ValueError('FINAL_INVARIANTS_FAILED')
        if len(samples)<3 or unsafe.is_set():raise ValueError('RESOURCE_EVIDENCE_INCOMPLETE')
        report['groups']={}
        for mode in ('business','cache-off','cache-on'):
            values=[v for v in report['runs'] if v['mode']==mode]
            group={'trials':len(values),'rps_mean':statistics.mean(v['achieved_rps'] for v in values),'rps_min':min(v['achieved_rps'] for v in values),'rps_max':max(v['achieved_rps'] for v in values),'trial_p95_ms':{op:[v['operations'][op]['p95_ms'] for v in values] for op in values[0]['operations']}}
            if mode!='business':group['cache_hit_ratios']=[v['cache_hit_ratio'] for v in values]
            report['groups'][mode]=group
        report['resource_summary']={}
        for node in NODES:
            vals=[v for sample in samples for v in sample['nodes'] if v['node']==node and v.get('status')=='PASS']
            report['resource_summary'][node]={'samples':len(vals),'cpu_peak_pct':max(v['cpu_pct'] or 0 for v in vals),'memory_peak_bytes':max(v['memory_used_bytes'] for v in vals)}
        report['sample_count']=len(samples);report['results_directory']=str(public)
        dbsamples=[v['database'] for sample in samples for v in sample['nodes'] if v['node']=='db1' and v.get('status')=='PASS']
        report['database_summary']={'connections_peak':max(v['connections'] for v in dbsamples),'waiting_locks_peak':max(v['waiting_locks'] for v in dbsamples),'replication_lag_peak_bytes':max(int(v['lag_bytes']) for v in dbsamples),'db_sync_all_samples':all(v['sync'] for v in dbsamples)}
        peak=max(report['resource_summary'],key=lambda n:report['resource_summary'][n]['cpu_peak_pct'])
        report['bottleneck_assessment']={'highest_sampled_host_cpu_node':peak,'cpu_peak_pct':report['resource_summary'][peak]['cpu_peak_pct'],'connection_utilization_peak':report['database_summary']['connections_peak']/db['database']['max_connections'],'conclusion':'Use short sampled peaks and per-operation p95 as indicators only; saturation/causality not established at 20 requests/s. No unsupported tuning or capacity claim.'}
        off=report['groups']['cache-off']['trial_p95_ms']['products'];on=report['groups']['cache-on']['trial_p95_ms']['products']
        report['cache_comparison']={'off_trial_p95_mean_ms':statistics.mean(off),'on_trial_p95_mean_ms':statistics.mean(on),'p95_reduction_fraction':1-statistics.mean(on)/statistics.mean(off) if statistics.mean(off) else None,'same_product_set_sha256':product_hash,'note':'Mean of trial p95 values, not pooled p95. Cache hit is response-level, not DB-query count.'}
        report['status']='STAGE10_SHORT_MEASUREMENT_COMPLETE'
        report['slo_targets_met_all_trials']=all(all(v['slo'].values()) for v in report['runs'])
        report['next']='Review bottleneck evidence and short-trial limits; 30min SLO remains unverified. S1/S2 not executed.'
        return 0
    except Exception as e:
        report['reason']=str(e) if re.fullmatch('[A-Z0-9_]+',str(e)) else type(e).__name__
        report['next']='Run from the existing user PowerShell with VPN; do not change key ACL or expose credentials.'
        return 2
    finally:
        stop.set()
        if child and child.poll() is None:child.kill()
        if sampler:sampler.join(timeout=max(0,min(10,start+args.minutes*60-time.monotonic())))
        report['finished_at_utc']=now();report['elapsed_seconds']=round(time.monotonic()-start,3)
        save(output/'Stage10-Execution-Review.json',report)
        lines=['# Stage10 bounded execution report','',f"Status: {report['status']}",f"Elapsed: {report['elapsed_seconds']} seconds",'', '30-minute SLO: NOT MEASURED (explicit user time limit).','']
        if report['runs']:
            lines+=['| Run | Seconds | Success RPS | Transfer TPS | Success ratio | Dropped |','|---|---:|---:|---:|---:|---:|']
            for v in report['runs']:lines.append(f"|{v['run_id']}|{v['measurement_s']}|{v['achieved_rps']:.3f}|{v['transfer_tps']:.3f}|{v['success_ratio']:.5f}|{v['dropped_iterations']}|")
            lines+=['','| Run | Operation | p50 ms | p95 ms | p99 ms |','|---|---|---:|---:|---:|']
            with (output/'Stage10-Summary.csv').open('w',encoding='utf-8-sig',newline='') as f:
                writer=csv.writer(f);writer.writerow(['run_id','operation','target_rps','measurement_s','attempted','success','achieved_rps','transfer_tps','p50_ms','p95_ms','p99_ms','dropped_iterations','cache_hit_ratio'])
                for v in report['runs']:
                    for op,s in v['operations'].items():
                        lines.append(f"|{v['run_id']}|{op}|{s['p50_ms']:.2f}|{s['p95_ms']:.2f}|{s['p99_ms']:.2f}|")
                        writer.writerow([v['run_id'],op,v['rate'],v['measurement_s'],s['attempted'],s['success'],v['achieved_rps'],v['transfer_tps'],s['p50_ms'],s['p95_ms'],s['p99_ms'],v['dropped_iterations'],v['cache_hit_ratio']])
        if 'cache_comparison' in report:lines+=['','## Cache comparison','```json',json.dumps(report['cache_comparison'],indent=2),'```']
        if 'bottleneck_assessment' in report:lines+=['','## Resource and bottleneck observations','```json',json.dumps({'resources':report['resource_summary'],'database':report['database_summary'],'assessment':report['bottleneck_assessment']},indent=2),'```']
        lines+=['','## Limits',*['- '+v for v in report['limitations']],'','No S1/S2, Terraform apply/destroy, production reset or credential disclosure.']
        (output/'Stage10-Report.md').write_text('\n'.join(lines)+'\n',encoding='utf-8')
        print(json.dumps({'status':report['status'],'elapsed_seconds':report['elapsed_seconds'],'return_only':str(output/'Stage10-Execution-Review.json')}),flush=True)

if __name__=='__main__':sys.exit(main())
