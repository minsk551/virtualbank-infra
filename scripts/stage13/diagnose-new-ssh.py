"""Read-only diagnostics outside frozen cycle tools. No trust or server configuration changes."""
from concurrent.futures import ThreadPoolExecutor
import datetime as dt
import importlib.util
import json
from pathlib import Path
import socket
import subprocess
import shutil
import os
def safe_stderr(raw):
    value=raw.decode('utf-8','replace')[:6000]
    for key in ('CLOUDSTACK_API_KEY','CLOUDSTACK_SECRET_KEY'):
        secret=os.environ.get(key)
        if secret:value=value.replace(secret,'[REDACTED]')
    return value
HERE=Path(__file__).resolve().parent
def module(file,name):
    s=importlib.util.spec_from_file_location(name,HERE/file);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
rb=module('prepare-rebuild.py','diag_rb')
def probe(pair):
    node,value=pair;ip=value['ip_address'];out={'node':node,'ip':ip,'vm_id':value['id']}
    try:
        with socket.create_connection((ip,22),timeout=4) as sock:
            out['tcp22']='OPEN';out['local_source_ip']=sock.getsockname()[0];sock.settimeout(2)
            try:
                banner=sock.recv(256).decode('ascii','replace').splitlines()
                out['ssh_banner']=next((x for x in banner if x.startswith('SSH-')),'NO_SSH_BANNER')
            except Exception as e:out['ssh_banner_error']=type(e).__name__
    except OSError as e:out.update(tcp22='NOT_OPEN',error_type=type(e).__name__,socket_errno=e.errno,winerror=getattr(e,'winerror',None))
    try:
        r=subprocess.run(['ssh-keyscan','-T','4','-t','ed25519,rsa,ecdsa',ip],capture_output=True,timeout=20)
        out['scan_exit_code']=r.returncode
        out['scan_stderr']=safe_stderr(r.stderr)
        out['offered_key_algorithms']=sorted({line.split()[1] for line in r.stdout.decode('ascii','replace').splitlines() if len(line.split())==3 and line.split()[0]==ip})
        lower=r.stderr.decode('ascii','replace').lower()
        out['scan_indicators']={k:k in lower for k in ('connection refused','connection timed out','no route to host','no matching','invalid','permission denied','connection closed','connection reset')}
    except Exception as e:out['scan_error']=type(e).__name__
    return out
def main():
    review=rb.load(HERE/'results/Cycle-Approval-Review.json');run=Path(review['run']);ctx=rb.load(run/'context.json');state=rb.load(Path(ctx['root'])/'local-private/T04/state/full/terraform.tfstate')
    nodes={i['index_key']:i['attributes'] for r in state['resources'] if r['type']=='cloudstack_instance' for i in r['instances']}
    if len(nodes)!=6 or not ctx.get('new_apply_done'):raise ValueError('SIX_CREATED_NODES_REQUIRED')
    with ThreadPoolExecutor(max_workers=6) as pool:rows=list(pool.map(probe,nodes.items()))
    command="Get-NetRoute -AddressFamily IPv4 -ErrorAction SilentlyContinue | Where-Object { $_.DestinationPrefix -in @('192.0.2.1/16','0.0.0.0/0') } | Select-Object DestinationPrefix,NextHop,InterfaceAlias,RouteMetric | ConvertTo-Json -Compress"
    route=subprocess.run(['powershell','-NoProfile','-Command',command],capture_output=True,timeout=20)
    try:routes=json.loads(route.stdout.decode('utf-8-sig')) if route.returncode==0 else None
    except Exception:routes=None
    cloud={}
    try:
        for node,v in nodes.items():
            result=rb.api('listVirtualMachines',id=v['id'],listall='false').get('virtualmachine',[])
            if len(result)!=1 or result[0]['id']!=v['id']:raise ValueError('CURRENT_VM_ID_NOT_FOUND')
            vm=result[0];cloud[node]={'state':vm.get('state'),'created':vm.get('created'),'nic_ip_matches_state':any(nic.get('ipaddress')==v['ip_address'] for nic in vm.get('nic',[]))}
        api_status='PASS'
    except Exception as e:api_status=type(e).__name__
    version=subprocess.run(['ssh','-V'],capture_output=True,timeout=10)
    paths={'ssh':shutil.which('ssh'),'ssh-keyscan':shutil.which('ssh-keyscan'),'ssh_version':safe_stderr(version.stdout+version.stderr)}
    report={'status':'DIAGNOSTIC_COMPLETE','diagnostic_revision':2,'at_utc':dt.datetime.now(dt.timezone.utc).isoformat(),'execution_context':'USER_POWERSHELL','cloud_or_guest_mutation':False,'host_keys_trusted':False,'client_tools':paths,'nodes':rows,'relevant_routes':routes,'api_status':api_status,'cloud_nodes':cloud,'expected_guest_visible_ssh_source':'192.0.2.2/32 per bootstrap; local socket source may differ due to VPN/SNAT.','frozen_cycle_files_modified':False}
    target=HERE/'results/New-SSH-Diagnostic.json';rb.save(target,report)
    print(json.dumps({'status':report['status'],'nodes':[{'node':v['node'],'tcp22':v['tcp22'],'algorithms':v.get('offered_key_algorithms',[])} for v in rows],'return_only':str(target)}))
if __name__=='__main__':main()
