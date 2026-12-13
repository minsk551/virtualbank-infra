"""Validate actual pilot observations before using standalone bootstrap for full mode."""
import datetime as dt
import hashlib
import ipaddress
import json
from pathlib import Path

def validate(path, cidrs=None, now=None):
    path = Path(path)
    raw = path.read_bytes()
    report = json.loads(raw.decode('utf-8-sig'))
    if report.get('stage') != 'T05' or report.get('status') != 'PILOT_RUNTIME_PASS':
        raise ValueError('Require the successful T05 pilot runtime report')
    for field in ('public_key_login', 'remote_ssh_verified', 'firewall', 'ssh_service',
                  'firewall_service', 'root_size'):
        if report.get(field) is not True:
            raise ValueError('Missing actual pilot observation: ' + field)
    for field in ('full_deployment_complete', 'raw_secrets_included', 'new_vm_or_reboot',
                  'password_auth_enabled', 'nologin_present'):
        if report.get(field) is not False:
            raise ValueError('Unexpected pilot result: ' + field)
    if (report.get('cloud_init_status') != 'done' or report.get('cloud_init_exit_code') != 0
            or report.get('bootstrap_marker') != 'BOOTSTRAP_FINISHED'
            or report.get('system_state') != 'running'
            or report.get('root_disk_bytes') != 20 * 1024**3):
        raise ValueError('Pilot boot/root disk observations incomplete')
    checked = dt.datetime.fromisoformat(report['checked_at_utc'])
    if checked.tzinfo is None:
        raise ValueError('Evidence time requires timezone')
    age = ((now or dt.datetime.now(dt.timezone.utc)) - checked).total_seconds()
    if not -60 <= age <= 86400:
        raise ValueError('Use pilot runtime observations from the last 24 hours')
    peer = ipaddress.ip_network(report['observed_peer_cidr'], strict=True)
    server = ipaddress.ip_address(report['server_address'])
    if peer.version != 4 or peer.prefixlen != 32 or server.version != 4:
        raise ValueError('Require an observed IPv4 peer host and server')
    if cidrs is not None and sorted(cidrs) != [str(peer)]:
        raise ValueError('Full admin sources must match the guest-observed pilot source')
    return {'status': 'PILOT_RUNTIME_PASS', 'evidence_file': str(path.resolve()),
            'sha256': hashlib.sha256(raw).hexdigest(), 'checked_at_utc': report['checked_at_utc'],
            'observed_peer_cidr': str(peer), 'server_address': str(server),
            'requested_root_gib_verified': 20}
