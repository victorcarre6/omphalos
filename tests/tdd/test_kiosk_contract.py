import io
import json
import unittest
from email.message import Message
from unittest.mock import MagicMock, Mock, patch

from backend import server


class KioskContractTests(unittest.TestCase):
    def setUp(self):
        self.handler = server.Handler.__new__(server.Handler)
        self.handler.path = "/api/kiosk"
        self.handler.headers = Message()
        self.handler.headers["Content-Type"] = "application/json"
        body = b'{"view":"health"}'
        self.handler.headers["Content-Length"] = str(len(body))
        self.handler.rfile = io.BytesIO(body)
        self.handler._json = Mock()
        self.enterContext(
            patch.object(server, "KIOSK_CONTROL_URL", "http://kiosk.test")
        )
        self.enterContext(patch.object(server, "KIOSK_CONTROL_TOKEN", "test-token"))

    def test_switch_uses_own_budget(self):
        with patch.object(server.urllib.request, "urlopen") as open_url:
            open_url.return_value.__enter__.return_value.read.return_value = (
                b'{"view":"health"}'
            )
            self.handler.do_POST()
        self.handler._json.assert_called_once_with({"view": "health"})
        self.assertGreater(open_url.call_args.kwargs["timeout"], server.PROBE_TIMEOUT)

    def test_timeout_reconciles_switch_that_finishes_after_proxy_deadline(self):
        def controller(request, **_kwargs):
            if request.get_method() == "POST":
                raise TimeoutError("proxy deadline")
            response = MagicMock()
            response.__enter__.return_value.read.return_value = b'{"view":"health"}'
            return response

        with patch.object(
            server.urllib.request, "urlopen", side_effect=controller
        ) as open_url:
            self.handler.do_POST()
        methods = [call.args[0].get_method() for call in open_url.call_args_list]
        self.assertEqual(methods, ["POST", "GET"])
        self.handler._json.assert_called_once_with({"view": "health"})

    def test_timeout_reports_observed_view_when_switch_has_yet_to_finish(self):
        response = MagicMock()
        response.__enter__.return_value.read.return_value = b'{"view":"live"}'
        timeout = server.urllib.error.URLError(TimeoutError("proxy deadline"))
        with patch.object(
            server.urllib.request, "urlopen", side_effect=[timeout, response]
        ):
            self.handler.do_POST()
        payload = self.handler._json.call_args.args[0]
        self.assertEqual(payload["view"], "live")
        self.assertEqual(self.handler._json.call_args.kwargs["status"], 504)

    def test_controller_failure_is_reported_as_bad_gateway(self):
        error = server.urllib.error.HTTPError(
            "http://kiosk.test/view", 502, "builder failed", {}, None
        )
        with patch.object(server.urllib.request, "urlopen", side_effect=error):
            self.handler.do_POST()
        payload = self.handler._json.call_args.args[0]
        self.assertIn("builder failed", payload["error"])
        self.assertEqual(self.handler._json.call_args.kwargs["status"], 502)
