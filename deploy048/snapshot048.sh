#!/bin/sh
set -eu
umask 077
# Retain verified archives until owner-reviewed offsite preservation/disposition.
# A stale lock is intentionally a review condition, not automatic takeover.
once() (
    stamp=$(date -u +%Y%m%dT%H%M%SZ)
    lock=/backups/.snapshot-lock
    mkdir "$lock" || { echo 'Snapshot busy or interrupted; review lock' >&2; exit 1; }
    tmp=''; checksum=''
    cleanup() { [ -z "$tmp" ] || rm -f -- "$tmp"; [ -z "$checksum" ] || rm -f -- "$checksum"; rmdir "$lock"; }
    trap cleanup EXIT
    trap 'exit 1' HUP INT TERM
    count=0
    # Stop early, even if a large archive inventory exists; never prune evidence.
    for item in /backups/campuswalk-*.dump /backups/campuswalk-*.dump.sha256; do
        [ -e "$item" ] || [ -L "$item" ] || continue
        count=$((count+1))
        [ "$count" -lt 32 ] || { echo 'Snapshot retention review required; no archive deleted' >&2; exit 1; }
    done
    [ "$count" -le 30 ] || { echo 'Snapshot retention review required' >&2; exit 1; }
    bytes=$(psql -X -qAt -v ON_ERROR_STOP=1 -c 'SELECT pg_database_size(current_database())') || exit 1
    free=$(df -Pk /backups | awk 'NR==2 {print $4}')
    case "$bytes" in ''|*[!0-9]*) exit 1;; esac
    case "$free" in ''|*[!0-9]*) exit 1;; esac
    # Reserve 256 MiB and conservative 2x database size; actual dump may vary.
    awk -v bytes="$bytes" -v free="$free" 'BEGIN {exit !(free*1024 >= 268435456 + 2*bytes)}' || { echo 'Insufficient backup storage' >&2; exit 1; }
    tmp=$(mktemp /backups/.partial.XXXXXX) || exit 1
    checksum=$(mktemp /backups/.checksum.XXXXXX) || exit 1
    pg_dump --format=custom --no-owner --no-acl --file="$tmp" || exit 1
    pg_restore --list "$tmp" >/dev/null || exit 1
    pg_restore --file=/dev/null "$tmp" || exit 1
    suffix=${tmp##*.}
    dest="/backups/campuswalk-${stamp}-${suffix}.dump"
    [ ! -e "$dest" ] && [ ! -L "$dest" ] && [ ! -e "$dest.sha256" ] && [ ! -L "$dest.sha256" ] || exit 1
    hash=$(sha256sum "$tmp") || exit 1; hash=${hash%% *}
    printf '%s  %s\n' "$hash" "$(basename "$dest")" > "$checksum" || exit 1
    mv "$tmp" "$dest" || exit 1; tmp=''
    mv "$checksum" "$dest.sha256" || exit 1; checksum=''
    (cd /backups && sha256sum -c "$(basename "$dest").sha256") || exit 1
    echo "Database archive validated: $stamp"
)
case "${1:-once}" in
  once) once;;
  loop) while true; do if once; then sleep 86400; else echo 'Backup deferred; retry in 15 minutes' >&2; sleep 900; fi; done;;
  *) exit 2;;
esac
