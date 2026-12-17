#!/usr/bin/env bash
# Deploy only the validated DEV stage to the isolated Worker.
set -euo pipefail
if [[ "${GITHUB_ACTIONS:-}" != true ||
      "${GITHUB_REF:-}" != refs/heads/experiment/web-serving-poc ||
      "${GITHUB_WORKFLOW:-}" != web-publication-dev ]]; then
  echo "DEV deployment requires the protected web-publication-dev workflow" >&2
  exit 1
fi
: "${DEV_STAGE:?}" "${BASE_ROOT:?}" "${CLOUDFLARE_API_TOKEN:?}" "${CLOUDFLARE_ACCOUNT_ID:?}"
CFG=web/cloudflare/wrangler.dev.jsonc
export CI=1 WRANGLER_SEND_METRICS=false WRANGLER_HIDE_BANNER=true
if [ -n "${GITHUB_ENV:-}" ]; then
  echo "DEPLOY_START=$(date +%s)" >> "$GITHUB_ENV"
  trap 'echo "DEPLOY_END=$(date +%s)" >> "$GITHUB_ENV"' EXIT
fi
IDENTITY=$(python -c 'import json, sys; print(json.load(open(sys.argv[1]))["release_identity"])' "$BASE_ROOT/stage-report.json")
[[ "$IDENTITY" =~ ^[0-9a-f]{64}$ ]]
LOG="$BASE_ROOT/wrangler-dev.log"
npx --yes wrangler@4.173.1 deploy --config "$CFG" --assets "$DEV_STAGE" --no-autoconfig \
  --message "DEV release sha256:$IDENTITY" | tee "$LOG"
VERSION=$(sed -n 's/.*Current Version ID: //p' "$LOG" | tail -1)
[[ "$VERSION" =~ ^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$ ]] || {
  echo "Wrangler did not report a DEV version ID" >&2
  exit 1
}
echo "WEB_DEPLOYMENT=$VERSION" >> "${GITHUB_OUTPUT:-/dev/null}"
echo "WEB_DEPLOYMENT=$VERSION"
