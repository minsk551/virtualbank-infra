#!/bin/sh
# Root-only, atomic replacement of this project's table. Never flush other tables.
set -eu
test "$(id -u)" = 0
source_file="$1"
test -f "$source_file"
batch="$(mktemp /run/vb-firewall.XXXXXX)"
trap 'rm -f "$batch"' EXIT HUP INT TERM
if nft list table inet virtualbank >/dev/null 2>&1; then
    printf '%s\n' 'delete table inet virtualbank' > "$batch"
fi
cat "$source_file" >> "$batch"
nft -c -f "$batch"
nft -f "$batch"
if test "$source_file" != /etc/virtualbank/firewall.nft; then
    install -m 600 "$source_file" /etc/virtualbank/firewall.nft
fi
