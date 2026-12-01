import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from gmail_calendar.broker import Broker
from gmail_calendar.files import Audit, PROJECT
from gmail_calendar.requests import BUILDERS


class BrokerTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory(dir=PROJECT))
        self.directory = Path(directory)
        self.audit = self.directory / "audit"
        self.broker = Broker(Audit(self.audit))

    def test_adapter_never_interprets_private_or_unknown_subprocess_output(self):
        with patch("gmail_calendar.broker.subprocess.run") as run:
            run.return_value.stdout = b"mock_succeeded\nFICTIONAL_PRIVATE_MARKER\n"
            self.assertEqual(self.broker.dispatch("list_events", {"days_ahead": 5}),
                             {"status": "outcome_unknown"})
            self.assertEqual(run.call_count, 1)
            self.assertNotIn("FICTIONAL_PRIVATE_MARKER", self.audit.read_text())

    def test_adapter_passes_only_the_typed_request(self):
        with patch("gmail_calendar.broker.subprocess.run") as run:
            run.return_value.stdout = b"rejected\n"
            self.assertEqual(self.broker.dispatch("list_events", {"days_ahead": 5}),
                             {"status": "rejected"})
            self.assertEqual(run.call_args.kwargs["input"],
                             b'{"arguments":{"days_ahead":5},"tool":"list_events"}')

    def test_oversize_does_not_start_broker(self):
        with patch("gmail_calendar.broker.subprocess.run") as run:
            self.assertEqual(self.broker.dispatch("search_emails", {"query": "x" * 4096}),
                             {"status": "invalid_input"})
            run.assert_not_called()

    def test_entry_points_expose_six_tools_and_disable_credentials(self):
        base = [sys.executable, "-m", "gmail_calendar.server"]
        queries = [
            {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
                "protocolVersion": "2025-11-25", "capabilities": {},
                "clientInfo": {"name": "test", "version": "1"},
            }},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        ]
        for flags in ([], ["--offline-broker"], ["--stage-demo-writes"]):
            with self.subTest(flags=flags):
                with subprocess.Popen(base + flags, cwd=PROJECT, text=True,
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE) as process:
                    for query in queries:
                        process.stdin.write(json.dumps(query) + "\n")
                        process.stdin.flush()
                        if "id" in query:
                            reply = json.loads(process.stdout.readline())
                            self.assertEqual(reply["id"], query["id"])
                    process.communicate(timeout=10)
                tools = reply["result"]["tools"]
                self.assertEqual(len(tools), 6)
                self.assertEqual({tool["name"] for tool in tools}, BUILDERS.keys())
                self.assertTrue(all(tool["inputSchema"]["additionalProperties"] is False for tool in tools))
                denied = subprocess.run(base + flags + ["--approved-token-file", "/fictional-unused-path"],
                                        cwd=PROJECT, text=True, capture_output=True, timeout=10)
                self.assertEqual(denied.returncode, 1)
                self.assertIn("Google access is disabled", denied.stderr)

    @unittest.skipUnless((PROJECT / "build" / "approval-broker").is_file(), "build native broker first")
    def test_native_stdin_cannot_approve_and_audit_is_sanitized(self):
        command = [PROJECT / "build" / "approval-broker"]
        result = subprocess.run(command, cwd=self.directory, capture_output=True, timeout=5,
                                input=b'{"arguments":{"days_ahead":5},"tool":"list_events",'
                                      b'"approval":"FICTIONAL_PRIVATE_MARKER"}', check=True)
        self.assertEqual(result.stdout, b"invalid_input\n")
        audit = self.directory / "broker-audit.jsonl"
        row = json.loads(audit.read_text())
        self.assertEqual(set(row), {"timestamp", "tool", "approval", "result"})
        self.assertEqual(row["result"], "invalid_input")
        self.assertEqual(row["tool"], "unknown_tool")
        self.assertEqual(row["approval"], "not_requested")
        self.assertNotIn("FICTIONAL_PRIVATE_MARKER", audit.read_text())
        self.assertEqual(audit.stat().st_mode & 0o777, 0o600)
        audit.unlink()
        target = self.directory / "target"
        target.write_text("original")
        os.symlink(target, audit)
        result = subprocess.run(
            command, cwd=self.directory, input=b'{"arguments":{"days_ahead":5},"tool":"list_events"}',
            capture_output=True, timeout=5, check=True,
        )
        self.assertEqual(result.stdout, b"audit_unavailable\n")
        self.assertEqual(target.read_text(), "original")

    @unittest.skipUnless((PROJECT / "build" / "approval-broker").is_file(), "build native broker first")
    def test_isolated_replay_survives_restart_and_failed_audit(self):
        request_id = "771e1ec5-0fe3-4532-b629-8ed2f8d1426f"
        request = json.dumps({"tool": "list_events", "arguments": {"days_ahead": 5},
                              "request_id": request_id}, sort_keys=True,
                             separators=(",", ":")).encode("ascii")
        command = [PROJECT / "build" / "approval-broker", "--isolated-mock"]
        audit = self.directory / "broker-audit.jsonl"
        audit.symlink_to(self.directory / "missing")

        def run():
            return subprocess.run(command, cwd=self.directory, input=request,
                                  capture_output=True, timeout=5, check=True).stdout

        self.assertEqual(run(), b"audit_unavailable\n")
        audit.unlink()
        self.assertEqual(run(), b"request_replayed\n")
        row = json.loads(audit.read_text())
        self.assertEqual(row["request_id"], request_id)
        self.assertEqual((row["approval"], row["result"]), ("denied", "request_replayed"))

    @unittest.skipUnless((PROJECT / "build" / "approval-broker").is_file(), "build native broker first")
    def test_isolated_mode_rejects_legacy_envelope(self):
        result = subprocess.run(
            [PROJECT / "build" / "approval-broker", "--isolated-mock"],
            cwd=self.directory, input=b'{"arguments":{"days_ahead":5},"tool":"list_events"}',
            capture_output=True, timeout=5, check=True,
        )
        self.assertEqual(result.stdout, b"invalid_input\n")
