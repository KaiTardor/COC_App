#!/usr/bin/env bash
# Verify the deployed pointer, retained manifests, and representative data.
set -euo pipefail
: "${DEV_STAGE:?}" "${SNAPSHOT_ID:?}"
ORIGIN="${PUBLIC_ORIGIN:-https://dev.clanreport.workers.dev}"
ENTRY=$(sed -n 's/.*src="\(\/assets\/index-[^"]*\.js\)".*/\1/p' "$DEV_STAGE/index.html")
[ -n "$ENTRY" ] || { echo "No entry asset"; exit 1; }
compare() {
  curl -fsS --max-time 15 "$ORIGIN$1" | cmp -s "$DEV_STAGE$2" -
}

verify_seo() {
  compare /robots.txt /robots.txt || return 1
  if [ -f "$DEV_STAGE/sitemap.xml" ]; then
    compare /sitemap.xml /sitemap.xml || return 1
    for route in /clanes /jugadores /cwl /rankings /estadisticas /proyecto; do
      compare "$route" "$route.html" || return 1
    done
    # The SPA must still serve a direct profile URL; the fallback remains noindex.
    compare /clan/%23200 /seo-fallback.html || return 1
    compare /player/%23200 /seo-fallback.html || return 1
    for route in / /clanes /jugadores /cwl /rankings /estadisticas /proyecto; do
      headers=$(curl -fsS --max-time 15 -D - -o /dev/null "$ORIGIN$route") || return 1
      if grep -qi '^x-robots-tag:.*noindex' <<< "$headers"; then return 1; fi
    done
  else
    headers=$(curl -fsS --max-time 15 -D - -o /dev/null "$ORIGIN/") || return 1
    grep -qi '^x-robots-tag:.*noindex' <<< "$headers" || return 1
  fi
}

verify() {
  compare / /index.html && compare "$ENTRY" "$ENTRY" &&
    compare /current.json /current.json && compare /frontend-assets.json /frontend-assets.json || return 1
  verify_seo || return 1
  for manifest in "$DEV_STAGE"/versions/*.json; do
    path="/versions/${manifest##*/}"
    compare "$path" "$path" || return 1
    global=$(python -c 'import json, sys; print(json.load(open(sys.argv[1]))["global"])' "$manifest") || return 1
    compare "/blobs/$global.json" "/blobs/$global.json" || return 1
  done
}

for attempt in $(seq 1 12); do
  if verify; then
    echo "Hosted entry, inventories, retained manifests and global blobs verified: $SNAPSHOT_ID"
    echo "VERIFY_OK=true" >> "${GITHUB_OUTPUT:-/dev/null}"
    exit 0
  fi
  hosted=$(curl -fsS --max-time 15 "$ORIGIN/current.json" 2>/dev/null \
    | python -c 'import json, sys; print(json.load(sys.stdin).get("snapshot_id"))' 2>/dev/null || echo unreachable)
  echo "Waiting for hosted release (attempt $attempt): hosted pointer $hosted, expected $SNAPSHOT_ID"
  sleep 10
done
echo "Post-deployment hosted verification mismatch: assets never matched the staged release after 12 attempts (the deployment itself succeeded; only verification was retried)" >&2
exit 1
