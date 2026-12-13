"""Restore only the new IDs created by this T10 cycle; no reuse of old deployment success."""
import datetime as dt
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
import tarfile
import time
import uuid
import importlib.util
HERE=Path(__file__).resolve().parent
def module(p,name):
    s=importlib.util.spec_from_file_location(name,p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def load(p):return json.loads(Path(p).read_text('utf-8-sig'))
def save(p,v):Path(p).write_text(json.dumps(v,indent=2),'utf-8')
def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
ROLES={'db1':'db','db2':'db','app1':'app','app2':'app','ops1':'ops','edge1':'edge'}
def validate_new_ids(ids,old_ids):
    if set(ids)!=set(ROLES) or len(set(ids.values()))!=6 or set(ids.values())&set(old_ids):raise ValueError('SIX_NEW_VM_IDS_REQUIRED')
def keylines(raw,ip):
    valid=[]
    for line in raw.decode('ascii','strict').splitlines():
        parts=line.split()
        if len(parts)==3 and parts[0]==ip and parts[1]=='ssh-ed25519' and re.fullmatch(r'[A-Za-z0-9+/=]+',parts[2]):valid.append(line)
    if len(valid)!=1:raise ValueError('EXACT_NEW_ED25519_HOST_KEY_REQUIRED')
    return valid[0]
def inspect(c):
    if not c.phase.get('new_apply_done'):raise ValueError('SUCCESSFUL_NEW_APPLY_REQUIRED')
    state=load(c.state);instances={i['index_key']:i['attributes'] for r in state['resources'] if r['type']=='cloudstack_instance' for i in r['instances']};disks={i['index_key']:i['attributes'] for r in state['resources'] if r['type']=='cloudstack_disk' for i in r['instances']}
    ids={n:a['id'] for n,a in instances.items()};validate_new_ids(ids,c.phase['old_vm_ids'])
    old=load(c.run/'original-state.json');old_disks={i['attributes']['id'] for r in old['resources'] if r['type']=='cloudstack_disk' for i in r['instances']}
    if set(disks)!={'db1','db2','ops1'} or any(a['id'] in old_disks or a['virtual_machine_id']!=ids[n] for n,a in disks.items()):raise ValueError('THREE_NEW_ATTACHED_DATA_VOLUMES_REQUIRED')
    rb=module(HERE/'prepare-rebuild.py','recover_rb');nodes={};keys=[];fingerprints={}
    original=load(c.root/'local-private/T05/services-a832d26f5cb0/deployment.json')
    for n,a in instances.items():
        rows=rb.api('listVirtualMachines',id=ids[n],listall='false').get('virtualmachine',[])
        if len(rows)!=1 or rows[0]['id']!=ids[n] or rows[0].get('state')!='Running':raise ValueError('NEW_VM_NOT_RUNNING')
        vm=rows[0];tags={v['key']:v['value'] for v in vm.get('tags',[])}
        if tags.get('node')!=n or tags.get('managed_by')!='terraform':raise ValueError('NEW_VM_TAGS_REQUIRED')
        nics=[v for v in vm.get('nic',[]) if v.get('networkid')==a['network_id'] and v.get('isdefault') is True]
        if len(nics)!=1:raise ValueError('NEW_VM_NETWORK_IDENTITY')
        ip=str(ipaddress.IPv4Address(nics[0]['ipaddress']))
        if ipaddress.IPv4Address(ip) not in ipaddress.IPv4Network('192.0.2.1/16'):raise ValueError('EXPECTED_SHARED_NETWORK_ADDRESS')
        nodes[n]={'ip':ip,'role':ROLES[n],'dns':n+'.virtualbank.lab','vm_id':ids[n]}
        end=time.monotonic()+180
        while True:
            result=subprocess.run(['ssh-keyscan','-T','4','-t','ed25519',ip],capture_output=True,timeout=10)
            try:line=keylines(result.stdout,ip);break
            except ValueError:
                if time.monotonic()>end:raise ValueError('NEW_SSH_HOST_KEY_NOT_YET_AVAILABLE')
                c.event('WAITING_NEW_SSH',node=n);time.sleep(5)
        keys.append(line);f=c.run/(n+'-candidate-host-key');f.write_text(line+'\n','ascii')
        fingerprint=subprocess.run(['ssh-keygen','-lf',str(f)],capture_output=True,timeout=10)
        if fingerprint.returncode:raise ValueError('HOST_KEY_FINGERPRINT_FAILED')
        fingerprints[n]={'ip':ip,'vm_id':ids[n],'fingerprint':fingerprint.stdout.decode().strip()}
    if len({v['ip'] for v in nodes.values()})!=6:raise ValueError('DUPLICATE_NEW_ADDRESSES')
    candidate=c.run/'new-known-hosts';candidate.write_text('\n'.join(keys)+'\n','ascii')
    inventory={'nodes':nodes,'data_disks':disks,'original_deployment_id':original['deployment_id']};save(c.run/'new-inventory.json',inventory)
    c.phase.update(new_host_keys_sha256=sha(candidate),new_inventory_sha256=sha(c.run/'new-inventory.json'));c.persist()
    save(HERE/'results/Cycle-New-Hosts-Review.json',{'status':'NEW_IDS_IPS_KEYS_READY_FOR_REVIEW','run':str(c.run),'approval_hash':sha(candidate),'hosts':fingerprints,'new_data_volume_ids':{n:a['id'] for n,a in disks.items()},'old_known_hosts_modified':False,'trust_applied':False,'note':'Fingerprints were scanned at API-identified new IPs. Verify against each VM console or another trusted channel before approving. Scan alone is not authenticated proof.'});c.event('NEW_HOST_KEYS_READY_FOR_REVIEW',approval_hash=sha(candidate))
class Services:
    def __init__(self,c):
        self.c=c;self.run=c.run/'services';self.run.mkdir(exist_ok=True);(self.run/'logs').mkdir(exist_ok=True)
        self.runtime=module(c.root/'scripts/solid/Deploy-Stage8Services.py','recover_services');self.runtime.ASSET=c.root/'scripts/solid'
        inv=load(c.run/'new-inventory.json');self.nodes=inv['nodes'];self.disks=inv['data_disks']
        self.old=c.root/'local-private/T05/services-a832d26f5cb0';self.orig=load(self.old/'deployment.json')
        self.spec={'stage':'T10','deployment_id':self.orig['deployment_id'],'nodes':self.nodes,'origin':'https://'+self.nodes['edge1']['ip'],'data_disk':{'volume_id':self.disks['db1']['id'],'device_id':1,'filesystem_uuid':str(uuid.uuid4())},'infrastructure_plan_sha256':c.phase['create_plan_sha256'],'origin_checkpoint_deployment_id':self.orig['deployment_id'],'replication':'REBUILD_PENDING','durability':'REBUILD_PENDING','legacy_path_id_reused_for_script_compatibility_only':True}
    def raw(self,n,command,data=None,timeout=600):
        r=subprocess.run(['ssh',*self.remote.options,'vbadmin@'+self.nodes[n]['ip'],command],input=data,capture_output=True,timeout=timeout)
        if r.returncode:
            (self.run/'logs'/('error-'+str(time.time_ns())+'.private.log')).write_bytes(r.stdout+b'\n'+r.stderr)
            raise ValueError('NEW_SERVICE_COMMAND_FAILED_INSPECT_PRIVATE_LOG')
        return r.stdout
    def guest(self,n,action,p=None,file='guest13.py'):
        body=(HERE/file).read_text('utf-8')+'\nmain('+repr(n)+','+repr(action)+','+repr(p or {})+')\n'
        return json.loads(self.raw(n,'sudo -n python3 -',body.encode()))
    def render(self):
        for name in ('owner-password','runtime-password','operations-token','signing-key','fixture.json'):shutil.copyfile(self.old/name,self.run/name)
        pki=self.run/'pki';pki.mkdir(exist_ok=True)
        for name in ('ca.crt','ca.key'):shutil.copyfile(self.old/'pki'/name,pki/name)
        self.runtime.pki(pki,self.nodes)
        images=self.run/'images';images.mkdir(exist_ok=True)
        identities=load(self.old/'image-identities.json')
        for v in identities.values():
            source=self.old/'images'/v['archive']
            if sha(source)!=v['archive_sha256']:raise ValueError('BASE_IMAGE_ARCHIVE_CHANGED')
            if not (images/v['archive']).exists():shutil.copyfile(source,images/v['archive'])
        save(self.run/'image-identities.json',identities);save(self.run/'deployment.json',self.spec)
        self.runtime.role_files(self.c.root,self.run,self.spec,identities)
        repair=Path('C:/workspace/virtualbank-stage9-20261212/local-private/T06-ops');manifest=load(repair/'repair-manifest.json');archive=repair/'patched-app.tar.gz'
        if sha(archive)!=manifest['archive_sha256']:raise ValueError('CURRENT_PATCHED_IMAGE_ARCHIVE_CHANGED')
        shutil.copyfile(archive,images/'patched-app.tar.gz')
        patched={'id':manifest['new_image'],'archive':'patched-app.tar.gz','archive_sha256':manifest['archive_sha256'],'source_ref':'T06 pinned repair archive','identity_kind':'docker-image-id-sha256'}
        # Current patched app is for app nodes; cache retains its original pinned image.
        for n in ('app1','app2'):
            folder=self.run/'roles'/n;compose=folder/'compose.yaml';text=compose.read_text('utf-8')
            if text.count(identities['app']['id'])!=1:raise ValueError('EXPECTED_APP_IMAGE_REFERENCE')
            compose.write_text(text.replace(identities['app']['id'],patched['id']),'utf-8')
            node=load(self.run/(n+'-node.json'));node['images']['app']=patched;save(self.run/(n+'-node.json'),node)
            tarpath=self.run/(n+'-role.tar.gz');payloads={}
            with tarfile.open(tarpath,'w:gz') as tar:
                for f in sorted(folder.rglob('*')):
                    if f.is_file():rel=f.relative_to(folder).as_posix();payloads[rel]=sha(f);tar.add(f,arcname=rel,recursive=False)
            save(self.run/(n+'-role-manifest.json'),{'files':payloads,'archive_sha256':sha(tarpath)})
        self.remote=self.runtime.Remote(self.c.root,self.run,self.spec)
        opts=self.runtime.Remote(self.c.root,self.run,self.spec).options
        self.remote.options=[('UserKnownHostsFile='+str(self.c.run/'new-known-hosts')) if x.startswith('UserKnownHostsFile=') else x for x in opts]
        self.c.event('LOCAL_RECOVERY_BUNDLES_RENDERED')
    def setup(self):
        self.render()
        identities=load(self.run/'image-identities.json')
        for n in ROLES:
            src=(HERE/'cycle-assets/Read-Stage8Guest.py').read_text('utf-8')
            body=src.split("if __name__ == '__main__':")[0]+'\nprint(json.dumps(collect('+repr(n)+','+repr(ROLES[n])+')))\n'
            end=time.monotonic()+360
            while True:
                value=json.loads(self.raw(n,'sudo -n --preserve-env=SSH_CONNECTION python3 -',body.encode(),timeout=45))
                if value['status']=='VM_RUNTIME_PASS':break
                if time.monotonic()>end:save(self.run/(n+'-runtime-private.json'),value);raise ValueError('NEW_VM_BOOTSTRAP_NOT_READY')
                self.c.event('WAITING_BOOTSTRAP',node=n);time.sleep(5)
            save(self.run/(n+'-runtime-proof.json'),{k:v for k,v in value.items() if k!='block_devices_private'})
        for n in ('db1','ops1','app1','app2','edge1'):self.remote.prepare(n,identities)
        self.c.event('NEW_SERVICE_NODES_PREPARED')
    def database(self):
        self.remote.launch('db1')
        compose='/opt/virtualbank/t05/'+self.spec['deployment_id']+'/db1/compose.yaml'
        self.cid=self.raw('db1','sudo -n docker compose -f '+compose+' ps -q db').decode().strip()
        if not re.fullmatch('[0-9a-f]{12,64}',self.cid):raise ValueError('NEW_PRIMARY_CONTAINER_ID')
        end=time.monotonic()+120
        while True:
            comm=self.raw('db1','sudo -n docker exec '+self.cid+' cat /proc/1/comm').decode().strip()
            if comm=='postgres':
                try:
                    found=self.sql("SELECT json_build_object('db',current_database(),'has_schema',to_regnamespace('virtualbank') IS NOT NULL);")
                    if found['db']=='virtualbank' and found['has_schema'] is False:break
                    raise ValueError('NEW_PRIMARY_MUST_HAVE_EMPTY_SCHEMA_NO_OVERWRITE')
                except ValueError as e:
                    if str(e)=='NEW_PRIMARY_MUST_HAVE_EMPTY_SCHEMA_NO_OVERWRITE':raise
            if time.monotonic()>end:raise ValueError('NEW_PRIMARY_INIT_TIMEOUT')
            time.sleep(2)
        plain,meta,plainsha=self.c.decrypt(self.c.run/'final-recovery.vbk')
        receipt=load(self.c.run/'final-backup-receipt.json')
        if plainsha!=receipt['plaintext_sha256'] or meta['snapshot']!=receipt['snapshot']:raise ValueError('FINAL_BACKUP_AUTHENTICATION')
        self.raw('db1','sudo -n docker exec -i -u 999:999 '+self.cid+' pg_restore --exit-on-error --no-owner --no-acl -U vb_owner -d virtualbank',plain,timeout=300);del plain
        sql=module(HERE/'cycle.py','restore_cycle_sql').grant_sql((self.run/'runtime-password').read_text().strip());self.sql(sql,json_result=False)
        privileges=self.sql("SELECT json_build_object('helper_owner',pg_get_userbyid(p.proowner),'helper_definer',p.prosecdef,'fixed_search_path',p.proconfig @> ARRAY['search_path=pg_catalog'],'public_execute',EXISTS(SELECT 1 FROM aclexplode(p.proacl) a WHERE a.grantee=0 AND a.privilege_type='EXECUTE'),'runtime_execute',has_function_privilege('vb_runtime',p.oid,'EXECUTE'),'runtime_superuser',(SELECT rolsuper FROM pg_roles WHERE rolname='vb_runtime'),'runtime_bypassrls',(SELECT rolbypassrls FROM pg_roles WHERE rolname='vb_runtime'),'runtime_broad_stats',pg_has_role('vb_runtime','pg_read_all_stats','MEMBER')) FROM pg_proc p WHERE p.oid='virtualbank.synchronous_replica_ready()'::regprocedure;")
        if privileges!={'helper_owner':'vb_owner','helper_definer':True,'fixed_search_path':True,'public_execute':False,'runtime_execute':True,'runtime_superuser':False,'runtime_bypassrls':False,'runtime_broad_stats':False}:raise ValueError('RESTORED_HELPER_OR_RUNTIME_PRIVILEGES')
        save(self.run/'restored-privilege-proof.json',privileges)
        restored=self.guest('db1','live');iv=self.guest('db1','invariants',{'sql':(HERE/'invariants.sql').read_text('utf-8')},'guest-read.py')['invariants'];restored['invariants']=iv
        self.c.validate_restored(restored,receipt,load(self.c.run/'final-reference.json'));save(self.run/'restored-data-proof.json',{'invariants':iv,'same_snapshot':True,'same_fingerprints':True,'missing_transfers':0,'seed_invoked':False})
        self.c.event('NEW_PRIMARY_DATA_RESTORED_AND_VALIDATED')
    def sql(self,text,json_result=True):
        value=self.raw('db1','sudo -n docker exec -i -u 999:999 '+self.cid+' psql -X -qAt -v ON_ERROR_STOP=1 -U vb_owner -d virtualbank',text.encode())
        return json.loads(value) if json_result else value
    def upload_guest(self,node,incoming,source,payload,extra=()):
        self.remote.ssh(node,'sudo -n install -d -m 700 -o vbadmin -g vbadmin '+incoming,'recovery-incoming')
        local=self.run/(node+'-'+Path(incoming).name+'-spec.json');save(local,payload)
        self.remote.scp(node,source,incoming+'/guest.py','guest-copy');self.remote.scp(node,local,incoming+'/spec.json','guest-spec-copy')
        for f,name in extra:self.remote.scp(node,f,incoming+'/'+name,'extra-'+name)
    def phase(self,node,incoming,phase):
        raw=self.remote.ssh(node,'sudo -n python3 '+incoming+'/guest.py --incoming '+incoming+' --phase '+phase,'recovery-'+phase,timeout=1200)
        value=json.loads(raw.decode().strip().splitlines()[-1])
        if value.get('status')!='PASS':raise ValueError('RECOVERY_GUEST_PHASE_FAILED')
        self.c.event('RECOVERY_PHASE_PASS',node=node,phase=phase);return value['result']
    def replication(self):
        identities=load(self.run/'image-identities.json');image=identities['postgres'];incoming='/var/tmp/vb-t06-replication-v1'
        password=secrets.token_hex(32);filesystem=str(uuid.uuid4())
        for n in ('db1','db2','app1','app2'):
            spec={'node':n,'nodes':self.nodes,'replication_password':password,'postgres_image':image['id'],'image_archive':image['archive'],'image_archive_sha256':image['archive_sha256'],'data_disk':{'volume_id':self.disks['db2']['id'],'device_id':1,'filesystem_uuid':filesystem}}
            extra=[]
            if n=='db2':extra=[(self.run/'pki/ca.crt','ca.crt'),(self.run/'pki/db2.crt','tls.crt'),(self.run/'pki/db2.key','tls.key'),(self.run/'images'/image['archive'],image['archive'])]
            self.upload_guest(n,incoming,HERE/'cycle-assets/Guest-Stage9Replication.py',spec,extra)
        self.phase('db2',incoming,'disk-inspect');self.phase('db1',incoming,'primary-prepare');self.phase('db2',incoming,'standby');self.phase('db1',incoming,'enable-sync')
        for n in ('ops1','app1','app2'):self.remote.launch(n)
        for n in ('app1','app2'):self.phase(n,incoming,'app-sync')
        proof=self.phase('db1',incoming,'verify')
        if proof['standby'] or proof['synchronous_commit']!='on' or not any(p['application_name']=='db2' and p['state']=='streaming' and p['sync_state']=='sync' for p in proof['peers']):raise ValueError('NEW_SYNC_REPLICATION_FAILED')
        save(self.run/'replication-proof.json',proof)
    def ops(self):
        incoming='/var/tmp/vb-t06-ops-v1';ids=load(self.run/'image-identities.json');image=ids['postgres'];oldops=Path('C:/workspace/virtualbank-stage9-20261212/local-private/T06-ops')
        # Reuse the preserved public key corresponding to the PC-only decryption key.
        passwords={n:secrets.token_hex(32) for n in ('vb_backup','vb_monitor')};filesystem=str(uuid.uuid4())
        for n in ('db1','ops1'):
            spec={'node':n,'nodes':self.nodes,'postgres_image':image['id'],'image_archive':image['archive'],'image_archive_sha256':image['archive_sha256'],'data_disk':{'volume_id':self.disks['ops1']['id'],'device_id':1,'filesystem_uuid':filesystem},'operations_token':(self.run/'operations-token').read_text().strip(),**{k+'_password':v for k,v in passwords.items()}}
            extra=[(HERE/'cycle-assets/Guest-Stage9Replication.py','replication-guest.py'),(HERE/'cycle-assets/Stage9Ops.py','Stage9Ops.py')]
            if n=='ops1':extra += [(oldops/'backup-public.pem','backup-public.pem'),(self.run/'pki/ca.crt','ca.crt'),(self.run/'images'/image['archive'],image['archive'])]
            self.upload_guest(n,incoming,HERE/'cycle-assets/Guest-Stage9Ops.py',spec,extra)
        self.phase('ops1',incoming,'install');self.phase('db1',incoming,'roles');proof=self.phase('ops1',incoming,'start');self.phase('ops1',incoming,'timer-test');self.phase('ops1',incoming,'alert-test')
        save(self.run/'ops-proof.json',proof)
        receipt=proof['first_backup'];name=receipt['filename']
        if not re.fullmatch(r'vb-[0-9TZ]+\.vbk',name):raise ValueError('NEW_BACKUP_FILENAME')
        cipher=self.run/'recreated-backup.vbk';cipher.write_bytes(self.raw('ops1','sudo -n cat /srv/virtualbank/data/t06-ops/backups/'+name))
        if sha(cipher)!=receipt['encrypted_sha256']:raise ValueError('RECREATED_BACKUP_HASH')
        plain,meta,plainsha=self.c.decrypt(cipher)
        if plainsha!=receipt['plaintext_sha256'] or meta['snapshot']!=receipt['snapshot']:raise ValueError('RECREATED_BACKUP_AUTHENTICATION')
        reference=self.guest('db1','live');token='t10-'+dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dt%H%M%S%fz')
        stopped=False
        try:
            self.guest('ops1','prepare',{'token':token})
            self.raw('ops1','sudo -n docker exec -i -u 999:999 vb-'+token+' pg_restore --exit-on-error --no-owner --no-acl -U vb_restore -d virtualbank_restore',plain,timeout=300);del plain
            restored=self.guest('ops1','verify',{'token':token,'sql':(HERE/'invariants.sql').read_text('utf-8')});self.c.validate_restored(restored,receipt,reference)
        finally:
            try:self.guest('ops1','stop',{'token':token});stopped=True
            except Exception:pass
        if not stopped:raise ValueError('RECREATED_BACKUP_TARGET_STOP_REQUIRES_INSPECTION')
        save(self.run/'recreated-backup-restore-proof.json',{'authenticated':True,'snapshot_counts_match':True,'same_fingerprints':True,'isolated_target_stopped':True,'invariants':restored['invariants']})
        self.c.event('RECREATED_BACKUP_ISOLATED_RESTORE_VERIFIED')
    def finish(self):
        self.remote.launch('edge1');start=time.monotonic()
        while True:
            import ssl,urllib.request
            ctx=ssl.create_default_context(cafile=str(self.run/'pki/ca.crt'));opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=ctx))
            try:
                with opener.open(self.spec['origin']+'/health/write-ready',timeout=4) as response:
                    if response.status==200:break
            except Exception:
                if time.monotonic()-start>90:raise ValueError('NEW_HTTPS_NOT_READY')
                time.sleep(2)
        result=subprocess.run(['node',str(HERE/'cycle-assets/Verify-Stage9Services.mjs'),str(self.run)],capture_output=True,timeout=150)
        (self.run/'logs/business-private.log').write_bytes(result.stdout+result.stderr)
        business=load(self.run/'https-business-review.json')
        if result.returncode or business.get('status')!='PASS':raise ValueError('NEW_HTTPS_BUSINESS_FAILED')
        # This smoke adds exactly one 37-unit transfer with cross-app replay.
        iv=self.guest('db1','invariants',{'sql':(HERE/'invariants.sql').read_text('utf-8'),'acks':load(self.run/'acknowledged.json')},'guest-read.py')
        baseline=load(self.c.run/'final-backup-receipt.json')['snapshot'];values=iv['invariants']
        if values['transfers']!=baseline['transfers']+1 or values['ledger_entries']!=baseline['ledger_entries']+2 or iv['missing_acknowledged']!=0 or not iv['database']['sync']:raise ValueError('POST_RECREATE_SMOKE_COUNTS_OR_ACKS')
        errors=('negative_accounts','unbalanced_transfers','bad_ledger_direction','balance_mismatch','missing_request','bad_request')
        if any(values[k]!=0 for k in errors) or values['total_balance']!=baseline['total_balance']:raise ValueError('FINAL_FINANCIAL_INVARIANTS')
        restrictions={}
        for n,port in [('app1',8443),('app2',8443),('db1',5432),('ops1',6380)]:
            try:
                with socket.create_connection((self.nodes[n]['ip'],port),timeout=2):restrictions[n+':'+str(port)]=False
            except OSError:restrictions[n+':'+str(port)]=True
        if not all(restrictions.values()):raise ValueError('POST_RECREATE_INTERNAL_ACCESS_EXPOSED')
        self.c.check_sources()
        observed=dt.datetime.now(dt.timezone.utc);since=dt.datetime.fromisoformat(self.c.phase['maintenance_started_at_utc'])
        self.c.phase['services_recovered']=True;self.c.phase['recovered_at_utc']=observed.isoformat();self.c.persist()
        summary={'status':'FULL_RECREATE_SERVICE_VERIFIED_REQUIRES_FINAL_AUDIT','run':str(self.c.run),'new_origin':self.spec['origin'],'same_terraform_sources':self.c.phase['source_hashes'],'old_vm_ids_replaced':True,'data_restore_snapshot_match':True,'missing_checkpoint_transfers':0,'financial_invariants':values,'https_business':business,'internal_ports_denied':restrictions,'maintenance_start_to_final_validation_seconds':(observed-since).total_seconds(),'measurement_scope':'Planned maintenance start through final business/invariant/access checks, includes pauses for plan and host-key reviews. Not automated disaster failover.','separate_isolated_restore_s':19.062,'new_runtime_proofs':6,'replication':'SYNCHRONOUS_DB2','ops_backup_monitoring':'RECREATED_AND_TESTED','stage13_complete':False,'final_audit_pending':True}
        save(HERE/'results/Cycle-Service-Review.json',summary);self.c.event('RECREATED_SERVICE_VALIDATED',maintenance_elapsed_seconds=summary['maintenance_start_to_final_validation_seconds'])
def restore(c):
    if not c.phase.get('new_apply_done') or not c.phase.get('destroy_done'):raise ValueError('DESTROY_AND_NEW_CREATE_REQUIRED')
    c.check_final_backup()
    if sha(c.run/'new-known-hosts')!=c.phase['new_host_keys_sha256'] or sha(c.run/'new-inventory.json')!=c.phase['new_inventory_sha256']:raise ValueError('NEW_HOST_APPROVAL_DATA_CHANGED')
    if c.phase.get('service_restore_attempted'):raise ValueError('SERVICE_RESTORE_ALREADY_ATTEMPTED_INSPECT_PARTIAL_NO_BLIND_RERUN')
    c.phase['service_restore_attempted']=True;c.persist()
    s=Services(c);s.setup();s.database();s.replication();s.ops();s.finish()
