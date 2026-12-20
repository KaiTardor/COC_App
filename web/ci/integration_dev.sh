#!/usr/bin/env bash
# Validate the staged release and rebuild with the same Gold inputs. Never deploys.
set -euo pipefail
: "${BASE_ROOT:?}" "${DEV_STAGE:?}" "${GOLD_ROOT:?}" "${SNAPSHOT_ID:?}" "${PREVIOUS_ID:?}" "${ACTIVE_RELEASE:?}"
cd "${GITHUB_WORKSPACE:?}"
python -m web.v3_oracle "$GOLD_ROOT/$SNAPSHOT_ID" "$BASE_ROOT/rankings.json"
python -m web.verify_public_views "$GOLD_ROOT/$SNAPSHOT_ID" \
  "$BASE_ROOT/v6-$SNAPSHOT_ID" "$BASE_ROOT/views.json" > "$BASE_ROOT/views-check.log"
python - "$ACTIVE_RELEASE" "$BASE_ROOT/retained-browser" "$SNAPSHOT_ID" <<'PY'
import sys
from pathlib import Path
from web.ci.live_dev import save_browser_fixture
from web.dev_release import load

before, output, snapshot = sys.argv[1:]
save_browser_fixture(load(Path(before)), Path(output), snapshot)
PY
(
  python -m web.lab_server --site "$DEV_STAGE" --dist "$DEV_STAGE" &
  server=$!
  trap 'kill "$server" 2>/dev/null || true' EXIT
  export CLAN_SITE="$DEV_STAGE" CLAN_ORACLE="$BASE_ROOT/rankings.json" CLAN_VIEWS_ORACLE="$BASE_ROOT/views.json"
  export CLAN_LAB_URL=http://127.0.0.1:4173
  if [ -f "$BASE_ROOT/retained-browser/current.json" ]; then
    export CLAN_RETAINED_SITE="$BASE_ROOT/retained-browser"
  fi
  # Basic publication smoke by default; full suite only when explicitly requested.
  # Optional probes (idle/visual/lab .mjs) and env-gated benchmark stay out.
  TEST_SCOPE="${TEST_SCOPE:-smoke}"
  case "$TEST_SCOPE" in
    smoke)
      SPECS=(serving.spec.ts recovery.spec.ts)
      ;;
    full)
      SPECS=(serving.spec.ts phase5.spec.ts phase6a.spec.ts phase6b.spec.ts recovery.spec.ts war-results.spec.ts)
      ;;
    *)
      echo "Unknown TEST_SCOPE: $TEST_SCOPE" >&2
      exit 1
      ;;
  esac
  PLAYWRIGHT_JSON_OUTPUT_FILE="$BASE_ROOT/playwright-integration.json" \
    npm test --prefix web/frontend -- "${SPECS[@]}" \
      --trace retain-on-failure --reporter=list,json --output "$BASE_ROOT/playwright"
)
CLAN_LAB_URL=https://clanreport-web-dev.clanreport.workers.dev \
  PLAYWRIGHT_JSON_OUTPUT_FILE="$BASE_ROOT/playwright-hosted.json" \
    npm test --prefix web/frontend -- hosted.spec.ts \
      --trace retain-on-failure --reporter=list,json --output "$BASE_ROOT/playwright-hosted"

TEST_SCOPE="${TEST_SCOPE:-smoke}"
if [[ "$TEST_SCOPE" == "full" ]]; then
  mv -- "$BASE_ROOT/stage-report.json" "$BASE_ROOT/first-stage-report.json"
  rm -r -- "$DEV_STAGE" "$BASE_ROOT/v6-$SNAPSHOT_ID" "$BASE_ROOT/v6-$PREVIOUS_ID"
  PYTHONHASHSEED=97 bash web/ci/stage_dev.sh > "$BASE_ROOT/repeat-build.log"
  python - "$BASE_ROOT" <<'PY'
import sys
from pathlib import Path
from web.dev_release import load

root = Path(sys.argv[1])
first, second = (load(root / name) for name in ("first-stage-report.json", "stage-report.json"))
for field in ("release_identity", "manifest_sha256", "paths", "raw", "retained"):
    if first[field] != second[field]:
        raise SystemExit(f"Determinism failed for {field}: {first[field]} != {second[field]}")
print(f"Independent restage matched all {first['paths']} paths: {first['release_identity']}")
print(f"Active manifest SHA-256: {first['manifest_sha256']}")
PY
else
  python - "$BASE_ROOT/stage-report.json" <<'PY'
import json, sys
report = json.load(open(sys.argv[1]))
print(f"Smoke validation: determinism restage skipped (scope=smoke). Release: {report['release_identity']}")
print(f"Active manifest SHA-256: {report['manifest_sha256']}")
PY
fi
echo "VERIFY_OK=true" >> "${GITHUB_OUTPUT:?}"
