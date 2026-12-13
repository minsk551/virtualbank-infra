import importlib.util
from pathlib import Path
import subprocess
import tempfile
import types
import unittest
from unittest.mock import patch

R = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location('runtime_finalizer', R/'scripts/solid/bootstrap-finalize.py')
runtime = importlib.util.module_from_spec(spec); spec.loader.exec_module(runtime)

class FakeLinux:
    def __init__(self, root, fail=None, weak=False, listener=True):
        self.root=root; self.fail=fail; self.weak=weak; self.listener=listener
        self.calls=[]; self.ssh_started=False; self.firewall_active=False
    def __call__(self, args, **kwargs):
        key=tuple(args);self.calls.append(key)
        if self.fail==key:
            raise subprocess.CalledProcessError(1,args)
        if key==('/usr/sbin/sshd','-t') and not (self.root/'run/sshd').is_dir():
            raise subprocess.CalledProcessError(255,args,stderr='Missing privilege separation directory: /run/sshd')
        if key==('systemctl','restart','virtualbank-firewall.service'):
            self.firewall_active=True
        if key==('systemctl','start','ssh.service'):
            if not self.firewall_active:raise AssertionError('SSH must not start before firewall readiness')
            self.ssh_started=True
        if key==('systemctl','reload','ssh.service') and not self.ssh_started:
            raise subprocess.CalledProcessError(1,args,stderr='ssh.service is not active, cannot reload')
        if key==('/usr/sbin/sshd','-T'):
            return types.SimpleNamespace(stdout='passwordauthentication '+('yes' if self.weak else 'no')+'\nkbdinteractiveauthentication no\npermitrootlogin no\npubkeyauthentication yes\n')
        if key==('ss','-H','-lnt','sport = :22'):
            return types.SimpleNamespace(stdout='LISTEN 0 128 0.0.0.0:22 0.0.0.0:*\n' if self.listener else '')
        return types.SimpleNamespace(stdout='')

class BootstrapRuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.marker=self.root/'etc/virtualbank/bootstrap-status'
        # Unit tests simulate systemctl/sshd and ownership inside a private temp root.
        # The production finalizer still requires real root ownership on Linux.
        self.owner_calls=[]
        def record_owner(path, uid, gid):
            self.assertEqual(Path(path), self.root/'run/sshd')
            self.owner_calls.append((uid, gid))
        owner=patch.object(runtime.os, 'chown', side_effect=record_owner, create=True)
        owner.start();self.addCleanup(owner.stop)
    def run_finalizer(self, fake, nft=True):
        return runtime.finalize(self.root, fake, lambda _: '/usr/sbin/nft' if nft else None)
    def test_observed_missing_directory_failure_reproduced(self):
        with self.assertRaises(subprocess.CalledProcessError) as caught:
            FakeLinux(self.root)(['/usr/sbin/sshd','-t'])
        self.assertIn('/run/sshd',caught.exception.stderr)
    def test_missing_runtime_and_inactive_socket_service_recover(self):
        fake=FakeLinux(self.root);result=self.run_finalizer(fake)
        self.assertEqual(self.marker.read_bytes(),b'BOOTSTRAP_FINISHED\n')
        self.assertFalse(result['remote_ssh_verified']);self.assertTrue(fake.ssh_started)
        if runtime.os.name == 'posix':
            self.assertEqual(self.owner_calls, [(0, 0)])
    @unittest.skipUnless(runtime.os.name == 'posix', 'POSIX ownership failure contract')
    def test_ownership_failure_blocks_before_firewall_or_ssh(self):
        fake=FakeLinux(self.root)
        with patch.object(runtime.os, 'chown', side_effect=PermissionError('synthetic denial')):
            with self.assertRaises(runtime.BootstrapFailure) as caught:
                self.run_finalizer(fake)
        self.assertEqual(caught.exception.phase, 'directories')
        self.assertFalse(fake.ssh_started)
        self.assertFalse(fake.firewall_active)
        self.assertFalse(self.marker.exists())
    def test_old_reload_only_sequence_fails_for_inactive_service(self):
        with self.assertRaises(subprocess.CalledProcessError):
            FakeLinux(self.root)(['systemctl','reload','ssh.service'])
    def test_firewall_failure_never_starts_ssh_and_removes_stale_success(self):
        self.marker.parent.mkdir(parents=True);self.marker.write_text('BOOTSTRAP_FINISHED\n')
        fake=FakeLinux(self.root,fail=('systemctl','restart','virtualbank-firewall.service'))
        with self.assertRaises(runtime.BootstrapFailure):self.run_finalizer(fake)
        self.assertFalse(fake.ssh_started);self.assertFalse(self.marker.exists())
    def test_invalid_sshd_config_never_starts_ssh(self):
        fake=FakeLinux(self.root,fail=('/usr/sbin/sshd','-t'))
        with self.assertRaises(runtime.BootstrapFailure):self.run_finalizer(fake)
        self.assertFalse(fake.ssh_started);self.assertFalse(self.marker.exists())
    def test_ssh_start_failure_never_claims_completion(self):
        fake=FakeLinux(self.root,fail=('systemctl','start','ssh.service'))
        with self.assertRaises(runtime.BootstrapFailure):self.run_finalizer(fake)
        self.assertFalse(self.marker.exists())
    def test_password_auth_or_missing_listener_never_claims_completion(self):
        with self.assertRaises(runtime.BootstrapFailure):self.run_finalizer(FakeLinux(self.root,weak=True))
        self.assertFalse(self.marker.exists())
        with self.assertRaises(runtime.BootstrapFailure):self.run_finalizer(FakeLinux(self.root,listener=False))
        self.assertFalse(self.marker.exists())
    def test_missing_nft_uses_package_install_then_checks_services(self):
        fake=FakeLinux(self.root);self.run_finalizer(fake,nft=False)
        self.assertIn(('apt-get','install','-y','--no-install-recommends','nftables'),fake.calls)
        self.assertTrue(self.marker.exists())

if __name__=='__main__':unittest.main(verbosity=2)
