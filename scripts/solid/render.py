"""Render protected deployment bundles locally. No SSH/Docker/API execution."""
import argparse,ipaddress,json,re,sys
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
import yaml
def render(inv,secrets,out):
    nodes=inv['nodes']; apps=[n for n,v in nodes.items() if v['role']=='app']
    assert {'edge1','db1','db2','ops1'}<=nodes.keys() and 1<=len(apps)<=3
    assert inv['require_sync'] is True or (inv.get('deployment_phase')=='T05' and inv['require_sync'] is False)
    assert re.fullmatch(r'https://[a-zA-Z0-9.-]+(?::[0-9]+)?',inv['origin'])
    assert re.fullmatch(r'[a-z][a-z0-9_]{0,30}',inv['db_name'])
    for key in ['app','postgres','haproxy']:
        assert re.fullmatch(r'(?:[a-zA-Z0-9./_:-]+@)?sha256:[0-9a-f]{64}',inv['images'][key]), 'Require verified immutable registry digest or local Docker image ID'
    for n,v in nodes.items():
        assert re.fullmatch(r'(edge1|app[1-3]|db[12]|ops1)',n)
        assert v['role']==('app' if n.startswith('app') else 'db' if n.startswith('db') else 'edge' if n=='edge1' else 'ops')
        ipaddress.IPv4Address(v['ip'])
        assert re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9.-]{0,250}',v['dns'])
    for key in ['admin_cidrs','client_cidrs']:
        assert inv[key] and all(ipaddress.ip_network(c).version==4 and ipaddress.ip_network(c).prefixlen>=24 for c in inv[key])
    u=urlsplit(secrets['database_url']);q=parse_qs(u.query)
    assert u.scheme=='postgresql' and u.hostname==nodes['db1']['dns'] and u.username=='vb_runtime' and u.password
    assert q.get('sslmode')==['verify-full'] and q.get('sslrootcert')==['/run/vb/ca.crt']
    assert secrets['signing_key_file']=='/run/vb/signing-key' and secrets['operations_token_file']=='/run/vb/operations-token'
    assert re.fullmatch(r'[a-zA-Z0-9_-]{1,32}',secrets['key_id'])
    out=Path(out);out.mkdir(parents=True,exist_ok=True)
    def save(p,t):
        p.parent.mkdir(parents=True,exist_ok=True);p.write_text(t,encoding='utf-8',newline='\n')
        p.chmod(0o600)
    hostmap={v['dns']:v['ip'] for v in nodes.values()}
    for n,v in nodes.items():
        p=out/n;cfg=p/'config';cfg.mkdir(parents=True,exist_ok=True)
        common={'restart':'unless-stopped','network_mode':'host','read_only':True,'cap_drop':['ALL'],
                'security_opt':['no-new-privileges:true'],'tmpfs':['/tmp:rw,noexec,nosuid,size=64m'],
                'extra_hosts':[f'{dns}={ip}' for dns,ip in hostmap.items()],
                'logging':{'driver':'json-file','options':{'max-size':'10m','max-file':'3'}}}
        role=v['role'];services={}
        def service(image,command,mounts):
            return {**common,'image':inv['images'][image],'command':command,'volumes':mounts}
        if role=='app':
            c={**secrets,'profile':'solid','origin':inv['origin'],'port':8443,'require_sync':inv['require_sync'],
               'tls':{'cert':'/run/vb/tls.crt','key':'/run/vb/tls.key'}}
            if inv.get('deployment_phase'):c['deployment_phase']=inv['deployment_phase']
            if inv.get('cache_enabled'):c['cache_url']=f"https://{nodes['ops1']['dns']}:6380"
            save(cfg/'app.json',json.dumps(c,indent=2))
            s=service('app',['node','dist/app/src/server.js'],['./config/app.json:/run/vb/app.json:ro','./secrets:/run/vb:ro'])
            # Individual config mount overlaps /run/vb parent: use a separate config location.
            s['volumes']=['./config:/etc/vb:ro','./secrets:/run/vb:ro']
            s['environment']={'VB_CONFIG':'/etc/vb/app.json','NODE_EXTRA_CA_CERTS':'/run/vb/ca.crt'}
            s['healthcheck']={'test':['CMD','node','-e',f"require('https').get('https://{v['dns']}:8443/health/ready',{{ca:require('fs').readFileSync('/run/vb/ca.crt')}},r=>{{r.resume();process.exit(r.statusCode===200?0:1)}}).on('error',()=>process.exit(1))"],'interval':'5s','timeout':'2s','retries':3}
            services['app']=s
        elif role=='edge':
            text='global\n  log stdout format raw local0\n  maxconn 1024\ndefaults\n  mode http\n  log global\n  timeout connect 1s\n  timeout client 10s\n  timeout server 6s\nfrontend https\n'
            text+=f"  bind {v['ip']}:443 ssl crt /run/vb/tls.pem ssl-min-ver TLSv1.2\n  default_backend apps\nbackend apps\n  balance roundrobin\n  option httpchk GET /health/ready\n  http-check expect status 200\n"
            for a in apps:
                x=nodes[a];text+=f"  server {a} {x['ip']}:8443 ssl verify required ca-file /run/vb/ca.crt verifyhost {x['dns']} sni str({x['dns']}) check check-sni {x['dns']} inter 1s fall 2 rise 2\n"
            text+='  http-response set-header X-VirtualBank-Node %[srv_name]\n'
            save(cfg/'haproxy.cfg',text)
            s=service('haproxy',['haproxy','-W','-db','-f','/usr/local/etc/haproxy/haproxy.cfg'],['./config/haproxy.cfg:/usr/local/etc/haproxy/haproxy.cfg:ro','./secrets:/run/vb:ro'])
            s['user']='0:0';s['cap_add']=['NET_BIND_SERVICE'];services['edge']=s
        elif role=='ops':
            services['cache']=service('app',['node','dist/app/src/cache-server.js'],[])
            services['cache']['environment']={'VB_CACHE_HOST':'127.0.0.1','VB_CACHE_PORT':'8081'}
            text=f"global\n  log stdout format raw local0\ndefaults\n  mode http\n  timeout connect 150ms\n  timeout client 2s\n  timeout server 150ms\nfrontend cache_tls\n  bind {v['ip']}:6380 ssl crt /run/vb/tls.pem ssl-min-ver TLSv1.2\n  default_backend cache\nbackend cache\n  server local 127.0.0.1:8081\n"
            save(cfg/'haproxy.cfg',text)
            services['cache_tls']=service('haproxy',['haproxy','-W','-db','-f','/usr/local/etc/haproxy/haproxy.cfg'],['./config/haproxy.cfg:/usr/local/etc/haproxy/haproxy.cfg:ro','./secrets:/run/vb:ro'])
            services['cache_tls']['user']='0:0'
        elif n=='db1':
            # Only primary starts here. T06 bootstraps a real standby from pg_basebackup, never initdb on db2.
            pg=f"listen_addresses = '{v['ip']},127.0.0.1'\nport = 5432\nssl = on\nssl_cert_file = '/run/vb/tls.crt'\nssl_key_file = '/run/vb/tls.key'\npassword_encryption = 'scram-sha-256'\nmax_connections = 100\nwal_level = replica\nmax_wal_senders = 5\nmax_replication_slots = 5\nmax_slot_wal_keep_size = '2GB'\nsynchronous_standby_names = '' # T05 bootstrap; T06 sets FIRST 1 (db2)\nsynchronous_commit = on\nhba_file = '/etc/vb/pg_hba.conf'\n"
            save(cfg/'postgresql.conf',pg)
            save(cfg/'pg_ident.conf','vb_owner postgres vb_owner\n')
            pg+="ident_file = '/etc/vb/pg_ident.conf'\n"
            save(cfg/'postgresql.conf',pg)
            hba='local all vb_owner peer map=vb_owner\nhostnossl all all 0.0.0.0/0 reject\n'
            for a in apps:hba+=f"hostssl {inv['db_name']} vb_runtime {nodes[a]['ip']}/32 scram-sha-256\n"
            hba+=f"hostssl {inv['db_name']} vb_owner {v['ip']}/32 scram-sha-256\n"
            hba+=f"hostssl replication vb_replication {nodes['db2']['ip']}/32 scram-sha-256\nhostssl {inv['db_name']} vb_backup,vb_monitor {nodes['ops1']['ip']}/32 scram-sha-256\nhostssl all all 0.0.0.0/0 reject\n"
            save(cfg/'pg_hba.conf',hba)
            s=service('postgres',['postgres','-c','config_file=/etc/vb/postgresql.conf'],['/srv/virtualbank/data:/var/lib/postgresql','./config:/etc/vb:ro','./secrets:/run/vb:ro'])
            s['user']='999:999';s['read_only']=True
            s['environment']={'POSTGRES_USER':'vb_owner','POSTGRES_DB':inv['db_name'],'POSTGRES_PASSWORD_FILE':'/run/vb/owner-password','PGDATA':'/var/lib/postgresql/18/docker','POSTGRES_INITDB_ARGS':'--auth=scram-sha-256 --encoding=UTF8 --no-locale'}
            s['tmpfs']+=['/var/run/postgresql:rw,nosuid,size=16m,uid=999,gid=999']
            services['db']=s
            tools=service('app',['node','dist/app/scripts/migrate.js'],['./secrets:/run/vb:ro','./owner-results:/workspace/local-private/solid-results'])
            tools['profiles']=['owner-tools'];tools['restart']='no';tools['user']='999:999'
            tools['environment']={'VB_ADMIN_CONFIG':'/run/vb/admin.json','VB_RUNTIME_PASSWORD_FILE':'/run/vb/runtime-password','VB_SEED_FIXTURE':'/workspace/local-private/solid-results/fixture.json','NODE_EXTRA_CA_CERTS':'/run/vb/ca.crt'}
            services['owner-tools']=tools
        else:
            save(p/'T06-STANDBY-NOT-INITIALIZED.txt','Stop: bootstrap db2 with pg_basebackup and recovery settings in T06. Do not create a second independent primary.\n')
        if services:save(p/'compose.yaml',yaml.safe_dump({'name':f'vb-{n}','services':services},sort_keys=False))
        ports=[(22,inv['admin_cidrs'])]
        if role=='edge':ports.append((443,inv['client_cidrs']))
        if role=='app':ports.append((8443,[nodes['edge1']['ip']+'/32',nodes['ops1']['ip']+'/32']))
        if role=='db':ports.append((5432,[nodes[x]['ip']+'/32' for x in apps+['db1','db2','ops1']]))
        if role=='ops':ports.append((6380,[nodes[x]['ip']+'/32' for x in apps]))
        fw='table inet virtualbank {\n chain input {\n  type filter hook input priority -10; policy drop;\n  ct state established,related accept\n  iifname "lo" accept\n  ct state invalid drop\n  ip protocol icmp accept\n  meta l4proto ipv6-icmp accept\n  udp sport 67 udp dport 68 accept\n'
        for port,cidrs in ports:fw+=f"  ip saddr {{ {', '.join(cidrs)} }} tcp dport {port} accept\n"
        fw+=' }\n}\n';save(cfg/'firewall.nft',fw)
        save(p/'bundle.json',json.dumps({'node':n,'role':role,'expected_ip':v['ip'],'image_digests':inv['images'],'status':'RENDERED_NOT_DEPLOYED'},indent=2))
    return {'status':'RENDERED_NOT_DEPLOYED','nodes':len(nodes),'db2':'T06_BLOCKED','secrets_created':False}
def main():
    a=argparse.ArgumentParser();a.add_argument('--inventory',required=True);a.add_argument('--app-secrets',required=True);a.add_argument('--output',required=True);args=a.parse_args()
    out=Path(args.output).resolve()
    assert 'local-private' in out.parts,'Rendered real configuration must remain under local-private'
    try:
        print(json.dumps(render(json.loads(Path(args.inventory).read_text()),json.loads(Path(args.app_secrets).read_text()),out)))
    except Exception:
        print('Render rejected: verify inventory, digest, role, TLS and private output contracts locally.',file=sys.stderr);return 1
    return 0
if __name__=='__main__':sys.exit(main())
