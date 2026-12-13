#!/usr/bin/env bash
# Existing filesystem only. Never guesses, formats, partitions or overwrites data.
set -euo pipefail
test "$(id -u)" = 0
device="${1:?explicit attached block device required}"
expected_uuid="${2:?expected filesystem UUID required}"
test -b "$device"
test "$(blkid -s UUID -o value "$device")" = "$expected_uuid"
test "$(blkid -s TYPE -o value "$device")" = ext4
mkdir -p /srv/virtualbank/data
if mountpoint -q /srv/virtualbank/data; then
  test "$(findmnt -no UUID /srv/virtualbank/data)" = "$expected_uuid"
else
  test -z "$(ls -A /srv/virtualbank/data)"
  mount -o nodev,nosuid "UUID=$expected_uuid" /srv/virtualbank/data
fi
# Persist only after validating the exact mount. fstab changes require a reviewed backup.
printf '%s\n' 'Mounted verified existing ext4 filesystem. Review fstab persistence before T05.'
