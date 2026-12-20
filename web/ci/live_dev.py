"""Read and compare the active static DEV release; this module never deploys."""

import argparse
import hashlib
import json
import re
import subprocess
from pathlib import Path
from time import sleep
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import UUID

from web.dev_release import ASSET_LIMIT, BUNDLE, CONFIG, HASH, PUBLIC, SNAPSHOT, VERSION, canonical, load
from web.ops import unchanged

import os
ORIGIN = os.environ.get("PUBLIC_ORIGIN", "https://clanreport-web-dev.clanreport.workers.dev")
WRANGLER = ("npx", "--yes", "wrangler@4.173.1")
RELEASE_MESSAGE_PREFIX = os.environ.get("RELEASE_MESSAGE_PREFIX", "DEV release sha256:")
# Backward-compatible alias
RELEASE_MESSAGE = RELEASE_MESSAGE_PREFIX
WRANGLER_CONFIG = Path(os.environ.get("WRANGLER_CONFIG", str(CONFIG)))
ASSET_REFERENCE = re.compile(
    rb"(?:[A-Za-z0-9_-]+-[A-Za-z0-9_-]+\.(?:js|css)|silkscreen-latin-[A-Za-z0-9_-]+\.woff2"
    rb"|silkscreen-OFL-[A-Za-z0-9_-]+\.txt)(?![A-Za-z0-9_.-])"
)


# Cloudflare rejects urllib's default Python-urllib user agent with HTTP 403 on every
# asset path, while curl (used by the earlier successful CI steps) succeeds. Identify
# this client explicitly; this neither bypasses a challenge nor changes permissions.
USER_AGENT = "ClanReport-DEV-Publication/1.0"
MAX_ATTEMPTS = 3

# After a successful deployment the activated Worker can briefly lead the hosted
# static assets (run 50233594560 observed the new Worker version and release
# identity next to the previous snapshot and manifest). Post-deployment
# observation therefore retries the observation only, with bounded backoff;
# the deployment itself is never repeated.
RELEASE_TUPLE = ("web_deployment", "snapshot_id", "manifest_sha256", "release_identity")
OBSERVE_ATTEMPTS = 6
OBSERVE_BACKOFF = (5, 10, 20, 30, 30)


def fetch(name, *, optional=False, revalidate=False):
    if not PUBLIC.fullmatch(name):
        raise ValueError(f"Invalid DEV asset path: {name}")
    route = "" if name == "index.html" else name
    headers = {"User-Agent": USER_AGENT, "Accept": "*/*"}
    if revalidate:
        # Supported revalidation semantics. _headers already serves current.json and
        # /versions/* as max-age=0, must-revalidate; no-cache forces a fresh response.
        headers["Cache-Control"] = "no-cache"
    request = Request(f"{ORIGIN}/{route}", headers=headers)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            with urlopen(request, timeout=30) as response:
                data = response.read(ASSET_LIMIT + 1)
            break
        except HTTPError as error:
            if optional and error.code == 404:
                return None
            if error.code < 500 or attempt == MAX_ATTEMPTS:
                raise
        except URLError:
            if attempt == MAX_ATTEMPTS:
                raise
        if attempt < MAX_ATTEMPTS:
            sleep(attempt)
    if len(data) > ASSET_LIMIT:
        raise ValueError(f"Oversize hosted DEV asset: {name}")
    if name.startswith("blobs/") and hashlib.sha256(data).hexdigest() != Path(name).stem:
        raise ValueError(f"Invalid hosted DEV blob: {name}")
    return data


def wrangler_json(*args):
    return json.loads(subprocess.check_output([*WRANGLER, *args, "--config", str(WRANGLER_CONFIG), "--json"]))


def active_version():
    versions = wrangler_json("deployments", "status")["versions"]
    if len(versions) != 1 or versions[0]["percentage"] != 100:
        raise ValueError("DEV requires a single active Worker version")
    return str(UUID(versions[0]["version_id"]))


def hosted_manifest(identifier, *, optional=False):
    data = fetch(f"versions/{identifier}.json", optional=optional, revalidate=True)
    if data is None:
        return None, None
    manifest = json.loads(data)
    if manifest["snapshot_id"] != identifier or manifest["format_version"] != VERSION:
        raise ValueError("Invalid hosted DEV manifest")
    return data, manifest


def observe():
    version = active_version()
    details = wrangler_json("versions", "view", version)
    if details["id"] != version:
        raise ValueError("Worker version details do not match deployment status")
    pointer = json.loads(fetch("current.json", revalidate=True))
    identifier = pointer["snapshot_id"]
    if pointer["format_version"] != VERSION or not re.fullmatch(SNAPSHOT, identifier):
        raise ValueError("Invalid live DEV pointer")
    data, _ = hosted_manifest(identifier)
    if hashlib.sha256(data).hexdigest() != pointer["sha256"] or active_version() != version:
        raise ValueError("Active DEV release changed or did not match its pointer")
    message = (details.get("annotations") or {}).get("workers/message") or ""
    match = re.fullmatch(re.escape(RELEASE_MESSAGE_PREFIX) + f"({HASH})(?:; gold=({SNAPSHOT}))?", message)
    if match and match[2] and match[2] != identifier:
        raise ValueError("Worker Gold snapshot annotation does not match the hosted pointer")
    return {
        "snapshot_id": identifier, "web_deployment": version, "manifest_sha256": pointer["sha256"],
        "release_identity": match[1] if match else None,
    }


def expected_release(stage_report, version=None):
    """Build the complete expected release tuple for a post-deployment observation."""
    expected = {
        "snapshot_id": stage_report["snapshot_id"],
        "manifest_sha256": stage_report["manifest_sha256"],
        "release_identity": stage_report["release_identity"],
    }
    if version:
        expected["web_deployment"] = str(UUID(version))
    return expected


def release_mismatch(expected, observed):
    """Describe every expected tuple field that differs; None when fully consistent."""
    return ", ".join(
        f"{field}={observed.get(field)!r} (expected {expected[field]!r})"
        for field in RELEASE_TUPLE
        if field in expected and observed.get(field) != expected[field]
    ) or None


def _temporary(error):
    if isinstance(error, HTTPError):
        return error.code >= 500
    return isinstance(error, (ValueError, URLError))


def observe_release(expected, *, attempts=OBSERVE_ATTEMPTS, backoff=OBSERVE_BACKOFF, observer=None):
    """Observe until the complete expected release tuple is consistent.

    Temporary mismatches and transport errors are retried with bounded
    backoff, but only the observation and verification repeat: the
    deployment is never redone, and an outdated snapshot stays rejected
    even when the Worker version or release identity already matches.
    """
    observe_once = observer or observe
    detail = "no observation completed"
    failure = None
    for attempt in range(1, attempts + 1):
        try:
            observed = observe_once()
        except (ValueError, URLError) as error:
            if not _temporary(error):
                raise
            detail = f"transient observation failure: {error}"
            failure = error
        else:
            mismatch = release_mismatch(expected, observed)
            if mismatch is None:
                if attempt > 1:
                    print(f"Hosted release consistent on observation {attempt}/{attempts}")
                return observed
            detail = f"hosted release mismatch: {mismatch}"
        if attempt < attempts:
            delay = backoff[min(attempt - 1, len(backoff) - 1)]
            print(f"Post-deployment verification mismatch (observation {attempt}/{attempts}): "
                  f"{detail}; retrying the observation in {delay}s (the deployment is not repeated)")
            sleep(delay)
    total = sum(backoff[min(attempt, len(backoff) - 1)] for attempt in range(attempts - 1))
    raise ValueError(
        "Post-deployment verification failed: the expected release tuple never became "
        f"consistent within {attempts} observations (~{total}s): "
        f"{detail}. The deployment succeeded; only the observation and verification were retried."
    ) from failure


def save_browser_fixture(observed, output, identifier):
    if identifier != observed["snapshot_id"]:
        print("Skipped saved-entry replay: the active release serves a different snapshot")
        return
    pointer = fetch("current.json", revalidate=True)
    if json.loads(pointer)["sha256"] != observed["manifest_sha256"]:
        raise ValueError("DEV pointer changed while capturing the browser fixture")
    data, _ = hosted_manifest(identifier)
    if hashlib.sha256(data).hexdigest() != observed["manifest_sha256"]:
        raise ValueError("DEV manifest changed while capturing the browser fixture")
    (output / "versions").mkdir(parents=True)
    (output / "index.html").write_bytes(fetch("index.html", revalidate=True))
    (output / "current.json").write_bytes(pointer)
    (output / "versions" / f"{identifier}.json").write_bytes(data)


class LiveAssets:
    def __init__(self, observed):
        self.observed = observed
        self.bootstrap_assets = {}

    def manifest(self, identifier):
        data, manifest = hosted_manifest(identifier, optional=identifier != self.observed["snapshot_id"])
        if identifier == self.observed["snapshot_id"] and (
            hashlib.sha256(data).hexdigest() != self.observed["manifest_sha256"]
        ):
            raise ValueError("Active manifest changed during DEV staging")
        return manifest

    def frontend_assets(self):
        # Managed releases enumerate all bundles, including generations no longer linked by the entry.
        data = fetch("frontend-assets.json", optional=not self.observed["release_identity"], revalidate=True)
        if data is not None:
            names = json.loads(data)
            if not isinstance(names, list) or not all(isinstance(n, str) and BUNDLE.fullmatch(n) for n in names):
                raise ValueError("Invalid hosted DEV frontend inventory")
            return sorted(set(names))

        # Bootstrap the existing release from its entry and the static Vite bundle references.
        pending = [fetch("index.html", revalidate=True)]
        while pending:
            for match in ASSET_REFERENCE.findall(pending.pop()):
                name = f"assets/{match.decode()}"
                if name not in self.bootstrap_assets:
                    contents = fetch(name)
                    self.bootstrap_assets[name] = contents
                    if name.endswith((".js", ".css")):
                        pending.append(contents)
            if len(self.bootstrap_assets) > 200:
                raise ValueError("Unexpected number of legacy DEV frontend assets")
        if not self.bootstrap_assets:
            raise ValueError("No entry bundles found in the legacy DEV release")
        return sorted(self.bootstrap_assets)

    def copy(self, name, stage):
        target = stage / name
        prior = self.bootstrap_assets.get(name)
        if not target.exists():
            target.write_bytes(prior if prior is not None else fetch(name))
        elif prior is not None and target.read_bytes() != prior:
            raise ValueError(f"Two frontend generations disagree about {name}")
        return target


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--before", type=Path)
    parser.add_argument("--stage-report", type=Path)
    parser.add_argument("--github-output", type=Path)
    parser.add_argument("--verify-global", action="store_true")
    parser.add_argument("--post-deploy", action="store_true",
                        help="Require the observed tuple to match --stage-report, retried with bounded backoff")
    parser.add_argument("--expect-version", help="Also require this active Worker version (implies --post-deploy)")
    args = parser.parse_args()
    if args.expect_version and not args.post_deploy:
        parser.error("--expect-version requires --post-deploy")
    if args.post_deploy:
        if not args.stage_report:
            parser.error("--post-deploy requires --stage-report")
        expected = expected_release(load(args.stage_report), args.expect_version)
        current = observe_release(expected)
        print("Post-deployment observation matched the complete expected release tuple: "
              f"worker {current['web_deployment']}, snapshot {current['snapshot_id']}, "
              f"manifest {current['manifest_sha256']}, identity {current['release_identity']}")
    else:
        current = observe()
    if args.before and current != load(args.before):
        raise ValueError("Active release changed since the initial observation")
    if args.verify_global:
        if not current["release_identity"]:
            raise ValueError("Active Worker has no managed release identity")
        data, manifest = hosted_manifest(current["snapshot_id"])
        if hashlib.sha256(data).hexdigest() != current["manifest_sha256"]:
            raise ValueError("Hosted manifest changed during verification")
        fetch(f"blobs/{manifest['global']}.json")
        if active_version() != current["web_deployment"]:
            raise ValueError("Active Worker changed during verification")
    args.output.write_bytes(canonical(current))
    if args.github_output:
        with args.github_output.open("a", encoding="utf-8") as stream:
            print(f"unchanged={str(unchanged(load(args.stage_report), current)).lower()}", file=stream)
