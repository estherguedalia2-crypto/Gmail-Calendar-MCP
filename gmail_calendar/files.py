import json
import os
import stat
from contextlib import ExitStack, contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .google import SCOPES

PROJECT = Path(__file__).resolve().parent.parent


def check_private(fd):
    info = os.fstat(fd)
    if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o600 or info.st_nlink != 1):
        raise PermissionError("Expected a private regular file with mode 0600")


@contextmanager
def open_private_parent(path):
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
        yield parent


def read_private_json(path):
    path = Path(path)
    with open_private_parent(path) as parent:
        fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        with os.fdopen(fd, "rb") as stream:
            check_private(stream.fileno())
            payload = stream.read(16385)
        if len(payload) > 16384:
            raise ValueError("Credential file exceeds size limit")
        return json.loads(payload)


def read_approved_token(path, *, scopes=SCOPES):
    data = read_private_json(path)
    if (type(data) is not dict or set(data) != {"access_token", "scopes"}
            or type(data["scopes"]) is not list
            or sorted(data["scopes"], key=str) != sorted(scopes)
            or type(data["access_token"]) is not str
            or not data["access_token"]
            or any(not 33 <= ord(char) <= 126 for char in data["access_token"])):
        raise ValueError("Unexpected credential fields or scopes")
    return data["access_token"]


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


class Audit:
    def __init__(self, path, request_id=None):
        self.path = path
        self.request_id = request_id

    def record(self, tool, approval, outcome):
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "tool": tool, "approval": approval, "result": outcome,
        }
        if self.request_id is not None:
            entry["request_id"] = self.request_id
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
            if self.request_id is not None:
                parent = os.open(Path(self.path).parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                try:
                    os.fsync(parent)
                finally:
                    os.close(parent)
        finally:
            os.close(fd)
