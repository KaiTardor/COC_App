#!/usr/bin/env bash
# Wait until the deployed entry asset is served, then verify the pointer.
set -euo pipefail
: "${DEV_STAGE:?}" "${SNAPSHOT_ID:?}"
ORIGIN=https://clanreport-web-dev.clanreport.workers.dev
ENTRY=$(sed -n 's/.*src="\(\/assets\/index-[^"]*\.js\)".*/\1/p' "$DEV_STAGE/index.html")
[ -n "$ENTRY" ] || { echo "No entry asset"; exit 1; }
for attempt in $(seq 1 12); do
  code=$(curl -sS -o /dev/null -w '%{http_code}' --max-time 15 "$ORIGIN$ENTRY")
  [ "$code" = 200 ] && break
  echo "Entry $ENTRY returned $code (attempt $attempt)"; sleep 10
done
[ "$code" = 200 ] || { echo "Entry asset never became available"; exit 1; }
curl -fsS --max-time 15 "$ORIGIN/current.json" | tee /tmp/current.json
grep -q "\"$SNAPSHOT_ID\"" /tmp/current.json
echo "Hosted entry and snapshot pointer verified"
echo "VERIFY_OK=true" >> "${GITHUB_OUTPUT:-/dev/null}"
