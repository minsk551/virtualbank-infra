"""Run static T04 checks only. No CloudStack credentials, apply, SSH, image pulls or Git writes.
Example: python scripts/Run-InfraChecks.py --checkov-python <existing-venv-python> --checkov-cli <existing-checkov-script>
"""
import argparse,datetime,importlib.util,json,os,pathlib,shutil,subprocess,sys,tempfile
R=pathlib.Path(__file__).resolve().parents[1]
def load(name,path):
 spec=importlib.util.spec_from_file_location(name,R/path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def main():
 a=argparse.ArgumentParser();a.add_argument('--checkov-python',default=sys.executable);a.add_argument('--checkov-cli');v=a.parse_args()
 evidence=R/'evidence/T04';evidence.mkdir(parents=True,exist_ok=True)
 private=R/'local-private/T04/static';private.mkdir(parents=True,exist_ok=True)
 env=os.environ.copy()
 for key in list(env):
  if key.startswith(('CLOUDSTACK_','TF_VAR_','TF_LOG','TF_CLI_ARGS','BC_API_KEY')):env.pop(key)
 env.update(PYTHONUTF8='1',CHECKOV_SKIP_DOWNLOAD='true')
 results={}
 def run(name,command,expected=(0,),public_log=False):
  r=subprocess.run(command,cwd=R,capture_output=True,encoding='utf-8',errors='replace',env=env)
  (private/(name+'.stdout')).write_text(r.stdout,encoding='utf-8');(private/(name+'.stderr')).write_text(r.stderr,encoding='utf-8')
  results[name]={'status':'PASS' if r.returncode in expected else 'FAIL','exit_code':r.returncode}
  if public_log:(evidence/(name+'.txt')).write_text(r.stdout+r.stderr,encoding='utf-8')
  if r.returncode not in expected:raise RuntimeError(name+' failed; inspect local-private/T04/static')
  return r
 run('prepare-pilot-fixtures',[v.checkov_python,str(R/'scripts/Prepare-PilotFixtures.py')])
 tf=['terraform','-chdir='+str(R/'terraform')]
 run('terraform-fmt',tf+['fmt','-check','-recursive'],public_log=True)
 run('terraform-validate',tf+['validate','-no-color'],public_log=True)
 test=run('terraform-test',tf+['test','-json','-verbose'])
 rows=[json.loads(x) for x in test.stdout.splitlines() if x.startswith('{')]
 summary=next(x['test_summary'] for x in rows if x.get('type')=='test_summary')
 results['terraform-test']['summary']=summary
 policy=load('plan_policies','security/check_plan.py');mock={}
 for row in rows:
  if row.get('type')=='test_plan' and row.get('@testrun') in {'pilot','baseline','s2'}:
   mock[row['@testrun']]={**policy.summary(row['test_plan']),'scope':'MOCK_PROVIDER_SYNTHETIC_ONLY_NOT_SOLID_PLAN'}
   assert all(mock[row['@testrun']]['policies'].values())
 (evidence/'mock-plan-summary.json').write_text(json.dumps(mock,indent=2),encoding='utf-8')
 checkov=[v.checkov_python,v.checkov_cli] if v.checkov_cli else [v.checkov_python,'-m','checkov.main']
 common=['--framework','terraform','--external-checks-dir',str(R/'security/checkov'),'--skip-download','--compact','-o','json']
 r=run('checkov',checkov+['-d','terraform','--var-file',str(R/'tests/infra/static-inputs.fixture.hcl')]+common)
 data=json.loads(r.stdout);s=data.get('summary',data)
 assert s['passed']>=4 and s['failed']==0 and s['skipped']==0 and s['parsing_errors']==0, 'Empty/incomplete Checkov scan is not a pass'
 (evidence/'checkov.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
 results['checkov']['summary']=s
 r=run('checkov-negative',checkov+['-d','tests/infra/checkov-negative']+common,expected=(1,))
 data=json.loads(r.stdout);failed={x['check_id'] for x in data['results']['failed_checks']}
 assert failed=={'CKV_VB_1','CKV_VB_2'}
 (evidence/'checkov-negative.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
 r=run('checkov-host-negative',checkov+['-d','tests/infra/checkov-host-negative']+common,expected=(1,))
 data=json.loads(r.stdout);assert {x['check_id'] for x in data['results']['failed_checks']}=={'CKV_VB_3','CKV_VB_4'}
 (evidence/'checkov-host-negative.json').write_text(json.dumps(data,indent=2),encoding='utf-8')
 results['checkov-negative']['meaning']='PASS means both intentional violations were rejected; raw exit 1 is expected'
 run('infra-unit-tests',[sys.executable,'-m','unittest','discover','-s','tests/infra','-p','test_*.py','-v'],public_log=True)
 bash=shutil.which('bash')
 if os.name=='nt' and pathlib.Path(r'C:\Program Files\Git\bin\bash.exe').is_file():bash=r'C:\Program Files\Git\bin\bash.exe'
 if bash:
  for script in sorted((R/'scripts/solid').glob('*.sh')):
   try:run('bash-'+script.stem,[bash,'-n',str(script)])
   except RuntimeError:
    error=(private/('bash-'+script.stem+'.stderr')).read_text()
    if 'NtCreateDirectoryObject' not in error or '0xC0000022' not in error:raise
    results['shell-syntax']={'status':'BLOCKED','reason':'Git Bash runtime denied by session security (NtCreateDirectoryObject 0xC0000022); no permission changes attempted'}
    results['bash-'+script.stem]['status']='BLOCKED'
    break
 else:results['shell-syntax']={'status':'NOT_RUN','reason':'bash unavailable'}
 # Render only RFC5737 synthetic inputs. Validate Compose without contacting Docker daemon.
 renderer=load('render_solid','scripts/solid/render.py');inv=json.loads((R/'config/solid/inventory.example.json').read_text());sec=json.loads((R/'config/solid/app-secrets.example.json').read_text())
 for key in inv['images']:inv['images'][key]='fixture/'+key+'@sha256:'+'0'*64
 render_dir=private/'render-fixture';renderer.render(inv,sec,render_dir)
 for n in ['edge1','app1','app2','db1','ops1']:
  run('compose-config-'+n,['docker','compose','-f',str(render_dir/n/'compose.yaml'),'config','--quiet'])
 run('secret-scan',[sys.executable,'security/scan_secrets.py','--root',str(R),'--output',str(evidence/'secret-scan.json')])
 report={'checked_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'scope':'LOCAL_STATIC_AND_SYNTHETIC_MOCK_ONLY','results':results,
  'ci_remote_execution':'NOT_RUN_NO_GIT_WRITE','solid_plan':'NOT_RUN_REQUIRES_CREDENTIALED_USERDATA_FETCH_AND_PRIVATE_INPUTS','apply_destroy_cloud_git_writes':False,
  'runtime_validators':{'haproxy-c':'NOT_RUN_NO_LINUX_RUNTIME','cloud-init-schema':'NOT_RUN_NO_CLOUD_INIT','nft-check':'NOT_RUN_NO_LINUX_RUNTIME'}}
 (evidence/'validation-summary.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
 print(json.dumps(report,indent=2));return 0
if __name__=='__main__':sys.exit(main())
