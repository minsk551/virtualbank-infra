"""Actual local PostgreSQL 18 restore + least-privilege validation in an isolated temporary cluster."""
import datetime as dt
import importlib.util
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import time
HERE=Path(__file__).resolve().parent
def module(file,name):
    s=importlib.util.spec_from_file_location(name,HERE/file);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
    c=module('cycle.py','sql_cycle');g=module('guest13.py','sql_guest');rb=module('prepare-rebuild.py','sql_rb')
    root=Path('D:/College/Uni.3-2/[Infra]_Final_Task');runtime=rb.module(root/'scripts/solid/Deploy-Stage8Services.py','sql_secure')
    folder=HERE/'local-private'/('sql-fixture-'+dt.datetime.now(dt.timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'));runtime.secure_folder(folder)
    binary=Path('C:/Program Files/PostgreSQL/18/bin');data=folder/'data';password=secrets.token_hex(24);pw=folder/'init-password';pw.write_text(password,'ascii')
    with socket.socket() as s:s.bind(('127.0.0.1',0));port=s.getsockname()[1]
    report={'status':'BLOCKED','local_fixture_only':True,'cloud_changes':False,'production_changed':False,'network_binding':'127.0.0.1','cluster_started':False,'cluster_stopped':False};server=None;log=None
    env={**os.environ,'PGPASSWORD':password,'PGHOST':'127.0.0.1','PGPORT':str(port),'PGUSER':'vb_owner','PGCONNECT_TIMEOUT':'3'}
    # Ignore ambient PostgreSQL service redirection; every command also sets its exact target explicitly.
    for k in ('PGSERVICE','PGSERVICEFILE','PGPASSFILE','PGOPTIONS'):env.pop(k,None)
    def run(program,args,input=None,ok=(0,),user='vb_owner',db='virtualbank',pwvalue=password):
        r=subprocess.run([str(binary/(program+'.exe')),*args],input=input,capture_output=True,env={**env,'PGPASSWORD':pwvalue,'PGUSER':user},timeout=180)
        if r.returncode not in ok:
            (folder/(program+'-'+str(time.time_ns())+'.private.log')).write_bytes(r.stdout+r.stderr);raise ValueError('LOCAL_'+program.upper()+'_FAILED')
        return r
    def sql(query,user='vb_owner',pwvalue=password,ok=(0,)):
        return run('psql',['-X','-qAt','-v','ON_ERROR_STOP=1','-h','127.0.0.1','-p',str(port),'-U',user,'-d','virtualbank'],query.encode(),ok=ok,user=user,pwvalue=pwvalue)
    try:
        run('initdb',['-D',str(data),'--username=vb_owner','--pwfile='+str(pw),'--auth=scram-sha-256','--encoding=UTF8','--no-locale'])
        log=(folder/'postgres.private.log').open('wb')
        server=subprocess.Popen([str(binary/'postgres.exe'),'-D',str(data),'-h','127.0.0.1','-p',str(port),'-c','timezone=UTC'],stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0);report['cluster_started']=True
        end=time.monotonic()+45
        while True:
            result=subprocess.run([str(binary/'pg_isready.exe'),'-h','127.0.0.1','-p',str(port),'-U','vb_owner'],capture_output=True,timeout=5)
            if result.returncode==0:break
            if time.monotonic()>end:raise ValueError('LOCAL_CLUSTER_START_TIMEOUT')
            time.sleep(.5)
        run('createdb',['-h','127.0.0.1','-p',str(port),'-U','vb_owner','virtualbank'])
        source=HERE/'local-private/t10-20261212t160506522570z';key=Path('C:/workspace/virtualbank-stage9-20261212/local-private/T06-ops/keys/backup-decryption-private.pem')
        plain,meta,plainsha=module('backup-envelope.py','sql_envelope').open_envelope(source/'recovery.vbk',key)
        receipt=rb.load(source/'backup-receipt.json')
        if plainsha!=receipt['plaintext_sha256']:raise ValueError('LOCAL_AUTHENTICATED_BACKUP_HASH')
        run('pg_restore',['--exit-on-error','--no-owner','--no-acl','-h','127.0.0.1','-p',str(port),'-U','vb_owner','-d','virtualbank'],plain);del plain
        runtime_password=(root/'local-private/T05/services-a832d26f5cb0/runtime-password').read_text().strip()
        sql(c.grant_sql(runtime_password))
        checked=json.loads(sql((HERE/'invariants.sql').read_text('utf-8')).stdout)
        ref=json.loads(sql(g.query()).stdout);ref['invariants']=checked
        checker=object.__new__(c.Cycle);checker.validate_restored(ref,receipt,rb.load(source/'live-reference.json'))
        privileges=json.loads(sql("SELECT json_build_object('helper_owner',pg_get_userbyid(p.proowner),'helper_definer',p.prosecdef,'public_execute',EXISTS(SELECT 1 FROM aclexplode(p.proacl) a WHERE a.grantee=0 AND a.privilege_type='EXECUTE'),'runtime_execute',has_function_privilege('vb_runtime',p.oid,'EXECUTE'),'runtime_superuser',(SELECT rolsuper FROM pg_roles WHERE rolname='vb_runtime'),'runtime_bypassrls',(SELECT rolbypassrls FROM pg_roles WHERE rolname='vb_runtime'),'runtime_broad_stats',pg_has_role('vb_runtime','pg_read_all_stats','MEMBER')) FROM pg_proc p WHERE p.oid='virtualbank.synchronous_replica_ready()'::regprocedure;").stdout)
        if privileges!={'helper_owner':'vb_owner','helper_definer':True,'public_execute':False,'runtime_execute':True,'runtime_superuser':False,'runtime_bypassrls':False,'runtime_broad_stats':False}:raise ValueError('LOCAL_RUNTIME_PRIVILEGES')
        count=int(sql('SELECT count(*) FROM virtualbank.accounts;',user='vb_runtime',pwvalue=runtime_password).stdout)
        if count!=40:raise ValueError('LOCAL_RUNTIME_ALLOWED_READ')
        denied=sql('BEGIN; UPDATE virtualbank.users SET login_id=login_id; ROLLBACK;',user='vb_runtime',pwvalue=runtime_password,ok=(0,3))
        if denied.returncode!=3 or b'permission denied' not in denied.stderr.lower():raise ValueError('LOCAL_RUNTIME_USER_UPDATE_NOT_DENIED')
        report.update(status='LOCAL_POSTGRES18_RESTORE_AND_PRIVILEGES_PASS',snapshot_counts_match=True,table_fingerprints_match=True,financial_invariants=checked,privileges=privileges,runtime_read_allowed=True,runtime_user_update_denied=True,plaintext_dump_file_created=False,scope='Restoration/grants on real local PostgreSQL 18 only. Does not validate cloud VM recreation, synchronous replica or new networking.')
    except subprocess.TimeoutExpired:
        report.update(reason='LOCAL_POSTGRES_COMMAND_TIMEOUT',validation_complete=False)
        raise
    finally:
        if server:
            stopped=subprocess.run([str(binary/'pg_ctl.exe'),'-D',str(data),'stop','-m','fast','-w','-t','30'],capture_output=True,timeout=40)
            if stopped.returncode==0:server.wait(timeout=10);report['cluster_stopped']=True
            else:report['cluster_stopped']=server.poll() is not None
        if log:log.close()
        target=HERE/'results/Cycle-SQL-Validation.json';rb.save(target,report);print(json.dumps(report))
if __name__=='__main__':main()
