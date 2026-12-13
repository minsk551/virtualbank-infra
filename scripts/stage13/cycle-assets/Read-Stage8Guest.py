"""Read-only guest observations, returned over the authenticated SSH session."""
import json
import os
from pathlib import Path
import subprocess
import sys

def command(args):
    result = subprocess.run(args, text=True, capture_output=True, timeout=15)
    return result.returncode, result.stdout.strip()

def collect(node, role):
    def text(path):
        try: return Path(path).read_text().strip()
        except FileNotFoundError: return ''
    cloud_exit, cloud_text = command(['cloud-init', 'status', '--format', 'json'])
    try: cloud = json.loads(cloud_text).get('status', 'unknown')
    except ValueError: cloud = 'unknown'
    _, effective = command(['/usr/sbin/sshd', '-T'])
    settings = dict(line.split(None, 1) for line in effective.splitlines() if len(line.split(None, 1)) == 2)
    ssh_security = all(settings.get(k) == v for k, v in {'passwordauthentication': 'no',
        'kbdinteractiveauthentication': 'no', 'permitrootlogin': 'no', 'pubkeyauthentication': 'yes'}.items())
    _, state = command(['systemctl', 'is-system-running'])
    _, block_json = command(['lsblk', '-J', '-b', '-o', 'NAME,PATH,TYPE,SIZE,FSTYPE,MOUNTPOINTS,SERIAL'])
    try: blocks = json.loads(block_json).get('blockdevices', [])
    except ValueError: blocks = []
    def walk(items):
        for item in items:
            yield item
            yield from walk(item.get('children', []))
    root_disk = next((disk for disk in blocks if any('/' in (item.get('mountpoints') or []) for item in walk([disk]))), None)
    peer = os.environ.get('SSH_CONNECTION', '').split()
    checks = {'node_matches': text('/etc/virtualbank-node') == node,
              'role_matches': text('/etc/virtualbank-role') == role,
              'bootstrap_finished': text('/etc/virtualbank/bootstrap-status') == 'BOOTSTRAP_FINISHED',
              'cloud_init_done': cloud_exit == 0 and cloud == 'done',
              'firewall_service': command(['systemctl', 'is-active', '--quiet', 'virtualbank-firewall.service'])[0] == 0,
              'ssh_service': command(['systemctl', 'is-active', '--quiet', 'ssh.service'])[0] == 0,
              'firewall_loaded': command(['nft', 'list', 'table', 'inet', 'virtualbank'])[0] == 0,
              'key_only_ssh': ssh_security,
              'root_20_gib': root_disk is not None and root_disk['size'] == 21474836480,
              'nologin_absent': not Path('/run/nologin').exists(),
              'peer_matches': bool(peer) and peer[0] == '192.0.2.2'}
    report = {'node': node, 'role': role, 'status': 'VM_RUNTIME_PASS' if all(checks.values()) else 'VM_RUNTIME_PENDING_OR_FAILED',
              'checks': checks, 'cloud_init_status': cloud, 'cloud_init_exit_code': cloud_exit,
              'system_state': state, 'observed_peer_cidr': peer[0] + '/32' if peer else None,
              'full_deployment_complete': False, 'cloud_or_guest_changes': False, 'raw_secrets_included': False,
              'block_devices_private': blocks}
    return report

if __name__ == '__main__':
    try:
        report = collect(sys.argv[1], sys.argv[2]); print(json.dumps(report))
        sys.exit(0 if report['status'] == 'VM_RUNTIME_PASS' else 3)
    except Exception as error:
        print(json.dumps({'status': 'GUEST_READ_FAILED', 'error_class': type(error).__name__, 'raw_secrets_included': False}))
        sys.exit(4)
