#!/usr/bin/env bash
# Deploy only the validated stage to the isolated Worker.
set -euo pipefail
EXPECTED_WORKFLOW="${EXPECTED_WORKFLOW:-web-publication-dev}"
EXPECTED_REF="${EXPECTED_REF:-refs/heads/feat/publication-efficiency}"
if [[ "${GITHUB_ACTIONS:-}" != true ||
      "${GITHUB_REF:-}" != "$EXPECTED_REF" ||
      "${GITHUB_WORKFLOW:-}" != "$EXPECTED_WORKFLOW" ]]; then
  echo "Deployment requires the protected $EXPECTED_WORKFLOW workflow on $EXPECTED_REF" >&2
  exit 1
fi
: "${DEV_STAGE:?}" "${BASE_ROOT:?}" "${CLOUDFLARE_API_TOKEN:?}" "${CLOUDFLARE_ACCOUNT_ID:?}"
CFG="${WRANGLER_CONFIG:-web/cloudflare/wrangler.dev.jsonc}"
RELEASE_PREFIX="${RELEASE_MESSAGE_PREFIX:-DEV release sha256:}"
export CI=1 WRANGLER_SEND_METRICS=false WRANGLER_HIDE_BANNER=true
if [ -n "${GITHUB_ENV:-}" ]; then
  echo "DEPLOY_START=$(date +%s)" >> "$GITHUB_ENV"
  trap 'echo "DEPLOY_END=$(date +%s)" >> "$GITHUB_ENV"' EXIT
fi
IDENTITY=$(python -c 'import json, sys; print(json.load(open(sys.argv[1]))["release_identity"])' "$BASE_ROOT/stage-report.json")
SNAPSHOT=$(python -c 'import json, sys; print(json.load(open(sys.argv[1]))["snapshot_id"])' "$BASE_ROOT/stage-report.json")
[[ "$IDENTITY" =~ ^[0-9a-f]{64}$ ]]
[[ "$SNAPSHOT" =~ ^[0-9]{8}T[0-9]{6}Z-[a-f0-9]{8}$ ]]
LOG="$BASE_ROOT/wrangler-deploy.log"
npx --yes wrangler@4.173.1 deploy --config "$CFG" --assets "$DEV_STAGE" --no-autoconfig \
  --message "${RELEASE_PREFIX}${IDENTITY}; gold=${SNAPSHOT}" | tee "$LOG"
VERSION=$(sed -n 's/.*Current Version ID: //p' "$LOG" | tail -1)
[[ "$VERSION" =~ ^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$ ]] || {
  echo "Wrangler did not report a version ID" >&2
  exit 1
}
echo "WEB_DEPLOYMENT=$VERSION" >> "${GITHUB_OUTPUT:-/dev/null}"
echo "WEB_DEPLOYMENT=$VERSION"
