"""Read-only T06 diagnosis. Return safe state and SQLSTATE, never credentials or raw logs."""
import importlib.util
import json
from pathlib import Path
import subprocess
import os

HERE=Path(__file__).resolve().parent
root=Path('D:/College/Uni.3-2/[Infra]_Final_Task')
old=root/'local-private/T05/services-a832d26f5cb0'
s=importlib.util.spec_from_file_location('t05',root/'scripts/solid/Deploy-Stage8Services.py')
m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
run=HERE/'local-private/T06-ops';remote=m.Remote(root,run,json.loads((old/'deployment.json').read_text('utf-8-sig')))
script=r'''
import importlib.util,json,re,subprocess
from pathlib import Path
assert Path('/etc/virtualbank-node').read_text().strip()=='ops1'
home=Path('/opt/virtualbank/t06/ops-v1');store=Path('/srv/virtualbank/data/t06-ops')
spec=importlib.util.spec_from_file_location('ops',home/'Stage9Ops.py');ops=importlib.util.module_from_spec(spec);spec.loader.exec_module(ops)
result={'stage':'T06_DIAGNOSIS','read_only':True,'guest_changes':False,'secret_values_included':False}
for name in ['state.json','latest-backup.json','last-backup-failure.json']:
 p=store/name
 if p.exists():result[name]=json.loads(p.read_text())
query="""\\set VERBOSITY verbose
SELECT json_build_object('sync',EXISTS(SELECT 1 FROM pg_stat_replication WHERE application_name='db2' AND state='streaming' AND sync_state='sync'),
 'lag_bytes',(SELECT pg_wal_lsn_diff(pg_current_wal_lsn(),replay_lsn) FROM pg_stat_replication WHERE application_name='db2' LIMIT 1),
 'slot_lost',EXISTS(SELECT 1 FROM pg_replication_slots WHERE slot_name='vb_t06_db2' AND wal_status='lost'));
"""
try:
 cmd=ops.pgcmd('vb_monitor','psql','-X','-qAt','-v','ON_ERROR_STOP=1',interactive=True)
 r=subprocess.run(cmd,input=query.encode(),capture_output=True,timeout=45)
 result['monitor_sql']={'exit_code':r.returncode,'sqlstate':re.findall(r'ERROR:\s+([A-Z0-9]{5}):',r.stderr.decode(errors='replace'))}
 if not r.returncode:
  try:result['monitor_sql']['result']=json.loads(r.stdout)
  except ValueError:result['monitor_sql']['result_parse_failed']=True
 # Export only allowlisted failure classifications, never raw text/connection data.
 err=r.stderr.decode(errors='replace').lower()
 result['monitor_sql']['classes']=[key for key,needle in {'permission':'permission denied','authentication':'password authentication failed','tls':'certificate verify failed','docker_permission':'permission denied while trying to connect','hostname':'could not translate host name','syntax':'syntax error','connection_refused':'connection refused'}.items() if needle in err]
except Exception as e:result['monitor_sql']={'error_class':type(e).__name__}
result['services']={}
for name in ['backup.service','collect.service','backup.timer','collect.timer','dashboard.service']:
 r=subprocess.run(['systemctl','show','vb-t06-'+name,'-p','ActiveState','-p','SubState','-p','Result','-p','ExecMainStatus'],capture_output=True,text=True,timeout=10)
 result['services'][name]=dict(line.split('=',1) for line in r.stdout.splitlines() if '=' in line)
print(json.dumps(result))
'''
try:
 r=subprocess.run(['ssh',*remote.options,'vbadmin@'+remote.spec['nodes']['ops1']['ip'],'sudo -n python3 -'],input=script.encode(),capture_output=True,timeout=100)
 if r.returncode:raise RuntimeError('DIAGNOSIS_TRANSPORT_FAILED')
 result=json.loads(r.stdout.decode('utf-8-sig'))
 path=HERE/'results/Stage9-Ops-Diagnosis-Review.json';path.write_text(json.dumps(result,indent=2),encoding='utf-8')
 print(json.dumps({'status':'DIAGNOSIS_COMPLETE','return_only_this_file':str(path)}))
except Exception as e:print(json.dumps({'status':'BLOCKED','error_class':type(e).__name__,'guest_changes':False}));raise SystemExit(2)
