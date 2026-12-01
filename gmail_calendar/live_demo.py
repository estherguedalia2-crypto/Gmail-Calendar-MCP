"""Manual handoff from MCP to a separately controlled local operator session."""

import argparse
import json
import os
import pwd
import stat
import sys
from pathlib import Path
from uuid import UUID, uuid4

from .approval import Terminal
from .files import Audit, PROJECT, read_approved_token
from .google import GoogleTransport, wire_request
from .requests import BUILDERS
from .service import Service

# These constants are independent of the request builders.
WRITE_ENDPOINTS = {
    "create_draft": ("POST", "https://gmail.googleapis.com/gmail/v1/users/me/drafts?fields=id"),
    "create_event": ("POST", "https://www.googleapis.com/calendar/v3/calendars/primary/events?sendUpdates=none&fields=id"),
}
DEMO_SCOPES = (
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/calendar.events.owned",
)
MAX_ENVELOPE_BYTES = 4096


def checked_action(tool, arguments):
    if tool not in WRITE_ENDPOINTS:
        raise ValueError("Unsupported demo write")
    action = wire_request(tool, *BUILDERS[tool](**arguments))
    if (action["method"], action["url"]) != WRITE_ENDPOINTS[tool]:
        raise ValueError("Unexpected method or endpoint")
    return action


class StagingService(Service):
    def _dispatch(self, tool, inputs):
        if tool not in WRITE_ENDPOINTS:
            return super()._dispatch(tool, inputs)
        request_id = str(uuid4())
        envelope = {"tool": tool, "arguments": inputs, "request_id": request_id}
        try:
            checked_action(tool, inputs)
            handoff = json.dumps(envelope, ensure_ascii=True, separators=(",", ":"))
            if len(handoff) > MAX_ENVELOPE_BYTES:
                raise ValueError
        except (ValueError, TypeError, OverflowError):
            self._record(tool, "not_requested", "invalid_input")
            return {"status": "invalid_input"}
        try:
            Audit(self.audit.path, request_id).record(tool, "not_requested", "staged")
        except OSError:
            return {"status": "audit_unavailable"}
        return {"status": "operator_review_required", "request_id": request_id, "handoff": handoff}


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


def claim(state, request_id):
    directory = os.open(state, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(directory)
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise PermissionError
        marker = os.open(
            "request-" + request_id, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
            0o600, dir_fd=directory,
        )
        try:
            os.fsync(marker)
            os.fsync(directory)
        finally:
            os.close(marker)
    finally:
        os.close(directory)


def run(payload, account, token_path, state, *, desktop_oauth=False):
    try:
        if len(payload) > MAX_ENVELOPE_BYTES:
            raise ValueError
        envelope = json.loads(payload)
        if type(envelope) is not dict or set(envelope) != {"tool", "arguments", "request_id"}:
            raise ValueError
        tool, arguments, request_id = (envelope[key] for key in ("tool", "arguments", "request_id"))
        if type(request_id) is not str or str(UUID(request_id)) != request_id:
            raise ValueError
        checked_action(tool, arguments)
    except (TypeError, ValueError, OverflowError):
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
