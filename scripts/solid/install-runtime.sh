#!/usr/bin/env bash
# T05 only: versions must come from the VM's apt-cache policy, not guessed in this package.
set -euo pipefail
test "${VB_EXECUTION_STAGE:-}" = T05
test "$(id -u)" = 0
docker_version="${1:?verified docker.io apt version required}"
compose_version="${2:?verified docker-compose-v2 apt version required}"
nft_version="${3:?verified nftables apt version required}"
apt-get update
DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
  "docker.io=$docker_version" "docker-compose-v2=$compose_version" "nftables=$nft_version"
docker version
docker compose version
nft --version
# Do not add the operator to docker group or expose a daemon TCP listener.
