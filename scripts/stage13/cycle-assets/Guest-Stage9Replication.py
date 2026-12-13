"""T06 replication phases for verified owned VMs; explicit controller approval required."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

DEPLOY='vb-t05-a832d26f5cb0'
HOME=Path('/opt/virtualbank/t06/replication-v1')
LOG=None

def call(args,timeout=90,input=None,check=True):
    r=subprocess.run([str(x) for x in args],input=input,capture_output=True,timeout=timeout)
    if LOG:
        with LOG.open('ab') as f:f.write(r.stdout+r.stderr)
    if check and r.returncode:raise RuntimeError('COMMAND_FAILED_'+str(args[0]))
    return r

def write(path,data,mode=0o600):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    previous=path.stat() if path.exists() else None
    temp=path.with_name(path.name+'.t06-new')
    if temp.is_symlink() or path.is_symlink():raise ValueError('SYMLINK_REFUSED')
    temp.write_bytes(data.encode() if isinstance(data,str) else data)
    temp.chmod((previous.st_mode & 0o777) if previous else mode)
    if previous:os.chown(temp,previous.st_uid,previous.st_gid)
    os.replace(temp,path)

def backup(path):
    p=Path(path);out=HOME/'rollback'/p.name
    out.parent.mkdir(parents=True,exist_ok=True)
    if not out.exists():shutil.copyfile(p,out);out.chmod(0o600)

def compose(node,*args):
    return ['docker','compose','-f',str(Path('/opt/virtualbank/t05')/DEPLOY/node/'compose.yaml'),*args]

def cid(node):return call(compose(node,'ps','-q','db')).stdout.decode().strip()

def sql(query):
    return call(['docker','exec','-u','999:999','-i',cid('db1'),'psql','-X','-qAt','-v','ON_ERROR_STOP=1','-U','vb_owner','-d','virtualbank'],input=query.encode()).stdout.decode().strip()

def disk_check(spec):
    """Use UUID serial, reverse root ancestry, signatures AND explicit 20GiB match."""
    blocks=json.loads(call(['lsblk','-J','-b','-o','PATH,TYPE,SIZE,FSTYPE,MOUNTPOINTS,SERIAL,PKNAME']).stdout)['blockdevices']
    def walk(bs):
        for b in bs:
            yield b
            yield from walk(b.get('children',[]))
    volume=spec['volume_id'].replace('-','').lower()
    matches=[b for b in walk(blocks) if b['type']=='disk' and re.fullmatch('[0-9a-f]{16,32}',(b.get('serial') or '').lower()) and volume.startswith(b['serial'].lower())]
    if len(matches)!=1:raise ValueError('VOLUME_SERIAL_NOT_UNIQUE')
    disk=matches[0];device=disk['path']
    if disk['size']!=21474836480:raise ValueError('DISK_SIZE_MISMATCH')
    roots=set()
    for target in ['/','/boot','/boot/efi']:
        source=call(['findmnt','-n','-o','SOURCE','--target',target]).stdout.decode().strip()
        if not source.startswith('/dev/'):raise ValueError('UNKNOWN_ROOT_DEVICE')
        parents=call(['lsblk','-s','-n','-o','PATH',source]).stdout.decode().splitlines()
        roots.update(p.strip() for p in parents)
    if device in roots:raise ValueError('ROOT_DEVICE_REFUSED')
    # lsblk may return a flat JSON list; never infer root safety from children alone.
    if any(b.get('pkname') in {device,Path(device).name} for b in walk(blocks)) or disk.get('children'):
        raise ValueError('PARTITIONED_TARGET_REFUSED')
    probe=call(['blkid','-p','-o','export',device],check=False)
    fields=dict(line.split('=',1) for line in probe.stdout.decode().splitlines() if '=' in line)
    signatures=json.loads(call(['wipefs','--no-act','--json',device]).stdout).get('signatures',[])
    return device,disk,probe.returncode,fields,signatures

def prepare_disk(spec):
    device,disk,rc,fields,signatures=disk_check(spec)
    expected=spec['filesystem_uuid'];target=Path('/srv/virtualbank/data')
    if rc==0:
        if fields.get('TYPE')!='ext4' or fields.get('UUID')!=expected:raise ValueError('EXISTING_DATA_REFUSED')
    else:
        if rc!=2 or any(k!='DEVNAME' for k in fields) or signatures or disk.get('fstype') or any(disk.get('mountpoints') or []):
            raise ValueError('DISK_NOT_VERIFIED_BLANK')
        if target.exists() and any(target.iterdir()):raise ValueError('DATA_PATH_NOT_EMPTY')
        # Controller review names this exact volume and new filesystem UUID.
        call(['mkfs.ext4','-q','-U',expected,'-m','0',device],timeout=180)
    target.mkdir(exist_ok=True,parents=True)
    if os.path.ismount(target):
        if call(['findmnt','-n','-o','UUID','--target',target]).stdout.decode().strip()!=expected:raise ValueError('WRONG_DATA_MOUNT')
    else:
        if any(target.iterdir()):raise ValueError('NONEMPTY_UNMOUNTED_PATH')
        call(['mount','-o','nodev,nosuid','UUID='+expected,target])
    fstab=Path('/etc/fstab');text=fstab.read_text()
    entries=[x for x in text.splitlines() if x.strip() and not x.lstrip().startswith('#') and len(x.split())>1 and x.split()[1]==str(target)]
    if entries and any(x.split()[0]!='UUID='+expected for x in entries):raise ValueError('FSTAB_CONFLICT')
    backup(fstab)
    if not entries:write(fstab,text.rstrip()+'\nUUID='+expected+' '+str(target)+' ext4 defaults,nodev,nosuid 0 2\n',0o644)
    os.chown(target,999,999);target.chmod(0o700)
    write('/etc/systemd/system/docker.service.d/virtualbank-data.conf','[Unit]\nRequiresMountsFor=/srv/virtualbank/data\n',0o644)
    call(['systemctl','daemon-reload'])

def runtime():
    if call(['sh','-c','command -v docker'],check=False).returncode or call(['docker','compose','version'],check=False).returncode:
        call(['apt-get','update'],timeout=240)
        versions=[]
        for p in ['docker.io','docker-compose-v2']:
            match=re.search(r'^\s*Candidate:\s*(\S+)',call(['apt-cache','policy',p]).stdout.decode(),re.M)
            if not match or match[1]=='(none)':raise ValueError('PACKAGE_UNAVAILABLE')
            versions.append(p+'='+match[1])
        call(['env','DEBIAN_FRONTEND=noninteractive','apt-get','-o','DPkg::Lock::Timeout=120','install','-y','--no-install-recommends',*versions],timeout=600)
    call(['systemctl','enable','--now','docker.service'])

def inspect(spec):
    device,disk,rc,fields,signatures=disk_check(spec['data_disk'])
    return {'volume_identity_match':True,'root_excluded':True,'size_bytes':disk['size'],
            'existing_filesystem':fields.get('TYPE'),'signature_count':len(signatures),
            'expected_filesystem_match':fields.get('UUID')==spec['data_disk']['filesystem_uuid'],
            'verified_blank':rc==2 and not signatures and not disk.get('fstype') and not any(disk.get('mountpoints') or []),
            'format_performed':False}

def primary_prepare(spec):
    password=spec['replication_password']
    if not re.fullmatch('[0-9a-f]{64}',password):raise ValueError('INVALID_SECRET_FORMAT')
    existing=sql("SELECT count(*) FROM pg_roles WHERE rolname='vb_replication';")
    marker=HOME/'role-created'
    if existing!='0' and not marker.exists():raise ValueError('PREEXISTING_ROLE_REQUIRES_REVIEW')
    if existing=='0':
        # mark intent first so an interrupted CREATE can resume without losing ownership evidence
        write(marker,'T06 replication role intent\n')
        sql("CREATE ROLE vb_replication LOGIN REPLICATION NOSUPERUSER NOCREATEDB NOCREATEROLE NOBYPASSRLS PASSWORD '"+password+"';")
    else:sql("ALTER ROLE vb_replication PASSWORD '"+password+"';")
    # Stage8 already grants only db2 /32. Confirm parsed rules, do not widen HBA.
    q="SELECT count(*) FROM pg_hba_file_rules WHERE type='hostssl' AND 'replication'=ANY(database) AND 'vb_replication'=ANY(user_name) AND address='"+spec['nodes']['db2']['ip']+"' AND netmask='255.255.255.255' AND auth_method='scram-sha-256' AND error IS NULL;"
    if sql(q)!='1':raise ValueError('REPLICATION_HBA_NOT_EXACT')
    return {'replication_role':True,'hba_db2_only':True,'synchronous_enabled':False}

def standby(spec,incoming):
    prepare_disk(spec['data_disk']);runtime()
    image=spec['postgres_image'];archive=incoming/spec['image_archive']
    if call(['docker','image','inspect',image],check=False).returncode:
        h=hashlib.sha256(archive.read_bytes()).hexdigest()
        if h!=spec['image_archive_sha256']:raise ValueError('IMAGE_HASH_MISMATCH')
        call(['docker','load','-i',archive],timeout=240)
    info=json.loads(call(['docker','image','inspect',image]).stdout)[0]
    if info['Id']!=image or info['Architecture']!='amd64' or info['Os']!='linux':raise ValueError('IMAGE_IDENTITY_MISMATCH')
    secrets=HOME/'secrets';secrets.mkdir(exist_ok=True)
    for name in ['ca.crt','tls.crt','tls.key']:
        write(secrets/name,(incoming/name).read_bytes());os.chown(secrets/name,999,999)
    passfile='db1.virtualbank.lab:5432:replication:vb_replication:'+spec['replication_password']+'\n'
    write(secrets/'replication.pgpass',passfile);os.chown(secrets/'replication.pgpass',999,999)
    cfg=HOME/'config';cfg.mkdir(exist_ok=True)
    write(cfg/'postgresql.conf',"listen_addresses = '"+spec['nodes']['db2']['ip']+",127.0.0.1'\nport = 5432\nssl = on\nssl_cert_file = '/run/vb/tls.crt'\nssl_key_file = '/run/vb/tls.key'\nwal_level = replica\nhot_standby = on\nsynchronous_commit = on\nhba_file = '/etc/vb/pg_hba.conf'\n",0o644)
    write(cfg/'pg_hba.conf','local all all trust\nhost all all 0.0.0.0/0 reject\nhost all all ::/0 reject\n',0o644)
    data=Path('/srv/virtualbank/data/18/docker')
    if data.exists() and any(data.iterdir()) and not (HOME/'basebackup-complete').exists():raise ValueError('PARTIAL_OR_FOREIGN_STANDBY_PRESERVE')
    if not (HOME/'basebackup-complete').exists():
        data.mkdir(parents=True,exist_ok=True);os.chown(data,999,999);data.chmod(0o700)
        conn="host=db1.virtualbank.lab port=5432 user=vb_replication application_name=db2 sslmode=verify-full sslrootcert=/run/vb/ca.crt passfile=/run/vb/replication.pgpass connect_timeout=10"
        cmd=['docker','run','--rm','--network','host','--user','999:999','--read-only','--cap-drop','ALL',
             '--security-opt','no-new-privileges:true','--add-host','db1.virtualbank.lab:'+spec['nodes']['db1']['ip'],
             '-v','/srv/virtualbank/data:/var/lib/postgresql','-v',str(secrets)+':/run/vb:ro',
             '--entrypoint','pg_basebackup',image,'-d',conn,'-D','/var/lib/postgresql/18/docker','-R','-X','stream','-C','-S','vb_t06_db2','--checkpoint=fast','--no-password']
        call(cmd,timeout=600)
        if not (data/'standby.signal').exists():raise ValueError('STANDBY_SIGNAL_MISSING')
        write(HOME/'basebackup-complete','T06 pg_basebackup complete\n')
    manifest={'name':'vb-t06-db2','services':{'db':{'image':image,'network_mode':'host','user':'999:999',
        'restart':'unless-stopped','read_only':True,'cap_drop':['ALL'],'security_opt':['no-new-privileges:true'],
        'tmpfs':['/tmp:rw,noexec,nosuid,size=64m','/var/run/postgresql:rw,nosuid,size=16m,uid=999,gid=999'],
        'extra_hosts':['db1.virtualbank.lab:'+spec['nodes']['db1']['ip']],
        'environment':{'PGDATA':'/var/lib/postgresql/18/docker'},
        'command':['postgres','-c','config_file=/etc/vb/postgresql.conf'],
        'volumes':['/srv/virtualbank/data:/var/lib/postgresql','./config:/etc/vb:ro','./secrets:/run/vb:ro'],
        'logging':{'driver':'json-file','options':{'max-size':'10m','max-file':'3'}}}}}
    write(HOME/'compose.json',json.dumps(manifest))
    call(['docker','compose','-f',HOME/'compose.json','up','-d','--pull','never'],timeout=120)
    deadline=time.monotonic()+120
    while True:
        try:
            container=call(['docker','compose','-f',HOME/'compose.json','ps','-q','db']).stdout.decode().strip()
            q="SELECT json_build_object('standby',pg_is_in_recovery(),'receiver_streaming',EXISTS(SELECT 1 FROM pg_stat_wal_receiver WHERE status='streaming'));"
            result=call(['docker','exec','-u','999:999',container,'psql','-X','-qAt','-U','vb_owner','-d','virtualbank','-c',q]).stdout
            observed=json.loads(result)
            if observed['standby'] and observed['receiver_streaming']:return observed
        except Exception:pass
        if time.monotonic()>deadline:raise RuntimeError('STANDBY_STREAMING_TIMEOUT')
        time.sleep(2)

def enable_sync(spec):
    if sql("SELECT count(*) FROM pg_stat_replication WHERE application_name='db2' AND state='streaming' AND pg_wal_lsn_diff(pg_current_wal_lsn(),replay_lsn)<16777216;")!='1':raise ValueError('STANDBY_NOT_CAUGHT_UP')
    conf=Path('/opt/virtualbank/t05')/DEPLOY/'db1/config/postgresql.conf';backup(conf)
    text=conf.read_text();new=re.sub(r'^synchronous_standby_names\s*=.*$',"synchronous_standby_names = 'FIRST 1 (db2)'",text,flags=re.M)
    if new==text and "synchronous_standby_names = 'FIRST 1 (db2)'" not in text:raise ValueError('CONFIG_SETTING_MISSING')
    write(conf,new);sql('SELECT pg_reload_conf();')
    deadline=time.monotonic()+40
    while time.monotonic()<deadline:
        if sql("SELECT count(*) FROM pg_stat_replication WHERE application_name='db2' AND state='streaming' AND sync_state='sync';")=='1':
            return {'synchronous_standby_names':'FIRST 1 (db2)','streaming':True,'sync_state':'sync'}
        time.sleep(1)
    raise RuntimeError('SYNC_CONFIRMATION_TIMEOUT')

def app_sync(node):
    path=Path('/opt/virtualbank/t05')/DEPLOY/node/'config/app.json';backup(path)
    config=json.loads(path.read_text());config['require_sync']=True;config['deployment_phase']='T06'
    write(path,json.dumps(config,indent=2))
    call(compose(node,'restart','app'),timeout=90)
    probe="const https=require('https'),fs=require('fs');https.get('https://127.0.0.1:8443/health/ready',{ca:fs.readFileSync('/run/vb/ca.crt'),servername:'"+node+".virtualbank.lab'},r=>{r.resume();process.exit(r.statusCode===200?0:2)}).on('error',()=>process.exit(3));"
    deadline=time.monotonic()+60
    while time.monotonic()<deadline:
        if call(compose(node,'exec','-T','app','node','-e',probe),check=False).returncode==0:
            return {'require_sync':True,'deployment_phase':'T06','readiness':True}
        time.sleep(2)
    raise RuntimeError('APP_READINESS_TIMEOUT')

def verify_primary():
    return json.loads(sql("BEGIN READ ONLY; SELECT json_build_object('standby',pg_is_in_recovery(),'synchronous_commit',current_setting('synchronous_commit'),'partners',current_setting('synchronous_standby_names'),'peers',(SELECT coalesce(json_agg(json_build_object('application_name',application_name,'state',state,'sync_state',sync_state,'lag_bytes',pg_wal_lsn_diff(pg_current_wal_lsn(),replay_lsn))),'[]'::json) FROM pg_stat_replication)); COMMIT;"))

def main():
    global LOG
    parser=argparse.ArgumentParser();parser.add_argument('--incoming',type=Path,required=True)
    parser.add_argument('--phase',choices=['disk-inspect','primary-prepare','standby','enable-sync','app-sync','verify'],required=True)
    a=parser.parse_args();node='unknown'
    try:
        incoming=a.incoming.resolve(strict=True)
        if incoming.parent!=Path('/var/tmp') or incoming.name!='vb-t06-replication-v1':raise ValueError('INCOMING_PATH')
        spec=json.loads((incoming/'spec.json').read_text());node=spec['node']
        if node not in ['db1','db2','app1','app2']:raise ValueError('NODE_SCOPE')
        if Path('/etc/virtualbank-node').read_text().strip()!=node:raise ValueError('NODE_IDENTITY')
        addresses=json.loads(call(['ip','-j','-4','addr','show']).stdout)
        if not any(x.get('local')==spec['nodes'][node]['ip'] for i in addresses for x in i.get('addr_info',[])):raise ValueError('IP_IDENTITY')
        if os.geteuid()!=0:raise ValueError('ROOT_REQUIRED')
        HOME.mkdir(parents=True,exist_ok=True);HOME.chmod(0o700)
        LOG=HOME/'execution-private.log';LOG.touch(mode=0o600,exist_ok=True);LOG.chmod(0o600)
        if a.phase=='disk-inspect':result=inspect(spec)
        elif a.phase=='primary-prepare':
            if node!='db1':raise ValueError('PRIMARY_ONLY')
            result=primary_prepare(spec)
        elif a.phase=='standby':
            if node!='db2':raise ValueError('STANDBY_ONLY')
            result=standby(spec,incoming)
        elif a.phase=='enable-sync':
            if node!='db1':raise ValueError('PRIMARY_ONLY')
            result=enable_sync(spec)
        elif a.phase=='app-sync':
            if node not in ['app1','app2']:raise ValueError('APP_ONLY')
            result=app_sync(node)
        else:
            if node!='db1':raise ValueError('PRIMARY_ONLY')
            result=verify_primary()
        print(json.dumps({'status':'PASS','node':node,'phase':a.phase,'result':result}));return 0
    except Exception as e:
        print(json.dumps({'status':'FAILED','node':node,'phase':a.phase,'error_class':type(e).__name__,
            'reason':str(e) if re.fullmatch('[A-Z_]+',str(e)) else 'INSPECT_GUEST_PRIVATE_LOG'}));return 1

if __name__=='__main__':sys.exit(main())
