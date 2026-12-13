"""Apply reviewed T06 backup/monitoring, isolated restore and safe evidence phases."""
import argparse
import datetime as dt
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import time

HOME=Path('/opt/virtualbank/t06/ops-v1')
STORE=Path('/srv/virtualbank/data/t06-ops')

def module(path,name):
    s=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def dump(v):return json.dumps(v)

def roles(spec,g):
    marker=g.HOME/'ops-roles-intent'
    for role in ['vb_backup','vb_monitor']:
        pw=spec[role+'_password']
        if not re.fullmatch('[0-9a-f]{64}',pw):raise ValueError('SECRET_FORMAT')
        existing=g.sql("SELECT count(*) FROM pg_roles WHERE rolname='"+role+"';")
        if existing!='0' and not marker.exists():raise ValueError('EXISTING_OPS_ROLE_REQUIRES_REVIEW')
    g.write(marker,'T06 owned ops role intent\n')
    for role in ['vb_backup','vb_monitor']:
        if g.sql("SELECT count(*) FROM pg_roles WHERE rolname='"+role+"';")=='0':
            g.sql('CREATE ROLE '+role+" LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS CONNECTION LIMIT 4 PASSWORD '"+spec[role+'_password']+"';")
        else:g.sql('ALTER ROLE '+role+" PASSWORD '"+spec[role+'_password']+"';")
        g.sql('ALTER ROLE '+role+" SET default_transaction_read_only = on; GRANT CONNECT ON DATABASE virtualbank TO "+role+';')
    g.sql('GRANT USAGE ON SCHEMA virtualbank TO vb_backup; GRANT SELECT ON ALL TABLES IN SCHEMA virtualbank TO vb_backup; GRANT SELECT ON ALL SEQUENCES IN SCHEMA virtualbank TO vb_backup; ALTER DEFAULT PRIVILEGES FOR ROLE vb_owner IN SCHEMA virtualbank GRANT SELECT ON TABLES TO vb_backup; ALTER DEFAULT PRIVILEGES FOR ROLE vb_owner IN SCHEMA virtualbank GRANT SELECT ON SEQUENCES TO vb_backup; GRANT pg_monitor TO vb_monitor;')
    q="SELECT count(*) FROM pg_hba_file_rules WHERE type='hostssl' AND 'virtualbank'=ANY(database) AND 'vb_backup'=ANY(user_name) AND 'vb_monitor'=ANY(user_name) AND address='"+spec['nodes']['ops1']['ip']+"' AND netmask='255.255.255.255' AND auth_method='scram-sha-256' AND error IS NULL;"
    if g.sql(q)!='1':raise ValueError('OPS_HBA_NOT_EXACT')
    return {'backup_role':'schema SELECT only','monitor_role':'pg_monitor','default_read_only':True,'hba_ops1_only':True}

def install(spec,incoming,g):
    if not (HOME/'installation-intent').exists():
        # Refuse another owner of local dashboard port; no listener is stopped.
        sockets=g.call(['ss','-H','-ltn','sport','=',':9090']).stdout.decode().strip()
        if sockets:raise ValueError('DASHBOARD_PORT_ALREADY_USED')
    g.prepare_disk(spec['data_disk'])
    HOME.mkdir(parents=True,exist_ok=True);HOME.chmod(0o700)
    g.write(HOME/'installation-intent','T06 owned ops installation\n')
    STORE.mkdir(mode=0o700,exist_ok=True);STORE.chmod(0o700)
    if g.call(['python3','-c','import cryptography'],check=False).returncode:
        g.call(['apt-get','update'],timeout=240)
        candidate=re.search(r'^\s*Candidate:\s*(\S+)',g.call(['apt-cache','policy','python3-cryptography']).stdout.decode(),re.M)
        if not candidate or candidate[1]=='(none)':raise ValueError('CRYPTOGRAPHY_PACKAGE_MISSING')
        g.call(['env','DEBIAN_FRONTEND=noninteractive','apt-get','-o','DPkg::Lock::Timeout=120','install','-y','--no-install-recommends','python3-cryptography='+candidate[1]],timeout=300)
    if g.call(['docker','image','inspect',spec['postgres_image']],check=False).returncode:
        if g.hashlib.sha256((incoming/spec['image_archive']).read_bytes()).hexdigest()!=spec['image_archive_sha256']:raise ValueError('IMAGE_ARCHIVE_HASH')
        g.call(['docker','load','-i',incoming/spec['image_archive']],timeout=240)
    image=json.loads(g.call(['docker','image','inspect',spec['postgres_image']]).stdout)[0]
    if image['Id']!=spec['postgres_image'] or image['Os']!='linux' or image['Architecture']!='amd64':raise ValueError('POSTGRES_IDENTITY')
    sec=HOME/'secrets';sec.mkdir(mode=0o755,exist_ok=True)
    g.write(sec/'ca.crt',(incoming/'ca.crt').read_bytes(),0o644)
    pgpass=''.join('db1.virtualbank.lab:5432:virtualbank:'+role+':'+spec[role+'_password']+'\n' for role in ['vb_backup','vb_monitor'])
    g.write(sec/'db.pgpass',pgpass);os.chown(sec/'db.pgpass',999,999)
    g.write(sec/'operations-token',spec['operations_token'])
    g.write(HOME/'backup-public.pem',(incoming/'backup-public.pem').read_bytes(),0o644)
    g.write(HOME/'Stage9Ops.py',(incoming/'Stage9Ops.py').read_bytes())
    g.write(HOME/'config.json',dump({'nodes':spec['nodes'],'postgres_image':spec['postgres_image']}))
    # Persistent timers; no system-wide firewall changes or additional published ports.
    common='After=docker.service network-online.target\nRequires=docker.service\nRequiresMountsFor=/srv/virtualbank/data\n'
    harden='User=root\nUMask=0077\nNoNewPrivileges=true\nPrivateTmp=true\nProtectSystem=strict\nProtectHome=true\nReadWritePaths=/srv/virtualbank/data/t06-ops\n'
    for name,action,timeout in [('backup','backup',300),('collect','collect',90)]:
        text='[Unit]\nDescription=VirtualBank T06 '+name+'\n'+common+'[Service]\nType=oneshot\n'+harden+'TimeoutStartSec='+str(timeout)+'\nExecStart=/usr/bin/python3 '+str(HOME/'Stage9Ops.py')+' '+action+'\n'
        g.write('/etc/systemd/system/vb-t06-'+name+'.service',text,0o644)
    for name,interval in [('backup','15min'),('collect','30s')]:
        text='[Unit]\nDescription=VirtualBank T06 '+name+' schedule\n[Timer]\nOnActiveSec='+interval+'\nOnUnitActiveSec='+interval+'\nAccuracySec=1s\n[Install]\nWantedBy=timers.target\n'
        g.write('/etc/systemd/system/vb-t06-'+name+'.timer',text,0o644)
    g.write('/etc/systemd/system/vb-t06-dashboard.service','[Unit]\nDescription=VirtualBank T06 loopback dashboard\n'+common+'[Service]\n'+harden+'ExecStart=/usr/bin/python3 '+str(HOME/'Stage9Ops.py')+' serve\nRestart=on-failure\n[Install]\nWantedBy=multi-user.target\n',0o644)
    g.call(['systemd-analyze','verify','/etc/systemd/system/vb-t06-backup.service','/etc/systemd/system/vb-t06-backup.timer','/etc/systemd/system/vb-t06-collect.service','/etc/systemd/system/vb-t06-collect.timer','/etc/systemd/system/vb-t06-dashboard.service'])
    g.call(['systemctl','daemon-reload'])
    packages=g.call(['dpkg-query','-W','-f=${Package} ${Version}\n','python3-cryptography','docker.io','docker-compose-v2']).stdout.decode()
    return {'owned_data_volume_mounted':True,'postgres_image_verified':True,'packages':packages.splitlines(),'dashboard_bind':'127.0.0.1:9090','timers_installed_not_enabled':True}

def start(g):
    g.call(['systemctl','start','vb-t06-backup.service'],timeout=330)
    g.call(['systemctl','start','vb-t06-collect.service'],timeout=120)
    g.call(['systemctl','enable','--now','vb-t06-backup.timer','vb-t06-collect.timer','vb-t06-dashboard.service'])
    # Verify the same public state is available via HTTP; no secret files are served.
    import urllib.request
    end=time.monotonic()+15
    while True:
        try:
            with urllib.request.urlopen('http://127.0.0.1:9090/api/state',timeout=3) as response:state=json.load(response)
            break
        except Exception:
            if time.monotonic()>end:raise
            time.sleep(1)
    if not state['database']['sync'] or not all(x['ready'] and x['metrics_ok'] for x in state['apps'].values()):raise ValueError('INITIAL_OBSERVABILITY_NOT_HEALTHY')
    return {'first_backup':json.loads((STORE/'latest-backup.json').read_text()),'initial_state':state,
        'active_timers':{n:g.call(['systemctl','is-active','--quiet','vb-t06-'+n+'.timer'],check=False).returncode==0 for n in ['backup','collect']},
        'dashboard_http':True}

def alert_test(g):
    runtime=module(HOME/'Stage9Ops.py','ops_runtime')
    runtime.save(STORE/'alert-test.json',{'expires_at_epoch':time.time()+120,'purpose':'controlled rule-path test; no service fault'})
    try:
        first=runtime.collect()
        if 'CONTROLLED_ALERT_TEST' not in first['alerts']:raise ValueError('ALERT_NOT_FIRED')
    finally:
        # Delete only this explicitly created, owned test sentinel.
        (STORE/'alert-test.json').unlink(missing_ok=True)
    second=runtime.collect()
    if 'CONTROLLED_ALERT_TEST' in second['alerts']:raise ValueError('ALERT_NOT_RESOLVED')
    events=[json.loads(x) for x in (STORE/'alerts.jsonl').read_text().splitlines() if 'CONTROLLED_ALERT_TEST' in x]
    if len(events)<2 or [x['state'] for x in events[-2:]]!=['FIRING','RESOLVED']:raise ValueError('ALERT_EVENT_EVIDENCE_MISSING')
    g.write(STORE/'alert-test-proof.json',dump({'status':'PASS','events':events[-2:],'actual_service_failure':False,'sink':'local event log + dashboard; no external message sent'}))
    return json.loads((STORE/'alert-test-proof.json').read_text())

def timer_test(g):
    before=json.loads((STORE/'latest-backup.json').read_text())['backup_id']
    unit='vb-t06-backup-proof-'+str(time.time_ns())
    g.call(['systemd-run','--unit='+unit,'--on-active=5s','/usr/bin/systemctl','start','vb-t06-backup.service'])
    deadline=time.monotonic()+90
    while time.monotonic()<deadline:
        receipt=json.loads((STORE/'latest-backup.json').read_text())
        if receipt['backup_id']!=before:
            result={'status':'PASS','timer_unit':unit+'.timer','scheduled_delay_seconds':5,
              'previous_backup_id':before,'scheduled_backup_id':receipt['backup_id'],
              'production_interval_seconds':900,'full_15minute_interval_observed':False}
            g.write(STORE/'timer-test-proof.json',dump(result));return result
        time.sleep(2)
    raise RuntimeError('SCHEDULED_BACKUP_PROOF_TIMEOUT')

def restore_prepare(spec,g,backup_id=None):
    if backup_id and not re.fullmatch('[0-9TZ]+',backup_id):raise ValueError('BACKUP_ID_FORMAT')
    source=STORE/'backups'/('vb-'+backup_id+'.json') if backup_id else STORE/'latest-backup.json'
    receipt=json.loads(source.read_text());stamp=receipt['backup_id']
    if not re.fullmatch('[0-9TZ]+',stamp):raise ValueError('BACKUP_ID_FORMAT')
    name='vb-t06-restore-'+stamp.lower();data=STORE/'sample-restores'/stamp
    if data.exists():raise ValueError('RESTORE_PATH_EXISTS_PRESERVE')
    data.mkdir(parents=True,mode=0o700);os.chown(data,999,999)
    password=STORE/'restore-password'
    if not password.exists():g.write(password,secrets.token_hex(32));os.chown(password,999,999)
    args=['docker','run','-d','--name',name,'--network','none','--memory','512m','--cpus','0.5','--pids-limit','128',
       '--user','999:999','--read-only','--cap-drop','ALL','--security-opt','no-new-privileges:true',
       '--tmpfs','/tmp:rw,noexec,nosuid,size=32m','--tmpfs','/var/run/postgresql:rw,nosuid,size=16m,uid=999,gid=999',
       '-v',str(data)+':/var/lib/postgresql','-v',str(password)+':/run/vb/restore-password:ro',
       '-e','POSTGRES_USER=vb_restore','-e','POSTGRES_DB=virtualbank_restore','-e','POSTGRES_PASSWORD_FILE=/run/vb/restore-password',
       '-e','POSTGRES_INITDB_ARGS=--auth-local=trust --auth-host=reject --encoding=UTF8 --no-locale',
       '-e','PGDATA=/var/lib/postgresql/18/docker',spec['postgres_image']]
    g.call(args,timeout=60)
    end=time.monotonic()+90
    while time.monotonic()<end:
        if not g.call(['docker','exec','-u','999:999',name,'pg_isready','-U','vb_restore','-d','virtualbank_restore'],check=False).returncode:
            proof={'name':name,'backup_id':stamp,'network':'none','published_ports':False,'created_at_utc':dt.datetime.now(dt.timezone.utc).isoformat()}
            g.write(STORE/'restore-target.json',dump(proof));return proof
        time.sleep(2)
    raise RuntimeError('RESTORE_DATABASE_INIT_TIMEOUT')

INVARIANTS="""BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL search_path=virtualbank,pg_catalog;
SELECT json_build_object('users',(SELECT count(*) FROM users),'accounts',(SELECT count(*) FROM accounts),
 'transfers',(SELECT count(*) FROM transfers),'ledger_entries',(SELECT count(*) FROM ledger_entries),
 'total_balance',(SELECT coalesce(sum(balance::numeric),0)::text FROM accounts),
 'total_opening',(SELECT coalesce(sum(opening_balance::numeric),0)::text FROM accounts),
 'negative_accounts',(SELECT count(*) FROM accounts WHERE balance<0),
 'unbalanced_transfers',(SELECT count(*) FROM transfers t LEFT JOIN (SELECT transfer_id,count(*) n,sum(delta::numeric) s FROM ledger_entries GROUP BY transfer_id) l ON l.transfer_id=t.id WHERE l.n IS DISTINCT FROM 2 OR l.s IS DISTINCT FROM 0),
 'bad_ledger_direction',(SELECT count(*) FROM ledger_entries l JOIN transfers t ON t.id=l.transfer_id WHERE NOT ((l.account_id=t.from_account_id AND l.delta=-t.amount) OR (l.account_id=t.to_account_id AND l.delta=t.amount))),
 'balance_mismatch',(SELECT count(*) FROM accounts a LEFT JOIN (SELECT account_id,sum(delta::numeric) s FROM ledger_entries GROUP BY account_id) l ON l.account_id=a.id WHERE a.balance::numeric<>a.opening_balance::numeric+coalesce(l.s,0)),
 'missing_request',(SELECT count(*) FROM transfers t LEFT JOIN transfer_requests r ON r.transfer_id=t.id AND r.actor_id=t.actor_id AND r.outcome='SUCCEEDED' WHERE r.transfer_id IS NULL),
 'bad_request',(SELECT count(*) FROM transfer_requests r LEFT JOIN transfers t ON t.id=r.transfer_id WHERE r.outcome IS NULL OR r.response_json IS NULL OR (r.outcome='SUCCEEDED' AND (t.id IS NULL OR t.actor_id<>r.actor_id)) OR (r.outcome='REJECTED' AND (r.transfer_id IS NOT NULL OR r.error_code IS NULL))));
COMMIT;"""

def restore_verify(g):
    target=json.loads((STORE/'restore-target.json').read_text());name=target['name']
    if not re.fullmatch('vb-t06-restore-[0-9tz]+',name):raise ValueError('RESTORE_NAME')
    raw=g.call(['docker','exec','-u','999:999','-i',name,'psql','-X','-qAt','-v','ON_ERROR_STOP=1','-U','vb_restore','-d','virtualbank_restore'],input=INVARIANTS.encode()).stdout
    values=json.loads(raw);receipt=json.loads((STORE/'backups'/('vb-'+target['backup_id']+'.json')).read_text());snapshot=receipt['snapshot']
    counts=all(str(values[k])==str(snapshot[k]) for k in ['users','accounts','transfers','ledger_entries','total_balance','total_opening'])
    errors=all(values[k]==0 for k in ['negative_accounts','unbalanced_transfers','bad_ledger_direction','balance_mismatch','missing_request','bad_request'])
    if not counts or not errors or values['total_balance']!=values['total_opening']:raise ValueError('RESTORED_DATA_VALIDATION_FAILED')
    g.call(['docker','stop',name],timeout=60)
    proof={'status':'PASS','snapshot_counts_match':counts,'invariants':values,'target':target,
      'production_overwritten':False,'standby_interrupted':False,'sample_container_stopped_data_preserved':True,
      'formal_service_RPO_RTO':'NOT_MEASURED_STAGE13'}
    g.write(STORE/'sample-restore-proof.json',dump(proof));return proof

def evidence(g):
    return {'backup':json.loads((STORE/'latest-backup.json').read_text()),
       'sample_restore':json.loads((STORE/'sample-restore-proof.json').read_text()),
       'alert_test':json.loads((STORE/'alert-test-proof.json').read_text()),
       'timer_test':json.loads((STORE/'timer-test-proof.json').read_text()),
       'monitoring':json.loads((STORE/'state.json').read_text()),
       'services':{n:g.call(['systemctl','is-active','--quiet','vb-t06-'+n],check=False).returncode==0 for n in ['backup.timer','collect.timer','dashboard.service']}}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--incoming',type=Path,required=True)
    parser.add_argument('--phase',choices=['roles','install','start','timer-test','alert-test','restore-prepare','restore-verify','evidence','live-verify'],required=True)
    parser.add_argument('--backup-id');a=parser.parse_args();node='unknown'
    try:
        incoming=a.incoming.resolve(strict=True)
        if incoming!=Path('/var/tmp/vb-t06-ops-v1'):raise ValueError('INCOMING_PATH')
        spec=json.loads((incoming/'spec.json').read_text());node=spec['node']
        if node not in ['db1','ops1'] or Path('/etc/virtualbank-node').read_text().strip()!=node or os.geteuid()!=0:raise ValueError('NODE_IDENTITY')
        g=module(incoming/'replication-guest.py','replication_tools')
        g.HOME=HOME;HOME.mkdir(parents=True,exist_ok=True);HOME.chmod(0o700)
        g.LOG=HOME/'execution-private.log';g.LOG.touch(mode=0o600,exist_ok=True)
        if a.phase in ['roles','live-verify']:
            if node!='db1':raise ValueError('PRIMARY_ONLY')
            if a.phase=='roles':value=roles(spec,g)
            else:
                values=json.loads(g.sql(INVARIANTS))
                good=all(values[k]==0 for k in ['negative_accounts','unbalanced_transfers','bad_ledger_direction','balance_mismatch','missing_request','bad_request']) and values['total_balance']==values['total_opening']
                if not good:raise ValueError('LIVE_INVARIANTS_FAILED')
                value={'status':'PASS','invariants':values,'synchronous_replication':g.verify_primary()}
        else:
            if node!='ops1':raise ValueError('OPS_ONLY')
            if a.phase=='install':value=install(spec,incoming,g)
            elif a.phase=='start':value=start(g)
            elif a.phase=='alert-test':value=alert_test(g)
            elif a.phase=='timer-test':value=timer_test(g)
            elif a.phase=='restore-prepare':value=restore_prepare(spec,g,a.backup_id)
            elif a.phase=='restore-verify':value=restore_verify(g)
            else:value=evidence(g)
        print(dump({'status':'PASS','phase':a.phase,'node':node,'result':value}));return 0
    except Exception as e:
        print(dump({'status':'FAIL','phase':a.phase,'node':node,'error_class':type(e).__name__,
           'reason':str(e) if re.fullmatch('[A-Z_]+',str(e)) else 'INSPECT_PROTECTED_GUEST_LOG'}));return 1

if __name__=='__main__':sys.exit(main())
