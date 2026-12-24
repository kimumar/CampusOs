#!/usr/bin/env bash
# Restore only into isolated disposable workspace and database, never a live volume.
set -Eeuo pipefail
umask 077
[[ $# == 3 && $1 == --isolated-rehearsal && $3 =~ ^[a-fA-F0-9]{64}$ ]] || exit 2
archive=$2; digest=$3
[[ -f "$archive" && ! -L "$archive" ]] || exit 2
scriptdir=$(cd -- "$(dirname -- "$0")" && pwd)
work=$(mktemp -d); cid=''
localdocker(){ docker --host unix:///var/run/docker.sock "$@"; }
cleanup(){
  if [[ -n "$cid" ]]; then localdocker rm -fv "$cid" >/dev/null 2>&1 || echo 'WARNING: disposable DB cleanup failed' >&2; fi
  rm -rf -- "$work"
}
trap cleanup EXIT
python3 -B "$scriptdir/storage_guard_r124.py" "$work/bundle.gpg" < "$archive"
actual=$(sha256sum < "$work/bundle.gpg"); [[ ${actual%% *} == "${digest,,}" ]] || exit 2
gpg --batch --no-tty --output - --decrypt -- "$work/bundle.gpg" 2>/dev/null | python3 -B "$scriptdir/storage_guard_r124.py" "$work/bundle.tar"
python3 -B "$scriptdir/disaster_bundle_m08.py" restore "$work/bundle.tar" "$work/restored"
# Explicit pre-provisioned reviewed DB image; no pull, host mounts or exposed ports.
: "${CW_POSTGRES_REHEARSAL_IMAGE:?Set reviewed postgres@sha256: digest}"
[[ "$CW_POSTGRES_REHEARSAL_IMAGE" =~ ^postgres@sha256:[a-f0-9]{64}$ ]] || exit 2
localdocker image inspect "$CW_POSTGRES_REHEARSAL_IMAGE" >/dev/null
cid=$(localdocker run --pull never -d --network none --memory 1g --cpus 1 --pids-limit 128 -e POSTGRES_HOST_AUTH_METHOD=trust -e POSTGRES_DB=cw_rehearsal "$CW_POSTGRES_REHEARSAL_IMAGE")
[[ "$cid" =~ ^[a-f0-9]{64}$ ]] || exit 2
for ((i=0;i<60;i++)); do
  if localdocker exec "$cid" pg_isready -U postgres -d cw_rehearsal -h 127.0.0.1 >/dev/null 2>&1; then break; fi
  sleep 2
done
localdocker exec "$cid" pg_isready -U postgres -d cw_rehearsal -h 127.0.0.1 >/dev/null
localdocker exec -i "$cid" pg_restore --exit-on-error --single-transaction --no-owner --no-acl -U postgres -d cw_rehearsal < "$work/restored/database.dump" >/dev/null 2>&1
localdocker exec "$cid" psql -X -Aqt -v ON_ERROR_STOP=1 -U postgres -d cw_rehearsal -c 'SELECT count(*) FROM public.django_migrations; SELECT count(*) FROM public.accounts_studentuser;' >/dev/null 2>&1
if [[ -f "$work/restored/database-inventory.jsonl" ]]; then
  version=$(python3 -c 'import json,sys;print(json.load(open(sys.argv[1]))["version"])' "$work/restored/manifest.json")
  inventory_sql=postgres_restore_inventory_m08.sql
  if [[ "$version" == 3 ]]; then inventory_sql=postgres_restore_inventory_v3_m08.sql; fi
  localdocker exec -i "$cid" psql -X -qAt -v ON_ERROR_STOP=1 -U postgres -d cw_rehearsal < "$scriptdir/$inventory_sql" | python3 -B "$scriptdir/storage_guard_r124.py" "$work/restored-inventory.jsonl"
  cmp -s "$work/restored/database-inventory.jsonl" "$work/restored-inventory.jsonl" || { echo 'Restored table/sequence inventory differs' >&2; exit 2; }
  echo 'All recorded public table counts and sequence states match.'
  if [[ "$version" == 3 ]]; then echo 'All recorded public table row multiset digests match.'; fi
else
  echo 'Legacy bundle lacks full inventory; not eligible for full inventory acceptance.' >&2
fi
# Optional reviewed local application image; never use production credentials.
if [[ -n "${CW_APP_REHEARSAL_IMAGE:-}" ]]; then
  source "$scriptdir/disaster-app-rehearsal-m08.sh"
  cw_rehearse_restored_app "$cid" "$work/restored" "$CW_APP_REHEARSAL_IMAGE"
fi
localdocker rm -fv "$cid" >/dev/null; cid='' 
echo 'Isolated restore finished. Production settings, key recovery, external integrations, failover and HTTPS require separate acceptance.'
