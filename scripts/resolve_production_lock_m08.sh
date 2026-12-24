#!/usr/bin/env bash
# Run on an existing Linux amd64 CPython 3.12 host; no provisioning or deployment.
set -Eeuo pipefail
root=$(cd -- "$(dirname -- "$0")/.." && pwd -P)
[[ $# == 1 && ! -e "$1" && ! -L "$1" ]] || { echo 'Supply a new private output directory' >&2; exit 2; }
python3.12 -I -c 'import sys,platform; assert (sys.platform,platform.machine(),sys.version_info[:2],sys.implementation.name) == ("linux","x86_64",(3,12),"cpython")'
umask 077
outparent=$(cd -- "$(dirname -- "$1")" && pwd -P)
out="$outparent/$(basename -- "$1")"
case "$out/" in "$root/"*) echo 'Output must be outside source tree' >&2; exit 2;; esac
mkdir -- "$out"
python3.12 -m venv "$out/venv"
py="$out/venv/bin/python"
"$py" -m pip --isolated install --dry-run --ignore-installed --only-binary=:all: --index-url https://pypi.org/simple --report "$out/resolution.json" -r "$root/backend/requirements.txt"
"$py" -B "$root/scripts/dependency_lock_m08.py" "$root/backend/requirements.txt" "$out/requirements-linux-x86_64.lock" --report "$out/resolution.json" --check-versions
mkdir -- "$out/wheels"
"$py" -m pip --isolated download --only-binary=:all: --require-hashes --index-url https://pypi.org/simple -r "$out/requirements-linux-x86_64.lock" --dest "$out/wheels"
"$py" -B "$root/scripts/dependency_lock_m08.py" "$root/backend/requirements.txt" "$out/requirements-linux-x86_64.lock" --check-versions --wheel-dir "$out/wheels" --inventory "$out/wheel-inventory.json"
"$py" -m pip --isolated install --no-index --find-links "$out/wheels" --only-binary=:all: --require-hashes -r "$out/requirements-linux-x86_64.lock"
"$py" -m pip check
(cd -- "$out" && sha256sum requirements-linux-x86_64.lock resolution.json wheel-inventory.json > sha256.txt)
printf 'Dependency evidence generated; review before freezing. No installation or production authorization.\n'
