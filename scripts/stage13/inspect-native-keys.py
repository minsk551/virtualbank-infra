"""Compatibility adapter for broken Windows keyscan KEX. Collect public host keys without authentication.
Frozen inspect logic still validates API IDs/IPs/volumes and produces the same explicit review.
"""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
HERE=Path(__file__).resolve().parent
def module(file,name):
    s=importlib.util.spec_from_file_location(name,HERE/file);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
cycle=module('cycle.py','native_cycle');recovery=module('recover-cycle.py','native_recovery')
def capture_args(ssh,ip,candidate):
    return [ssh,'-F',os.devnull,'-N','-T','-o','BatchMode=yes','-o','ConnectTimeout=4','-o','ConnectionAttempts=1','-o','KexAlgorithms=curve25519-sha256','-o','HostKeyAlgorithms=ssh-ed25519','-o','HashKnownHosts=no','-o','StrictHostKeyChecking=accept-new','-o','UserKnownHostsFile='+str(candidate),'-o','GlobalKnownHostsFile='+os.devnull,'-o','PubkeyAuthentication=no','-o','PasswordAuthentication=no','-o','KbdInteractiveAuthentication=no','-o','GSSAPIAuthentication=no','-o','HostbasedAuthentication=no','-o','PreferredAuthentications=none','-o','IdentityAgent=none','-o','IdentityFile=none','-o','ClearAllForwardings=yes','-o','PermitLocalCommand=no','-o','LogLevel=ERROR','vbadmin@'+ip]
class NativeCapture:
    def __init__(self,run):
        self.run_dir=run;self.ssh=str(Path(os.environ['WINDIR'])/'System32/OpenSSH/ssh.exe')
        if not Path(self.ssh).is_file():raise ValueError('EXISTING_NATIVE_SSH_REQUIRED')
    def run(self,args,**kwargs):
        if args[0]!='ssh-keyscan':return subprocess.run(args,**kwargs)
        ip=str(__import__('ipaddress').IPv4Address(args[-1]));candidate=self.run_dir/('untrusted-'+ip.replace('.','-')+'.known-host')
        # A previously captured candidate remains untrusted; never rewrite a changed host key.
        try:r=subprocess.run(capture_args(self.ssh,ip,candidate),capture_output=True,timeout=12)
        except subprocess.TimeoutExpired:return subprocess.CompletedProcess(args,1,b'',b'NATIVE_SSH_CAPTURE_TIMEOUT')
        (self.run_dir/('native-key-'+ip.replace('.','-')+'.private.log')).write_bytes(r.stderr)
        if b'REMOTE HOST IDENTIFICATION HAS CHANGED' in r.stderr or b'Host key verification failed' in r.stderr:
            return subprocess.CompletedProcess(args,1,b'',b'CANDIDATE_HOST_KEY_CHANGED_REVIEW_REQUIRED')
        if r.returncode!=255 or b'Permission denied' not in r.stderr:
            return subprocess.CompletedProcess(args,1,b'',b'EXPECTED_NO_AUTH_HANDSHAKE_NOT_CONFIRMED')
        if not candidate.is_file():return subprocess.CompletedProcess(args,1,b'',b'NO_CANDIDATE_HOST_KEY')
        raw=candidate.read_bytes()
        try:line=recovery.keylines(raw,ip)
        except ValueError:return subprocess.CompletedProcess(args,1,b'',b'CANDIDATE_FORMAT_OR_IP_MISMATCH')
        # Authentication failure is expected: all credential methods were disabled.
        return subprocess.CompletedProcess(args,0,(line+'\n').encode('ascii'),b'PUBLIC_KEY_CAPTURE_ONLY_NO_AUTH')
def main():
    status={'status':'BLOCKED','server_changes':False,'authentication_methods_enabled':False,'frozen_code_modified':False}
    try:
        r=cycle.load(HERE/'results/Cycle-Approval-Review.json');run=Path(r['run']);ctx=cycle.load(run/'context.json');c=cycle.Cycle(Path(ctx['root']),run);c.check_sources()
        recovery.subprocess=NativeCapture(run)
        recovery.inspect(c)
        review=cycle.load(HERE/'results/Cycle-New-Hosts-Review.json')
        review.update(key_capture_method='Native Windows ssh.exe; curve25519-sha256; ssh-ed25519; authentication disabled; temporary untrusted candidate file only',trusted_channel_fingerprint_verification_required=True,global_ssh_configuration_modified=False,frozen_cycle_source_modified=False)
        cycle.save(HERE/'results/Cycle-New-Hosts-Review.json',review);status.update(status='NEW_HOST_KEYS_CAPTURED_PENDING_REVIEW',approval_hash=review['approval_hash'])
        return 0
    except Exception as e:
        status['reason']=str(e) if str(e).replace('_','').isalnum() else type(e).__name__;return 2
    finally:
        cycle.save(HERE/'results/Native-SSH-Capture-Review.json',status)
        print(json.dumps({'status':status['status'],'reason':status.get('reason'),'return_only':str(HERE/'results/Cycle-New-Hosts-Review.json' if status['status']=='NEW_HOST_KEYS_CAPTURED_PENDING_REVIEW' else HERE/'results/Native-SSH-Capture-Review.json')}))
if __name__=='__main__':sys.exit(main())
