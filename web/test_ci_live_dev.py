"""Mocked HTTP tests for the active DEV release observer."""

import hashlib
import io
import json
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from web.ci import live_dev

SNAPSHOT = "20261216T215650Z-83124ce0"
VERSION = "77fc965b-2845-4b79-b8a2-ded49b6ee8dd"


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
        with patch("web.ci.live_dev.active_version", return_value=VERSION), \
             patch("web.ci.live_dev.wrangler_json",
                   return_value={"id": VERSION, "annotations": {"workers/message":
                              f"DEV release sha256:{'a' * 64}"}}), \
             patch("web.ci.live_dev.fetch", side_effect=lambda name, **_: responses[name]):
            observed = live_dev.observe()
        self.assertEqual(observed["web_deployment"], VERSION)
        self.assertEqual(observed["release_identity"], "a" * 64)


if __name__ == "__main__":
    unittest.main()
