"""T08 fixed, owned app-container actions. No VM, DB, network or image changes."""
import datetime as dt
import hashlib
import json
from pathlib import Path
import re
import subprocess

DEPLOYMENT='vb-t05-a832d26f5cb0'
IMAGE='sha256:f1c8bc9e3d2c5c0cba15d3bf113e2824b540ad710c908c68b5184d15309ba4d5'
def call(args):
    r=subprocess.run(args,capture_output=True,text=True,timeout=25)
    if r.returncode:raise RuntimeError('GUEST_COMMAND_FAILED')
    return r.stdout.strip()
def app_identity(node):
    if node not in ('app1','app2'):raise ValueError('APP_ONLY')
    assert Path('/etc/virtualbank-node').read_text().strip()==node
    assert Path('/etc/virtualbank-role').read_text().strip()=='app'
    base=Path('/opt/virtualbank/t05')/DEPLOYMENT/node
    cid=call(['docker','compose','-f',str(base/'compose.yaml'),'ps','-a','-q','app'])
    assert re.fullmatch('[0-9a-f]{64}',cid)
    data=json.loads(call(['docker','inspect',cid]))[0]
    labels=data['Config']['Labels']
    assert labels['com.docker.compose.service']=='app'
    assert Path(labels['com.docker.compose.project.working_dir']).resolve()==base.resolve()
    assert data['Image']==IMAGE
    assert data['HostConfig']['RestartPolicy']['Name']=='unless-stopped'
    hashes={str(p.relative_to(base)):hashlib.sha256(p.read_bytes()).hexdigest() for p in [base/'compose.yaml',base/'config/app.json']}
    return cid,data,hashes
def main(node,action,payload):
    assert Path('/etc/virtualbank-node').read_text().strip()==node
    out={'node':node,'action':action,'at_utc':dt.datetime.now(dt.timezone.utc).isoformat()}
    if node=='edge1':
        assert action=='inspect' and Path('/etc/virtualbank-role').read_text().strip()=='edge'
        base=Path('/opt/virtualbank/t05')/DEPLOYMENT/node
        text=(base/'config/haproxy.cfg').read_text()
        assert all(re.search(r'\bserver '+n+r'\s',text) for n in ('app1','app2'))
        out['config_sha256']=hashlib.sha256(text.encode()).hexdigest()
        out['health_check_lines']=[re.sub(r'10\.\d+\.\d+\.\d+', '<private-ip>',s.strip()) for s in text.splitlines() if 'inter ' in s or 'httpchk' in s or 'timeout ' in s]
        token=payload.get('token','')
        assert re.fullmatch('t08-[0-9]{8}T[0-9]{6}',token)
        since=dt.datetime.strptime(token[4:],'%Y%m%dT%H%M%S').replace(tzinfo=dt.timezone.utc).isoformat()
        cid=call(['docker','compose','-f',str(base/'compose.yaml'),'ps','-q','edge'])
        assert re.fullmatch('[0-9a-f]{64}',cid)
        logs=subprocess.run(['docker','logs','--timestamps','--since',since,'--tail','2000',cid],capture_output=True,text=True,timeout=15)
        out['backend_events']=[]
        for line in (logs.stdout+'\n'+logs.stderr).splitlines():
            match=re.search(r'Server apps/(app[12]) is (DOWN|UP)',line)
            if match:out['backend_events'].append({'docker_timestamp':line.split()[0],'node':match[1],'state':match[2]})
    elif node in ('app1','app2'):
        cid,data,hashes=app_identity(node)
        token=payload.get('token','')
        assert re.fullmatch('t08-[0-9]{8}T[0-9]{6}',token)
        unit='vb-'+token+'-'+node
        if action=='arm':
            assert data['State']['Running']
            # Independent of the PC/VPN: start this exact container after 10 minutes.
            call(['systemd-run','--collect','--unit='+unit,'--on-active=600s','--timer-property=AccuracySec=1s','/usr/bin/docker','start',cid])
            call(['systemctl','is-active',unit+'.timer'])
        elif action in ('stop','crash'):
            call(['systemctl','is-active',unit+'.timer'])
            assert data['State']['Running']
            call(['docker','stop','--time',('0' if action=='crash' else '10'),cid])
            out['stop_completed_at_utc']=dt.datetime.now(dt.timezone.utc).isoformat()
        elif action=='restore':
            call(['docker','start',cid])
        elif action=='disarm':
            assert data['State']['Running']
            subprocess.run(['systemctl','stop',unit+'.timer'],capture_output=True,timeout=10)
        else:assert action=='inspect'
        _,after,_=app_identity(node)
        out.update(running=after['State']['Running'],image_id=data['Image'],config_sha256=hashes,restart_policy='unless-stopped')
    else:raise ValueError('OWNED_NODE_REQUIRED')
    print(json.dumps(out),flush=True)
