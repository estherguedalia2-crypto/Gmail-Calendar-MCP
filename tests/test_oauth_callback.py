import io
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

from gmail_calendar.oauth_callback import AUTH_ENDPOINT, CallbackHandler, capture_code


class CallbackTests(unittest.TestCase):
    def handle(self, target, *, host="127.0.0.1:54321", now=100):
        request = Mock()
        message = f"GET {target} HTTP/1.1\r\nHost: {host}\r\n\r\n"
        request.makefile.return_value = io.BytesIO(message.encode("ascii"))
        server = SimpleNamespace(
            deadline=110, server_port=54321, oauth_state="fixture-state",
            code=None, finished=False,
        )
        with patch("gmail_calendar.oauth_callback.time.monotonic", return_value=now):
            CallbackHandler(request, ("127.0.0.1", 12345), server)
        response = b"".join(call.args[0] for call in request.sendall.call_args_list)
        self.assertNotIn(b"fixture-code", response)
        self.assertNotIn(b"fixture-state", response)
        return server, response

    def test_accepts_matching_state_once_per_loop(self):
        server, response = self.handle("/oauth/callback?state=fixture-state&code=fixture-code")
        self.assertIn(b" 200 ", response.splitlines()[0])
        self.assertIn(b"Cache-Control: no-store", response)
        self.assertTrue(server.finished)
        self.assertEqual(server.code, "fixture-code")

    def test_denied_consent_finishes_without_a_code(self):
        server, response = self.handle("/oauth/callback?state=fixture-state&error=access_denied")
        self.assertIn(b" 200 ", response.splitlines()[0])
        self.assertTrue(server.finished)
        self.assertIsNone(server.code)

    def test_invalid_state_malformed_request_and_expired_callback(self):
        cases = (
            ("/oauth/callback?state=wrong&code=fixture-code", "127.0.0.1:54321", 100),
            ("/oauth/callback?state=fixture-state&state=wrong&code=fixture-code", "127.0.0.1:54321", 100),
            ("/oauth/callback?state=fixture-state&code=fixture-code&code=duplicate", "127.0.0.1:54321", 100),
            ("/oauth/callback?state=fixture-state&code=", "127.0.0.1:54321", 100),
            ("/oauth/callback?state=fixture-state&code=fixture-code&code=", "127.0.0.1:54321", 100),
            ("/oauth/callback?state=fixture-state&error=", "127.0.0.1:54321", 100),
            ("/wrong?state=fixture-state&code=fixture-code", "127.0.0.1:54321", 100),
            ("/oauth/callback?state=fixture-state&code=fixture-code", "example.invalid", 100),
            ("/oauth/callback?state=fixture-state&code=fixture-code", "127.0.0.1:54321", 110),
        )
        for target, host, now in cases:
            with self.subTest(target=target, host=host, now=now):
                server, response = self.handle(target, host=host, now=now)
                self.assertIn(b" 400 ", response.splitlines()[0])
                self.assertFalse(server.finished)
                self.assertIsNone(server.code)

    def test_browser_timeout_closes_listener_without_code(self):
        with (
            patch("gmail_calendar.oauth_callback.CallbackServer") as constructor,
            patch("gmail_calendar.oauth_callback.webbrowser.open", return_value=True) as browser,
            patch("gmail_calendar.oauth_callback.time.monotonic", side_effect=[10, 10, 310]),
        ):
            manager = constructor.return_value
            server = manager.__enter__.return_value
            server.server_port = 54321
            self.assertEqual(capture_code("client", "user@example.invalid", "scope", "verifier", 54321),
                             (None, "http://127.0.0.1:54321/oauth/callback"))
            constructor.assert_called_once()
            self.assertEqual(constructor.call_args.args[0], ("127.0.0.1", 54321))
            server.handle_request.assert_called_once()
            self.assertEqual(server.timeout, 300)
            manager.__exit__.assert_called_once()
            url = browser.call_args.args[0]
            self.assertTrue(url.startswith(AUTH_ENDPOINT + "?"))
            self.assertEqual(parse_qs(urlsplit(url).query)["code_challenge_method"], ["S256"])
