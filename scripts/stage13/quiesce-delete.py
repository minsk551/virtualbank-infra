"""Gracefully quiesce an owned old VM immediately before its reviewed destruction."""
import json
import os
from pathlib import Path
import subprocess
def owned_container(value):
    labels=value.get('Config',{}).get('Labels') or {}
    return str(labels.get('com.docker.compose.project','')).startswith('vb-') or labels.get('virtualbank.stage')=='T10'
def call(args):
    r=subprocess.run(args,capture_output=True,timeout=120)
    if r.returncode:raise RuntimeError('QUIESCE_COMMAND_FAILED')
    return r.stdout
def main(node):
    if node not in ('db1','db2','ops1','app1','app2','edge1') or os.geteuid()!=0 or Path('/etc/virtualbank-node').read_text().strip()!=node:raise ValueError('QUIESCE_NODE_IDENTITY')
    if node=='ops1':call(['systemctl','stop','vb-t06-backup.timer','vb-t06-collect.timer','vb-t06-backup.service','vb-t06-collect.service','vb-t06-dashboard.service'])
    ids=call(['docker','ps','-q']).decode().splitlines()
    for cid in ids:
        if not owned_container(json.loads(call(['docker','inspect',cid]))[0]):raise ValueError('UNOWNED_CONTAINER_ON_TARGET_VM')
    if ids:call(['docker','stop','--time','30',*ids])
    call(['sync'])
    mounted=os.path.ismount('/srv/virtualbank/data')
    if mounted:call(['umount','/srv/virtualbank/data'])
    print(json.dumps({'node':node,'owned_containers_stopped':len(ids),'data_mount_unmounted':mounted,'files_deleted':False}))
