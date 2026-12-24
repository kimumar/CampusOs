#!/bin/sh
# Run on database host/container; output only min free bytes for data, WAL, and tablespaces.
# Failure leaves old report to expire; never renews stale capacity.
set -eu
umask 022
: "${PGDATA:?}" "${POSTGRES_DB:?}" "${CW_DB_CAPACITY_HOST:?}" "${CW_DB_CAPACITY_FILE:?}"
case "$CW_DB_CAPACITY_HOST:$POSTGRES_DB" in *[!a-zA-Z0-9_.:-]*) exit 1;; esac
[ -d "$PGDATA" ] && [ -d "$PGDATA/pg_wal" ] && [ -d "$PGDATA/pg_tblspc" ]
min=''
count=0
for dir in "$PGDATA" "$PGDATA/pg_wal" "$PGDATA"/pg_tblspc/*; do
  if [ "$dir" = "$PGDATA/pg_tblspc/*" ] && [ ! -e "$dir" ]; then continue; fi
  [ -d "$dir" ] || exit 1
  count=$((count+1)); [ "$count" -le 66 ] || exit 1
  blocks=$(LC_ALL=C df -Pk "$dir" | awk 'NR==2 {print $4} END {if(NR!=2)exit 1}')
  case "$blocks" in ''|*[!0-9]*) exit 1;; esac
  [ "${#blocks}" -le 15 ] || exit 1
  if [ -z "$min" ] || [ "$blocks" -lt "$min" ]; then min=$blocks; fi
done
[ -n "$min" ] || exit 1
stamp=$(date +%s)
tmp=$(mktemp "${CW_DB_CAPACITY_FILE}.XXXXXX")
trap 'rm -f "$tmp"' EXIT HUP INT TERM
printf 'CW_DB_CAPACITY_V1\n%s\n%s\n%s\n%s\n' "$CW_DB_CAPACITY_HOST" "$POSTGRES_DB" "$stamp" "$((min*1024))" > "$tmp"
chmod 0644 "$tmp"
mv -f "$tmp" "$CW_DB_CAPACITY_FILE"
