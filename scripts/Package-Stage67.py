"""Create a source-only T04 handoff snapshot, reopen/extract it, and verify all hashes.
Never includes private inputs, Terraform provider binaries/state/plan or generated credentials.
"""
import argparse,datetime,hashlib,importlib.util,json,pathlib,sys,zipfile
R=pathlib.Path(__file__).resolve().parents[1]
EXCLUDED={'.git','.terraform','.venv','node_modules','local-private','__pycache__','dist'}
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def eligible(p):
 parts=p.relative_to(R).parts;n=p.name.lower()
 if any(x in EXCLUDED for x in parts):return False
 if 'deferred-implementation' in parts:return False
 if n=='stage67-manifest.json':return False
 if n.startswith('.env') and n!='.env.example':return False
 if '.tfstate' in n or n.endswith(('.tfplan','.pyc','.dump','.sql.gz','.pem','.key','.p12','.pfx','.ovpn','.zip','.exe')):return False
 if n.endswith(('.tfvars','.tfvars.json')):return False
 if n in {'plan','plan.json','kubeconfig','crash.log'} or n.startswith(('id_rsa','id_ed25519','crash.')):return False
 if p.is_symlink() or (hasattr(p,'is_junction') and p.is_junction()):raise ValueError('Symlink source refused')
 return True
def main():
 a=argparse.ArgumentParser();a.add_argument('--baseline',type=pathlib.Path,required=True);a.add_argument('--output',type=pathlib.Path,required=True);v=a.parse_args()
 out=v.output.resolve();out.mkdir(parents=True,exist_ok=True)
 if out.is_relative_to(R):raise ValueError('Delivery output must be outside source tree')
 files=sorted(p for p in R.rglob('*') if p.is_file() and eligible(p))
 entries=[]
 for p in files:
  rel=p.relative_to(R).as_posix();d=v.baseline/rel
  entries.append({'path':rel,'bytes':p.stat().st_size,'sha256':digest(p),'d_baseline_sha256':digest(d) if d.is_file() else None})
 manifest={'schema':1,'scope':'STAGE67_T04_SOURCE_HANDOFF_NOT_LMS_FINAL','created_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'self_excluded':True,'D_write':False,'cloud_write':False,'git_write':False,'files':entries}
 (R/'stage67-manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
 files.append(R/'stage67-manifest.json')
 name='VirtualBank_Stage67_Completed_20261212.zip';z=out/name
 with zipfile.ZipFile(z,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=9) as f:
  for p in files:f.write(p,p.relative_to(R).as_posix())
 extract=out/('verified-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f'));extract.mkdir()
 with zipfile.ZipFile(z) as f:
  assert f.testzip() is None
  for n in f.namelist():
   q=pathlib.PurePosixPath(n);assert not q.is_absolute() and '..' not in q.parts and ':' not in n and '\\' not in n
  f.extractall(extract)
 for p in files:assert (extract/p.relative_to(R)).read_bytes()==p.read_bytes()
 for item in entries:assert digest(extract/item['path'])==item['sha256']
 spec=importlib.util.spec_from_file_location('scanner67',R/'security/scan_secrets.py');scanner=importlib.util.module_from_spec(spec);spec.loader.exec_module(scanner)
 findings=scanner.findings(extract);assert not findings,findings
 report=out/'VirtualBank_Stage67_Completion_Report_20261212.md';report.write_bytes((R/'docs/stage67-handoff.md').read_bytes())
 assert report.read_bytes()==(extract/'docs/stage67-handoff.md').read_bytes()
 validation=json.loads((R/'evidence/T04/final-review/consolidated-status.json').read_text())
 receipt={'name':name,'bytes':z.stat().st_size,'sha256':digest(z),'files':len(files),'manifest_entries':len(entries),
 'checked_at':datetime.datetime.now(datetime.timezone.utc).isoformat(),'CRC':'PASS','fresh_extraction_byte_comparison':'PASS','all_manifest_hashes':'PASS','safe_paths':'PASS','excluded_sensitive_artifacts':'PASS','report_handoff_match':'PASS',
 'secret_scan':{'status':'PASS','findings':0,'scope':'regex current text tree of final extracted package; no binary/entropy/history guarantee','gitleaks':'NOT_RUN','git_history':'NOT_RUN'},
 'validation':validation,'D_write':False,'apply_destroy_cloud_fault_git_write':False,
 'historical_stage5_reference':{'bytes':370325,'sha256':'69cb736f61f06a576b0efdbd23877c34ae9b87af1ede1c62a3b1e5d882dc9869','prior_session_manifest_hashes_checked':162},
 'actual_solid_plan':'PILOT_SANITIZED_SUMMARY_REVIEWED_FULL_NOT_RUN','scope':'Stage67 T04 predeployment complete: latest Linux PASS, available actual pilot plan reviewed; no deployment/runtime success claimed',
 'return_from_user':'No further T04 validation requested; T05 deployment requires a separate instruction'}
 (out/'Stage67_Completion_Checks_20261212.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
 print(json.dumps({'zip':str(z),'bytes':z.stat().st_size,'sha256':digest(z),'files':len(files),'report':str(report),'checks':str(out/'Stage67_Completion_Checks_20261212.json')},indent=2))
if __name__=='__main__':main()
