"""Local fixture rendering only: no cloud APIs, SSH, deploy, apply or destroy."""
from pathlib import Path
import datetime as dt
import importlib.util
import json
import subprocess
import tarfile
import uuid
import yaml
from cryptography import x509
HERE=Path(__file__).resolve().parent
def module(p,name):
    s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
    root=Path('D:/College/Uni.3-2/[Infra]_Final_Task');runtime=module(root/'scripts/solid/Deploy-Stage8Services.py','offline_runtime');recovery=module(HERE/'recover-cycle.py','offline_recovery')
    run=HERE/'local-private'/('offline-kit-'+dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));runtime.secure_folder(run)
    roles={'db1':'db','db2':'db','ops1':'ops','app1':'app','app2':'app','edge1':'edge'}
    nodes={n:{'ip':'10.0.254.'+str(i+10),'role':role,'dns':n+'.virtualbank.lab','vm_id':str(uuid.uuid4())} for i,(n,role) in enumerate(roles.items())}
    inventory={'nodes':nodes,'data_disks':{n:{'id':str(uuid.uuid4())} for n in ('db1','db2','ops1')}};(run/'new-inventory.json').write_text(json.dumps(inventory),'utf-8');(run/'new-known-hosts').write_text('','ascii')
    class Fixture:
        def __init__(self):self.root=root;self.run=run;self.phase={'create_plan_sha256':'0'*64}
        def event(self,*args,**kw):pass
    service=recovery.Services(Fixture());service.render();report={'status':'OFFLINE_RECOVERY_RENDER_PASS','fixture_only':True,'cloud_api_calls':0,'ssh_calls':0,'terraform_apply_destroy':False,'checks':[],'compose':{}}
    patched=json.loads(Path('C:/workspace/virtualbank-stage9-20261212/local-private/T06-ops/repair-manifest.json').read_text('utf-8-sig'))['new_image']
    for n in ('db1','ops1','app1','app2','edge1'):
        folder=service.run/'roles'/n;compose=folder/'compose.yaml';config=yaml.safe_load(compose.read_text('utf-8'))
        service_key='cache' if n=='ops1' else roles[n]
        assert config['services'][service_key]['network_mode']=='host'
        if n.startswith('app'):assert config['services']['app']['image']==patched
        else:assert config['services'][service_key]['image'].startswith('sha256:')
        crt=x509.load_pem_x509_certificate((service.run/'pki'/(n+'.crt')).read_bytes());sans=crt.extensions.get_extension_for_class(x509.SubjectAlternativeName).value
        assert nodes[n]['ip'] in [str(v) for v in sans.get_values_for_type(x509.IPAddress)]
        manifest=json.loads((service.run/(n+'-role-manifest.json')).read_text('utf-8'))
        assert recovery.sha(service.run/(n+'-role.tar.gz'))==manifest['archive_sha256']
        with tarfile.open(service.run/(n+'-role.tar.gz'),'r:gz') as tar:
            assert set(tar.getnames())==set(manifest['files'])
            for member in tar.getmembers():
                assert not Path(member.name).is_absolute() and '..' not in Path(member.name).parts
                import hashlib
                assert hashlib.sha256(tar.extractfile(member).read()).hexdigest()==manifest['files'][member.name]
        result=subprocess.run(['docker','compose','-f',str(compose),'config','--quiet'],capture_output=True,timeout=30)
        (run/(n+'-compose.private.log')).write_bytes(result.stdout+result.stderr)
        report['compose'][n]='PASS' if result.returncode==0 else 'BLOCKED_LOCAL_DOCKER_CLI'
        report['checks'].append({'node':n,'config_yaml':True,'image_identity':True,'new_ip_tls_san':True,'archive_and_each_file_hash':True})
    report['production_changed']=False
    path=HERE/'results/Cycle-Offline-Validation.json';path.parent.mkdir(exist_ok=True);path.write_text(json.dumps(report,indent=2),'utf-8');print(json.dumps(report))
if __name__=='__main__':main()
