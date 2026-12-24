#!/usr/bin/env bash
# Owner-authorized, trusted encrypted archive only. No live DB or host mount.
set -Eeuo pipefail
umask 077
[[ $# == 3 && $1 == --isolated-rehearsal ]] || { echo 'Usage: restore_rehearsal056.sh --isolated-rehearsal archive.gpg expected-ciphertext-sha256' >&2; exit 2; }
archive=$2; digest=$3
[[ -f "$archive" && ! -L "$archive" && "$digest" =~ ^[a-fA-F0-9]{64}$ ]] || exit 2
command -v sha256sum >/dev/null || { echo "sha256sum is required to verify ciphertext" >&2; exit 2; }
# Copy ciphertext only into a private temporary directory. Verify the exact copy
# that will be decrypted; do not pass the original mutable path to GPG.
work=$(mktemp -d); cid=''
# Use the local Docker socket, never an inherited remote Docker context.
localdocker(){ docker --host unix:///var/run/docker.sock "$@"; }
cleanup(){
  if [[ -n "$cid" ]]; then localdocker rm -fv "$cid" >/dev/null 2>&1 || echo 'WARNING: disposable container cleanup failed' >&2; fi
  rm -rf -- "$work"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
cp -- "$archive" "$work/archive.gpg"
actual=$(sha256sum < "$work/archive.gpg"); actual=${actual%% *}
[[ "$actual" == "${digest,,}" ]] || { echo 'Ciphertext digest mismatch' >&2; exit 2; }
for tool in docker gpg; do command -v "$tool" >/dev/null || { echo "Required restore tool unavailable: $tool" >&2; exit 2; }; done
# Image must be pre-provisioned locally. No host mounts or ports.
localdocker image inspect postgres:16 >/dev/null
cid=$(localdocker run --pull never -d --network none --memory 1g --cpus 1 --pids-limit 128 -e POSTGRES_HOST_AUTH_METHOD=trust -e POSTGRES_DB=cw_rehearsal postgres:16)
[[ "$cid" =~ ^[a-f0-9]{64}$ ]] || { cid=''; exit 2; }
for ((i=0;i<60;i++)); do
  if localdocker exec "$cid" pg_isready -U postgres -d cw_rehearsal -h 127.0.0.1 >/dev/null 2>&1; then break; fi
  sleep 2
done
localdocker exec "$cid" pg_isready -U postgres -d cw_rehearsal -h 127.0.0.1 >/dev/null
# Avoid printing restored data or SQL error details. Custom-format pg_restore
# reads stdin. GPG output is streamed; no plaintext file written on host.
if ! gpg --batch --no-tty --decrypt -- "$work/archive.gpg" 2>/dev/null | localdocker exec -i "$cid" pg_restore --exit-on-error --single-transaction --no-owner --no-acl -U postgres -d cw_rehearsal >/dev/null 2>&1; then
  echo 'Decryption or isolated restoration failed' >&2; exit 1
fi
# Verify application schema presence and queryability without exposing row data.
result=$(localdocker exec "$cid" psql -X -Aqt -v ON_ERROR_STOP=1 -U postgres -d cw_rehearsal -c "SELECT CASE WHEN to_regclass('public.django_migrations') IS NOT NULL AND to_regclass('public.accounts_studentuser') IS NOT NULL THEN 'schema_present' ELSE 'schema_missing' END;" 2>/dev/null)
[[ "$result" == schema_present ]] || { echo 'Expected application tables missing' >&2; exit 1; }
localdocker exec "$cid" psql -X -Aqt -v ON_ERROR_STOP=1 -U postgres -d cw_rehearsal -c 'SELECT count(*) FROM public.django_migrations; SELECT count(*) FROM public.accounts_studentuser;' >/dev/null 2>&1
# Explicit cleanup is a gate; no success message on failure.
localdocker rm -fv "$cid" >/dev/null; cid=''
echo 'Isolated encrypted database restore and application-table read passed; not an end-to-end application or media restore.'
