#!/bin/sh
# PGHOST, PGPORT, PGUSER, PGPASSWORD and PGDATABASE are supplied by the environment.
set -eu
umask 077
: "${PGDATABASE:?database required}" "${BACKUP_DIR:?backup directory required}"
mkdir -p "$BACKUP_DIR"
archive="$BACKUP_DIR/scoutboard-$(date -u +%Y%m%dT%H%M%SZ).dump"
part=$(mktemp "$BACKUP_DIR/.partial.XXXXXX")
trap 'rm -f "$part"' EXIT
pg_dump -Fc --no-owner --no-acl -f "$part" "$PGDATABASE"
pg_restore --list "$part" >/dev/null
test ! -e "$archive"
mv "$part" "$archive"
printf '%s\n' "$archive"
