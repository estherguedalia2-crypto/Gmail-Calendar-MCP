from threading import Lock
import time

from .google import wire_request
from .requests import BUILDERS
from .results import private_result


class Service:
    def __init__(self, transport, terminal, audit):
        self.transport = transport
        self.terminal = terminal
        self.audit = audit
        self.lock = Lock()

    def dispatch(self, tool, inputs):
        with self.lock:
            return self._dispatch(tool, inputs)

    def record_rejected_call(self, tool, outcome):
        name = tool if isinstance(tool, str) and tool in BUILDERS else "unknown_tool"
        self._record(name, "not_requested", outcome)

    def _record(self, tool, approval, outcome):
        try:
            self.audit.record(tool, approval, outcome)
        except OSError:
            return False
        return True

    def _dispatch(self, tool, inputs):
        if tool not in BUILDERS:
            self._record("unknown_tool", "not_requested", "unauthorized")
            return {"status": "unauthorized"}
        try:
            action = wire_request(tool, *BUILDERS[tool](**inputs))
        except (TypeError, ValueError, OverflowError, OSError):
            self._record(tool, "not_requested", "invalid_input")
            return {"status": "invalid_input"}
        if self.transport is None:
            self._record(tool, "not_requested", "disconnected")
            return {"status": "disconnected"}
        if not self._record(tool, "pending", "awaiting_approval"):
            return {"status": "audit_unavailable"}
        approval = self.terminal.authorize(action)
        if approval is None or not approval.consume(action):
            self._record(tool, "denied", "no_valid_approval")
            return {"status": "approval_required"}
        if not self._record(tool, "approved", "execution_pending"):
            return {"status": "audit_unavailable"}
        if time.monotonic() >= approval.deadline:
            self._record(tool, "denied", "approval_expired_before_execution")
            return {"status": "approval_required"}
        try:
            result = self.transport.execute(action)
        except Exception:
            self._record(tool, "approved", "outcome_unknown")
            return {"status": "outcome_unknown"}
        try:
            private = private_result(action, result)
            if private is not None:
                self.terminal.show(private)
        except Exception:
            self._record(tool, "approved", "response_unavailable")
            return {"status": "response_unavailable"}
        if not self._record(tool, "approved", "succeeded"):
            return {"status": "audit_unavailable_after_execution"}
        return {"status": "shown_in_local_terminal" if private is not None else "succeeded"}
