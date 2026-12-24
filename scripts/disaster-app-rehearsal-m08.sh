#!/usr/bin/env bash
# Sourced only by the isolated restore harness. Never invoke against live services.
# DB namespace has network none, no host volumes, no published ports.
cw_rehearse_restored_app(){
  local dbid=$1 tree=$2 image=$3 appid='' secret actual network
  [[ "$dbid" =~ ^[a-f0-9]{64}$ && "$image" =~ ^sha256:[a-f0-9]{64}$ ]] || return 2
  network=$(localdocker inspect --format '{{.HostConfig.NetworkMode}}' "$dbid") || return 2
  [[ "$network" == none ]] || return 2
  actual=$(localdocker image inspect --format '{{.Id}}' "$image") || return 2
  [[ "$actual" == "$image" ]] || return 2
  [[ -d "$tree/media" && -d "$tree/state" ]] || return 2
  secret=$(python3 -c 'import secrets;print(secrets.token_urlsafe(64))') || return 2
  # Use a subshell trap so failures remove only this disposable application container.
  (
    trap 'if [[ -n "$appid" ]]; then localdocker rm -fv "$appid" >/dev/null 2>&1 || echo "WARNING: isolated app cleanup failed" >&2; fi' EXIT
    appid=$(localdocker run --pull never -d --network "container:$dbid" --memory 1g --cpus 1 --pids-limit 128 --security-opt no-new-privileges --entrypoint /bin/sh -e DJANGO_SETTINGS_MODULE=config.settings -e DJANGO_DEBUG=1 -e DJANGO_SECRET_KEY="$secret" -e DATABASE_URL=postgresql://postgres@127.0.0.1:5432/cw_rehearsal -e DJANGO_ALLOWED_HOSTS=127.0.0.1 -e CW_LOCAL_EXPLICIT_HOSTS=1 -e CWIC_CANDIDATE_ENABLED=0 -e CW_TRUST_ENABLED=0 -e CW_TRUST_REQUIRED=0 -e PAYSTACK_SECRET_KEY= "$image" -c 'sleep 3600')
    [[ "$appid" =~ ^[a-f0-9]{64}$ ]] || exit 2
    # No bind mounts. Copies are confined to the disposable container filesystem.
    localdocker cp "$tree/media/." "$appid:/srv/media/" >/dev/null 2>&1
    localdocker cp "$tree/state/." "$appid:/srv/state/" >/dev/null 2>&1
    localdocker exec --user 0:0 "$appid" chown -R 10001:10001 /srv/media /srv/state >/dev/null 2>&1
    localdocker exec --user 10001:10001 "$appid" sh -ec 'test -r /srv/media && test -w /srv/media && test -r /srv/state && test -w /srv/state' >/dev/null 2>&1
    localdocker exec --user 10001:10001 "$appid" python manage.py migrate --noinput >/dev/null 2>&1
    localdocker exec --user 10001:10001 "$appid" python manage.py migrate --check >/dev/null 2>&1
    localdocker exec --user 10001:10001 "$appid" python manage.py check >/dev/null 2>&1
    if [[ -n "${CW_DELETION_LEDGER_FILE:-}" ]]; then
      [[ -f "$CW_DELETION_LEDGER_FILE" && ! -L "$CW_DELETION_LEDGER_FILE" && ${CW_DELETION_LEDGER_SHA256:-} =~ ^[a-f0-9]{64}$ ]] || exit 2
      [[ $(sha256sum < "$CW_DELETION_LEDGER_FILE" | cut -d' ' -f1) == "$CW_DELETION_LEDGER_SHA256" ]] || exit 2
      localdocker cp "$CW_DELETION_LEDGER_FILE" "$appid:/tmp/deletion-ledger.json" >/dev/null
      localdocker exec --user 0:0 "$appid" chown 10001:10001 /tmp/deletion-ledger.json
      localdocker exec --user 0:0 "$appid" chmod 600 /tmp/deletion-ledger.json
      [[ $(localdocker exec --user 10001:10001 "$appid" sha256sum /tmp/deletion-ledger.json | cut -d' ' -f1) == "$CW_DELETION_LEDGER_SHA256" ]] || exit 2
      localdocker exec --user 10001:10001 "$appid" python manage.py cw_deletion_restore_guard_m08 replay /tmp/deletion-ledger.json --expected-sha256 "$CW_DELETION_LEDGER_SHA256" --offline-restore-target
      localdocker exec --user 10001:10001 "$appid" python manage.py cw_deletion_restore_guard_m08 check /tmp/deletion-ledger.json --expected-sha256 "$CW_DELETION_LEDGER_SHA256"
    else
      echo 'No separately retained deletion ledger supplied; restored-account suppression has not been assessed.' >&2
    fi
    localdocker exec -d --user 10001:10001 "$appid" gunicorn config.wsgi:application --bind 127.0.0.1:8000 --workers 1 --timeout 30
    local ok=0
    for ((i=0;i<30;i++)); do
      if localdocker exec --user 10001:10001 "$appid" python -c 'import json,urllib.request; r=urllib.request.urlopen("http://127.0.0.1:8000/local-health055/",timeout=2); assert json.load(r)=={"service":"campus-walk-local","status":"ok"}' >/dev/null 2>&1; then ok=1;break;fi
      sleep 1
    done
    [[ "$ok" == 1 ]] || exit 2
    echo 'Disposable restored application migration, checks, volume access and loopback health passed (debug rehearsal only).'
    localdocker rm -fv "$appid" >/dev/null; appid=''
  )
}
