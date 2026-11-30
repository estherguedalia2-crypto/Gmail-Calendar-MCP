"""Explicit offline demo adapter. The native process owns review and execution."""
import json
import subprocess

from .files import PROJECT
from .requests import BUILDERS

STATUSES = {
    b"approval_required", b"rejected", b"expired", b"invalid_input",
    b"audit_unavailable", b"outcome_unknown", b"mock_succeeded",
}


class Broker:
    def __init__(self, audit):
        self.audit = audit

    def _record(self, tool, result):
        try:
            self.audit.record(tool, "not_requested", result)
        except OSError:
            return False
        return True

    def record_rejected_call(self, tool, outcome):
        self._record(tool if isinstance(tool, str) and tool in BUILDERS else "unknown_tool", outcome)

    def dispatch(self, tool, inputs):
        request = json.dumps(
            {"tool": tool, "arguments": inputs}, sort_keys=True, separators=(",", ":"),
        ).encode("ascii")
        if len(request) > 4096:
            status = "invalid_input" if self._record(tool, "invalid_input") else "audit_unavailable"
            return {"status": status}
        try:
            response = subprocess.run(
                [PROJECT / "build" / "approval-broker"], cwd=PROJECT, input=request,
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=90, check=True,
            ).stdout.strip()
        except FileNotFoundError:
            status = "broker_unavailable"
        except (OSError, subprocess.SubprocessError):
            status = "outcome_unknown"
        else:
            if response in STATUSES:
                return {"status": response.decode("ascii")}
            status = "outcome_unknown"
        return {"status": status if self._record(tool, status) else "audit_unavailable"}
