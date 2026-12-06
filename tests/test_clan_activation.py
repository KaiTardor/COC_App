import unittest
from unittest.mock import Mock, patch

import requests
from streamlit.testing.v1 import AppTest

from app.services.activation import activate_clan


TAG = "#2002CYRY8"
URL = "https://coc-activation-dev.clanreport.workers.dev/activate"
TOKEN = "mock-dev-token"


def response(code, body):
    return Mock(status_code=code, json=Mock(return_value=body))


class ClanActivationTests(unittest.TestCase):
    @patch("app.services.activation.requests.post")
    def test_insecure_or_malformed_endpoint_never_receives_token(self, post):
        for endpoint in ("http://example.test/activate", "https://[invalid", "https://user@example.test/activate"):
            with self.subTest(endpoint=endpoint):
                self.assertEqual(activate_clan(endpoint, TOKEN, TAG).status, "retry")
        post.assert_not_called()

    @patch("app.services.activation.requests.post")
    def test_worker_response_contract(self, post):
        for code, body, expected in (
            (200, {"status": "active"}, "active"),
            (404, {"status": "not_found"}, "not_found"),
            (503, {"status": "retry"}, "retry"),
            (500, {"status": "active"}, "retry"),
            (200, [], "retry"),
        ):
            with self.subTest(code=code, body=body):
                post.return_value = response(code, body)
                self.assertEqual(activate_clan(URL, TOKEN, TAG).status, expected)
        post.assert_called_with(
            URL, json={"clan_tag": TAG}, headers={"Authorization": f"Bearer {TOKEN}"},
            timeout=50, allow_redirects=False,
        )
        post.return_value.json.side_effect = ValueError
        self.assertEqual(activate_clan(URL, TOKEN, TAG).status, "retry")
        post.side_effect = requests.Timeout
        self.assertEqual(activate_clan(URL, TOKEN, TAG).status, "retry")

    @patch("app.services.activation.requests.post")
    def test_expiry_only_uses_a_timestamp_supplied_by_dev(self, post):
        post.return_value = response(200, {"status": "active"})
        self.assertIsNone(activate_clan(URL, TOKEN, TAG).tracking_until)
        post.return_value = response(200, {"status": "active", "tracking_until": "2027-01-02T13:00:00+01:00"})
        expiry = activate_clan(URL, TOKEN, TAG).tracking_until
        self.assertEqual(expiry.isoformat(), "2027-01-02T12:00:00+00:00")

    @patch("app.services.activation.requests.post")
    def test_only_clicks_send_requests_and_reruns_keep_result(self, post):
        post.side_effect = [response(200, {"status": "active"}), response(200, {"status": "active"})]
        app = AppTest.from_string(
            f"from app.activation_ui import activation_panel\nactivation_panel({TAG!r})",
            default_timeout=15,
        )
        app.secrets["COC_ACTIVATION_URL"] = URL
        app.secrets["COC_ACTIVATION_TOKEN"] = TOKEN
        app.run()
        post.assert_not_called()
        app.button[0].click().run()
        self.assertEqual(app.success[0].value, "Seguimiento activo")
        app.run()
        self.assertEqual(app.success[0].value, "Seguimiento activo")
        post.assert_called_once()
        app.button[0].click().run()
        self.assertEqual(app.success[0].value, "Seguimiento activo")
        self.assertEqual(post.call_count, 2)

    @patch("app.services.activation.requests.post")
    def test_missing_token_never_sends_request(self, post):
        app = AppTest.from_string(
            f"from app.activation_ui import activation_panel\nactivation_panel({TAG!r})",
            default_timeout=15,
        )
        app.secrets["COC_ACTIVATION_URL"] = URL
        app.run().button[0].click().run()
        self.assertEqual(app.warning[0].value, "No se pudo completar la activación. Inténtalo de nuevo")
        post.assert_not_called()
