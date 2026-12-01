import base64
from email import message_from_bytes
from email.policy import default
import json
import ssl
import unittest
from unittest.mock import MagicMock
from urllib.request import HTTPSHandler, ProxyHandler

from gmail_calendar.google import GoogleTransport, NoRedirect, wire_request
from gmail_calendar.requests import BUILDERS
from gmail_calendar.results import free_slots, private_result


class OperationTests(unittest.TestCase):
    def test_google_https_opener_loads_trusted_cas_and_checks_hostname(self):
        opener = GoogleTransport("synthetic-token")._opener
        handler = next(item for item in opener.handlers if isinstance(item, HTTPSHandler))
        self.assertGreater(handler._context.cert_store_stats()["x509_ca"], 0)
        self.assertEqual(handler._context.verify_mode, ssl.CERT_REQUIRED)
        self.assertTrue(handler._context.check_hostname)
        self.assertTrue(any(isinstance(item, NoRedirect) for item in opener.handlers))
        self.assertFalse(any(isinstance(item, ProxyHandler) for item in opener.handlers))

    def test_private_result_projects_allowlisted_fields_and_limits(self):
        marker = "FICTIONAL_PRIVATE_MARKER"
        encoded = base64.urlsafe_b64encode(marker.encode()).decode()
        result = private_result({"tool": "read_email"}, {"payload": {
            "mimeType": "multipart/mixed",
            "headers": [{"name": "Subject", "value": "x" * 2049, "extra": marker},
                        {"name": "Bcc", "value": marker}],
            "parts": [{"mimeType": "text/html", "body": {"data": encoded}},
                      {"mimeType": "text/plain", "headers": [
                          {"name": "Content-Disposition", "value": "attachment"}],
                       "body": {"data": encoded}},
                      {"mimeType": "text/plain", "body": {"data": "SGVsbG8="}}],
        }})
        self.assertNotIn(marker, str(result))
        self.assertEqual(result["headers"], [{"name": "Subject", "value": "x" * 2048}])
        self.assertEqual(result["plain_text"], "Hello")

        event = {"summary": "Meeting", "description": marker, "attendees": [marker],
                 "start": {"date": "2026-11-25", "extra": marker}}
        result = private_result({"tool": "list_events"},
                                {"items": [event] * 101, "nextPageToken": marker})
        self.assertEqual(result, {"events": [{"summary": "Meeting",
                                               "start": {"date": "2026-11-25"}}] * 100,
                                  "more_results": True})
        with self.assertRaises(ValueError):
            private_result({"tool": "list_events"}, {"items": [
                {"summary": [{"unexpected": marker}]},
            ]})

    def test_draft_is_posted_to_drafts_endpoint(self):
        action = wire_request("create_draft", *BUILDERS["create_draft"](
            "test@example.org", "synthetic subject", "synthetic body",
        ))
        encoded = json.loads(action["body"])["message"]["raw"]
        message = message_from_bytes(base64.urlsafe_b64decode(encoded), policy=default)
        self.assertEqual(message["To"], "test@example.org")
        self.assertEqual(set(message.keys()), {
            "To", "Subject", "Content-Type", "Content-Transfer-Encoding", "MIME-Version",
        })
        self.assertEqual(message.get_content().strip(), "synthetic body")
        self.assertEqual(action["method"], "POST")
        self.assertEqual(action["url"], "https://gmail.googleapis.com/gmail/v1/users/me/drafts?fields=id")

    def test_transport_uses_the_approved_wire_request(self):
        action = wire_request("create_event", *BUILDERS["create_event"](
            "synthetic event", "2026-11-25T11:00:00+02:00",
            "2026-11-25T12:00:00+02:00", "",
        ))
        transport = GoogleTransport("synthetic-token")
        transport._opener = MagicMock()
        response = transport._opener.open.return_value.__enter__.return_value
        response.read.return_value = b'{"id":"synthetic-event-id"}'
        self.assertEqual(transport.execute(action), {"id": "synthetic-event-id"})
        request = transport._opener.open.call_args.args[0]
        self.assertEqual(request.full_url, action["url"])
        self.assertIn("sendUpdates=none", request.full_url)
        self.assertEqual(request.data, action["body"].encode("ascii"))
        self.assertNotIn("attendees", json.loads(request.data))
        self.assertNotIn("synthetic-token", json.dumps(action))
        transport._opener.open.assert_called_once()

    def test_free_windows_on_short_jerusalem_day(self):
        action = wire_request("find_free_slots", *BUILDERS["find_free_slots"](
            "2026-03-27", 60,
        ))
        response = {"calendars": {"primary": {"busy": [{
            "start": "2026-03-27T01:30:00+02:00",
            "end": "2026-03-27T03:30:00+03:00",
        }]}}}
        self.assertEqual(free_slots(action, response), {"free_windows": [
            {"start": "2026-03-27T00:00:00+02:00", "end": "2026-03-27T01:30:00+02:00"},
            {"start": "2026-03-27T03:30:00+03:00", "end": "2026-03-28T00:00:00+03:00"},
        ]})
        response["calendars"]["primary"]["errors"] = [{"reason": "notFound"}]
        with self.assertRaises(ValueError):
            free_slots(action, response)
