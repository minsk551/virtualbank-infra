"""Read-only resource, replication and invariant queries on the six owned nodes."""
import datetime as dt
import json
import os
from pathlib import Path
import subprocess
import time

DEPLOYMENT='vb-t05-a832d26f5cb0'
def verify_backup_file(latest,store):
    import hashlib
    name=latest['filename']
    if Path(name).name!=name:raise ValueError('BACKUP_BASENAME_REQUIRED')
    folder=(Path(store)/'backups').resolve()
    backup=folder/name
    if backup.resolve().parent!=folder:raise ValueError('BACKUP_PATH_OUTSIDE_STORE')
    return backup.is_file() and backup.stat().st_size==latest['encrypted_bytes'] and hashlib.sha256(backup.read_bytes()).hexdigest()==latest['encrypted_sha256']
def call(cmd,stdin=None):
    r=subprocess.run(cmd,input=stdin,capture_output=True,text=True,timeout=8)
    if r.returncode:raise RuntimeError('READ_COMMAND_FAILED')
    return r.stdout.strip()
def cpu():
    return [int(x) for x in Path('/proc/stat').read_text().splitlines()[0].split()[1:9]]
def main(node,action,payload):
    assert Path('/etc/virtualbank-node').read_text().strip()==node
    assert Path('/etc/virtualbank-role').read_text().strip()=={'edge1':'edge','app1':'app','app2':'app','db1':'db','db2':'db','ops1':'ops'}[node]
    out={'node':node,'at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'identity_verified':True}
    import hashlib
    base=Path('/opt/virtualbank/t05')/DEPLOYMENT/node
    config_files=[]
    if node in ('app1','app2','edge1','db1'):
        if not (base/'compose.yaml').is_file():raise ValueError('OWNED_COMPOSE_REQUIRED')
        config_files.append(base/'compose.yaml')
    if node in ('app1','app2'):config_files.append(base/'config/app.json')
    if node=='edge1':config_files.append(base/'config/haproxy.cfg')
    out['config_sha256']={str(p.relative_to(base)):hashlib.sha256(p.read_bytes()).hexdigest() for p in config_files}
    role={'app1':'app','app2':'app','edge1':'edge','db1':'db','db2':'db','ops1':'ops'}[node]
    # Ops has multiple monitoring/backup services; its exact service layout is checked by the existing monitoring receipt.
    if node in ('app1','app2','edge1','db1'):
        service_id=call(['docker','compose','-f',str(base/'compose.yaml'),'ps','-q',role])
        if not service_id:raise ValueError('OWNED_SERVICE_NOT_RUNNING')
    a=cpu();time.sleep(.2);b=cpu();total=sum(b)-sum(a);idle=(b[3]+b[4])-(a[3]+a[4])
    out['cpu_pct']=100*(1-idle/total) if total else None
    mem={p[0].rstrip(':'):int(p[1])*1024 for line in Path('/proc/meminfo').read_text().splitlines() if len(p:=line.split())>=2 and p[1].isdigit()}
    out.update(memory_total_bytes=mem['MemTotal'],memory_used_bytes=mem['MemTotal']-mem['MemAvailable'],vcpus=os.cpu_count())
    out['disks']={}
    for name in ['/','/srv/virtualbank/data']:
        if Path(name).exists():
            s=os.statvfs(name);out['disks'][name]={'used_fraction':1-s.f_bavail/s.f_blocks,'free_bytes':s.f_bavail*s.f_frsize}
    out['containers']=[]
    for cid in call(['docker','ps','-q']).splitlines():
        v=json.loads(call(['docker','inspect','--format','{{json .State}}',cid]))
        out['containers'].append({'image_id':call(['docker','inspect','--format','{{.Image}}',cid]),'running':v['Running'],'oom_killed':v['OOMKilled']})
    if node=='ops1':
        latest=json.loads(Path('/srv/virtualbank/data/t06-ops/latest-backup.json').read_text())
        out['backup']={k:latest[k] for k in ['status','completed_at_utc','encrypted_bytes']}
        if action=='invariants':
            out['backup']['file_hash_verified']=verify_backup_file(latest,'/srv/virtualbank/data/t06-ops')
        if Path('/srv/virtualbank/data/t06-ops/state.json').exists():
            state=json.loads(Path('/srv/virtualbank/data/t06-ops/state.json').read_text())
            out['monitoring']={k:state.get(k) for k in ['at_utc','database','ops','backup_age_seconds','alerts']}
    if node=='db1':
        compose='/opt/virtualbank/t05/'+DEPLOYMENT+'/db1/compose.yaml'
        cid=call(['docker','compose','-f',compose,'ps','-q','db'])
        def sql(text):
            return json.loads(call(['docker','exec','-u','999:999','-i',cid,'psql','-X','-qAt','-v','ON_ERROR_STOP=1','-U','vb_owner','-d','virtualbank'],text))
        out['database']=sql("""BEGIN READ ONLY; SET LOCAL statement_timeout='5000ms';
        SELECT json_build_object('version',current_setting('server_version_num'),'synchronous_commit',current_setting('synchronous_commit'),
        'max_connections',current_setting('max_connections')::int,'database_bytes',pg_database_size(current_database()),
        'connections',(SELECT count(*) FROM pg_stat_activity WHERE datname=current_database()),
        'waiting_locks',(SELECT count(*) FROM pg_locks WHERE NOT granted),
        'wait_events',(SELECT coalesce(json_object_agg(k,n),'{}'::json) FROM (SELECT coalesce(wait_event_type,'CPU_or_running') k,count(*) n FROM pg_stat_activity WHERE datname=current_database() GROUP BY 1) e),
        'xact_commit',(SELECT xact_commit FROM pg_stat_database WHERE datname=current_database()),
        'blks_read',(SELECT blks_read FROM pg_stat_database WHERE datname=current_database()),
        'blks_hit',(SELECT blks_hit FROM pg_stat_database WHERE datname=current_database()),
        'wal_bytes',(SELECT wal_bytes::text FROM pg_stat_wal),
        'sync',(SELECT coalesce(bool_or(state='streaming' AND sync_state='sync'),false) FROM pg_stat_replication),
        'lag_bytes',(SELECT coalesce(max(pg_wal_lsn_diff(pg_current_wal_lsn(),replay_lsn)),0)::text FROM pg_stat_replication)); COMMIT;""")
        if action=='invariants':
            out['invariants']=sql(payload['sql'])
            ids=payload.get('acks',[])
            import re
            if not all(isinstance(v,str) and re.fullmatch('[0-9a-f-]{36}',v) for v in ids):raise ValueError('ACK_FORMAT')
            array=','.join("'"+v+"'::uuid" for v in ids)
            out['acknowledged_count']=len(ids)
            out['missing_acknowledged']=sql("BEGIN READ ONLY; SET LOCAL statement_timeout='10000ms'; SELECT to_json(count(*)) FROM unnest(ARRAY["+array+"]::uuid[]) a(id) WHERE NOT EXISTS(SELECT 1 FROM virtualbank.transfers t WHERE t.id=a.id); COMMIT;")
    print(json.dumps(out),flush=True)
