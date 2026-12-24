# Sourced by deploy.sh after the production approval gate.
# Restore only unchanged, formerly running containers before web replacement.
cw_capture_worker_ids() {
    CW_PREVIOUS_WORKERS=()
    local service id running
    for service in worker autopilot supervisor; do
        id=$(compose --profile recruitment --profile intelligence ps -q "$service") || return 1
        [[ -z "$id" ]] && continue
        [[ "$id" =~ ^[a-f0-9]{12,64}$ ]] || return 1
        running=$(docker --host unix:///var/run/docker.sock inspect --format '{{.State.Running}}' "$id") || return 1
        [[ "$running" == true || "$running" == false ]] || return 1
        if [[ "$running" == true ]]; then CW_PREVIOUS_WORKERS+=("$service:$id"); fi
    done
}
cw_restore_pre_switch_workers() {
    local entry service id actual running
    [[ -n "$old" && "$old" =~ ^[a-f0-9]{12,64}$ ]] || return 1
    [[ $(compose ps -q web) == "$old" ]] || return 1
    [[ $(docker --host unix:///var/run/docker.sock inspect --format '{{.State.Health.Status}}' "$old") == healthy ]] || return 1
    # Verify every identity before starting any worker.
    for entry in "${CW_PREVIOUS_WORKERS[@]}"; do
        service=${entry%%:*}; id=${entry#*:}
        actual=$(compose --profile recruitment --profile intelligence ps -a -q "$service") || return 1
        [[ "$actual" == "$id" ]] || return 1
    done
    for entry in "${CW_PREVIOUS_WORKERS[@]}"; do
        id=${entry#*:}
        running=$(docker --host unix:///var/run/docker.sock inspect --format '{{.State.Running}}' "$id") || return 1
        if [[ "$running" == false ]]; then docker --host unix:///var/run/docker.sock start "$id" >/dev/null || return 1
        elif [[ "$running" != true ]]; then return 1; fi
        [[ $(docker --host unix:///var/run/docker.sock inspect --format '{{.State.Running}}' "$id") == true ]] || return 1
    done
}
