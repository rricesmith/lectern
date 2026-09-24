"""Sha-checked atomic writes.

Every write re-reads the file, compares its sha256 with the sha the caller last saw, and only
then replaces it through a temp file in the same directory. The comparison and the write happen
under one process-wide lock, so two concurrent requests cannot both pass the check. Files are
read and written as bytes: no newline translation, so an untouched file round-trips exactly.
"""
from __future__ import annotations

import hashlib
import os
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable

from .errors import Conflict

REPLACE_ATTEMPTS = 5
REPLACE_BASE_DELAY = 0.02  # seconds; doubles after each failure

_LOCK = threading.RLock()


class StaleError(Conflict):
    """The file changed on disk since the caller read it."""


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_file(path: Path) -> tuple[str, str]:
    """(text, sha) of `path`, decoded as UTF-8 with no newline translation.
    A missing file reads as ("", "") -- the empty sha means "does not exist"."""
    try:
        data = Path(path).read_bytes()
    except FileNotFoundError:
        return "", ""
    return data.decode("utf-8"), sha256_bytes(data)


def _replace_with_retry(tmp: str, path: Path) -> None:
    """os.replace can raise PermissionError transiently on Windows while an indexer or
    antivirus holds the fresh temp file. The temp file is complete, so retry only the rename;
    re-raise when the attempts are exhausted."""
    delay = REPLACE_BASE_DELAY
    for attempt in range(REPLACE_ATTEMPTS):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == REPLACE_ATTEMPTS - 1:
                raise
            time.sleep(delay)
            delay *= 2


def atomic_write_bytes(path: Path, data: bytes) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        _replace_with_retry(tmp, path)
    except BaseException:
        # Best effort: a cleanup failure must not shadow the original exception.
        try:
            if os.path.exists(tmp):
                os.unlink(tmp)
        except OSError:
            pass
        raise


def update(path: Path, expect_sha: str, transform: Callable[[str], str]) -> str:
    """Apply `transform` to the file's current text and write the result atomically, but only
    if the file's sha still equals `expect_sha` ("" = the file must not exist yet).
    Returns the new sha. Raises StaleError (nothing written) on a mismatch; an exception from
    `transform` also leaves the file untouched."""
    path = Path(path)
    with _LOCK:
        current, sha = read_file(path)
        if sha != expect_sha:
            raise StaleError(
                f"{path.name} changed on disk since it was read "
                f"(expected sha {expect_sha[:12] or '(no file)'}, "
                f"found {sha[:12] or '(no file)'})")
        data = transform(current).encode("utf-8")
        atomic_write_bytes(path, data)
        return sha256_bytes(data)
