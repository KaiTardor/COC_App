#!/usr/bin/env bash
# Verify the deployed pointer, retained manifests, and representative data.
set -euo pipefail
: "${DEV_STAGE:?}" "${SNAPSHOT_ID:?}"
ORIGIN=https://clanreport-web-dev.clanreport.workers.dev
ENTRY=$(sed -n 's/.*src="\(\/assets\/index-[^"]*\.js\)".*/\1/p' "$DEV_STAGE/index.html")
[ -n "$ENTRY" ] || { echo "No entry asset"; exit 1; }
for attempt in $(seq 1 12); do
  if curl -fsS --max-time 15 "$ORIGIN$ENTRY" | cmp -s "$DEV_STAGE$ENTRY" - &&
     curl -fsS --max-time 15 "$ORIGIN/current.json" | cmp -s "$DEV_STAGE/current.json" -; then
    ready=true
    break
  fi
  echo "Waiting for hosted DEV release (attempt $attempt)"
  sleep 10
done
[ "${ready:-}" = true ] || { echo "Hosted DEV release did not match the stage"; exit 1; }
for manifest in "$DEV_STAGE"/versions/*.json; do
  curl -fsS --max-time 15 "$ORIGIN/versions/${manifest##*/}" | cmp "$manifest" -
  global=$(python -c 'import json, sys; print(json.load(open(sys.argv[1]))["global"])' "$manifest")
  curl -fsS --max-time 15 "$ORIGIN/blobs/$global.json" | cmp "$DEV_STAGE/blobs/$global.json" -
  echo "Verified hosted manifest and global blob: ${manifest##*/}"
done
echo "Hosted entry and snapshot pointer verified: $SNAPSHOT_ID"
echo "VERIFY_OK=true" >> "${GITHUB_OUTPUT:-/dev/null}"
