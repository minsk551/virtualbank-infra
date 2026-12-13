"""T06 read-only inspection. Never formats, deploys, changes SQL or exports secrets."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import sys

NODES = ('db1', 'db2', 'ops1', 'app1', 'app2', 'edge1')
DEPLOYMENT = 'vb-t05-a832d26f5cb0'

# stdin is the script, never a password. Only fixed SELECT/SHOW SQL is issued.
GUEST = r'''
import json,os,subprocess,sys
from pathlib import Path
node=sys.argv[1]; deployment=sys.argv[2]
def call(args):
 r=subprocess.run(args,capture_output=True,text=True,timeout=35)
 if r.returncode:raise RuntimeError('READ_COMMAND_FAILED')
 return r.stdout.strip()
def exists(path):return Path(path).exists()
assert Path('/etc/virtualbank-node').read_text().strip()==node
role=Path('/etc/virtualbank-role').read_text().strip()
assert role==({'db1':'db','db2':'db','ops1':'ops','app1':'app','app2':'app','edge1':'edge'}[node])
blocks=json.loads(call(['lsblk','-J','-b','-o','NAME,PATH,TYPE,SIZE,FSTYPE,MOUNTPOINTS,SERIAL']))['blockdevices']
def disk(b):
 return {'size_bytes':b['size'],'type':b['type'],'fstype':b.get('fstype'),
  'mountpoints':b.get('mountpoints') or [],'serial_sha256':__import__('hashlib').sha256((b.get('serial') or '').encode()).hexdigest(),
  'children':[disk(c) for c in b.get('children',[])]}
v=os.statvfs('/'); report={'node':node,'identity_verified':True,'root_free_bytes':v.f_bavail*v.f_frsize,
 'disks':[disk(b) for b in blocks],'data_mounted':os.path.ismount('/srv/virtualbank/data'),
 'data_path_exists':exists('/srv/virtualbank/data'),'docker_installed':exists('/usr/bin/docker'),
 'python3':True,'openssl_installed':exists('/usr/bin/openssl')}
if exists('/srv/virtualbank/data'):
 p=Path('/srv/virtualbank/data');report['data_directory_empty']=not any(p.iterdir())
 v=os.statvfs(p);report['data_free_bytes']=v.f_bavail*v.f_frsize
report['firewall_active']=subprocess.run(['systemctl','is-active','--quiet','virtualbank-firewall.service']).returncode==0
if report['docker_installed']:
 ids=call(['docker','ps','-q']).splitlines();report['running_container_count']=len(ids)
 # Do not inspect environment, mounts containing credentials, or command-line secrets.
 report['containers']=[{'image_id':call(['docker','inspect','--format','{{.Image}}',i]),
  'running':call(['docker','inspect','--format','{{.State.Running}}',i])=='true'} for i in ids]
 if node=='db1':
  compose='/opt/virtualbank/t05/'+deployment+'/db1/compose.yaml'
  cid=call(['docker','compose','-f',compose,'ps','-q','db'])
  assert cid and '\n' not in cid
  sql="""BEGIN READ ONLY; SET LOCAL statement_timeout='15000ms';
  SELECT json_build_object('version_num',current_setting('server_version_num')::int,
   'standby',pg_is_in_recovery(),'synchronous_commit',current_setting('synchronous_commit'),
   'synchronous_standby_names',current_setting('synchronous_standby_names'),
   'wal_level',current_setting('wal_level'),'fsync',current_setting('fsync'),
   'full_page_writes',current_setting('full_page_writes'),
   'database_bytes',pg_database_size(current_database()),
   'replication_peers',(SELECT coalesce(json_agg(json_build_object('application_name',application_name,'state',state,'sync_state',sync_state)),'[]'::json) FROM pg_stat_replication),
   'users',(SELECT count(*) FROM virtualbank.users),
   'accounts',(SELECT count(*) FROM virtualbank.accounts),
   'transfers',(SELECT count(*) FROM virtualbank.transfers),
   'ledger_entries',(SELECT count(*) FROM virtualbank.ledger_entries),
   'negative_accounts',(SELECT count(*) FROM virtualbank.accounts WHERE balance<0),
   'total_equals_opening',(SELECT sum(balance::numeric)=sum(opening_balance::numeric) FROM virtualbank.accounts));
  COMMIT;"""
  raw=call(['docker','exec','-u','999:999',cid,'psql','-X','-qAt','-v','ON_ERROR_STOP=1','-U','vb_owner','-d','virtualbank','-c',sql])
  report['primary']=json.loads(raw)
  # File content is NOT returned, only file existence and size.
  base=Path('/opt/virtualbank/t05')/deployment/'db1'
  report['db_config_files_present']=all((base/'config'/n).is_file() for n in ['postgresql.conf','pg_hba.conf'])
print(json.dumps(report))
'''

def classify_disks(disks):
    """Observation only: a blank-looking disk is NEVER authorization to format."""
    def mounts(d):
        return d.get('mountpoints', []) + [m for c in d.get('children', []) for m in mounts(c)]
    candidates = [d for d in disks if d.get('type') == 'disk'
                  and d.get('size_bytes') == 20 * 1024**3
                  and not any(m in ('/', '/boot', '/boot/efi') for m in mounts(d))]
    if len(candidates) != 1:
        return 'MANUAL_REVIEW_DISK_COUNT'
    d = candidates[0]
    if d.get('fstype') or d.get('children') or any(mounts(d)):
        return 'EXISTING_DATA_PRESERVE'
    return 'BLANK_APPEARANCE_REQUIRES_VOLUME_UUID_AND_SIGNATURE_CHECK'

def inspect_node(node, spec, options):
    cmd = ['ssh', *options, 'vbadmin@' + spec['nodes'][node]['ip'],
           'sudo -n python3 - ' + node + ' ' + DEPLOYMENT]
    try:
        r = subprocess.run(cmd, input=GUEST.encode(), capture_output=True, timeout=90)
        if r.returncode:
            # Raw errors and remote stdout are never included in the shareable report.
            err = r.stderr.decode(errors='replace')
            reason = ('TRANSPORT_PERMISSION_DENIED' if 'Permission denied' in err else
                      'HOST_KEY_VERIFICATION' if 'Host key verification failed' in err else
                      'CONNECT_TIMEOUT' if 'timed out' in err else 'SSH_OR_GUEST_READ_FAILED')
            return {'node': node, 'status': 'BLOCKED', 'reason': reason, 'exit_code': r.returncode}
        item = json.loads(r.stdout.decode('utf-8-sig'))
        if item.get('node') != node or item.get('identity_verified') is not True:
            raise ValueError('identity')
        item.update(status='PASS', disk_observation=classify_disks(item['disks']))
        return item
    except Exception as e:
        return {'node': node, 'status': 'BLOCKED', 'reason': type(e).__name__}

def quota():
    """Query own account only, sign in memory, emit numeric counters only."""
    import base64, hmac, urllib.parse, urllib.request
    required = ('CLOUDSTACK_API_URL', 'CLOUDSTACK_API_KEY', 'CLOUDSTACK_SECRET_KEY')
    if not all(os.environ.get(k) for k in required):
        return {'status': 'NOT_QUERIED', 'reason': 'EXISTING_AUTH_ENV_NOT_IN_THIS_PROCESS'}
    try:
        url, key, secret = [os.environ[k] for k in required]
        if not url.startswith('https://') or os.environ.get('TF_LOG') or os.environ.get('TF_LOG_PATH'):
            raise ValueError('HTTPS_AND_NO_DEBUG_REQUIRED')
        p = {'command':'listAccounts','details':'resource','listall':'false','response':'json',
             'apikey':key,'page':'1','pagesize':'2'}
        encoded = '&'.join(k+'='+urllib.parse.quote_plus(v) for k,v in sorted(p.items(),key=lambda i:i[0].lower()))
        signature=base64.b64encode(hmac.new(secret.encode(),encoded.lower().replace('+','%20').encode(),hashlib.sha1).digest()).decode()
        request=urllib.request.Request(url,data=(encoded+'&signature='+urllib.parse.quote_plus(signature)).encode(),method='POST')
        with urllib.request.urlopen(request,timeout=30) as response: a=json.load(response)['listaccountsresponse']
        if a.get('count')!=1 or len(a.get('account',[]))!=1 or a['account'][0].get('accounttype')!=0:
            raise ValueError('OWN_PERSONAL_ACCOUNT_REQUIRED')
        a=a['account'][0];out={}
        for name,prefix in [('vm','vm'),('vcpu','cpu'),('ram_mib','memory'),('volumes','volume'),('primary_gib','primarystorage')]:
            values={k:a.get(prefix+k) for k in ['limit','total','available']}
            if not all(re.fullmatch(r'\d+',str(v)) for v in values.values()):raise ValueError('NUMERIC_QUOTA_REQUIRED')
            values={k:int(v) for k,v in values.items()}
            if values['total']>values['limit'] or values['available']>values['limit']-values['total']:raise ValueError('QUOTA_CONFLICT')
            out[name]=values
        return {'status':'PASS','metrics':out,'source':'own listAccounts at inspection time'}
    except Exception as e:return {'status':'BLOCKED','reason':type(e).__name__}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--project-root',type=Path,default=Path('D:/College/Uni.3-2/[Infra]_Final_Task'))
    p.add_argument('--output-dir',type=Path,default=Path(__file__).resolve().parent/'results')
    args=p.parse_args();args.output_dir.mkdir(parents=True,exist_ok=True)
    report={'stage':'T06','status':'BLOCKED','read_only':True,'cloud_changes':False,
            'guest_changes':False,'secret_values_included':False,'checked_at_utc':dt.datetime.now(dt.timezone.utc).isoformat()}
    try:
        root=args.project_root.resolve(strict=True)
        old=root/'local-private/T05/services-a832d26f5cb0'
        spec=json.loads((old/'deployment.json').read_text('utf-8-sig'))
        proof=json.loads((old/'T05-Stage8-Completion-Review.json').read_text('utf-8-sig'))
        if spec['deployment_id']!=DEPLOYMENT or proof['status']!='STAGE8_COMPLETE':raise ValueError('T05_PROOF_REQUIRED')
        for n in NODES:
            if not ipaddress.ip_address(spec['nodes'][n]['ip']).is_private:raise ValueError('PRIVATE_IP_REQUIRED')
        key=Path(os.environ['USERPROFILE'])/'.ssh/finsh_bastion'
        known=root/'local-private/T05/full-known-hosts'
        if not key.is_file() or not known.is_file():raise ValueError('EXISTING_SSH_IDENTITY_REQUIRED')
        options=['-o','BatchMode=yes','-o','IdentitiesOnly=yes','-o','StrictHostKeyChecking=yes',
                 '-o','ConnectTimeout=10','-o','ConnectionAttempts=1','-o','ServerAliveInterval=5',
                 '-o','ServerAliveCountMax=3','-o','UserKnownHostsFile='+str(known),'-i',str(key)]
        with ThreadPoolExecutor(max_workers=3) as ex:
            report['nodes']=list(ex.map(lambda n:inspect_node(n,spec,options),NODES))
        report['quota']=quota()
        report['status']='INSPECTION_COMPLETE' if all(n['status']=='PASS' for n in report['nodes']) else 'BLOCKED'
        report['ready_for_changes']=False
        report['next_gate']='Review exact volume ownership/signatures, backup capacity, rollback and configuration diff before any mutation.'
    except Exception as e:report['reason']=type(e).__name__
    target=args.output_dir/'Stage9-Preflight-Review.json'
    target.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps({'status':report['status'],'return_only_this_file':str(target),'guest_changes':False,'cloud_changes':False},ensure_ascii=False))
    return 0 if report['status']=='INSPECTION_COMPLETE' else 2

if __name__=='__main__':sys.exit(main())
