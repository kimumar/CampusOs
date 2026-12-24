#!/usr/bin/env bash
# Retry only the exact candidate after durable switch intent. Never recreate DB,
# migrate, restore an old image, or activate workers. Requires existing approval.
set -Eeuo pipefail
root=$(git rev-parse --show-toplevel); cd "$root"
sha=${1:-}
[[ $# == 1 && "$sha" =~ ^[0-9a-f]{40}$ && $(git rev-parse HEAD) == "$sha" && -z $(git status --porcelain --untracked-files=normal) ]] || exit 2
[[ -f deploy048/.env.production ]] && git check-ignore -q deploy048/.env.production && [[ -z $(git ls-files deploy048/.env.production) ]] || exit 2
python3 -B backend/cwic/release_gate056.py production "$sha"
python3 -B scripts/production_transaction_m08.py status >/dev/null
exec 9>/var/lib/campuswalk/release-transactions/deploy.lock
flock -n 9 || exit 2
localdocker(){ docker --host unix:///var/run/docker.sock "$@"; }
export CW_IMAGE="campuswalk:git-$sha"
compose(){ localdocker compose --env-file deploy048/.env.production -f deploy048/compose.yml "$@"; }
journal(){ python3 -B scripts/production_transaction_m08.py "$@"; }
db=$(compose ps -q db); [[ "$db" =~ ^[a-f0-9]{12,64}$ ]] || exit 2
db=$(localdocker inspect --format '{{.Id}}' "$db")
[[ $(localdocker inspect --format '{{.State.Health.Status}}' "$db") == healthy ]] || exit 2
config_hash=$(compose --profile recruitment --profile intelligence config | sha256sum | cut -d' ' -f1)
image=$(journal forward-runtime "$sha" "$db" "$config_hash")
[[ $(localdocker image inspect --format '{{.Id}}' "$CW_IMAGE") == "$image" ]] || exit 2
# Refuse unplanned active writers; no implicit stopping of unknown services.
for service in worker autopilot supervisor; do
  [[ -z $(compose --profile recruitment --profile intelligence ps -q --status running "$service") ]] || exit 2
done
compose run --rm --no-deps web python manage.py migrate --check
compose run --rm --no-deps web python manage.py check --deploy --fail-level ERROR
compose run --rm --no-deps web python manage.py collectstatic --noinput
compose up -d --no-deps --pull never --wait --wait-timeout 180 web proxy backup
web=$(compose ps -q web)
[[ "$web" =~ ^[a-f0-9]{12,64}$ && $(localdocker inspect --format '{{.Image}}' "$web") == "$image" && $(localdocker inspect --format '{{.State.Health.Status}}' "$web") == healthy ]] || exit 2
[[ $(localdocker inspect --format '{{.Id}}' "$(compose ps -q db)") == "$db" ]] || exit 2
[[ $(compose --profile recruitment --profile intelligence config | sha256sum | cut -d' ' -f1) == "$config_hash" ]] || exit 2
journal advance "$sha" web_healthy >/dev/null
journal advance "$sha" completed >/dev/null
printf 'Exact candidate forward recovery completed; HTTPS and worker acceptance separate.\n'
