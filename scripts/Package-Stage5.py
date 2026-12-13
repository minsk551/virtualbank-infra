"""Allowlist development handoff, never an LMS submission or deployment action."""
from pathlib import Path
import json,hashlib,zipfile,subprocess,sys,datetime,re,tempfile,ast,shutil
root=Path(__file__).resolve().parent.parent
target=Path('D:/College/Uni.3-2/[Infra]_Final_Task')
out=Path(sys.argv[1]).resolve() if len(sys.argv)>1 else root.parent/'virtualbank-stage5-delivery'
out.mkdir(parents=True,exist_ok=True)
e=root/'evidence/T03-stage5'
ps_bin=shutil.which('pwsh') or 'powershell'
def sha(data):return hashlib.sha256(data).hexdigest()
def putjson(path,data):path.parent.mkdir(parents=True,exist_ok=True);path.write_text(json.dumps(data,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
def run(command,cwd=root):
 p=subprocess.run(command,cwd=cwd,text=True,capture_output=True,encoding='utf-8',errors='replace')
 if p.returncode:raise RuntimeError('Check failed: '+str(command[0])+': '+p.stdout[-200:]+p.stderr[-200:])
 return p
# No dependency downloads or Docker mutation. All build outputs stay outside the package.
checks=[]
for args,label in [(['npm.cmd','run','typecheck'],'typecheck'),(['npm.cmd','run','build'],'build'),(['docker','compose','-f','compose.local.yaml','config','--quiet'],'compose_config')]:run(args);checks.append(label)
for p in (root/'scripts').glob('*.py'):ast.parse(p.read_text(encoding='utf-8-sig'))
checks.append('python_syntax')
for p in [*list((root/'scripts').glob('*.mjs')),root/'app/web/app.js']:run(['node','--check',str(p)])
checks.append('javascript_syntax')
ps=[ps_bin,'-NoProfile','-Command',"$tokens=$null; $errors=$null; [System.Management.Automation.Language.Parser]::ParseFile('"+str(root/'scripts/Merge-Stage5.ps1')+"',[ref]$tokens,[ref]$errors) | Out-Null; if($errors.Count){exit 1}"]
run(ps);checks.append('powershell_merge_syntax')
required=['tests/core.test.ts','tests/integration.test.ts','tests/crash-worker.ts','tests/stage5.test.ts','app/web/index.html','app/web/style.css','app/web/app.js','compose.local.yaml','Dockerfile','scripts/verify-compose.mjs','app/db/migrations/002_public_products_grant.sql']
for p in required:assert (root/p).is_file(),p
putjson(e/'static-checks.json',{'checked_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'status':'PASS','checks':checks,'dependency_installation':'not performed; unchanged lockfile and retained node_modules','docker_build_up':'NOT_RUN','postgres17':'NOT_VERIFIED'})
topfiles={'.dockerignore','.env.example','.gitignore','AGENTS.md','README.md','README_STAGE3.md','THIRD_PARTY.md','ai-log.md','package.json','package-lock.json','requirements-dev.lock.txt','requirements-test.lock.txt','tsconfig.json','versions.lock.md','stage3-manifest.json','stage4-manifest.json','Dockerfile','compose.local.yaml'}
dirs={'app','config','diagrams','docs','evidence','scripts','terraform','stage1','tests'}
blocked={'.git','.venv','.terraform','local-private','node_modules','dist','__pycache__','.github'}
def allowed(p):
 rel=p.relative_to(root)
 if any(x in blocked for x in rel.parts):return False
 if rel.as_posix()=='output/VirtualBank_AI_Execution_Plan.md':return True
 if len(rel.parts)==1:return rel.name in topfiles
 if rel.parts[0] not in dirs:return False
 name=p.name.lower()
 if 'tfstate' in name or ('.tfvars' in name and not name.endswith('.tfvars.example')) or name in {'.env','plan','plan.json'}:return False
 if p.suffix.lower() in {'.pem','.key','.pfx','.p12','.dump','.tap','.log','.pyc','.zip'}:return False
 return p.suffix.lower() in {'.md','.json','.yaml','.yml','.mmd','.ts','.js','.mjs','.py','.ps1','.sql','.txt','.hcl','.tf','.example','.html','.css'} or p.name in {'.gitignore','.dockerignore'}
def manifest():
 files=[];baseline=[]
 for p in sorted(root.rglob('*')):
  if p.is_file() and allowed(p):
   assert not p.is_symlink();rel=p.relative_to(root).as_posix();data=p.read_bytes();files.append({'path':rel,'bytes':len(data),'sha256':sha(data)})
   old=target/rel
   if old.is_file():baseline.append({'path':rel,'sha256':sha(old.read_bytes())})
 result={'version':1,'scope':'Stage5 local implementation handoff; not final LMS submission','d_apply_executed':False,'files':files,'baseline':baseline}
 putjson(root/'stage5-manifest.json',result);return result
def scan(paths):
 # Check generated credentials without printing or exporting them.
 secretset=set();urls=set()
 def collect(v):
  if isinstance(v,dict):
   for k,x in v.items():
    if k in {'password','hash'} and isinstance(x,str) and len(x)>=16:secretset.add(x)
    if k in {'database_url','ownerUrl','appUrl'} and isinstance(x,str):urls.add(x)
    collect(x)
  elif isinstance(v,list):
   for x in v:collect(x)
 for p in (root/'local-private').rglob('*.json'):
  if 'pgdata' in p.parts:continue
  try:collect(json.loads(p.read_text(encoding='utf-8')))
  except (ValueError,UnicodeError):pass
 for p in (root/'local-private').rglob('*'):
  if p.is_file() and p.name in {'ops-token','owner-password','runtime-password'}:secretset.add(p.read_text().strip())
 for rel,data in paths:
  text=data.decode('utf-8')
  assert not re.search(r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',text),rel
  assert not re.search(r'(?:AKIA|ASIA)[A-Z0-9]{16}',text),rel
  assert not re.search(r'gh[pousr]_[A-Za-z0-9]{30,}',text),rel
  assert not any(u in text for u in urls),rel
  assert not secretset.intersection(re.findall(r'[A-Za-z0-9_+/=-]{16,}',text)),rel
 return {'status':'PASS','generated_credential_values_checked':len(secretset),'patterns':'private key PEM, AWS-like, GitHub-like, generated credentials and connection URLs','gitleaks':'NOT_RUN_NOT_INSTALLED','scope':'selected package files; no Git history scan or blanket secret-free guarantee'}
zip_path=out/'VirtualBank_Stage5_Web_Local_Integration_20261211.zip'
def makezip(m):
 payload=[(x['path'],(root/x['path']).read_bytes()) for x in m['files']]+[('stage5-manifest.json',(root/'stage5-manifest.json').read_bytes())]
 scan_result=scan(payload)
 with zipfile.ZipFile(zip_path,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as z:
  for name,data in payload:z.writestr(name,data)
 return payload,scan_result
def extract_verify(m,label):
 folder=Path(tempfile.mkdtemp(prefix='vb5-'+label+'-',dir=str(out)))
 with zipfile.ZipFile(zip_path) as z:
  assert z.testzip() is None
  expected={x['path'] for x in m['files']}|{'stage5-manifest.json'};assert set(z.namelist())==expected
  for name in z.namelist():assert not Path(name).is_absolute() and '..' not in Path(name).parts
  z.extractall(folder)
 for item in m['files']:assert sha((folder/item['path']).read_bytes())==item['sha256'],item['path']
 for name in required:assert (folder/name).is_file(),name
 return folder
def merge_fixture(extracted,m):
 fixture=Path(tempfile.mkdtemp(prefix='vb5-target-',dir=str(out)))
 for item in m['baseline']:
  p=fixture/item['path'];p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((target/item['path']).read_bytes())
 cmd=[ps_bin,'-NoProfile','-File',str(extracted/'scripts/Merge-Stage5.ps1'),'-Target',str(fixture)]
 run(cmd);run(cmd+['-Apply']);run(cmd+['-Apply'])
 for item in m['files']:assert sha((fixture/item['path']).read_bytes())==item['sha256']
 assert list((fixture/'local-private').glob('stage5-merge-backup-*/journal.json'))
 p=fixture/'README.md';p.write_text('fixture concurrent edit',encoding='utf-8')
 failure=subprocess.run(cmd+['-Apply'],cwd=root,capture_output=True)
 assert failure.returncode!=0 and p.read_text()=='fixture concurrent edit'
 return {'preview':'PASS','apply':'PASS','idempotent_reapply':'PASS','conflict_rejected':'PASS','backup_journal':'PASS','file_hashes':'PASS','D_actual_apply':False}
m=manifest();payload,scan_result=makezip(m);first=extract_verify(m,'review');merges=merge_fixture(first,m)
review={'checked_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'status':'PASS','reviewed_source_files':len(m['files']),'required_test_sources':'PASS','crc_and_extraction_hashes':'PASS','merge_fixture':merges,'secret_review':scan_result,'final_receipt':'delivery-manifest.json next to the ZIP records final ZIP bytes/hash and independent final extraction','not_claimed':['Docker runtime','cloud','PostgreSQL17','Git history secret scan']}
putjson(e/'package-review.json',review)
# Add the completed review as data and validate the final delivery again.
m=manifest();payload,scan_result=makezip(m);final=extract_verify(m,'final');final_merge=merge_fixture(final,m)
receipt={'name':zip_path.name,'bytes':zip_path.stat().st_size,'sha256':sha(zip_path.read_bytes()),'files':len(payload),'final_crc':'PASS','final_extraction_hashes':'PASS','final_merge_fixture':final_merge,'secret_review':scan_result,'d_write':False,'cloud_write':False,'git_write':False}
putjson(out/'delivery-manifest.json',receipt)
handoff=out/'VirtualBank_Stage5_Report_and_Handoff_20261211.md'
handoff.write_text((root/'docs/stage5-handoff.md').read_text(encoding='utf-8')+'\n\n## 최종 전달 검사\n\n- ZIP '+str(receipt['bytes'])+'바이트 / '+str(receipt['files'])+'파일.\n- SHA256 `'+receipt['sha256']+'`.\n- 최종 CRC·새 폴더 압축 해제·모든 manifest 파일 해시·시험소스 포함·제한된 비밀 패턴/생성 인증자료 검사 PASS.\n- 최종 전달본의 병합 preview/적용/재적용/해시/백업 journal/충돌 거절을 별도 C: fixture에서 확인했다. D:에는 적용하지 않았다.\n- Docker 실제 실행·17 호환성·클라우드·Git 쓰기는 미수행이다.\n',encoding='utf-8')
print(json.dumps(receipt,ensure_ascii=False))
