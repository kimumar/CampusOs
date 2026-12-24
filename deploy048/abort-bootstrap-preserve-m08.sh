#!/usr/bin/env bash
# Abort an unexposed failed bootstrap without deleting a database or restarting any source.
set -Eeuo pipefail
[[ $# == 1 && $1 =~ ^[a-f0-9]{40}$ && $(id -u) == 0 ]] || exit 2
sha=$1
root=$(git rev-parse --show-toplevel); cd "$root"
[[ $(git rev-parse HEAD) == "$sha" && -z $(git status --porcelain --untracked-files=normal) ]] || exit 2
state=/var/lib/campuswalk/release-transactions
python3 -B scripts/production_transaction_m08.py status >/dev/null
exec 9>"$state/deploy.lock"; flock -n 9 || exit 2
# Query all project-labelled containers including stopped ones. A web/proxy/worker
# container's existence is treated as ambiguous exposure, not permission to delete it.
for service in web proxy worker autopilot supervisor; do
    ids=$(docker --host unix:///var/run/docker.sock ps -a -q --filter label=com.docker.compose.project=campuswalk048 --filter "label=com.docker.compose.service=$service")
    [[ -z "$ids" ]] || { echo 'Possible exposure: preserve journal and volumes for forward recovery.' >&2; exit 2; }
done
python3 -B scripts/production_transaction_m08.py abort-bootstrap "$sha" no-service-containers
printf 'Unexposed bootstrap marked aborted. All containers/volumes preserved; no source restart, no authorization to discard data.\n'
