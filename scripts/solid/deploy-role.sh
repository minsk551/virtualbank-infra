#!/usr/bin/env bash
# Invoke only after reviewed T05 approval. This script never creates cloud resources.
set -euo pipefail
test "${VB_EXECUTION_STAGE:-}" = T05
test "$(id -u)" = 0
cd "${1:?reviewed role bundle absolute directory required}"
test -f bundle.json
test -f compose.yaml
test "$(cat /etc/virtualbank-node)" = "$(python3 -c 'import json; print(json.load(open("bundle.json"))["node"])')"
test "$(cat /etc/virtualbank-role)" = "$(python3 -c 'import json; print(json.load(open("bundle.json"))["role"])')"
expected_ip="$(python3 -c 'import json; print(json.load(open("bundle.json"))["expected_ip"])')"
ip -4 -o addr show | awk '{print $4}' | cut -d/ -f1 | grep -Fxq "$expected_ip"
test -d secrets
test -f secrets/ca.crt
test -f secrets/tls.crt
test -f secrets/tls.key
case "$(cat /etc/virtualbank-role)" in
  edge|ops) test -f secrets/tls.pem ;;
esac
if test "$(cat /etc/virtualbank-role)" = db; then
  mountpoint -q /srv/virtualbank/data
  test "$(stat -c %u /srv/virtualbank/data)" = 999
  install -d -o 999 -g 999 -m 700 owner-results
fi
# Mount permissions for non-root image users. Never print or source secret files.
case "$(cat /etc/virtualbank-role)" in
  app) runtime_gid=1000 ;;
  db) runtime_gid=999 ;;
  *) runtime_gid=0 ;;
esac
chown -R "root:$runtime_gid" config secrets
find config secrets -type d -exec chmod 750 {} +
find config secrets -type f -exec chmod 640 {} +
# Host networking avoids Docker DNAT bypass of the INPUT allowlist. No ports: publishing is used.
docker compose config --quiet
test "${VB_FIREWALL_RECOVERY_READY:-}" = yes
test -x /usr/local/sbin/vb-apply-firewall
test -f /etc/virtualbank/firewall.nft
if systemctl is-active --quiet vb-firewall-rollback.timer; then
  printf '%s\n' 'Prior firewall validation is still pending; stop and inspect.' >&2
  exit 1
fi
install -m 600 /etc/virtualbank/firewall.nft /etc/virtualbank/firewall.previous.nft
# Recovery restores the previous default-deny configuration, never deletes protection.
systemd-run --unit=vb-firewall-rollback --on-active=120s \
  /usr/local/sbin/vb-apply-firewall /etc/virtualbank/firewall.previous.nft
/usr/local/sbin/vb-apply-firewall "$(pwd)/config/firewall.nft"
# No automatic image pulls: operator loads/pulls and verifies reviewed digests before invocation.
docker compose up -d --pull never --no-build
docker compose ps --format json
printf '%s\n' 'Process launch only. TLS/readiness/network denial/transaction checks are still required.'
printf '%s\n' 'After independent VPN checks succeed, stop vb-firewall-rollback.timer; otherwise it restores the previous default-deny firewall.'
