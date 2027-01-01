#!/bin/sh
set -eu
while :; do
  sh /ops/backup.sh
  sleep "${BACKUP_SECONDS:-86400}"
done
