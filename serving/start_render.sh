#!/usr/bin/env bash
set -euo pipefail

: "${PORT:?Set PORT before starting ClanReport}"
umask 077

export COC_SNAPSHOT_CATALOG=pro_coc
export COC_SNAPSHOT_DIR="${COC_SNAPSHOT_DIR:-$PWD/data/snapshots}"
export COC_SYNC_INTERVAL_SECONDS="${COC_SYNC_INTERVAL_SECONDS:-300}"

sync_pid=
app_pid=
stop_children() {
    if [[ -n "$app_pid" ]]; then
        kill "$app_pid" 2>/dev/null || true
    fi
    if [[ -n "$sync_pid" ]]; then
        kill "$sync_pid" 2>/dev/null || true
    fi
    wait || true
}
trap stop_children EXIT
trap 'exit 143' TERM
trap 'exit 130' INT

python -m serving.sync_snapshot &
sync_pid=$!

# Streamlit reads the local snapshot. Only the synchronizer needs host secrets.
env -i "PATH=$PATH" "HOME=${HOME:-/tmp}" "LANG=${LANG:-C.UTF-8}" \
    "COC_SNAPSHOT_CATALOG=$COC_SNAPSHOT_CATALOG" \
    "COC_SNAPSHOT_DIR=$COC_SNAPSHOT_DIR" \
    "COC_SYNC_INTERVAL_SECONDS=$COC_SYNC_INTERVAL_SECONDS" \
    "COC_REFRESH_INTERVAL_SECONDS=${COC_REFRESH_INTERVAL_SECONDS:-300}" \
    "COC_PUBLIC_URL=${COC_PUBLIC_URL:-}" \
    python -m streamlit run app/home.py --server.address=0.0.0.0 --server.port "$PORT" &
app_pid=$!

wait -n "$sync_pid" "$app_pid"
