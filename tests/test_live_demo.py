import io
import json
import os
import pwd
import sys
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch
from uuid import UUID, uuid4

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from gmail_calendar import live_demo, supervised_demo
from gmail_calendar.approval import Approval, fingerprint
from gmail_calendar.files import Audit
from gmail_calendar.live_demo import OperatorTransport, StagingService, checked_action, run

ACCOUNT = "assignment@example.invalid"
DRAFT = {"to": "reader@example.invalid", "subject": "Assignment 03", "body": "Fictional"}
EVENT = {
    "title": "Assignment 03", "start": "2026-12-10T10:00:00+02:00",
    "end": "2026-12-10T11:00:00+02:00", "description": "Fictional",
}


class LiveDemoTests(unittest.TestCase):
    def test_stage_approve_and_replay_both_writes(self):
        def approve(_terminal, action):
            self.assertEqual(action["test_account"], ACCOUNT)
            return Approval(fingerprint(action), time.monotonic() + 30)

        with (
            tempfile.TemporaryDirectory() as directory,
            patch("gmail_calendar.live_demo.Terminal.authorize", autospec=True, side_effect=approve),
            patch("gmail_calendar.live_demo.read_approved_token", return_value="fictional") as token,
            patch("gmail_calendar.live_demo.GoogleTransport") as google,
        ):
            state = Path(directory)
            google.return_value.execute.return_value = {"id": "private-marker"}
            staging = StagingService(None, None, Audit(state / "staging.jsonl"))
            self.assertEqual(staging.dispatch("list_events", {"days_ahead": 1})["status"], "disconnected")
            for tool, arguments in (("create_draft", DRAFT), ("create_event", EVENT)):
                staged = staging.dispatch(tool, arguments)
                self.assertEqual(staged["status"], "operator_review_required")
                payload = staged["handoff"]
                self.assertEqual(json.loads(payload)["request_id"], staged["request_id"])
                self.assertEqual(run(payload, ACCOUNT, state / "unused", state), "succeeded")
                self.assertEqual(run(payload, ACCOUNT, state / "unused", state), "request_replayed")
            self.assertEqual(token.call_count, 2)
            self.assertEqual(google.return_value.execute.call_count, 2)
            audit = (state / "live-demo-audit.jsonl").read_text()
            self.assertIn("execution_pending", audit)
            self.assertNotIn(ACCOUNT, audit)
            self.assertNotIn("private-marker", audit)

    def test_denial_never_loads_credentials(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch("gmail_calendar.live_demo.Terminal.authorize", return_value=None),
            patch("gmail_calendar.live_demo.read_approved_token") as token,
        ):
            state = Path(directory)
            payload = json.dumps({"tool": "create_draft", "arguments": DRAFT, "request_id": str(uuid4())})
            self.assertEqual(run(payload, ACCOUNT, state / "unused", state), "approval_required")
            self.assertEqual(run(payload, ACCOUNT, state / "unused", state), "request_replayed")
            token.assert_not_called()

    def test_execution_boundary_rechecks_exact_method_endpoint_and_body(self):
        request_id = str(uuid4())
        transport = OperatorTransport(Path("/unused"), ACCOUNT, request_id)
        action = dict(checked_action("create_event", EVENT), test_account=ACCOUNT, request_id=request_id)
        with patch("gmail_calendar.live_demo.read_approved_token") as token:
            for tampered in (
                dict(action, url="https://gmail.googleapis.com/gmail/v1/users/me/messages/send"),
                dict(action, method="DELETE"),
                dict(action, body='{"attendees":[{"email":"reader@example.invalid"}]}'),
                dict(action, test_account="another@example.invalid"),
            ):
                with self.assertRaises(PermissionError):
                    transport.execute(tampered)
            token.assert_not_called()

    def test_supervised_command_uses_shared_approval_and_isolated_command_still_refuses_same_uid(self):
        with tempfile.TemporaryDirectory() as directory:
            state = Path(directory).resolve()
            arguments = [
                "--test-account", ACCOUNT, "--state", str(state),
                "--token-file", str(state / "unused"),
            ]
            payload = json.dumps({
                "tool": "create_draft", "arguments": DRAFT, "request_id": str(uuid4()),
            }).encode()
            with (
                patch.object(sys, "argv", ["isolated", *arguments, "--mcp-user",
                                           pwd.getpwuid(os.getuid()).pw_name]),
                redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit) as rejected,
            ):
                live_demo.main()
            self.assertEqual(rejected.exception.code, 2)
            self.assertEqual(list(state.iterdir()), [])

            with (
                patch.object(sys, "argv", ["supervised", *arguments]),
                redirect_stderr(io.StringIO()),
                self.assertRaises(SystemExit) as missing_attestation,
            ):
                supervised_demo.main()
            self.assertEqual(missing_attestation.exception.code, 2)
            self.assertEqual(list(state.iterdir()), [])

            with (
                patch.object(sys, "argv", ["supervised", *arguments, "--confirm-dedicated-test-account"]),
                patch.object(sys, "stdin") as stdin,
                patch("gmail_calendar.live_demo.Terminal.authorize", return_value=None) as authorize,
                patch("gmail_calendar.live_demo.read_approved_token") as token,
                redirect_stdout(io.StringIO()) as stdout,
            ):
                stdin.buffer.read.return_value = payload
                supervised_demo.main()
                supervised_demo.main()
            self.assertEqual(stdout.getvalue().splitlines(), ["approval_required", "request_replayed"])
            authorize.assert_called_once()
            token.assert_not_called()


class StagingResponseTests(unittest.IsolatedAsyncioTestCase):
    async def test_stdio_client_receives_handoff_as_structured_and_text_content(self):
        server_script = """
import logging
import sys
from pathlib import Path
from gmail_calendar.files import Audit
from gmail_calendar.live_demo import StagingService
from gmail_calendar.server import build_server

logging.disable(logging.CRITICAL)
build_server(StagingService(None, None, Audit(Path(sys.argv[1])))).run(transport="stdio")
"""
        with tempfile.TemporaryDirectory() as directory:
            audit_path = Path(directory) / "audit.jsonl"
            server = StdioServerParameters(
                command=sys.executable, args=["-c", server_script, str(audit_path)],
            )
            async with stdio_client(server) as (reader, writer):
                async with ClientSession(reader, writer) as client:
                    await client.initialize()
                    staged_ids = []
                    for tool, arguments in (("create_draft", DRAFT), ("create_event", EVENT)):
                        with self.subTest(tool=tool):
                            response = await client.call_tool(tool, arguments)
                            self.assertFalse(response.isError)
                            staged = response.structuredContent
                            self.assertIsNotNone(staged)
                            self.assertEqual(staged, json.loads(response.content[0].text))
                            self.assertEqual(staged["status"], "operator_review_required")
                            request_id = staged["request_id"]
                            self.assertEqual(str(UUID(request_id)), request_id)
                            self.assertEqual(json.loads(staged["handoff"]), {
                                "tool": tool, "arguments": arguments, "request_id": request_id,
                            })
                            staged_ids.append(request_id)
            audit = [json.loads(line) for line in audit_path.read_text().splitlines()]
            self.assertEqual([row["request_id"] for row in audit], staged_ids)
