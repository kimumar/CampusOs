#!/usr/bin/env bash
# Synthetic GitHub Actions fixture only. No owner backups or keys.
set -Eeuo pipefail
umask 077
[[ ${GITHUB_ACTIONS:-} == true && ${CW_CI_SYNTHETIC:-} == 1 && ${CW_RESTORE_CI_CONTAINER:-} =~ ^[a-f0-9]{64}$ ]] || exit 2
# Refuse any container without the expected synthetic database configuration.
cid=$CW_RESTORE_CI_CONTAINER
docker --host unix:///var/run/docker.sock inspect --format '{{range .Config.Env}}{{println .}}{{end}}' "$cid" | grep -Fx 'POSTGRES_DB=cw_ci' >/dev/null
docker --host unix:///var/run/docker.sock inspect --format '{{range .Config.Env}}{{println .}}{{end}}' "$cid" | grep -Fx 'POSTGRES_USER=cw_ci' >/dev/null
work=$(mktemp -d); export GNUPGHOME="$work/gnupg"; mkdir -m 700 "$GNUPGHOME"
trap 'gpgconf --kill gpg-agent >/dev/null 2>&1 || true; rm -rf -- "$work"' EXIT
# This database is created only in the ephemeral CI service, never a production DB.
docker --host unix:///var/run/docker.sock exec "$cid" createdb -U cw_ci cw_restore_fixture
docker --host unix:///var/run/docker.sock exec "$cid" psql -X -v ON_ERROR_STOP=1 -U cw_ci -d cw_restore_fixture -c 'CREATE TABLE django_migrations (id integer PRIMARY KEY); CREATE TABLE accounts_studentuser (id integer PRIMARY KEY); INSERT INTO django_migrations VALUES (1); INSERT INTO accounts_studentuser VALUES (1);' >/dev/null
gpg --batch --pinentry-mode loopback --passphrase '' --quick-generate-key 'Campus Walk synthetic CI <ci@example.invalid>' default default 1d >/dev/null 2>&1
recipient=$(gpg --batch --with-colons --list-keys | awk -F: '$1=="fpr" && !seen {print $10;seen=1}')
[[ "$recipient" =~ ^[A-F0-9]{40,64}$ ]]
docker --host unix:///var/run/docker.sock exec "$cid" pg_dump -U cw_ci -d cw_restore_fixture --format=custom --no-owner --no-acl | gpg --batch --trust-model always --recipient "$recipient" --output "$work/fixture.gpg" --encrypt
sha=$(sha256sum < "$work/fixture.gpg"); sha=${sha%% *}
bash scripts/restore_rehearsal056.sh --isolated-rehearsal "$work/fixture.gpg" "$sha"
# Wrong ciphertext checksum must be rejected.
if bash scripts/restore_rehearsal056.sh --isolated-rehearsal "$work/fixture.gpg" "$(printf '%064d' 0)"; then
  echo 'Invalid digest unexpectedly accepted' >&2; exit 1
fi
