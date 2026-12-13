import copy
import hashlib
import datetime as dt
import importlib.util
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
from solid.pilot_evidence import validate

def good():
    return {'stage': 'T05', 'status': 'PILOT_RUNTIME_PASS',
            'checked_at_utc': '2026-12-12T06:27:10+00:00',
            'public_key_login': True, 'remote_ssh_verified': True, 'firewall': True,
            'ssh_service': True, 'firewall_service': True, 'root_size': True,
            'full_deployment_complete': False, 'raw_secrets_included': False,
            'new_vm_or_reboot': False, 'password_auth_enabled': False,
            'nologin_present': False, 'cloud_init_status': 'done', 'cloud_init_exit_code': 0,
            'bootstrap_marker': 'BOOTSTRAP_FINISHED', 'system_state': 'running',
            'root_disk_bytes': 21474836480, 'observed_peer_cidr': '192.0.2.10/32',
            'server_address': '192.0.2.79'}

class EvidenceTests(unittest.TestCase):
    def test_packaged_standalone_fixture_hash_chain(self):
        # Public fixtures are sanitized data, not fresh runtime evidence.
        terraform = ROOT / 'terraform'
        folder = terraform / 'tests/fixtures/full-evidence'
        receipt = json.loads((folder / 'bootstrap-receipt.json').read_text('utf-8'))
        evidence = receipt['pilot_runtime_evidence']
        self.assertEqual(receipt['scope'], 'SYNTHETIC_OFFLINE_ONLY')
        self.assertEqual(hashlib.sha256((terraform / evidence['evidence_file']).read_bytes()).hexdigest(), evidence['sha256'])
        self.assertEqual(hashlib.sha256((folder / 'merged-userdata.txt').read_bytes()).hexdigest(), receipt['userdata_sha256'])

    def check(self, value, cidrs=None, now=None):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'report.json'
            path.write_text(json.dumps(value), encoding='utf-8-sig')
            return validate(path, cidrs, now or dt.datetime(2026, 12, 12, 7, tzinfo=dt.timezone.utc))

    def test_actual_pass_has_hash_without_claiming_new_vms_verified(self):
        result = self.check(good(), ['192.0.2.10/32'])
        self.assertEqual(len(result['sha256']), 64)
        self.assertEqual(result['requested_root_gib_verified'], 20)
        self.assertNotIn('full_deployment_complete', result)

    def test_each_missing_observation_blocks_full(self):
        for field in ('public_key_login', 'remote_ssh_verified', 'firewall', 'ssh_service',
                      'firewall_service', 'root_size', 'raw_secrets_included',
                      'password_auth_enabled', 'nologin_present'):
            with self.subTest(field=field):
                value = good(); del value[field]
                with self.assertRaises(ValueError): self.check(value)

    def test_fail_boot_partial_root_or_enabled_password_blocks(self):
        for field, value in [('status', 'FAILED'), ('cloud_init_exit_code', 1),
                             ('cloud_init_status', 'error'), ('root_disk_bytes', 10737418240),
                             ('password_auth_enabled', True), ('bootstrap_marker', 'MISSING')]:
            with self.subTest(field=field):
                data = good(); data[field] = value
                with self.assertRaises(ValueError): self.check(data)

    def test_windows_vpn_address_cannot_replace_guest_observation(self):
        with self.assertRaises(ValueError): self.check(good(), ['198.51.100.7/32'])

    def test_stale_future_and_timezone_missing_evidence_blocks(self):
        for stamp in ('2026-12-10T07:00:00+00:00', '2026-12-13T07:00:00+00:00', '2026-12-12T06:00:00'):
            value = good(); value['checked_at_utc'] = stamp
            with self.subTest(stamp=stamp), self.assertRaises(ValueError): self.check(value)

    def test_wide_peer_blocks(self):
        value = good(); value['observed_peer_cidr'] = '192.0.2.0/24'
        with self.assertRaises(ValueError): self.check(value)

if __name__ == '__main__': unittest.main()
