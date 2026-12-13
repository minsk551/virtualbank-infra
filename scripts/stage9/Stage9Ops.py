"""Owned ops1 backup/collection runtime. No private decryption key exists on ops1."""
import argparse
import base64
import datetime as dt
try:import fcntl
except ImportError:fcntl=None  # Portable crypto tests; runtime scheduling is Linux-only.
import hashlib
import http.server
import json
import os
from pathlib import Path
import re
import select
import struct
import subprocess
import time
import urllib.request
import ssl
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import padding
from cryptography.hazmat.primitives.ciphers import Cipher,algorithms,modes

HOME=Path('/opt/virtualbank/t06/ops-v1')
STORE=Path('/srv/virtualbank/data/t06-ops')
MAGIC=b'VBK1'

def now():return dt.datetime.now(dt.timezone.utc).isoformat()
def load(p):return json.loads(Path(p).read_text())
def save(p,v):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True);tmp=p.with_name(p.name+'.new')
    tmp.write_text(json.dumps(v,indent=2),encoding='utf-8');tmp.chmod(0o600);os.replace(tmp,p)
def digest(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1048576),b''):h.update(b)
    return h.hexdigest()

def pgcmd(user,program,*args,interactive=False):
    cfg=load(HOME/'config.json')
    cmd=['docker','run','--rm']+(['-i'] if interactive else [])
    return cmd+['--network','host','--read-only','--user','999:999','--memory','256m','--cpus','0.5','--pids-limit','64','--cap-drop','ALL','--security-opt','no-new-privileges:true',
        '--add-host','db1.virtualbank.lab:'+cfg['nodes']['db1']['ip'],
        '--tmpfs','/tmp:rw,noexec,nosuid,size=16m','-v',str(HOME/'secrets')+':/run/vb:ro',
        '-e','PGPASSFILE=/run/vb/db.pgpass','-e','PGSSLMODE=verify-full','-e','PGSSLROOTCERT=/run/vb/ca.crt',
        '-e','PGCONNECT_TIMEOUT=5','-e','PGOPTIONS=-c statement_timeout=30000',
        '--entrypoint',program,cfg['postgres_image'],'-h','db1.virtualbank.lab','-U',user,'-d','virtualbank',*args]

COUNTS_SQL="""SELECT json_build_object('snapshot',pg_export_snapshot(),'snapshot_at_utc',clock_timestamp(),
 'users',(SELECT count(*) FROM virtualbank.users),'accounts',(SELECT count(*) FROM virtualbank.accounts),
 'transfers',(SELECT count(*) FROM virtualbank.transfers),'ledger_entries',(SELECT count(*) FROM virtualbank.ledger_entries),
 'total_balance',(SELECT coalesce(sum(balance::numeric),0)::text FROM virtualbank.accounts),
 'total_opening',(SELECT coalesce(sum(opening_balance::numeric),0)::text FROM virtualbank.accounts));"""

def seal_stream(source,target,public_pem,metadata):
    """Hybrid envelope: authenticate metadata/header, encrypt stream, append GCM tag."""
    pub=serialization.load_pem_public_key(public_pem)
    key=os.urandom(32);nonce=os.urandom(12)
    wrapped=pub.encrypt(key,padding.OAEP(mgf=padding.MGF1(hashes.SHA256()),algorithm=hashes.SHA256(),label=None))
    header=json.dumps({'format':'VBK1','cipher':'AES-256-GCM','key_wrap':'RSA-OAEP-SHA256',
        'wrapped_key':base64.b64encode(wrapped).decode(),'nonce':base64.b64encode(nonce).decode(),
        'snapshot':metadata},sort_keys=True,separators=(',',':')).encode()
    prefix=MAGIC+struct.pack('>I',len(header))+header
    encryptor=Cipher(algorithms.AES(key),modes.GCM(nonce)).encryptor();encryptor.authenticate_additional_data(prefix)
    plain=hashlib.sha256();size=0
    with Path(target).open('xb') as f:
        os.chmod(target,0o600);f.write(prefix)
        for data in iter(lambda:source.read(1048576),b''):
            plain.update(data);size+=len(data);f.write(encryptor.update(data))
        f.write(encryptor.finalize());f.write(encryptor.tag)
    return {'plaintext_sha256':plain.hexdigest(),'plaintext_bytes':size,'encrypted_sha256':digest(target),'encrypted_bytes':Path(target).stat().st_size}

def backup():
    STORE.mkdir(parents=True,exist_ok=True)
    with (STORE/'backup.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        folder=STORE/'backups';folder.mkdir(mode=0o700,exist_ok=True)
        stamp=dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
        dest=folder/('vb-'+stamp+'.vbk');partial=dest.with_suffix('.vbk.partial')
        exporter=dumper=None
        try:
            with (STORE/'backup-private.log').open('ab') as log:
                os.chmod(STORE/'backup-private.log',0o600)
                exporter=subprocess.Popen(pgcmd('vb_backup','psql','-X','-qAt','-v','ON_ERROR_STOP=1',interactive=True),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=log)
                exporter.stdin.write(('BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;\n'+COUNTS_SQL+'\n').encode());exporter.stdin.flush()
                ready,_,_=select.select([exporter.stdout],[],[],45)
                if not ready:raise RuntimeError('SNAPSHOT_TIMEOUT')
                snapshot=json.loads(exporter.stdout.readline())
                if not re.fullmatch('[0-9A-Fa-f-]+',snapshot['snapshot']):raise ValueError('SNAPSHOT_FORMAT')
                dumper=subprocess.Popen(pgcmd('vb_backup','pg_dump','-Fc','--schema=virtualbank','--no-owner','--no-acl','--no-password',
                    '--snapshot='+snapshot['snapshot']),stdout=subprocess.PIPE,stderr=log)
                proof=seal_stream(dumper.stdout,partial,(HOME/'backup-public.pem').read_bytes(),snapshot)
                if dumper.wait(timeout=180):raise RuntimeError('PG_DUMP_FAILED')
                exporter.stdin.write(b'COMMIT;\n\\q\n');exporter.stdin.flush()
                if exporter.wait(timeout=15):raise RuntimeError('SNAPSHOT_END_FAILED')
            os.replace(partial,dest)
            receipt={'status':'PASS','backup_id':stamp,'filename':dest.name,'snapshot':snapshot,
                'completed_at_utc':now(),'encrypted_on':'ops1; outside primary VM','encryption':'RSA-OAEP-SHA256/AES-256-GCM',
                'private_key_on_ops':False,**proof}
            save(STORE/'latest-backup.json',receipt);save(dest.with_suffix('.json'),receipt)
            # Retain all evidence by default; warn on disk usage. No automatic deletions in this phase.
            print(json.dumps(receipt));return receipt
        except Exception as error:
            save(STORE/'last-backup-failure.json',{'status':'FAIL','at_utc':now(),'error_class':type(error).__name__})
            raise
        finally:
            for process in [dumper,exporter]:
                if process and process.poll() is None:
                    process.kill()
                    try:process.wait(timeout=10)
                    except subprocess.TimeoutExpired:pass

def metrics(text):
    result={}
    for line in text.splitlines():
        if not line or line.startswith('#'):continue
        name,sep,value=line.rpartition(' ')
        if sep and name.startswith('vb_'):
            try:result[name]=float(value)
            except ValueError:pass
    return result

def conditions(state,test=False):
    alarms=[]
    for node,a in state.get('apps',{}).items():
        if not a.get('ready') or not a.get('metrics_ok'):alarms.append('APP_UNHEALTHY_'+node)
    db=state.get('database',{})
    if not db.get('sync'):alarms.append('DB_SYNC_NOT_READY')
    if float(db.get('lag_bytes') or 0)>16777216:alarms.append('DB_REPLICATION_LAG_HIGH')
    if db.get('slot_lost'):alarms.append('DB_REPLICATION_SLOT_LOST')
    if state.get('backup_age_seconds') is None or state['backup_age_seconds']>1200:alarms.append('BACKUP_STALE')
    if state['ops']['data_free_fraction']<0.1:alarms.append('OPS_DATA_DISK_LOW')
    if state['ops']['memory_used_fraction']>0.9:alarms.append('OPS_MEMORY_HIGH')
    if test:alarms.append('CONTROLLED_ALERT_TEST')
    return sorted(alarms)

def app_observation(opener,base,token):
    item={'ready':False,'metrics_ok':False}
    try:
        with opener.open(base+'/health/write-ready',timeout=4) as response:item['ready']=response.status==200;item['ready_http_status']=response.status
    except Exception as e:
        item['ready_error_class']=type(e).__name__;item['ready_http_status']=getattr(e,'code',None)
    try:
        req=urllib.request.Request(base+'/metrics',headers={'Authorization':'Bearer '+token})
        with opener.open(req,timeout=4) as response:item['metrics']=metrics(response.read().decode());item['metrics_ok']=response.status==200;item['metrics_http_status']=response.status
    except Exception as e:
        item['metrics_error_class']=type(e).__name__;item['metrics_http_status']=getattr(e,'code',None)
    return item

def collect():
    STORE.mkdir(parents=True,exist_ok=True)
    with (STORE/'collect.lock').open('a') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        cfg=load(HOME/'config.json');state={'at_utc':now(),'apps':{}}
        ctx=ssl.create_default_context(cafile=str(HOME/'secrets/ca.crt'))
        opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=ctx))
        token=(HOME/'secrets/operations-token').read_text().strip()
        for n in ['app1','app2']:
            base='https://'+cfg['nodes'][n]['ip']+':8443'
            state['apps'][n]=app_observation(opener,base,token)
        try:
            query="""SELECT json_build_object('sync',EXISTS(SELECT 1 FROM pg_stat_replication WHERE application_name='db2' AND state='streaming' AND sync_state='sync'),
             'lag_bytes',(SELECT pg_wal_lsn_diff(pg_current_wal_lsn(),replay_lsn) FROM pg_stat_replication WHERE application_name='db2' LIMIT 1),
             'connections',(SELECT count(*) FROM pg_stat_activity),'database_bytes',pg_database_size(current_database()),
             'slot_retained_bytes',(SELECT pg_wal_lsn_diff(pg_current_wal_lsn(),restart_lsn) FROM pg_replication_slots WHERE slot_name='vb_t06_db2'),
             'slot_lost',EXISTS(SELECT 1 FROM pg_replication_slots WHERE slot_name='vb_t06_db2' AND wal_status='lost'));"""
            r=subprocess.run(pgcmd('vb_monitor','psql','-X','-qAt','-v','ON_ERROR_STOP=1','-c',query),capture_output=True,timeout=40)
            if r.returncode:raise RuntimeError('MONITOR_SQL_FAILED')
            state['database']=json.loads(r.stdout)
        except Exception as e:state['database']={'sync':False,'error_class':type(e).__name__}
        mem={x.split(':')[0]:int(x.split()[1])*1024 for x in Path('/proc/meminfo').read_text().splitlines() if len(x.split())>=2}
        v=os.statvfs(STORE);cpu=[int(x) for x in Path('/proc/stat').read_text().splitlines()[0].split()[1:9]]
        old=load(STORE/'state.json') if (STORE/'state.json').exists() else {}
        previous=old.get('ops',{}).get('cpu_ticks');cpu_pct=None
        if previous and sum(cpu)>sum(previous):cpu_pct=100*(1-((cpu[3]+cpu[4])-(previous[3]+previous[4]))/(sum(cpu)-sum(previous)))
        state['ops']={'cpu_pct':cpu_pct,'cpu_ticks':cpu,'memory_total_bytes':mem['MemTotal'],
            'memory_available_bytes':mem['MemAvailable'],'memory_used_fraction':1-mem['MemAvailable']/mem['MemTotal'],
            'data_free_bytes':v.f_bavail*v.f_frsize,'data_free_fraction':v.f_bavail/v.f_blocks}
        receipt=load(STORE/'latest-backup.json') if (STORE/'latest-backup.json').exists() else None
        state['backup_age_seconds']=(dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(receipt['snapshot']['snapshot_at_utc'])).total_seconds() if receipt else None
        state['latest_backup']=receipt
        test=False
        if (STORE/'alert-test.json').exists():test=load(STORE/'alert-test.json')['expires_at_epoch']>time.time()
        state['alerts']=conditions(state,test)
        before=set(old.get('alerts',[]));after=set(state['alerts']);events=[]
        for name in sorted(before|after):
            if (name in before)!=(name in after):events.append({'at_utc':state['at_utc'],'alert':name,'state':'FIRING' if name in after else 'RESOLVED','controlled_test':name=='CONTROLLED_ALERT_TEST'})
        with (STORE/'alerts.jsonl').open('a') as f:
            for e in events:f.write(json.dumps(e)+'\n');print(json.dumps(e))
        save(STORE/'state.json',state)
        history=(STORE/'history.jsonl').read_text().splitlines()[-2879:] if (STORE/'history.jsonl').exists() else []
        history.append(json.dumps(state,separators=(',',':')))
        temp=STORE/'history.jsonl.new';temp.write_text('\n'.join(history)+'\n');temp.chmod(0o600);os.replace(temp,STORE/'history.jsonl')
        return state

DASHBOARD='''<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>VirtualBank Operations</title><style>body{font:16px system-ui;background:#101827;color:#e6edf8;margin:28px}h1{font-size:24px}section{background:#1b293f;padding:18px;border-radius:12px;margin:16px 0}table{border-collapse:collapse;width:100%}td,th{text-align:left;padding:8px;border-bottom:1px solid #38506c}.bad{color:#ffb6b6}.ok{color:#96e4bb}svg{width:100%;height:170px}small{color:#b3c0d2}</style><h1>VirtualBank Operations</h1><small>SSH tunnel only · app / DB / backup · refresh 15s</small><p id="time"></p><section><h2>상태</h2><table id="status"></table></section><section><h2>최근 수집 추이</h2><small>앱 RSS 합계 (MiB) · 관측값만 표시</small><svg id="plot" viewBox="0 0 900 170"></svg></section><section><h2>경보</h2><pre id="alerts"></pre></section><section><h2>정기 백업</h2><pre id="backup"></pre></section><script>const text=x=>String(x??'미관측');async function refresh(){try{let s=await(await fetch('/api/state')).json(),h=await(await fetch('/api/history')).json();document.querySelector('#time').textContent=s.at_utc;const rows=[['항목','관측값'],...Object.entries(s.apps).map(([n,v])=>[n,v.ready&&v.metrics_ok?'READY':'CHECK']),['DB synchronous',s.database.sync],['복제 지연 bytes',s.database.lag_bytes],['DB connections',s.database.connections],['Ops CPU %',s.ops.cpu_pct?.toFixed(1)],['Ops RAM 사용 %',(s.ops.memory_used_fraction*100).toFixed(1)],['백업 경과 seconds',s.backup_age_seconds?.toFixed(0)]];let table=document.querySelector('#status');table.replaceChildren(...rows.map(r=>{let tr=document.createElement('tr');r.forEach(v=>{let td=document.createElement('td');td.textContent=text(v);tr.append(td)});return tr}));document.querySelector('#alerts').textContent=s.alerts.length?s.alerts.join('\\n'):'현재 활성 경보 없음';document.querySelector('#backup').textContent=JSON.stringify(s.latest_backup,null,2);let values=h.slice(-120).map(v=>Object.values(v.apps).reduce((n,a)=>n+(a.metrics?.vb_process_rss_bytes??0),0)/1048576),max=Math.max(...values,1);let poly=document.createElementNS('http://www.w3.org/2000/svg','polyline');poly.setAttribute('points',values.map((v,i)=>`${i*900/Math.max(values.length-1,1)},${160-v/max*140}`).join(' '));poly.setAttribute('fill','none');poly.setAttribute('stroke','#89caff');poly.setAttribute('stroke-width','2');document.querySelector('#plot').replaceChildren(poly)}catch(e){document.querySelector('#time').textContent='수집 상태 확인 필요'}}refresh();setInterval(refresh,15000)</script></html>'''

def serve():
    class Handler(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path=='/':data=DASHBOARD.encode();typ='text/html; charset=utf-8'
            elif self.path=='/api/state':data=(STORE/'state.json').read_bytes();typ='application/json'
            elif self.path=='/api/history':data=json.dumps([json.loads(x) for x in (STORE/'history.jsonl').read_text().splitlines()[-120:]]).encode();typ='application/json'
            else:self.send_error(404);return
            self.send_response(200);self.send_header('Content-Type',typ);self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.end_headers();self.wfile.write(data)
        def log_message(self,*args):pass
    http.server.ThreadingHTTPServer(('127.0.0.1',9090),Handler).serve_forever()

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('action',choices=['backup','collect','serve']);a=p.parse_args()
    try:
        if a.action=='backup':backup()
        elif a.action=='collect':print(json.dumps(collect()))
        else:serve()
    except Exception as e:print(json.dumps({'status':'FAILED','action':a.action,'error_class':type(e).__name__}));raise SystemExit(1)
