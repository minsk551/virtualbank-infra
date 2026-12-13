"""Deploy and verify the T05 service on the already-created owned VMs. No Terraform/cloud mutations."""
import argparse
import base64
from concurrent.futures import ThreadPoolExecutor, as_completed
import datetime as dt
import gzip
import hashlib
import importlib.util
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tarfile
import time
import uuid
from cryptography import x509
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID,ExtendedKeyUsageOID

ORIGIN_PLAN='a4915ce3cccdbbf86b4565dae82e52642a953998a19baf52c62dc4995f3b1e5f'
ACTIVE=['db1','ops1','app1','app2','edge1']
ROLES={'db1':'db','ops1':'ops','app1':'app','app2':'app','edge1':'edge','db2':'db'}
ASSET=Path(__file__).parent
def load(path):return json.loads(Path(path).read_text('utf-8-sig'))
def save(path,value):Path(path).write_text(json.dumps(value,indent=2),encoding='utf-8')
def sha(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for chunk in iter(lambda:f.read(1048576),b''):h.update(chunk)
    return h.hexdigest()
def module(path):
    s=importlib.util.spec_from_file_location('service_render',path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def write_once(path,data):
    if not path.exists():path.write_bytes(data)
def secure_folder(path):
    path.mkdir(parents=True,exist_ok=True)
    if os.name=='nt':
        who=subprocess.check_output(['whoami'],text=True).strip()
        result=subprocess.run(['icacls',str(path),'/inheritance:r','/grant:r',who+':(OI)(CI)F'],capture_output=True)
        if result.returncode:raise RuntimeError('Cannot protect local secret directory ACL')
    else:path.chmod(0o700)
def capture(args,log,cwd=None,env=None,input=None,timeout=None):
    log.parent.mkdir(parents=True,exist_ok=True)
    options={'input':input} if input is not None else {'stdin':subprocess.DEVNULL}
    try:
        result=subprocess.run([str(a) for a in args],cwd=cwd,env=env,capture_output=True,timeout=timeout,**options)
    except subprocess.TimeoutExpired as exc:
        log.write_bytes((exc.stdout or b'')+(exc.stderr or b'')+b'\nLOCAL_COMMAND_TIMEOUT\n')
        raise RuntimeError('Command timed out; inspect '+log.name) from None
    log.write_bytes(result.stdout+result.stderr)
    if result.returncode:raise RuntimeError('Command failed; inspect '+log.name)
    return result.stdout
def pki(folder,nodes):
    folder.mkdir(exist_ok=True);key_file=folder/'ca.key';crt_file=folder/'ca.crt'
    now=dt.datetime.now(dt.timezone.utc)
    if key_file.exists():key=serialization.load_pem_private_key(key_file.read_bytes(),password=None)
    else:
        if crt_file.exists():raise ValueError('Existing CA certificate without its private key')
        key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        key_file.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
    name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'VirtualBank T05 Lab CA')])
    if crt_file.exists():ca=x509.load_pem_x509_certificate(crt_file.read_bytes())
    else:
        ca=(x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now-dt.timedelta(minutes=5)).not_valid_after(now+dt.timedelta(days=30))
            .add_extension(x509.BasicConstraints(ca=True,path_length=0),True)
            .add_extension(x509.KeyUsage(True,False,False,False,False,True,True,False,False),True).sign(key,hashes.SHA256()))
        crt_file.write_bytes(ca.public_bytes(serialization.Encoding.PEM))
    if ca.public_key().public_numbers()!=key.public_key().public_numbers():raise ValueError('CA key/certificate mismatch')
    for node,value in nodes.items():
        k=folder/(node+'.key');c=folder/(node+'.crt')
        if c.exists() and k.exists():continue
        if c.exists() or k.exists():raise ValueError('Partial leaf certificate material; inspect locally')
        leaf_key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
        names=[x509.DNSName(value['dns']),x509.IPAddress(ipaddress.ip_address(value['ip']))]
        if node=='edge1':names.append(x509.DNSName('virtualbank.lab'))
        cert=(x509.CertificateBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,value['dns'])]))
            .issuer_name(ca.subject).public_key(leaf_key.public_key()).serial_number(x509.random_serial_number())
            .not_valid_before(now-dt.timedelta(minutes=5)).not_valid_after(now+dt.timedelta(days=14))
            .add_extension(x509.BasicConstraints(ca=False,path_length=None),True).add_extension(x509.SubjectAlternativeName(names),False)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]),False).sign(key,hashes.SHA256()))
        k.write_bytes(leaf_key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
        c.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
def build_context(root,run):
    target=run/'build-context';target.mkdir(exist_ok=True)
    for name in ['Dockerfile','package.json','package-lock.json','tsconfig.json']:
        shutil.copyfile(root/name,target/name)
    for name in ['app','tests']:
        shutil.copytree(root/name,target/name,dirs_exist_ok=True,ignore=shutil.ignore_patterns('__pycache__','node_modules','*.pyc'))
    (target/'scripts').mkdir(exist_ok=True);shutil.copyfile(root/'scripts/build.mjs',target/'scripts/build.mjs')
    fingerprint=hashlib.sha256()
    for p in sorted(target.rglob('*')):
        if p.is_file():fingerprint.update(str(p.relative_to(target)).replace('\\','/').encode()+b'\0'+p.read_bytes())
    return target,fingerprint.hexdigest()
def images(root,run):
    logs=run/'logs';info=capture(['docker','info','--format','{{.OSType}}'],logs/'docker-info-private.log').decode().strip()
    if info!='linux':raise ValueError('Docker must be running with Linux containers')
    context,source_hash=build_context(root,run);tag='virtualbank-t05:'+source_hash[:16]
    result=subprocess.run(['docker','image','inspect',tag],capture_output=True)
    if result.returncode:
        print('Building the application image from protected source-only context.',flush=True)
        capture(['docker','build','--platform','linux/amd64','--tag',tag,'.'],logs/'build-app-private.log',cwd=context)
    refs={'app':tag,'postgres':'postgres:18-bookworm','haproxy':'haproxy:3.2-trixie'}
    previous=load(run/'image-identities.json') if (run/'image-identities.json').exists() else {}
    result={};(run/'images').mkdir(exist_ok=True)
    for kind,ref in refs.items():
        expected=previous.get(kind)
        if expected and expected.get('source_ref')==ref:
            exists=subprocess.run(['docker','image','inspect',expected['id']],capture_output=True)
            if exists.returncode and (run/'images'/expected['archive']).is_file():
                capture(['docker','load','--input',run/'images'/expected['archive']],logs/('reload-'+kind+'-private.log'))
            ref=expected['id']
        elif kind!='app':
            print('Resolving official '+kind+' image and pinning its exact local image ID.',flush=True)
            capture(['docker','pull','--platform','linux/amd64',ref],logs/('pull-'+kind+'-private.log'))
        data=json.loads(capture(['docker','image','inspect',ref],logs/('inspect-'+kind+'-private.json')))[0]
        image_id=data['Id']
        if not re.fullmatch('sha256:[0-9a-f]{64}',image_id) or data['Os']!='linux' or data['Architecture']!='amd64':raise ValueError('Unexpected image identity/platform')
        filename=kind+'-'+image_id[7:19]+'.tar.gz';archive=run/'images'/filename
        if not archive.exists():
            raw=archive.with_suffix('');capture(['docker','save','--output',raw,image_id],logs/('save-'+kind+'-private.log'))
            temporary=archive.with_suffix('.gz.partial')
            with raw.open('rb') as src,gzip.open(temporary,'wb',compresslevel=1) as dst:shutil.copyfileobj(src,dst,1048576)
            os.replace(temporary,archive)
            if not raw.resolve().is_relative_to((run/'images').resolve()):raise ValueError('Unsafe temporary archive path')
            raw.unlink()
        result[kind]={'id':image_id,'source_ref':refs[kind],'archive':filename,'archive_sha256':sha(archive),'identity_kind':'docker-image-id-sha256'}
    save(run/'image-identities.json',result);return result
def role_files(root,run,spec,identities):
    inv={'nodes':spec['nodes'],'images':{k:v['id'] for k,v in identities.items()},'origin':spec['origin'],'db_name':'virtualbank',
         'admin_cidrs':['192.0.2.2/32'],'client_cidrs':['192.0.2.2/32'],'require_sync':False,'deployment_phase':'T05','cache_enabled':True}
    owner=(run/'owner-password').read_text();runtime=(run/'runtime-password').read_text()
    suffix='@db1.virtualbank.lab:5432/virtualbank?sslmode=verify-full&sslrootcert=/run/vb/ca.crt'
    app={'database_url':'postgresql://vb_runtime:'+runtime+suffix,'signing_key_file':'/run/vb/signing-key','operations_token_file':'/run/vb/operations-token','key_id':'solid-t05-v1'}
    out=run/'roles';module(root/'scripts/solid/render.py').render(inv,app,out)
    for node in ACTIVE:
        folder=out/node;secret=folder/'secrets';secret.mkdir(exist_ok=True)
        for name,source in [('ca.crt','ca.crt'),('tls.crt',node+'.crt'),('tls.key',node+'.key')]:shutil.copyfile(run/'pki'/source,secret/name)
        if ROLES[node] in {'edge','ops'}:(secret/'tls.pem').write_bytes((secret/'tls.key').read_bytes()+(secret/'tls.crt').read_bytes())
        if ROLES[node]=='app':
            shutil.copyfile(run/'signing-key',secret/'signing-key');shutil.copyfile(run/'operations-token',secret/'operations-token')
        if node=='db1':
            shutil.copyfile(run/'owner-password',secret/'owner-password');shutil.copyfile(run/'runtime-password',secret/'runtime-password')
            save(secret/'admin.json',{'database_url':'postgresql://vb_owner:'+owner+suffix,'runtime_database_url':app['database_url']})
        (folder/'deploy-role.sh').write_bytes((root/'scripts/solid/deploy-role.sh').read_bytes().replace(b'\r\n',b'\n'))
        payloads={}
        archive=run/(node+'-role.tar.gz')
        with tarfile.open(archive,'w:gz') as tar:
            for p in sorted(folder.rglob('*')):
                if p.is_file():
                    rel=p.relative_to(folder).as_posix();payloads[rel]=sha(p);tar.add(p,arcname=rel,recursive=False)
        save(run/(node+'-role-manifest.json'),{'files':payloads,'archive_sha256':sha(archive)})
        required={'db1':['postgres','app'],'ops1':['app','haproxy'],'app1':['app'],'app2':['app'],'edge1':['haproxy']}[node]
        node_spec={'node':node,'role':ROLES[node],'ip':spec['nodes'][node]['ip'],'deployment_id':spec['deployment_id'],
                   'images':{k:identities[k] for k in required}}
        if node=='db1':node_spec['data_disk']=spec['data_disk']
        save(run/(node+'-node.json'),node_spec)

class Remote:
    def __init__(self,root,run,spec):
        self.root=root;self.run=run;self.spec=spec;self.key=Path(os.environ['USERPROFILE'])/'.ssh/finsh_bastion'
        self.known=root/'local-private/T05/full-known-hosts'
        if not self.key.is_file() or not self.known.is_file():raise ValueError('Existing SSH key/known-host records missing')
        self.options=['-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes','-o','ConnectTimeout=10','-o','ConnectionAttempts=1','-o','ServerAliveInterval=5','-o','ServerAliveCountMax=3','-o','UserKnownHostsFile='+str(self.known),'-i',str(self.key)]
    def incoming(self,node):return '/var/tmp/'+self.spec['deployment_id']+'-'+node
    def ssh(self,node,command,label,timeout=60):
        return capture(['ssh','-n',*self.options,'vbadmin@'+self.spec['nodes'][node]['ip'],command],self.run/'logs'/(node+'-'+label+'-private.log'),timeout=timeout)
    def scp(self,node,source,target,label):
        return capture(['scp',*self.options,str(source),'vbadmin@'+self.spec['nodes'][node]['ip']+':'+target],self.run/'logs'/(node+'-'+label+'-private.log'),timeout=600)
    def prepare(self,node,identities):
        incoming=self.incoming(node)
        self.ssh(node,'sudo -n install -d -m 700 -o vbadmin -g vbadmin '+incoming,'incoming')
        self.scp(node,ASSET/'Guest-Stage8Services.py',incoming+'/guest.py','copy-guest')
        self.scp(node,self.run/(node+'-node.json'),incoming+'/node.json','copy-spec')
        self.scp(node,self.run/(node+'-role-manifest.json'),incoming+'/role-manifest.json','copy-manifest')
        self.scp(node,self.run/(node+'-role.tar.gz'),incoming+'/role.tar.gz','copy-role')
        for data in load(self.run/(node+'-node.json'))['images'].values():
            present=False
            try:
                actual=json.loads(self.ssh(node,'sudo -n docker image inspect '+data['id'],'cached-image-'+data['id'][7:19]))
                present=bool(actual) and actual[0]['Id']==data['id']
            except Exception:pass
            if not present:self.scp(node,self.run/'images'/data['archive'],incoming+'/'+data['archive'],'copy-image-'+data['id'][7:19])
        self.phase(node,'setup');print(node+': runtime/images/config prepared',flush=True)
    def phase(self,node,phase):
        try:
            raw=self.ssh(node,'sudo -n --preserve-env=SSH_CONNECTION python3 '+self.incoming(node)+'/guest.py --incoming '+self.incoming(node)+' --phase '+phase,phase,timeout=600)
            report=json.loads(raw.decode('utf-8-sig').strip().splitlines()[-1])
            if report.get('status')!='NODE_PHASE_PASS' or report.get('node')!=node:raise ValueError('Guest phase result invalid')
            return report
        except Exception:
            try:self.ssh(node,'sudo -n tail -n 160 '+self.incoming(node)+'/guest-private.log','diagnostic-'+phase)
            except Exception:pass
            raise
    def launch(self,node):
        self.phase(node,'deploy');self.phase(node,'commit');print(node+': service launched and fresh SSH/firewall commit passed',flush=True)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--project-root',type=Path,required=True)
    parser.add_argument('--infrastructure-run',type=Path);a=parser.parse_args()
    run=None;phase='preflight';lock=None
    try:
        root=a.project_root.resolve(strict=True);apply_dir=(a.infrastructure_run or root/'local-private/T04/plan-full-20261212T072644506Z/recovery-20261212T080853481Z').resolve(strict=True)
        if not apply_dir.is_relative_to((root/'local-private/T04').resolve()):raise ValueError('Infrastructure runtime evidence must stay in this project private T04 directory')
        proof=load(apply_dir/'T05-Full-Apply-Review.json');inventory=load(apply_dir/'Full-Deployment-Inventory-private.json')
        if proof.get('status')!='FULL_INFRASTRUCTURE_RUNTIME_PASS' or proof.get('runtime_passed')!=6 or proof.get('original_pilots_unchanged') is not True:raise ValueError('The six-VM runtime pass is required')
        origin_plan=proof.get('original_creation_plan_sha256','')
        if not re.fullmatch('[0-9a-f]{64}',origin_plan) or (a.infrastructure_run is None and origin_plan!=ORIGIN_PLAN) or proof['plan_sha256']!=inventory['plan_sha256']:raise ValueError('Deployment identity differs')
        checked=dt.datetime.fromisoformat(proof['checked_at_utc'].replace('Z','+00:00'))
        if not -60<=(dt.datetime.now(dt.timezone.utc)-checked).total_seconds()<=86400:raise ValueError('Use the successful six-VM runtime report from the last 24 hours')
        run=root/'local-private/T05'/('services-'+proof['plan_sha256'][:12]);secure_folder(run);(run/'logs').mkdir(exist_ok=True)
        lock=(run/'.service-deployment.lock').open('a+b')
        if lock.tell()==0:lock.write(b'0');lock.flush()
        lock.seek(0)
        if os.name=='nt':
            import msvcrt
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(lock.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
        nodes={node:{'role':role,'ip':inventory['addresses'][node],'dns':node+'.virtualbank.lab','vm_id':inventory['node_ids'][node]} for node,role in ROLES.items()}
        for value in nodes.values():ipaddress.IPv4Address(value['ip'])
        if len({v['ip'] for v in nodes.values()})!=6:raise ValueError('Duplicate VM addresses')
        current=load(root/'local-private/T04/state/full/terraform.tfstate')
        managed={i['index_key']:i['attributes']['id'] for r in current['resources'] if r['type']=='cloudstack_instance' for i in r['instances']}
        if managed!={node:value['vm_id'] for node,value in nodes.items()}:raise ValueError('Current Terraform VM identities differ from the runtime proof')
        db_disk=next(i['attributes'] for r in current['resources'] if r['type']=='cloudstack_disk' for i in r['instances'] if i['index_key']=='db1')
        if db_disk['id']!=inventory['data_disks']['db1']['id'] or db_disk['virtual_machine_id']!=nodes['db1']['vm_id']:raise ValueError('Primary data-volume attachment differs')
        deployment_file=run/'deployment.json'
        if deployment_file.exists():
            spec=load(deployment_file)
            if spec['nodes']!=nodes or spec['data_disk']['volume_id']!=inventory['data_disks']['db1']['id']:raise ValueError('Existing deployment manifest belongs to other resources')
        else:
            spec={'stage':'T05','deployment_id':'vb-t05-'+proof['plan_sha256'][:12],'origin':'https://'+nodes['edge1']['ip'],'nodes':nodes,
                  'data_disk':{'volume_id':inventory['data_disks']['db1']['id'],'device_id':inventory['data_disks']['db1']['device_id'],'filesystem_uuid':str(uuid.uuid4())},
                  'replication':'T06_PENDING','durability':'PRIMARY_WAL_ON','original_creation_plan_sha256':origin_plan,'infrastructure_plan_sha256':proof['plan_sha256']}
            save(deployment_file,spec)
        remote=Remote(root,run,spec)
        phase='preflight_ssh'
        for node in ['edge1','db1']:remote.ssh(node,'true','preflight-ssh')
        phase='local_credentials_and_pki'
        for name in ['owner-password','runtime-password','operations-token']:write_once(run/name,secrets.token_urlsafe(36).encode())
        write_once(run/'signing-key',os.urandom(48));pki(run/'pki',nodes)
        phase='build_and_pin_images';identities=images(root,run)
        phase='render_role_bundles';role_files(root,run,spec,identities);remote=Remote(root,run,spec)
        for node in ACTIVE:capture(['docker','compose','-f',run/'roles'/node/'compose.yaml','config','--quiet'],run/'logs'/(node+'-compose-validation-private.log'))
        for node in ['edge1','ops1']:
            folder=run/'roles'/node
            capture(['docker','run','--rm','--network','none','--read-only','--cap-drop','ALL','--user','0:0',
                '--mount','type=bind,source='+str(folder/'config/haproxy.cfg')+',target=/usr/local/etc/haproxy/haproxy.cfg,readonly',
                '--mount','type=bind,source='+str(folder/'secrets')+',target=/run/vb,readonly',
                '--entrypoint','haproxy',identities['haproxy']['id'],'-c','-f','/usr/local/etc/haproxy/haproxy.cfg'],run/'logs'/(node+'-haproxy-validation-private.log'))
        phase='prepare_five_active_nodes'
        print('Preparing five active service nodes in parallel; db2 and its disk stay reserved for T06.',flush=True)
        with ThreadPoolExecutor(max_workers=5) as executor:
            tasks={executor.submit(remote.prepare,node,identities):node for node in ACTIVE}
            for future in as_completed(tasks):future.result()
        phase='primary_database';remote.launch('db1')
        # PostgreSQL initialization is asynchronous inside the container; probe before owner tools.
        deadline=time.monotonic()+120
        while True:
            try:
                remote.ssh('db1','sudo -n docker compose -f /opt/virtualbank/t05/'+spec['deployment_id']+'/db1/compose.yaml exec -T db pg_isready -h '+nodes['db1']['ip']+' -p 5432 -U vb_owner -d virtualbank','postgres-ready');break
            except Exception:
                if time.monotonic()>=deadline:raise RuntimeError('PostgreSQL did not become ready within two minutes')
                time.sleep(3)
        remote.phase('db1','init')
        fixture=remote.ssh('db1','sudo -n cat /opt/virtualbank/t05/'+spec['deployment_id']+'/db1/owner-results/fixture.json','fixture-fetch')
        save(run/'fixture.json',json.loads(fixture.decode('utf-8-sig')))
        phase='cache_and_app_services'
        with ThreadPoolExecutor(max_workers=3) as executor:
            for task in as_completed([executor.submit(remote.launch,node) for node in ['ops1','app1','app2']]):task.result()
        phase='https_edge';remote.launch('edge1')
        phase='https_business_checks'
        # Wait only on observable HTTPS readiness, never on script/authentication failures.
        deadline=time.monotonic()+90
        import ssl,urllib.request
        context=ssl.create_default_context(cafile=str(run/'pki/ca.crt'))
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=context))
        while True:
            try:
                with opener.open(spec['origin']+'/health/write-ready',timeout=5) as response:
                    if response.status==200:break
            except urllib.error.URLError as error:
                if isinstance(error.reason,ssl.SSLError):raise ValueError('HTTPS certificate verification failed')
            except Exception:pass
            if time.monotonic()>=deadline:raise RuntimeError('HTTPS write readiness did not become healthy')
            time.sleep(2)
        capture(['node',ASSET/'Verify-Stage8Services.mjs',run],run/'logs/https-check-private.log',timeout=120)
        https=load(run/'https-business-review.json')
        if https['status']!='PASS':raise ValueError('HTTPS business tests failed')
        phase='real_browser'
        save(run/'browser-config.json',{'root':str(root),'run':str(run)})
        env={**os.environ,'VB_TEST_CONFIG':str(run/'browser-config.json'),'VB_BROWSER_URL':spec['origin']}
        choices=[Path(os.environ.get('PROGRAMFILES','C:/Program Files'))/'Google/Chrome/Application/chrome.exe',Path(os.environ.get('PROGRAMFILES(X86)','C:/Program Files (x86)'))/'Google/Chrome/Application/chrome.exe']
        for candidate in choices:
            if candidate.is_file():env['VB_BROWSER_EXECUTABLE']=str(candidate);break
        raw=capture([sys.executable,root/'scripts/browser-stage5.py'],run/'logs/browser-check-private.log',env=env,timeout=150)
        browser=json.loads(raw.decode('utf-8-sig').strip().splitlines()[-1]);save(run/'browser-review.json',browser)
        if browser.get('status')!='PASS':raise ValueError('Real browser verification failed')
        phase='database_final_invariants';remote.scp('db1',run/'acknowledged.json',remote.incoming('db1')+'/acknowledged.json','copy-acknowledged');remote.phase('db1','verify')
        phase='external_port_restrictions'
        def denied(node,port):
            try:
                with socket.create_connection((nodes[node]['ip'],port),timeout=2):return node+':'+str(port),False
            except (OSError,TimeoutError):return node+':'+str(port),True
        with ThreadPoolExecutor(max_workers=4) as executor:
            restrictions=dict(executor.map(lambda p:denied(*p),[('app1',8443),('app2',8443),('db1',5432),('ops1',6380)]))
        if not all(restrictions.values()):raise ValueError('An internal service port is reachable from the VPN client')
        user=load(run/'fixture.json')['users'][0]
        (run/'Demo-Login-PRIVATE.txt').write_text('Synthetic lab account only\nURL: '+spec['origin']+'\nLogin: '+user['login_id']+'\nPassword: '+user['password']+'\n',encoding='utf-8')
        result={'stage':'T05','status':'STAGE8_COMPLETE','checked_at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'full_deployment_complete':True,
                'service_url':spec['origin'],'active_app_nodes':['app1','app2'],'database_durability':'PRIMARY_WAL_ON','replication':'T06_PENDING',
                'https_business_checks':https['checks'],'real_browser':browser,'database_invariants':'PASS','internal_ports_denied':restrictions,
                'image_identities':{k:{'id':v['id'],'source_ref':v['source_ref'],'identity_kind':v['identity_kind']} for k,v in identities.items()},
                'tls':'Private lab CA; client CA verification passed; browser test exception limited to a fresh test context; no OS trust-store change',
                'new_cloud_resources':0,'existing_pilots_retained':True,'backup_monitoring_load_failure_tests':'LATER_STAGES','raw_secrets_included':False}
        save(run/'T05-Stage8-Completion-Review.json',result);print(json.dumps(result,indent=2))
        print('Safe result: '+str(run/'T05-Stage8-Completion-Review.json'));print('Private demo login stays local: '+str(run/'Demo-Login-PRIVATE.txt'));return 0
    except Exception as error:
        result={'stage':'T05','status':'SERVICE_DEPLOYMENT_STOPPED','phase':phase,'error_class':type(error).__name__,
                'details':str(error) if isinstance(error,(ValueError,RuntimeError)) else 'Inspect protected local phase log',
                'full_deployment_complete':False,'automatic_destroy_reseed_or_reboot':False,'raw_secrets_included':False}
        if run is not None:save(run/'T05-Service-Failure-Review.json',result)
        print(json.dumps(result,indent=2),file=sys.stderr);return 1
    finally:
        if lock is not None:lock.close()
if __name__=='__main__':sys.exit(main())
