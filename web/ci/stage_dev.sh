#!/usr/bin/env bash
# Stage one complete release. All paths are explicit so a partial
# environment cannot silently publish the wrong snapshot.
set -euo pipefail
: "${SNAPSHOT_ID:?}" "${BASE_ROOT:?}" "${DEV_STAGE:?}"
PYTHON="${PYTHON:-python}"
GOLD_ROOT="${GOLD_ROOT:-data/snapshots-dev}"
FRONTEND_DIST="${FRONTEND_DIST:-web/frontend/dist}"
CATALOG="${CATALOG:-dev_coc}"
ENVIRONMENT="${ENVIRONMENT:-dev}"
SNAPSHOTS=("$SNAPSHOT_ID")
if [ -n "${PREVIOUS_ID:-}" ] && [ "${PREVIOUS_ID}" != "$SNAPSHOT_ID" ]; then
  SNAPSHOTS+=("$PREVIOUS_ID")
fi
for id in "${SNAPSHOTS[@]}"; do
  "$PYTHON" -m web.publish --root "$GOLD_ROOT" --snapshot-id "$id" --out "$BASE_ROOT/v1-$id"
  "$PYTHON" -m web.optimize build "$BASE_ROOT/v1-$id/$id" "$BASE_ROOT/v2-$id"
  rm -r -- "$BASE_ROOT/v1-$id"
  "$PYTHON" -m web.public_views --root "$GOLD_ROOT" --snapshot-id "$id" \
    --base "$BASE_ROOT/v2-$id" --out "$BASE_ROOT/v6-$id"
  rm -r -- "$BASE_ROOT/v2-$id"
done
PREVIOUS_ARG=()
if [ -n "${PREVIOUS_ID:-}" ] && [ "${PREVIOUS_ID}" != "$SNAPSHOT_ID" ]; then
  PREVIOUS_ARG=(--previous "$BASE_ROOT/v6-$PREVIOUS_ID")
fi
RETAIN_ARG=()
if [ -n "${ACTIVE_RELEASE:-}" ] && [ -f "${ACTIVE_RELEASE}" ]; then
  RETAIN_ARG=(--retain-live "$ACTIVE_RELEASE")
elif [ -n "${RETAIN_FRONTEND:-}" ] && [ -d "${RETAIN_FRONTEND}/versions" ]; then
  RETAIN_ARG=(--retain-frontend "$RETAIN_FRONTEND")
fi
REPORT="$BASE_ROOT/stage-report.json"
"$PYTHON" -m web.dev_release --current "$BASE_ROOT/v6-$SNAPSHOT_ID" \
  "${PREVIOUS_ARG[@]}" "${RETAIN_ARG[@]}" \
  --gold-root "$GOLD_ROOT" --dist "$FRONTEND_DIST" --limit "${STAGE_LIMIT:-20000}" \
  --catalog "$CATALOG" --environment "$ENVIRONMENT" \
  --out "$DEV_STAGE" > "$REPORT"
cat "$REPORT"
