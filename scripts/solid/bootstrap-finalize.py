#!/usr/bin/env python3
"""Finish host bootstrap. Never report completion until firewall and SSH checks pass."""
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

class BootstrapFailure(RuntimeError):
    def __init__(self, phase):
        super().__init__(phase)
        self.phase = phase

def finalize(root=Path('/'), runner=subprocess.run, find_command=shutil.which):
    root = Path(root)
    folder = root / 'etc/virtualbank'
    marker = folder / 'bootstrap-status'
    folder.mkdir(parents=True, exist_ok=True)
    marker.unlink(missing_ok=True)
    phase = 'packages'
    def run(args, capture=False):
        return runner(args, check=True, text=True, capture_output=capture)
    try:
        if not find_command('nft'):
            run(['apt-get', 'update'])
            run(['apt-get', 'install', '-y', '--no-install-recommends', 'nftables'])
        phase = 'directories'
        (root / 'opt/virtualbank').mkdir(parents=True, exist_ok=True)
        runtime = root / 'run/sshd'
        if runtime.is_symlink():
            raise BootstrapFailure('unsafe_runtime_directory')
        runtime.mkdir(parents=True, exist_ok=True)
        runtime.chmod(0o755)
        if os.name == 'posix':
            os.chown(runtime, 0, 0)
        phase = 'firewall'
        run(['systemctl', 'daemon-reload'])
        run(['systemctl', 'enable', 'virtualbank-firewall.service'])
        run(['systemctl', 'restart', 'virtualbank-firewall.service'])
        run(['systemctl', 'is-active', '--quiet', 'virtualbank-firewall.service'])
        phase = 'sshd_configuration'
        run(['/usr/sbin/sshd', '-t'])
        phase = 'ssh_start_and_reload'
        # Socket activation can leave ssh.service inactive until a connection arrives.
        run(['systemctl', 'start', 'ssh.service'])
        run(['systemctl', 'reload', 'ssh.service'])
        run(['systemctl', 'is-active', '--quiet', 'ssh.service'])
        phase = 'ssh_effective_security'
        effective = run(['/usr/sbin/sshd', '-T'], capture=True).stdout
        settings = dict(line.split(None, 1) for line in effective.splitlines() if len(line.split(None, 1)) == 2)
        for key, value in {'passwordauthentication': 'no', 'kbdinteractiveauthentication': 'no',
                           'permitrootlogin': 'no', 'pubkeyauthentication': 'yes'}.items():
            if settings.get(key) != value:
                raise BootstrapFailure('ssh_effective_security')
        phase = 'ssh_listener'
        listener = run(['ss', '-H', '-lnt', 'sport = :22'], capture=True).stdout
        if not listener.strip():
            raise BootstrapFailure('ssh_listener')
        phase = 'completion_marker'
        fd, name = tempfile.mkstemp(prefix='bootstrap-status-', dir=folder)
        temporary = Path(name)
        try:
            with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as handle:
                handle.write('BOOTSTRAP_FINISHED\n')
            temporary.chmod(0o600)
            os.replace(temporary, marker)
        finally:
            temporary.unlink(missing_ok=True)
        return {'status': 'BOOTSTRAP_FINISHED', 'remote_ssh_verified': False}
    except BootstrapFailure:
        raise
    except Exception as error:
        raise BootstrapFailure(phase) from error

def main():
    if getattr(os, 'geteuid', lambda: -1)() != 0:
        print('BOOTSTRAP_FAILED phase=root_required', file=sys.stderr)
        return 1
    os.environ['DEBIAN_FRONTEND'] = 'noninteractive'
    try:
        finalize()
        print('BOOTSTRAP_FINISHED: local firewall/SSH checks passed; remote access still requires verification.')
        return 0
    except BootstrapFailure as error:
        print('BOOTSTRAP_FAILED phase=' + error.phase, file=sys.stderr)
        return 1

if __name__ == '__main__':
    sys.exit(main())
