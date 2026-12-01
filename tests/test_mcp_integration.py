from collections import Counter
import json
from pathlib import Path
import tempfile
import unittest

from gmail_calendar.files import PROJECT

from mcp_harness import BEGIN, EMAIL, END, INPUTS, MARKER, MCPHarness


class MCPIntegrationTests(MCPHarness, unittest.TestCase):
    def test_six_closed_schemas_and_fictional_operations(self):
        with tempfile.TemporaryDirectory(dir=PROJECT) as temp:
            directory = Path(temp)
            with self.mock_server(directory) as rpc:
                tools = rpc("tools/list")["tools"]
                self.assertEqual(len(tools), 6)
                self.assertEqual({tool["name"] for tool in tools}, INPUTS.keys())
                for tool in tools:
                    with self.subTest(tool=tool["name"]):
                        args = INPUTS[tool["name"]]
                        schema = tool["inputSchema"]
                        self.assertEqual(schema["type"], "object")
                        self.assertIs(schema["additionalProperties"], False)
                        self.assertEqual(set(schema["required"]), args.keys())
                        self.assertEqual({k: v["type"] for k, v in schema["properties"].items()},
                                         {k: "integer" if type(v) is int else "string"
                                          for k, v in args.items()})
                for name, args in INPUTS.items():
                    expected = ("succeeded" if name in {"create_draft", "create_event"}
                                else "shown_in_local_terminal")
                    with self.subTest(tool=name):
                        self.assertEqual(self.call(rpc, name, args), expected)

            self.assertEqual((directory / "executed").read_text().splitlines(), list(INPUTS))
            display = (directory / "display").read_text()
            self.assertIn(r"\u001b", display)
            search, email, events, slots = map(json.loads, display.splitlines())
            self.assertEqual(search, {"message_ids": ["fictional-id"], "more_results": True})
            self.assertEqual(email["plain_text"], EMAIL)
            self.assertEqual(events["events"][0]["summary"], MARKER)
            self.assertEqual(slots["free_windows"], [
                {"start": "2026-11-25T00:00:00+02:00", "end": BEGIN},
                {"start": END, "end": "2026-11-26T00:00:00+02:00"},
            ])
            self.assertEqual(self.audit_outcomes(directory), Counter(
                awaiting_approval=6, execution_pending=6, succeeded=6,
            ))

    def test_invalid_and_unknown_arguments_never_execute(self):
        invalid = {
            "search_emails": ("max_results", 101),
            "read_email": ("message_id", "../drafts"),
            "create_draft": ("subject", f"{MARKER}\r\nBcc: reader@example.invalid"),
            "list_events": ("days_ahead", 0),
            "find_free_slots": ("date", "2026-02-30"),
            "create_event": ("end", BEGIN),
        }
        with tempfile.TemporaryDirectory(dir=PROJECT) as temp:
            directory = Path(temp)
            with self.mock_server(directory) as rpc:
                for name, args in INPUTS.items():
                    field, value = invalid[name]
                    wrong_types = (MARKER, "5", True, 2.0, None) if type(value) is int else (42, [MARKER], None)
                    failures = [
                        {k: v for k, v in args.items() if k != field},
                        dict(args, approval=MARKER),
                        dict(args, unexpected=MARKER),
                        *(dict(args, **{field: item}) for item in wrong_types),
                    ]
                    for case in failures:
                        with self.subTest(tool=name, fields=case.keys()):
                            self.assertEqual(self.call(rpc, name, case), "tool_error")
                    self.assertEqual(self.call(rpc, name, dict(args, **{field: value})),
                                     "invalid_input")
                for name in ("send_email", "delete_email", "delete_event", "approve", "refresh_token"):
                    self.assertEqual(self.call(rpc, name, {"approval": MARKER}), "tool_error")
            self.assertFalse((directory / "executed").exists())
            self.assertEqual(self.audit_outcomes(directory), Counter(
                invalid_input=6, unknown_arguments=12, tool_call_failed=28, unauthorized=5,
            ))

    def test_malformed_tool_envelopes_are_audited_without_inputs(self):
        with tempfile.TemporaryDirectory(dir=PROJECT) as temp:
            directory = Path(temp)
            with self.mock_server(directory) as rpc:
                for params in (
                    {"name": "search_emails", "arguments": MARKER},
                    {"name": [MARKER], "arguments": {}},
                ):
                    error = rpc("tools/call", params, expect_error=True)
                    self.assertEqual(error["message"], "Invalid request parameters")
            self.assertFalse((directory / "executed").exists())
            self.assertEqual(self.audit_outcomes(directory), Counter(malformed_tool_call=2))
            rows = [json.loads(line) for line in (directory / "audit").read_text().splitlines()]
            self.assertEqual([row["tool"] for row in rows], ["search_emails", "unknown_tool"])

    def test_denied_missing_expired_reused_approvals_and_sanitized_timeout(self):
        with tempfile.TemporaryDirectory(dir=PROJECT) as temp:
            directory = Path(temp)
            with self.mock_server(directory) as rpc:
                for query, expected in (
                    ("denied", "approval_required"),
                    ("missing", "approval_required"),
                    ("expired", "approval_required"),
                    ("replay", "shown_in_local_terminal"),
                    ("replay", "approval_required"),
                    ("timeout", "outcome_unknown"),
                ):
                    self.assertEqual(self.call(rpc, "search_emails", {
                        "query": query, "max_results": 5,
                    }), expected)
            self.assertEqual((directory / "executed").read_text().splitlines(),
                             ["search_emails", "search_emails"])
            self.assertEqual(self.audit_outcomes(directory), Counter(
                awaiting_approval=6, no_valid_approval=4, execution_pending=2,
                succeeded=1, outcome_unknown=1,
            ))
