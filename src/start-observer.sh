#!/usr/bin/env bash
set -euo pipefail
quota_study_root=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)
quota_user_id=${SUDO_UID:-$(id -u)}
if [[ $(id -u) != 0 ]]; then systemctl --user start edgequota.slice; fi
quota_user_cgroup=$(stat -Lc %i "/sys/fs/cgroup/user.slice/user-${quota_user_id}.slice/user@${quota_user_id}.service/edgequota.slice")
mkdir -p "$quota_study_root/results"
printf 'on\n' > "$quota_study_root/results/monitor-mode.txt"
touch "$quota_study_root/results/live-events.jsonl" "$quota_study_root/results/live-observer.log"
if [[ $(id -u) == 0 ]]; then
    chown "$quota_user_id" "$quota_study_root/results/monitor-mode.txt" "$quota_study_root/results/live-events.jsonl" "$quota_study_root/results/live-observer.log"
fi
echo 'Starting the read-only scheduler observer for up to 60 minutes. Ctrl-C stops it.'
echo "Events: $quota_study_root/results/live-events.jsonl"
exec sudo timeout --signal=INT 3600 "$quota_study_root/build/observer" \
    "$quota_study_root/build/observer.bpf.o" "$quota_user_cgroup" "@$quota_study_root/results/monitor-mode.txt" \
    > "$quota_study_root/results/live-events.jsonl" \
    2> "$quota_study_root/results/live-observer.log"
