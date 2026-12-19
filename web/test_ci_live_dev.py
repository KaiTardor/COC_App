"""Mocked HTTP tests for the active DEV release observer."""

import hashlib
import io
import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.error import HTTPError, URLError

from web.ci import live_dev

SNAPSHOT = "20261216T215650Z-83124ce0"
VERSION = "77fc965b-2845-4b79-b8a2-ded49b6ee8dd"
# Shapes taken from the failed publication run 50233594560: the deployment
# activated a new Worker version while the hosted pointer still served the
# previous snapshot.
NEW_VERSION = "ae1b8239-455f-4bb6-b87b-b123a22bf3c1"
OLD_VERSION = "e70d30bf-f5a8-4481-8d7f-ddad26d65bad"
OLD_SNAPSHOT = "20261217T191131Z-023278c1"


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def http_error(code):
    return HTTPError(live_dev.ORIGIN + "/current.json", code, "error", hdrs=None, fp=None)


class FetchTest(unittest.TestCase):
    def test_success_sends_identifying_headers_and_revalidation(self):
        with patch("web.ci.live_dev.urlopen", return_value=Response(b'{"ok":true}')) as open_url:
            data = live_dev.fetch("current.json", revalidate=True)
        self.assertEqual(data, b'{"ok":true}')
        request = open_url.call_args.args[0]
        self.assertEqual(request.get_header("User-agent"), live_dev.USER_AGENT)
        self.assertNotIn("Python-urllib", request.get_header("User-agent"))
        self.assertEqual(request.get_header("Cache-control"), "no-cache")
        self.assertNotIn("publication-check", request.full_url)

    def test_forbidden_is_not_retried_or_swallowed(self):
        with patch("web.ci.live_dev.urlopen", side_effect=http_error(403)) as open_url:
            with self.assertRaisesRegex(HTTPError, "403"):
                live_dev.fetch("current.json", revalidate=True)
        self.assertEqual(open_url.call_count, 1)

    def test_transient_failure_is_retried(self):
        with patch("web.ci.live_dev.urlopen",
                   side_effect=[URLError("connection reset"), Response(b"{}")]) as open_url, \
             patch("web.ci.live_dev.sleep"):
            self.assertEqual(live_dev.fetch("current.json", revalidate=True), b"{}")
        self.assertEqual(open_url.call_count, 2)

    def test_server_error_exhausts_attempts(self):
        with patch("web.ci.live_dev.urlopen", side_effect=http_error(503)) as open_url, \
             patch("web.ci.live_dev.sleep"):
            with self.assertRaisesRegex(HTTPError, "503"):
                live_dev.fetch("current.json")
        self.assertEqual(open_url.call_count, live_dev.MAX_ATTEMPTS)

    def test_missing_optional_asset_returns_none(self):
        with patch("web.ci.live_dev.urlopen", side_effect=http_error(404)):
            self.assertIsNone(live_dev.fetch("frontend-assets.json", optional=True))

    def test_blob_content_must_match_its_address(self):
        address = hashlib.sha256(b"expected").hexdigest()
        with patch("web.ci.live_dev.urlopen", return_value=Response(b"actual")):
            with self.assertRaisesRegex(ValueError, "Invalid hosted DEV blob"):
                live_dev.fetch(f"blobs/{address}.json")


class ObserveTest(unittest.TestCase):
    def test_version_queries_use_the_selected_worker_config(self):
        config = Path("web/cloudflare/wrangler.pro.jsonc")
        with patch.object(live_dev, "WRANGLER_CONFIG", config), \
             patch.object(live_dev.subprocess, "check_output",
                          side_effect=[b'{"versions":[{"percentage":100,"version_id":"'
                                       + VERSION.encode() + b'"}]}', b"{}"]) as run:
            self.assertEqual(live_dev.active_version(), VERSION)
            live_dev.wrangler_json("versions", "view", VERSION)
        for call in run.call_args_list:
            self.assertEqual(call.args[0][-3:], ["--config", str(config), "--json"])

    def test_pointer_hash_mismatch_is_rejected(self):
        manifest = {"snapshot_id": SNAPSHOT, "format_version": 2}
        pointer = {"format_version": 2, "snapshot_id": SNAPSHOT, "sha256": "0" * 64}
        responses = {
            "current.json": json.dumps(pointer).encode(),
            f"versions/{SNAPSHOT}.json": json.dumps(manifest).encode(),
        }
        with patch("web.ci.live_dev.active_version", return_value=VERSION), \
             patch("web.ci.live_dev.wrangler_json",
                   return_value={"id": VERSION, "annotations": {}}), \
             patch("web.ci.live_dev.fetch", side_effect=lambda name, **_: responses[name]):
            with self.assertRaisesRegex(ValueError, "did not match its pointer"):
                live_dev.observe()

    def test_matching_pointer_and_version_are_accepted(self):
        manifest = {"snapshot_id": SNAPSHOT, "format_version": 2}
        manifest_bytes = json.dumps(manifest).encode()
        pointer = {"format_version": 2, "snapshot_id": SNAPSHOT,
                   "sha256": hashlib.sha256(manifest_bytes).hexdigest()}
        responses = {
            "current.json": json.dumps(pointer).encode(),
            f"versions/{SNAPSHOT}.json": manifest_bytes,
        }
        annotations = {"workers/message": f"DEV release sha256:{'a' * 64}"}
        with patch("web.ci.live_dev.active_version", return_value=VERSION), \
             patch("web.ci.live_dev.wrangler_json", return_value={"id": VERSION, "annotations": annotations}), \
             patch("web.ci.live_dev.fetch", side_effect=lambda name, **_: responses[name]):
            observed = live_dev.observe()
            annotations["workers/message"] += f"; gold={SNAPSHOT}"
            self.assertEqual(live_dev.observe(), observed)
            annotations["workers/message"] = f"DEV release sha256:{'a' * 64}; gold=20261201T000000Z-12345678"
            with self.assertRaisesRegex(ValueError, "Gold snapshot annotation"):
                live_dev.observe()
        self.assertEqual(observed["web_deployment"], VERSION)
        self.assertEqual(observed["release_identity"], "a" * 64)


class PostDeployObservationTest(unittest.TestCase):
    """Regression for run 50233594560: the Worker activated before the hosted
    static assets converged, so one observation saw the new Worker version and
    release identity next to the previous snapshot and manifest."""

    def setUp(self):
        self.stage = {"snapshot_id": SNAPSHOT, "manifest_sha256": "2" * 64,
                      "release_identity": "3" * 64}
        self.expected = live_dev.expected_release(self.stage, NEW_VERSION)
        self.consistent = {"web_deployment": NEW_VERSION, "snapshot_id": SNAPSHOT,
                           "manifest_sha256": "2" * 64, "release_identity": "3" * 64}
        # The Worker already announced the new release identity, but current.json
        # and the hosted manifest still describe the previous snapshot.
        self.stale_pointer = {**self.consistent, "snapshot_id": OLD_SNAPSHOT,
                              "manifest_sha256": "1" * 64}

    def test_new_worker_version_with_old_hosted_pointer_is_rejected(self):
        observer = Mock(return_value=self.stale_pointer)
        with patch("web.ci.live_dev.sleep"):
            with self.assertRaisesRegex(ValueError, "Post-deployment verification") as caught:
                live_dev.observe_release(self.expected, attempts=3, observer=observer)
        self.assertEqual(observer.call_count, 3)
        message = str(caught.exception)
        self.assertIn(OLD_SNAPSHOT, message)
        self.assertIn(SNAPSHOT, message)
        # A matching Worker version and release identity must not mask the
        # outdated snapshot and manifest.
        self.assertEqual(self.stale_pointer["web_deployment"],
                         self.expected["web_deployment"])
        self.assertEqual(self.stale_pointer["release_identity"],
                         self.expected["release_identity"])

    def test_eventual_consistency_on_a_subsequent_observation(self):
        observer = Mock(side_effect=[self.stale_pointer, self.consistent])
        with patch("web.ci.live_dev.sleep") as backoff:
            observed = live_dev.observe_release(self.expected, attempts=3, observer=observer)
        self.assertEqual(observed, self.consistent)
        self.assertEqual(observer.call_count, 2)
        backoff.assert_called_once_with(live_dev.OBSERVE_BACKOFF[0])

    def test_persistent_inconsistency_fails_at_the_timeout(self):
        observer = Mock(return_value=self.stale_pointer)
        with patch("web.ci.live_dev.sleep") as backoff:
            with self.assertRaisesRegex(ValueError, "never became consistent") as caught:
                live_dev.observe_release(self.expected, attempts=4, observer=observer)
        self.assertEqual(observer.call_count, 4)
        self.assertEqual(backoff.call_count, 3)
        message = str(caught.exception)
        self.assertIn("Post-deployment verification", message)
        self.assertIn("The deployment succeeded", message)

    def test_release_tuple_requires_the_worker_version(self):
        observed = {**self.consistent, "web_deployment": OLD_VERSION}
        mismatch = live_dev.release_mismatch(self.expected, observed)
        self.assertIsNotNone(mismatch)
        self.assertIn("web_deployment", mismatch)
        self.assertIsNone(live_dev.release_mismatch(self.expected, self.consistent))


if __name__ == "__main__":
    unittest.main()
