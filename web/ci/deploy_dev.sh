#!/usr/bin/env bash
# Deploy only the validated DEV stage to the isolated Worker.
set -euo pipefail
: "${DEV_STAGE:?}" "${CLOUDFLARE_API_TOKEN:?}" "${CLOUDFLARE_ACCOUNT_ID:?}"
CFG=web/cloudflare/wrangler.dev.jsonc
export CI=1 WRANGLER_SEND_METRICS=false WRANGLER_HIDE_BANNER=true
npx --yes wrangler@4.173.1 deploy --config "$CFG" --assets "$DEV_STAGE" --no-autoconfig \
  --message "Automated DEV publication ${SNAPSHOT_ID:?}" | tee /tmp/wrangler-dev.log
VERSION=$(sed -n 's/.*Current Version ID: //p' /tmp/wrangler-dev.log | tail -1)
echo "WEB_DEPLOYMENT=$VERSION" >> "${GITHUB_OUTPUT:-/dev/null}"
echo "WEB_DEPLOYMENT=$VERSION"
