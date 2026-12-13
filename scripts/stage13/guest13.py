"""Isolated restore only. No production writes, formatting or cloud mutations."""
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import time

STORE=Path('/srv/virtualbank/data/t06-ops')
BASE=Path('/opt/virtualbank/t05/vb-t05-a832d26f5cb0/db1/compose.yaml')
def call(args,data=None,timeout=120):
    r=subprocess.run(args,input=data,capture_output=True,timeout=timeout)
    if r.returncode:
        folder=STORE/'stage13-diagnostics';folder.mkdir(mode=0o700,exist_ok=True)
        path=folder/('error-'+str(time.time_ns())+'.log')
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
        with os.fdopen(fd,'wb') as f:f.write(r.stdout+b'\n'+r.stderr)
        raise RuntimeError('GUEST_COMMAND_FAILED_PRIVATE_DIAGNOSTIC_PRESERVED')
    return r.stdout
def sql(cid,user,db,text):
    return json.loads(call(['docker','exec','-i','-u','999:999',cid,'psql','-X','-qAt','-v','ON_ERROR_STOP=1','-U',user,'-d',db],text.encode()))
def identity(node):
    if os.geteuid()!=0 or Path('/etc/virtualbank-node').read_text().strip()!=node:raise ValueError('NODE_IDENTITY')
def target(token):
    if not re.fullmatch(r't10-[0-9]{8}t[0-9]{12}z',token):raise ValueError('TARGET_TOKEN')
    return 'vb-'+token,STORE/'stage13-restores'/token
def final_ready(process_name,ready_code):
    # Image entrypoint runs a temporary socket server during initdb.
    # Only the final exec of postgres as PID 1 is an eligible restore target.
    return process_name.strip()=='postgres' and ready_code==0
def query():
    parts=[]
    for table in ('users','accounts','transfers','ledger_entries','transfer_requests'):
        parts.append("'%s',(SELECT md5(coalesce(string_agg(h,'' ORDER BY h),'')) FROM (SELECT md5(to_jsonb(t)::text) h FROM virtualbank.%s t) q)"%(table,table))
    return "BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY; SET LOCAL statement_timeout='60000ms'; SELECT json_build_object('at_utc',clock_timestamp(),'transfer_ids',(SELECT coalesce(json_agg(id),'[]') FROM virtualbank.transfers),'fingerprints',json_build_object("+','.join(parts)+")); COMMIT;"
def main(node,action,p):
    identity(node)
    if action=='live':
        if node!='db1':raise ValueError('PRIMARY_ONLY')
        cid=call(['docker','compose','-f',str(BASE),'ps','-q','db']).decode().strip()
        out=sql(cid,'vb_owner','virtualbank',query())
    else:
        if node!='ops1':raise ValueError('OPS_ONLY')
        if action=='backup':
            receipt=json.loads((STORE/'latest-backup.json').read_text())
            name=receipt['filename']
            if not re.fullmatch(r'vb-[0-9TZ]+\.vbk',name):raise ValueError('BACKUP_NAME')
            path=STORE/'backups'/name
            if path.stat().st_size!=receipt['encrypted_bytes'] or hashlib.sha256(path.read_bytes()).hexdigest()!=receipt['encrypted_sha256']:raise ValueError('BACKUP_HASH')
            out={'receipt':receipt,'cutoff_utc':dt.datetime.now(dt.timezone.utc).isoformat()}
        elif action=='diagnose':
            name,_=target(p['token'])
            v=json.loads(call(['docker','inspect',name]))[0]
            if v.get('Config',{}).get('Labels',{}).get('virtualbank.stage')!='T10':raise ValueError('T10_DIAGNOSTIC_IDENTITY_REQUIRED')
            # PostgreSQL writes many lifecycle messages to stderr; include both streams.
            lr=subprocess.run(['docker','logs','--timestamps',name],capture_output=True,timeout=20)
            if lr.returncode:raise RuntimeError('PRIOR_LOG_DIAGNOSTIC_FAILED')
            logs=(lr.stdout+lr.stderr).decode('utf-8','replace')
            patterns={'init_complete':'PostgreSQL init process complete; ready for start up.','ready':'database system is ready to accept connections','shutdown':'database system is shut down','connection_terminated':'terminating connection due to administrator command','recovery':'database system was interrupted'}
            events=[]
            for line in logs.splitlines():
                for label,needle in patterns.items():
                    if needle in line:
                        stamp=line.split(' ',1)[0]
                        events.append({'event':label,'at_utc':stamp if re.fullmatch(r'[0-9T:.Z+-]+',stamp) else None})
            out={'name':name,'running':v['State']['Running'],'exit_code':v['State']['ExitCode'],'oom_killed':v['State']['OOMKilled'],'network':v['HostConfig']['NetworkMode'],'published_ports':bool(v['HostConfig'].get('PortBindings')),'lifecycle_events':events,'raw_logs_returned':False}
        elif action=='prepare':
            name,data=target(p['token'])
            # Never overwrite an earlier run or reuse the T06 restore pointer.
            if data.exists():raise ValueError('RESTORE_TARGET_EXISTS_PRESERVE')
            spec=json.loads(Path('/opt/virtualbank/t06/ops-v1/config.json').read_text())
            data.mkdir(parents=True,mode=0o700);os.chown(data,999,999)
            password=data.parent/(p['token']+'-password');password.write_text(secrets.token_hex(32));password.chmod(0o400);os.chown(password,999,999)
            call(['docker','run','-d','--name',name,'--label','virtualbank.stage=T10','--network','none','--memory','512m','--cpus','0.5','--pids-limit','128','--user','999:999','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges:true','--tmpfs','/tmp:rw,noexec,nosuid,size=32m','--tmpfs','/var/run/postgresql:rw,nosuid,size=16m,uid=999,gid=999','-v',str(data)+':/var/lib/postgresql','-v',str(password)+':/run/vb/password:ro','-e','POSTGRES_USER=vb_restore','-e','POSTGRES_DB=virtualbank_restore','-e','POSTGRES_PASSWORD_FILE=/run/vb/password','-e','POSTGRES_INITDB_ARGS=--auth-local=trust --auth-host=reject --encoding=UTF8 --no-locale','-e','PGDATA=/var/lib/postgresql/18/docker',spec['postgres_image']])
            end=time.monotonic()+90
            while True:
                process=subprocess.run(['docker','exec',name,'cat','/proc/1/comm'],capture_output=True,timeout=10)
                r=subprocess.run(['docker','exec','-u','999:999',name,'pg_isready','-U','vb_restore','-d','virtualbank_restore'],capture_output=True,timeout=10)
                if process.returncode==0 and final_ready(process.stdout.decode('utf-8','replace'),r.returncode):break
                if time.monotonic()>end:raise RuntimeError('RESTORE_INIT_TIMEOUT')
                time.sleep(1)
            # A real SQL round trip additionally checks the expected DB/role after entrypoint exit.
            check=sql(name,'vb_restore','virtualbank_restore',"SELECT json_build_object('db',current_database(),'user',current_user,'recovery',pg_is_in_recovery());")
            if check!={'db':'virtualbank_restore','user':'vb_restore','recovery':False}:raise ValueError('RESTORE_SQL_READINESS_FAILED')
            out={'name':name,'network':'none','published_ports':False,'final_postgres_pid1':True,'sql_readiness':True}
        elif action=='verify':
            name,_=target(p['token'])
            inspected=json.loads(call(['docker','inspect',name]))[0]
            if inspected['HostConfig']['NetworkMode']!='none' or inspected['HostConfig'].get('PortBindings'):raise ValueError('ISOLATION_FAILED')
            out=sql(name,'vb_restore','virtualbank_restore',query())
            out['invariants']=sql(name,'vb_restore','virtualbank_restore',p['sql'])
        elif action=='stop':
            name,_=target(p['token']);call(['docker','stop',name],timeout=60)
            out={'stopped':True,'data_preserved':True}
        else:raise ValueError('ACTION')
    print(json.dumps(out))
