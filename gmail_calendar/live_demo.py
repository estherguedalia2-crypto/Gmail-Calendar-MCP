"""Manual handoff from MCP to a separately controlled local operator session."""

import argparse
import json
import os
import pwd
import sys
from pathlib import Path
from uuid import UUID

from .approval import Terminal
from .demo_handoff import DEMO_SCOPES, MAX_ENVELOPE_BYTES, WRITE_ENDPOINTS, checked_action
from .files import Audit, PROJECT, claim, read_approved_token
from .google import GoogleTransport
from .service import Service

class OperatorTransport:
    def __init__(self, token_path, account, request_id, *, transport=None):
        self.token_path = token_path
        self.transport = transport
        self.request_id = request_id
        self.account = account

    def execute(self, action):
        tool = action["tool"]
        if (tool not in WRITE_ENDPOINTS
                or (action["method"], action["url"]) != WRITE_ENDPOINTS[tool]
                or action["test_account"] != self.account):
            raise PermissionError
        # Check the exact body against a reconstruction from the approved inputs.
        context = action["context"]
        if tool == "create_event":
            context = {
                "title": context["summary"], "start": context["start"]["dateTime"],
                "end": context["end"]["dateTime"], "description": context["description"],
            }
        expected = checked_action(tool, context)
        if action != {**expected, "test_account": self.account, "request_id": self.request_id}:
            raise PermissionError
        if self.transport is not None:
            return self.transport.execute(action)
        token = read_approved_token(self.token_path, scopes=DEMO_SCOPES)
        return GoogleTransport(token).execute(action)


class OperatorTerminal(Terminal):
    def __init__(self, account, request_id):
        self.account = account
        self.request_id = request_id

    def authorize(self, action):
        action["test_account"] = self.account
        action["request_id"] = self.request_id
        return super().authorize(action)


def run(payload, account, token_path, state, *, desktop_oauth=False):
    try:
        if len(payload.encode("utf-8") if isinstance(payload, str) else payload) > MAX_ENVELOPE_BYTES:
            raise ValueError
        envelope = json.loads(payload)
        if type(envelope) is not dict or set(envelope) != {"tool", "arguments", "request_id"}:
            raise ValueError
        tool, arguments, request_id = (envelope[key] for key in ("tool", "arguments", "request_id"))
        if type(request_id) is not str or str(UUID(request_id)) != request_id:
            raise ValueError
        checked_action(tool, arguments)
    except (TypeError, ValueError, OverflowError, RecursionError):
        return "invalid_input"

    audit = Audit(state / "live-demo-audit.jsonl", request_id)
    try:
        claim(state, request_id)
    except FileExistsError:
        try:
            audit.record(tool, "denied", "request_replayed")
        except OSError:
            return "audit_unavailable"
        return "request_replayed"
    except OSError:
        return "audit_unavailable"

    transport = None
    if desktop_oauth:
        from .desktop_oauth import prepare_transport

        transport, status = prepare_transport(token_path, account, request_id, DEMO_SCOPES, audit)
        if status is not None:
            try:
                audit.record(tool, "not_requested", status)
            except OSError:
                return "audit_unavailable"
            return status
    service = Service(
        OperatorTransport(token_path, account, request_id, transport=transport),
        OperatorTerminal(account, request_id), audit,
    )
    return service.dispatch(tool, arguments)["status"]


def operator_parser(*, optional_token=False):
    parser = argparse.ArgumentParser()
    parser.add_argument("--test-account", required=True)
    parser.add_argument("--token-file", type=Path, required=not optional_token)
    parser.add_argument("--state", type=Path, required=True)
    return parser


def submit(parser, args, *, desktop_oauth=False):
    state = args.state
    if not state.is_absolute() or state != state.resolve() or state.is_relative_to(PROJECT):
        parser.error("Use an absolute operator-owned state directory outside the installation.")
    if not args.token_file.is_absolute() or args.token_file.is_relative_to(PROJECT):
        parser.error("Use an absolute token-file path outside the installation.")
    print(run(
        sys.stdin.buffer.read(MAX_ENVELOPE_BYTES + 1), args.test_account,
        args.token_file, state, desktop_oauth=desktop_oauth,
    ))


def main():
    parser = operator_parser()
    parser.add_argument("--mcp-user", required=True, help="Local OS account running the MCP client.")
    args = parser.parse_args()
    try:
        mcp_uid = pwd.getpwnam(args.mcp_user).pw_uid
    except KeyError:
        parser.error("The MCP client OS account must exist.")
    if os.getuid() == 0 or mcp_uid in {0, os.getuid()}:
        parser.error("Use separate standard operator and MCP client accounts.")
    submit(parser, args)


if __name__ == "__main__":
    main()
