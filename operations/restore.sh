#!/bin/sh
# Only restore to a newly created database. Never overwrite an existing one.
set -eu
: "${RESTORE_DATABASE:?set a new database name}"
case "$RESTORE_DATABASE" in
  scout_restore_?*) ;;
  *) echo 'Use a fresh scout_restore_ name' >&2; exit 1 ;;
esac
case "$RESTORE_DATABASE" in *[!a-z0-9_]*) exit 1;; esac
pg_restore --list "$1" >/dev/null
createdb "$RESTORE_DATABASE"
pg_restore --single-transaction --exit-on-error --no-owner --no-acl -d "$RESTORE_DATABASE" "$1"
