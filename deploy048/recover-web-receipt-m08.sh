#!/usr/bin/env bash
# Forward-only receipt reconciliation for an already healthy candidate. No restart,
# migrations, database restore, or worker activation. Unhealthy state stays blocked.
set -Eeuo pipefail
root=$(git rev-parse --show-toplevel); cd "$root"
sha=${1:-}
[[ "$sha" =~ ^[0-9a-f]{40}$ && $(git rev-parse HEAD) == "$sha" && -z $(git status --porcelain --untracked-files=normal) ]] || exit 2
[[ -f deploy048/.env.production ]] && git check-ignore -q deploy048/.env.production && [[ -z $(git ls-files deploy048/.env.production) ]] || exit 2
python3 -B backend/cwic/release_gate056.py production "$sha"
python3 -B scripts/production_transaction_m08.py status >/dev/null
exec 9>/var/lib/campuswalk/release-transactions/deploy.lock
flock -n 9 || exit 2
image_id=$(python3 -B scripts/production_transaction_m08.py forward-image "$sha")
export CW_IMAGE="campuswalk:git-$sha"
compose(){ docker --host unix:///var/run/docker.sock compose --env-file deploy048/.env.production -f deploy048/compose.yml "$@"; }
web=$(compose ps -q web)
[[ "$web" =~ ^[a-f0-9]{12,64}$ && $(docker --host unix:///var/run/docker.sock inspect --format '{{.Image}}' "$web") == "$image_id" && $(docker --host unix:///var/run/docker.sock inspect --format '{{.State.Health.Status}}' "$web") == healthy ]] || { echo 'Exact healthy candidate required; no changes made.' >&2; exit 2; }
phase=$(python3 -B scripts/production_transaction_m08.py status | python3 -c 'import json,sys; print(json.load(sys.stdin)["phase"])')
if [[ "$phase" != completed ]]; then
    schema=$(python3 -B scripts/production_transaction_m08.py status | python3 -c 'import json,sys; print(json.load(sys.stdin)["schema"])')
    if [[ "$schema" == 2 ]]; then
        db=$(compose ps -q db)
        [[ "$db" =~ ^[a-f0-9]{12,64}$ ]] || exit 2
        db=$(docker --host unix:///var/run/docker.sock inspect --format '{{.Id}}' "$db")
        [[ $(docker --host unix:///var/run/docker.sock inspect --format '{{.State.Health.Status}}' "$db") == healthy ]] || exit 2
        config_hash=$(compose --profile recruitment --profile intelligence config | sha256sum | cut -d' ' -f1)
        python3 -B scripts/production_transaction_m08.py forward-runtime "$sha" "$db" "$config_hash" >/dev/null
    fi
    python3 -B scripts/production_transaction_m08.py advance "$sha" web_healthy >/dev/null
    python3 -B scripts/production_transaction_m08.py advance "$sha" completed >/dev/null
fi
printf 'Web deployment receipt reconciled. Worker activation and production acceptance remain separate.\n'
