"""Validate latest bootstrap and role fixtures in an existing local tools image.
No API, real credentials, original UserData, SSH, application start, image pull or firewall apply.
One user command: python scripts/Validate-Linux-Stage67.py --project-root <project>
"""
import argparse,base64,datetime,hashlib,importlib.util,json,os,pathlib,struct,subprocess,sys
from email import policy
from email.parser import BytesParser
def load(root,name,rel):
 s=importlib.util.spec_from_file_location(name,root/rel);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def generate(root,out):
 import yaml
 prep=load(root,'linux_prep','scripts/Prepare-SolidPilot.py')
 render=load(root,'linux_render','scripts/solid/render.py')
 pub=out/'synthetic.pub';pub.write_text('ssh-ed25519 '+base64.b64encode(struct.pack('>I',11)+b'ssh-ed25519'+struct.pack('>I',32)+bytes(range(32))).decode()+' SYNTHETIC_OFFLINE_ONLY\n')
 inv=json.loads((root/'config/solid/inventory.example.json').read_text());sec=json.loads((root/'config/solid/app-secrets.example.json').read_text())
 for k in inv['images']:inv['images'][k]='fixture/'+k+'@sha256:'+'0'*64
 render.render(inv,sec,out/'roles')
 checks=out/'checks';checks.mkdir()
 counts={'cloud_init':0,'bootstrap_nft':0,'embedded_shell':0,'source_shell':0,'embedded_python':0,'source_python':0,'role_nft':len(list((out/'roles').glob('*/config/firewall.nft'))),'haproxy':len(list((out/'roles').glob('*/config/haproxy.cfg')))}
 for name,original,standalone in [
  ('preserve',b'#cloud-config\napt:\n  preserve_sources_list: true\npackages: [ca-certificates]\nruncmd: [[touch, /run/synthetic-original]]\n',False),
  ('standalone',b'',True),('mime',b"#!/bin/sh\nprintf 'synthetic original not executed\\n'\n",False)]:
  p=out/name;p.mkdir()
  if not standalone:
   (p/'original-userdata.txt').write_bytes(original)
   (p/'original-receipt.json').write_text(json.dumps({'original_sha256':prep.sha(original),'template_id':'fixture-ubuntu'}))
  receipt=prep.prepare(root,p,pub,['198.51.100.10/32'],'SYNTHETIC_OFFLINE_ONLY',standalone=standalone)
  assert receipt['runtime_verified'] is False and receipt['original_preserved'] is (not standalone)
  roles={'pilot1':'pilot'} if standalone or name=='mime' else {n:v['role'] for n,v in inv['nodes'].items()}
  for node,role in roles.items():
   raw=(p/'merged-userdata.txt').read_bytes().replace(b'__VB_NODE__',node.encode()).replace(b'__VB_ROLE__',role.encode())
   if raw.startswith(b'#cloud-config'):cfg=yaml.safe_load(raw)
   else:
    parts=list(BytesParser(policy=policy.default).parsebytes(raw).walk())
    configs=[x.get_content() for x in parts if x.get_content_type()=='text/cloud-config'];assert len(configs)==1
    cfg=yaml.safe_load(configs[0])
    for i,x in enumerate(parts):
     if x.get_content_type()=='text/x-shellscript':
      (checks/f'{name}-{node}-original-{i}.sh').write_bytes(x.get_payload(decode=True));counts['embedded_shell']+=1
   assert cfg['ssh_pwauth'] is False and cfg['disable_root'] is True
   assert ['/usr/local/sbin/vb-bootstrap-finalize'] in cfg['runcmd']
   (checks/f'{name}-{node}.yaml').write_text('#cloud-config\n'+yaml.safe_dump(cfg,sort_keys=False),encoding='utf-8',newline='\n');counts['cloud_init']+=1
   for item in cfg['write_files']:
    content=item['content'];label=pathlib.PurePosixPath(item['path']).name
    if label=='firewall.nft':
     assert 'policy drop;' in content
     (checks/f'{name}-{node}.nft').write_text(content,encoding='utf-8',newline='\n');counts['bootstrap_nft']+=1
    elif content.startswith('#!') and 'python' in content.splitlines()[0]:
     (checks/f'{name}-{node}-{label}.py').write_text(content,encoding='utf-8',newline='\n');counts['embedded_python']+=1
    elif content.startswith('#!'):
     (checks/f'{name}-{node}-{label}.sh').write_text(content,encoding='utf-8',newline='\n');counts['embedded_shell']+=1
 for p in (root/'scripts/solid').glob('*.sh'):
  (checks/('source-'+p.name)).write_bytes(p.read_bytes());counts['source_shell']+=1
 for p in (root/'scripts/solid').glob('bootstrap-finalize.py'):
  (checks/('source-'+p.name)).write_bytes(p.read_bytes());counts['source_python']+=1
 script='''#!/usr/bin/env bash
set -euo pipefail
for p in /checks/checks/*.sh; do bash -n "$p"; printf 'SHELL PASS: %s\\n' "$p"; done
python3 -c 'import ast,pathlib; [(ast.parse(p.read_text()),print("PYTHON PASS:",p.name)) for p in pathlib.Path("/checks/checks").glob("*.py")]'
for p in /checks/checks/*.yaml; do cloud-init schema --config-file "$p"; done
mkdir -p /run/vb
openssl req -x509 -newkey rsa:2048 -nodes -keyout /run/vb/tls.key -out /run/vb/ca.crt -days 1 -subj '/CN=fixture.invalid' >/dev/null 2>&1
cat /run/vb/ca.crt /run/vb/tls.key > /run/vb/tls.pem
for p in /checks/roles/*/config/haproxy.cfg; do haproxy -c -f "$p"; done
for p in /checks/checks/*.nft /checks/roles/*/config/firewall.nft; do nft -c -f "$p"; printf 'NFT PASS: %s\\n' "$p"; done
cloud-init --version
haproxy -v
nft --version
printf '\\nLATEST_PILOT_LINUX_VALIDATION_PASS\\n'
'''
 (out/'run.sh').write_text(script,encoding='utf-8',newline='\n')
 return counts
def main():
 a=argparse.ArgumentParser();a.add_argument('--project-root',type=pathlib.Path,default=pathlib.Path(__file__).resolve().parents[1]);a.add_argument('--image',default='virtualbank-static-validator:stage67');args=a.parse_args()
 root=args.project_root.resolve();now=datetime.datetime.now(datetime.timezone.utc)
 out=root/'local-private/T04'/('linux-final-'+now.strftime('%Y%m%dT%H%M%S%fZ'));out.mkdir(parents=True)
 ev=root/'evidence/T04/final-review';ev.mkdir(parents=True,exist_ok=True)
 report={'checked_at':now.isoformat(),'scope':'LATEST_CODE_SYNTHETIC_PRESERVE_STANDALONE_MIME_AND_ROLE_FIXTURES','image':args.image,'cloud_api_or_deployment':False,'source_hashes':{p.relative_to(root).as_posix():hashlib.sha256(p.read_bytes()).hexdigest() for p in [root/'scripts/Prepare-SolidPilot.py',root/'scripts/solid/render.py',root/'scripts/solid/bootstrap-finalize.py',*sorted((root/'scripts/solid').glob('*.sh'))]}}
 report['fixture_checks']=generate(root,out);report['python_contract_checks']='PASS'
 env=os.environ.copy()
 for k in list(env):
  if k.startswith(('CLOUDSTACK_','TF_VAR_','TF_LOG')):env.pop(k)
 cmd=['docker','run','--rm','--pull=never','--network','none','--cap-add','NET_ADMIN','--mount',f'type=bind,source={out},target=/checks,readonly',args.image,'bash','/checks/run.sh']
 result=subprocess.run(cmd,capture_output=True,encoding='utf-8',errors='replace',env=env)
 log=result.stdout+result.stderr;(ev/'latest-linux-validation.txt').write_text(log,encoding='utf-8')
 report['exit_code']=result.returncode
 report['status']='PASS' if result.returncode==0 and 'LATEST_PILOT_LINUX_VALIDATION_PASS' in result.stdout else 'BLOCKED' if 'Access is denied' in log or 'permission denied' in log.lower() else 'FAIL'
 report['linux_validator_execution']='PASS' if report['status']=='PASS' else 'NOT_COMPLETED'
 report['reason']='Docker daemon access denied by this session; run same command in the user normal PowerShell.' if report['status']=='BLOCKED' else None
 (ev/'latest-linux-validation.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
 print(json.dumps(report,indent=2));return 0 if report['status']=='PASS' else 2 if report['status']=='BLOCKED' else 1
if __name__=='__main__':sys.exit(main())
