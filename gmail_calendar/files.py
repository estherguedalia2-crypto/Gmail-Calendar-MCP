import json
import os
import stat
from contextlib import ExitStack
from datetime import datetime, timezone
from pathlib import Path

from .google import SCOPES

PROJECT = Path(__file__).resolve().parent.parent


def check_private(fd):
    info = os.fstat(fd)
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1):
        raise PermissionError("Expected a private regular file with mode 0600")


def read_approved_token(path):
    path = Path(path)
    if not path.is_absolute() or ".." in path.parts:
        raise PermissionError("Use an absolute credential path without symlinks")
    if path.is_relative_to(PROJECT):
        raise PermissionError("Credential storage must be outside the project")
    directory_flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    with ExitStack() as resources:
        parent = os.open(path.anchor, directory_flags)
        resources.callback(os.close, parent)
        for component in path.parts[1:-1]:
            parent = os.open(component, directory_flags, dir_fd=parent)
            resources.callback(os.close, parent)
        info = os.fstat(parent)
        if info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) != 0o700:
            raise PermissionError("Expected an owner-only credential directory with mode 0700")
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        stream = resources.enter_context(os.fdopen(fd, "rb"))
        check_private(stream.fileno())
        payload = stream.read(16385)
        if len(payload) > 16384:
            raise ValueError("Credential file exceeds size limit")
        data = json.loads(payload)
        if (type(data) is not dict or set(data) != {"access_token", "scopes"}
                or type(data["scopes"]) is not list
                or sorted(data["scopes"], key=str) != sorted(SCOPES)
                or type(data["access_token"]) is not str
                or not data["access_token"]
                or any(not 33 <= ord(char) <= 126 for char in data["access_token"])):
            raise ValueError("Unexpected credential fields or scopes")
        return data["access_token"]


class Audit:
    def __init__(self, path):
        self.path = path

    def record(self, tool, approval, outcome):
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "tool": tool, "approval": approval, "result": outcome,
        }
        line = (json.dumps(entry, ensure_ascii=True) + "\n").encode("ascii")
        fd = os.open(
            self.path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW
            | os.O_NONBLOCK, 0o600,
        )
        try:
            check_private(fd)
            if os.write(fd, line) != len(line):
                raise OSError("Short audit write")
            os.fsync(fd)
        finally:
            os.close(fd)
