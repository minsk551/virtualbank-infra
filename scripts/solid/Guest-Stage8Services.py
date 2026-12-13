"""Owned-node service deployment. No CloudStack operations, reboots, data clearing, or port publishing."""
import argparse
import gzip
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

LOG=None
def run(args,check=True,env=None,cwd=None):
    result=subprocess.run(args,capture_output=True,text=True,env=env,cwd=cwd)
    if LOG:
        with LOG.open('a',encoding='utf-8') as handle:handle.write(result.stdout+result.stderr)
    if check and result.returncode:raise RuntimeError('Guest command failed: '+args[0])
    return result
def read(path):return json.loads(Path(path).read_text())
def digest(path):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()
def atomic(path,data,mode=0o600):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(prefix='.vb-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as handle:handle.write(data)
        os.chmod(name,mode);os.replace(name,path)
    finally:Path(name).unlink(missing_ok=True)
def disk_candidate(blocks,volume_id):
    compact=volume_id.replace('-','').lower()
    choices=[]
    for block in blocks:
        serial=(block.get('serial') or '').replace('-','').lower()
        if block.get('type')=='disk' and re.fullmatch('[0-9a-f]{16,32}',serial) and compact.startswith(serial):choices.append(block)
    if len(choices)!=1:raise ValueError('Require one block disk matching the provider volume UUID')
    disk=choices[0]
    def mounts(item):return (item.get('mountpoints') or [])+[m for c in item.get('children',[]) for m in mounts(c)]
    if disk['size']!=21474836480 or any(m in ('/','/boot','/boot/efi') for m in mounts(disk)):
        raise ValueError('Refuse root/boot or wrong-sized disk')
    return disk
def filesystem_action(disk,exit_code,fields,signatures,expected_uuid):
    if exit_code==0 or any(key!='DEVNAME' for key in fields):
        if fields.get('UUID')!=expected_uuid or fields.get('TYPE')!='ext4':
            raise ValueError('Existing filesystem is not this deployment filesystem; refuse overwrite')
        return 'reuse'
    if exit_code!=2 or signatures is None or signatures or disk.get('fstype') or any(disk.get('mountpoints') or []):
        raise ValueError('Data disk is not verified blank; no format')
    return 'format'
def prepare_data(spec):
    blocks=json.loads(run(['lsblk','-J','-b','-o','PATH,TYPE,SIZE,FSTYPE,MOUNTPOINTS,SERIAL']).stdout)['blockdevices']
    disk=disk_candidate(blocks,spec['volume_id']);device=disk['path'];expected=spec['filesystem_uuid']
    if spec['device_id']!=1 or disk.get('children'):raise ValueError('Unexpected data disk layout')
    probe=run(['blkid','-p','-o','export',device],check=False)
    fields=dict(line.split('=',1) for line in probe.stdout.splitlines() if '=' in line)
    signatures=json.loads(run(['wipefs','--no-act','--json',device]).stdout).get('signatures',[])
    if filesystem_action(disk,probe.returncode,fields,signatures,expected)=='format':
        run(['mkfs.ext4','-q','-U',expected,'-m','0',device])
    target=Path('/srv/virtualbank/data');target.mkdir(parents=True,exist_ok=True)
    mounted=run(['mountpoint','-q',str(target)],check=False).returncode==0
    if mounted:
        if run(['findmnt','-no','UUID',str(target)]).stdout.strip()!=expected:raise ValueError('Wrong filesystem mounted at data directory')
    else:
        if any(target.iterdir()):raise ValueError('Nonempty unmounted data directory')
        run(['mount','-o','nodev,nosuid','UUID='+expected,str(target)])
    os.chown(target,999,999);target.chmod(0o700)
    fstab=Path('/etc/fstab');text=fstab.read_text()
    lines=[line for line in text.splitlines() if line.strip() and not line.lstrip().startswith('#') and len(line.split())>1 and line.split()[1]==str(target)]
    if lines and any(line.split()[0]!='UUID='+expected for line in lines):raise ValueError('Conflicting persistent data mount')
    if not lines:
        backup=Path('/root/virtualbank-stage8-backups');backup.mkdir(mode=0o700,exist_ok=True)
        if not (backup/'fstab-before-data').exists():shutil.copyfile(fstab,backup/'fstab-before-data')
        atomic(fstab,(text.rstrip()+'\nUUID='+expected+' '+str(target)+' ext4 defaults,nodev,nosuid 0 2\n').encode(),0o644)
    atomic('/etc/systemd/system/docker.service.d/virtualbank-data.conf',b'[Unit]\nRequiresMountsFor=/srv/virtualbank/data\n',0o644)
    run(['systemctl','daemon-reload'])
def extract(incoming,role_dir):
    manifest=read(incoming/'role-manifest.json')
    if digest(incoming/'role.tar.gz')!=manifest['archive_sha256']:raise ValueError('Role archive integrity mismatch')
    if role_dir.is_symlink():raise ValueError('Unsafe role directory')
    role_dir.mkdir(parents=True,exist_ok=True)
    with tarfile.open(incoming/'role.tar.gz','r:gz') as archive:
        members=archive.getmembers()
        for member in members:
            p=Path(member.name)
            if p.is_absolute() or '..' in p.parts or not member.isfile() or member.name not in manifest['files']:
                raise ValueError('Unexpected archive entry')
            destination=role_dir/p
            for parent in [destination,*destination.parents]:
                if parent==role_dir.parent:break
                if parent.is_symlink():raise ValueError('Symlink in extraction path')
            raw=archive.extractfile(member).read()
            if hashlib.sha256(raw).hexdigest()!=manifest['files'][member.name]:raise ValueError('Role file hash mismatch')
            atomic(destination,raw,0o700 if p.suffix=='.sh' else 0o600)
    if {member.name for member in members}!=set(manifest['files']):raise ValueError('Incomplete role archive')
    return manifest
def install_runtime():
    exists=run(['sh','-c','command -v docker'],check=False).returncode==0
    compose=run(['docker','compose','version'],check=False).returncode==0 if exists else False
    if not exists or not compose:
        run(['apt-get','update'])
        versions=[]
        for package in ['docker.io','docker-compose-v2']:
            candidate=re.search(r'^\s*Candidate:\s*(\S+)',run(['apt-cache','policy',package]).stdout,re.M)
            if not candidate or candidate[1]=='(none)':raise ValueError('No signed Ubuntu package candidate: '+package)
            versions.append(package+'='+candidate[1])
        env={**os.environ,'DEBIAN_FRONTEND':'noninteractive'}
        run(['apt-get','-o','DPkg::Lock::Timeout=120','install','-y','--no-install-recommends',*versions],env=env)
    run(['systemctl','enable','--now','docker.service']);run(['docker','info']);run(['docker','compose','version'])
def load_images(incoming,spec):
    for image in spec['images'].values():
        ref=image['id'];existing=run(['docker','image','inspect','--format','{{.Id}}',ref],check=False)
        if existing.returncode or existing.stdout.strip()!=ref:
            archive=incoming/image['archive']
            if digest(archive)!=image['archive_sha256']:raise ValueError('Image archive digest mismatch')
            run(['docker','load','--input',str(archive)])
        result=run(['docker','image','inspect',ref]);actual=json.loads(result.stdout)[0]
        if actual['Id']!=ref or actual['Os']!='linux' or actual['Architecture']!='amd64':raise ValueError('Loaded image identity/platform differs')
def commit_firewall(role_dir):
    peer=os.environ.get('SSH_CONNECTION','').split()
    if not peer or peer[0]!='192.0.2.2':raise ValueError('Commit requires a fresh authorized VPN SSH connection')
    run(['nft','list','table','inet','virtualbank'])
    atomic('/etc/virtualbank/firewall.nft',(role_dir/'config/firewall.nft').read_bytes())
    run(['systemctl','restart','virtualbank-firewall.service'])
    run(['systemctl','stop','vb-firewall-rollback.timer'],check=False)
    run(['systemctl','is-active','--quiet','virtualbank-firewall.service'])

def main():
    global LOG
    p=argparse.ArgumentParser();p.add_argument('--incoming',type=Path,required=True)
    p.add_argument('--phase',choices=['setup','deploy','commit','init','verify'],required=True);a=p.parse_args()
    node='unknown'
    try:
        if os.geteuid()!=0:raise ValueError('Root required')
        incoming=a.incoming.resolve(strict=True)
        if incoming.parent!=Path('/var/tmp') or not re.fullmatch(r'vb-t05-[a-z0-9-]+',incoming.name):raise ValueError('Owned incoming directory required')
        spec=read(incoming/'node.json');node=spec['node'];role=spec['role']
        if node not in {'edge1','app1','app2','db1','ops1'} or role not in {'edge','app','db','ops'}:raise ValueError('Unexpected active T05 node')
        if Path('/etc/virtualbank-node').read_text().strip()!=node or Path('/etc/virtualbank-role').read_text().strip()!=role:raise ValueError('Guest identity differs')
        addresses=json.loads(run(['ip','-j','-4','addr','show']).stdout)
        if not any(x.get('local')==spec['ip'] for interface in addresses for x in interface.get('addr_info',[])):raise ValueError('Guest address differs')
        if not re.fullmatch(r'vb-t05-[0-9a-f]{12}',spec['deployment_id']):raise ValueError('Invalid deployment ID')
        role_dir=Path('/opt/virtualbank/t05')/spec['deployment_id']/node
        LOG=incoming/'guest-private.log';LOG.touch(mode=0o600,exist_ok=True);LOG.chmod(0o600)
        if a.phase=='setup':
            if node=='db1':prepare_data(spec['data_disk'])
            install_runtime();load_images(incoming,spec);extract(incoming,role_dir)
            if node=='db1':
                results=role_dir/'owner-results';results.mkdir(exist_ok=True);os.chown(results,999,999);results.chmod(0o700)
        elif a.phase=='deploy':
            if run(['systemctl','is-active','--quiet','vb-firewall-rollback.timer'],check=False).returncode==0:commit_firewall(role_dir)
            env={**os.environ,'VB_EXECUTION_STAGE':'T05','VB_FIREWALL_RECOVERY_READY':'yes'}
            run(['bash',str(role_dir/'deploy-role.sh'),str(role_dir)],env=env)
        elif a.phase=='commit':commit_firewall(role_dir)
        elif a.phase in {'init','verify'}:
            if node!='db1':raise ValueError('Owner tools run on primary only')
            if a.phase=='verify':
                acknowledgement=incoming/'acknowledged.json'
                atomic(role_dir/'owner-results/acknowledged.json',acknowledgement.read_bytes());os.chown(role_dir/'owner-results/acknowledged.json',999,999)
            args=['docker','compose','--profile','owner-tools','run','--rm','--no-deps','--pull','never']
            if a.phase=='verify':args+=['-e','VB_ACK_FILE=/workspace/local-private/solid-results/acknowledged.json']
            args+=['owner-tools','node','dist/app/scripts/solid-init.js']
            run(args,cwd=role_dir)
        print(json.dumps({'status':'NODE_PHASE_PASS','node':node,'phase':a.phase,'service_stage':'T05','raw_secrets_included':False}));return 0
    except Exception as error:
        print(json.dumps({'status':'NODE_PHASE_FAILED','node':node,'phase':a.phase,'error_class':type(error).__name__,'raw_secrets_included':False}));return 1
if __name__=='__main__':sys.exit(main())
