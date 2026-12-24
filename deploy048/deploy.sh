#!/usr/bin/env bash
# Run on the deployment server from an already reconciled PRIVATE git repository.
set -Eeuo pipefail
root=$(git rev-parse --show-toplevel)
cd "$root"
mode=${1:-}
[[ "$mode" == bootstrap || "$mode" == bootstrap-import || "$mode" == deploy ]] || { echo 'Usage: bash deploy048/deploy.sh bootstrap|deploy <full commit SHA> OR bootstrap-import <full commit SHA> <snapshot> <sha256>'; exit 2; }
sha=${2:-}
[[ "$sha" =~ ^[0-9a-f]{40}$ ]] && [[ $(git rev-parse HEAD) == "$sha" ]] || { echo 'Explicit checked-out full commit SHA required'; exit 2; }
[[ -z $(git status --porcelain --untracked-files=normal) ]] || { echo 'Refuse deployment from dirty checkout'; exit 2; }
# Host-owned, commit-specific acceptance and owner authorization; fail closed.
python3 -B backend/cwic/release_gate056.py production "$sha"
import_snapshot=''; import_digest=''
if [[ "$mode" == bootstrap-import ]]; then
    [[ $# == 4 && -f "$3" && ! -L "$3" && "$4" =~ ^[a-f0-9]{64}$ ]] || exit 2
    import_snapshot=$(realpath -e -- "$3"); import_digest=$4
    [[ "$import_snapshot" != *','* && "$import_snapshot" != *':'* && "$import_snapshot" != "$root/"* ]] || exit 2
    for suffix in -wal -shm -journal; do [[ ! -e "$import_snapshot$suffix" ]] || exit 2; done
    [[ $(sha256sum < "$import_snapshot" | cut -d' ' -f1) == "$import_digest" ]] || exit 2
    python3 -B scripts/cold_import_approval_m08.py "$sha" "$import_digest"
    # Journal uses bootstrap semantics; existing source remains external and fenced.
    mode=bootstrap
else
    [[ $# == 2 ]] || exit 2
fi
[[ -f deploy048/.env.production ]] || { echo 'Configure deploy048/.env.production (never commit it)'; exit 2; }
git check-ignore -q deploy048/.env.production || { echo 'Secrets file is not git-ignored'; exit 2; }
[[ -z $(git ls-files deploy048/.env.production) ]] || { echo 'Secrets file is tracked; rotate any exposed credentials'; exit 2; }
# Lock the deployment process on this server.
state=/var/lib/campuswalk/release-transactions
python3 -B scripts/production_transaction_m08.py status >/dev/null
exec 9>"$state/deploy.lock"
flock -n 9 || { echo 'Deployment already active'; exit 2; }
python3 -B scripts/production_transaction_m08.py assert-clear >/dev/null
journal(){ python3 -B scripts/production_transaction_m08.py "$@"; }
# Build exact committed source, not the Windows working directory.
ctx=$(mktemp -d); trap 'rm -rf "$ctx"' EXIT
git archive "$sha" backend deploy048/Dockerfile deploy048/Dockerfile.dockerignore scripts | tar -x -C "$ctx"
# Refuse known private file classes even if they were committed accidentally.
if find "$ctx/backend" -type f \( -iname '*.sqlite*' -o -iname '*.db' -o -iname '*.pem' -o -iname '*.key' -o -iname '*.clixml' -o -iname '.env*' ! -iname '.env.example' \) | grep -q .; then echo 'Private-looking files in committed backend; review and rotate secrets'; exit 2; fi
export CW_IMAGE="campuswalk:git-$sha"
[[ ${CW_PYTHON_IMAGE:-} =~ ^python@sha256:[a-f0-9]{64}$ ]] || { echo "Set reviewed CW_PYTHON_IMAGE digest (python@sha256:...)"; exit 2; }
python3 -B scripts/dependency_lock_m08.py backend/requirements.txt backend/requirements-linux-x86_64.lock
docker --host unix:///var/run/docker.sock build --platform linux/amd64 --build-arg CW_PYTHON_IMAGE="$CW_PYTHON_IMAGE" -f "$ctx/deploy048/Dockerfile" -t "$CW_IMAGE" "$ctx"
# Use only the configured fixed project; no public database or app ports.
compose(){ docker --host unix:///var/run/docker.sock compose --env-file deploy048/.env.production -f deploy048/compose.yml "$@"; }
compose config --quiet
# Only reviewed immutable dependency images; avoid replacing database/proxy with a drifting tag.
images=$(compose --profile recruitment --profile intelligence config --images)
printf '%s\n' "$images" | grep -Eq '^postgres@sha256:[a-f0-9]{64}$' || { echo 'Reviewed PostgreSQL image digest required' >&2; exit 2; }
printf '%s\n' "$images" | grep -Eq '^caddy@sha256:[a-f0-9]{64}$' || { echo 'Reviewed Caddy image digest required' >&2; exit 2; }
while IFS= read -r image; do
    [[ "$image" == "$CW_IMAGE" || "$image" =~ ^(postgres|caddy)@sha256:[a-f0-9]{64}$ ]] || { echo 'Unexpected production image reference' >&2; exit 2; }
done <<< "$images"
old=$(compose ps -a -q web)
[[ -z "$old" || "$old" =~ ^[a-f0-9]{12,64}$ ]] || exit 2
existing_db=$(compose ps -a -q db)
if [[ "$mode" == deploy ]]; then
    [[ "$old" =~ ^[a-f0-9]{12,64}$ && "$existing_db" =~ ^[a-f0-9]{12,64}$ ]] || { echo 'Existing web and database required' >&2; exit 2; }
    [[ $(docker --host unix:///var/run/docker.sock inspect --format '{{.State.Health.Status}}' "$old") == healthy && $(docker --host unix:///var/run/docker.sock inspect --format '{{.State.Health.Status}}' "$existing_db") == healthy ]] || { echo 'Existing service health not established' >&2; exit 2; }
    postgres_image=$(printf '%s\n' "$images" | grep -E '^postgres@sha256:[a-f0-9]{64}$' | sort -u)
    [[ $(docker --host unix:///var/run/docker.sock inspect --format '{{.Image}}' "$existing_db") == "$(docker --host unix:///var/run/docker.sock image inspect --format '{{.Id}}' "$postgres_image")" ]] || { echo 'Database image change requires separate reviewed migration' >&2; exit 2; }
else
    [[ -z "$old" && -z "$existing_db" ]] || { echo 'Bootstrap refuses existing database or web container' >&2; exit 2; }
    # A volume can outlive a removed container. Never bootstrap over old bytes.
    volumes=$(docker --host unix:///var/run/docker.sock volume ls --filter label=com.docker.compose.project=campuswalk048 --format '{{.Name}}')
    [[ -z "$volumes" ]] || { echo 'Bootstrap refuses existing project volumes' >&2; exit 2; }
fi
image_id=$(docker --host unix:///var/run/docker.sock image inspect --format '{{.Id}}' "$CW_IMAGE")
[[ "$image_id" =~ ^sha256:[a-f0-9]{64}$ ]] || exit 2
previous=''
if [[ -n "$old" ]]; then previous=$(docker --host unix:///var/run/docker.sock inspect --format '{{.Config.Image}}' "$old"); fi
python3 -B backend/cwic/release_gate056.py production "$sha"
# Capture previously running worker identities, without changing any container.
source "$root/deploy048/worker-restore-pre-switch-m08.sh"
CW_PREVIOUS_WORKERS=()
cw_restore_armed=0
cw_deploy_cleanup(){
    local rc=$?
    trap - EXIT
    if [[ $rc -ne 0 && $cw_restore_armed == 1 ]] && journal recovery-values "$sha" >/dev/null 2>&1; then
        if cw_restore_pre_switch_workers; then
            journal advance "$sha" pre_switch_restored || echo 'Restoration journal not finalized; explicit recovery required.' >&2
            echo 'Previously running workers restored on unchanged healthy web container.' >&2
        else
            echo 'Automatic worker restoration not verified; inspect exact container identities before recovery.' >&2
        fi
    fi
    rm -rf -- "$ctx"
    exit "$rc"
}
trap cw_deploy_cleanup EXIT
if [[ "$mode" == deploy ]]; then cw_capture_worker_ids; fi
journal begin "$sha" "$mode" "$old" "${CW_PREVIOUS_WORKERS[@]}" --image "$image_id"
if [[ "$mode" == bootstrap ]]; then compose up -d --wait db; fi
# Strict settings and database connectivity. No schema changes on regular deployments.
compose run --rm --no-deps web python manage.py check
if [[ "$mode" == bootstrap ]]; then
    [[ -z "$previous" ]] || { echo 'Bootstrap refused on existing web service'; exit 2; }
    compose run --rm --no-deps web python manage.py migrate --noinput
    if [[ -n "$import_snapshot" ]]; then
        # Never expose PostgreSQL to the host. The imported DB has no web or worker traffic.
        # Single read-only snapshot mount; scripts are exact clean committed sources.
        compose run --rm --no-deps \
            -v "$import_snapshot:/import.sqlite3:ro" \
            -v "$ctx/scripts:/opt/cw-scripts:ro" \
            web python -B /opt/cw-scripts/postgres_import_frozen_m08.py --snapshot /import.sqlite3 --sha256 "$import_digest"
        [[ $(sha256sum < "$import_snapshot" | cut -d' ' -f1) == "$import_digest" ]] || exit 2
    fi
    compose run --rm --no-deps web python manage.py createcachetable
else
    compose run --rm --no-deps web python manage.py migrate --check
    journal advance "$sha" workers_stop_intent
    cw_restore_armed=1
    compose --profile recruitment --profile intelligence stop worker autopilot supervisor
    # Before updates, create and validate a database archive. This is not proof of restore.
    compose run --rm --no-deps --entrypoint /bin/sh backup /scripts/snapshot048.sh once
fi
compose --profile recruitment --profile intelligence stop worker autopilot supervisor
compose run --rm --no-deps web python manage.py cw_configuration048 --production
compose run --rm --no-deps web python manage.py check --deploy --fail-level ERROR
# Shared static writes and the web switch require forward recovery, not blind worker restart.
# Bind the actual full database container ID and private Compose configuration.
# The hash is private journal evidence; no rendered secrets are printed or exported.
db=$(compose ps -q db)
[[ "$db" =~ ^[a-f0-9]{12,64}$ ]] || exit 2
db=$(docker --host unix:///var/run/docker.sock inspect --format '{{.Id}}' "$db")
[[ $(docker --host unix:///var/run/docker.sock inspect --format '{{.State.Health.Status}}' "$db") == healthy ]] || exit 2
config_hash=$(compose --profile recruitment --profile intelligence config | sha256sum | cut -d' ' -f1)
journal bind-runtime "$sha" "$db" "$config_hash" >/dev/null
journal advance "$sha" switch_intent >/dev/null
cw_restore_armed=0
compose run --rm --no-deps web python manage.py collectstatic --noinput
if ! compose up -d --no-deps --wait --wait-timeout 180 web proxy backup; then
    echo 'Web switch uncertain. No automatic image rollback. Preserve journal and inspect candidate health; forward recovery required.' >&2
    exit 1
fi
new_web=$(compose ps -q web)
[[ "$new_web" =~ ^[a-f0-9]{12,64}$ && $(docker --host unix:///var/run/docker.sock inspect --format '{{.Image}}' "$new_web") == "$image_id" && $(docker --host unix:///var/run/docker.sock inspect --format '{{.State.Health.Status}}' "$new_web") == healthy ]] || { echo 'Candidate web identity/health not verified; forward recovery required.' >&2; exit 1; }
[[ $(docker --host unix:///var/run/docker.sock inspect --format '{{.Id}}' "$(compose ps -q db)") == "$db" ]] || exit 2
[[ $(compose --profile recruitment --profile intelligence config | sha256sum | cut -d' ' -f1) == "$config_hash" ]] || exit 2
journal advance "$sha" web_healthy >/dev/null
journal advance "$sha" completed >/dev/null
printf 'Web health check passed for %s. Verify HTTPS, login, registration, recovery, and API compatibility.\n' "$sha"
printf 'Recruitment activation is deliberately separate: after staging and backup checks, enable CW_RECRUITMENT_ENABLED=1 and run compose --profile recruitment up -d worker with this same image tag.\n'

printf 'Intelligence activation is separate: after worker acceptance and documented provider permissions, use compose --profile intelligence up -d autopilot supervisor with the same reviewed image.\n'
