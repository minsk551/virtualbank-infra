"""Generate a fresh private local Compose profile; never starts Docker."""
from pathlib import Path
import os,json,subprocess,sys
root=Path(__file__).resolve().parent.parent
folder=root/'local-private/compose'
folder.mkdir(parents=True,exist_ok=False)
if os.name=='nt':
 who=subprocess.check_output(['whoami'],text=True).strip()
 subprocess.run(['icacls',str(folder),'/inheritance:r','/grant:r',who+':(OI)(CI)F'],check=True,stdout=subprocess.DEVNULL)
subprocess.run([sys.executable,str(root/'scripts/create-test-cert.py'),str(folder)],check=True)
def put(name,value):
 with (folder/name).open('x',encoding='utf-8') as out:out.write(value)
owner=os.urandom(32).hex();runtime=os.urandom(32).hex()
put('owner-password',owner);put('runtime-password',runtime);put('ops-token',os.urandom(32).hex())
(folder/'signing-key').write_bytes(os.urandom(48))
base={'profile':'local','container_local':True,'signing_key_file':'/run/vb/signing-key','key_id':'local-v1','database_url':f'postgresql://vb_runtime:{runtime}@db:5432/virtualbank_local','require_sync':False,'port':8443,'cache_url':'http://cache:8081','operations_token_file':'/run/vb/ops-token','tls':{'cert':'/run/vb/tls.crt','key':'/run/vb/tls.key'}}
for name,port in [('a',8443),('b',8444)]:put('app-'+name+'.json',json.dumps(dict(base,origin='https://localhost:'+str(port))))
put('admin.json',json.dumps({'database_url':f'postgresql://vb_owner:{owner}@db:5432/virtualbank_local'}))
result=root/'local-private/compose-results';result.mkdir(exist_ok=False)
print(json.dumps({'status':'PREPARED','profile':'local-standalone','secrets':'protected local-private only','docker_started':False}))
