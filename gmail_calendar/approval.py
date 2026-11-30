import hashlib
import json
import os
import secrets
import select
import termios
import time
from dataclasses import dataclass


def canonical(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, allow_nan=False)


def fingerprint(action):
    return hashlib.sha256(canonical(action).encode()).digest()


@dataclass
class Approval:
    digest: bytes
    deadline: float
    used: bool = False

    def consume(self, action):
        if self.used:
            return False
        self.used = True
        return time.monotonic() < self.deadline and self.digest == fingerprint(action)


class Terminal:
    def authorize(self, action):
        challenge = secrets.token_hex(4)
        deadline = time.monotonic() + 60
        try:
            with (open("/dev/tty", encoding="ascii") as tty,
                  open("/dev/tty", "w", encoding="ascii") as display):
                if os.tcgetpgrp(tty.fileno()) != os.getpgrp():
                    return None
                if not termios.tcgetattr(tty.fileno())[3] & termios.ICANON:
                    return None
                termios.tcflush(tty, termios.TCIFLUSH)
                display.write(
                    "\nProposed Google operation\n" + canonical(action)
                    + f"\nType {challenge} within 60 seconds to approve.\n"
                )
                display.flush()
                remaining = max(0, deadline - time.monotonic())
                if select.select([tty], [], [], remaining)[0]:
                    if os.read(tty.fileno(), 128) == (challenge + "\n").encode("ascii"):
                        return Approval(fingerprint(action), deadline)
        except (OSError, UnicodeError, termios.error):
            return None
        return None

    def show(self, result):
        with open("/dev/tty", "w", encoding="ascii") as tty:
            if os.tcgetpgrp(tty.fileno()) != os.getpgrp():
                raise PermissionError
            tty.write("\nGoogle response (untrusted data)\n" + canonical(result) + "\n")
