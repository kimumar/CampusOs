#!/usr/bin/env bash
# Restart only the original worker containers if the durable journal proves
# no shared-static/web switch was attempted. Never touch PostgreSQL or APKs.
set -Eeuo pipefail
root=$(git rev-parse --show-toplevel); cd "$root"
sha=${1:-}
[[ "$sha" =~ ^[0-9a-f]{40}$ && $(git rev-parse HEAD) == "$sha" && -z $(git status --porcelain --untracked-files=normal) ]] || { echo 'Exact clean recovery commit required'; exit 2; }
[[ -f deploy048/.env.production ]] && git check-ignore -q deploy048/.env.production && [[ -z $(git ls-files deploy048/.env.production) ]] || exit 2
python3 -B scripts/production_transaction_m08.py status >/dev/null
exec 9>/var/lib/campuswalk/release-transactions/deploy.lock
flock -n 9 || exit 2
values=$(python3 -B scripts/production_transaction_m08.py recovery-values "$sha")
mapfile -t rows <<< "$values"
old=${rows[0]}
CW_PREVIOUS_WORKERS=()
for row in "${rows[@]:1}"; do [[ -z "$row" ]] || CW_PREVIOUS_WORKERS+=("$row"); done
export CW_IMAGE="campuswalk:git-$sha"
compose(){ docker --host unix:///var/run/docker.sock compose --env-file deploy048/.env.production -f deploy048/compose.yml "$@"; }
source "$root/deploy048/worker-restore-pre-switch-m08.sh"
cw_restore_pre_switch_workers
python3 -B scripts/production_transaction_m08.py advance "$sha" pre_switch_restored
