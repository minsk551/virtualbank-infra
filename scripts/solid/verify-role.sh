#!/usr/bin/env bash
set -euo pipefail
cd "${1:?role bundle directory}"
docker compose config --quiet
role="$(cat /etc/virtualbank-role)"
case "$role" in
  edge) docker compose exec -T edge haproxy -c -f /usr/local/etc/haproxy/haproxy.cfg ;;
  app)
    host="${2:?certificate DNS name required}"
    curl --fail --silent --show-error --cacert secrets/ca.crt "https://$host:8443/health/ready"
    curl --fail --silent --show-error --cacert secrets/ca.crt "https://$host:8443/health/write-ready" ;;
  db) docker compose exec -T --user 999 db psql -U vb_owner -d postgres -Atc 'select pg_is_in_recovery();' ;;
  ops) curl --fail --silent --show-error --cacert secrets/ca.crt "https://${2:?cache DNS name}:6380/health/live" ;;
  *) exit 1 ;;
esac
