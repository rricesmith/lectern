"""Sha-checked atomic writes.

Every write re-reads the file, compares its sha256 with the sha the caller last saw, and only
then replaces it through a temp file in the same directory. The comparison and the write happen
under one process-wide lock, so two concurrent requests cannot both pass the check. That
threading lock only serializes writers *within this process*, though -- a CLI invocation and a
running server are two separate processes and would both sail past it -- so an advisory
`<name>.lock` file (created with O_CREAT|O_EXCL) additionally serializes across processes,
held across the same read-check-write span. Files are read and written as bytes: no newline
translation, so an untouched file round-trips exactly.
"""
from __future__ import annotations

import contextlib
import hashlib
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable

from .errors import BadEncoding, Conflict

REPLACE_ATTEMPTS = 5
REPLACE_BASE_DELAY = 0.02  # seconds; doubles after each failure

LOCK_TIMEOUT_SECONDS = 3.0   # give up and fail if the lock isn't free within this long
LOCK_STALE_SECONDS = 30.0    # a lock file older than this is presumed abandoned (crash) and broken
LOCK_RETRY_DELAY = 0.05      # seconds between acquisition attempts

_LOCK = threading.RLock()


class StaleError(Conflict):
    """The file changed on disk since the caller read it."""


class LockTimeout(Conflict):
    """Another process is still writing this file; the advisory lock did not free up in time."""


def _lock_path(path: Path) -> Path:
    return path.with_name(path.name + ".lock")


def _break_if_stale(lock_path: Path) -> None:
    try:
        age = time.time() - os.path.getmtime(lock_path)
    except OSError:
        return  # already gone -- someone else's finally beat us to it
    if age > LOCK_STALE_SECONDS:
        try:
            os.unlink(lock_path)
        except OSError:
            pass  # lost the race to remove it; the next open() attempt will just retry


def _unlink_with_retry(path: Path) -> None:
    """Same backoff as _replace_with_retry: an indexer or antivirus on Windows can hold the
    lock file transiently too, not just the target file. If every attempt still fails, leaving
    the lock behind is not silent -- it would otherwise sit there (blocking other writers) for
    up to LOCK_STALE_SECONDS with nothing said about it -- so warn, naming the file, instead of
    swallowing the error."""
    delay = REPLACE_BASE_DELAY
    for attempt in range(REPLACE_ATTEMPTS):
        try:
            os.unlink(path)
            return
        except FileNotFoundError:
            return  # already gone
        except PermissionError:
            if attempt == REPLACE_ATTEMPTS - 1:
                print(f"lectern: could not remove lock file {path} after "
                     f"{REPLACE_ATTEMPTS} attempts; it will be treated as stale after "
                     f"{LOCK_STALE_SECONDS:g}s", file=sys.stderr)
                return
            time.sleep(delay)
            delay *= 2


@contextlib.contextmanager
def _file_lock(path: Path):
    """Hold `<path>.lock` for the duration of the `with` block. Blocks (with backoff) up to
    LOCK_TIMEOUT_SECONDS for a live lock; a lock older than LOCK_STALE_SECONDS (an abandoned
    lock from a crashed writer) is broken immediately instead of waited out."""
    lock_path = _lock_path(path)
    deadline = time.monotonic() + LOCK_TIMEOUT_SECONDS
    fd = None
    while fd is None:
        try:
            fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        except FileExistsError:
            _break_if_stale(lock_path)
            if time.monotonic() >= deadline:
                raise LockTimeout(
                    f"{path.name}: another writer holds {lock_path.name}; try again"
                ) from None
            time.sleep(LOCK_RETRY_DELAY)
    os.close(fd)
    try:
        yield
    finally:
        _unlink_with_retry(lock_path)


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def read_file(path: Path) -> tuple[str, str]:
    """(text, sha) of `path`, decoded as UTF-8 with no newline translation.
    A missing file reads as ("", "") -- the empty sha means "does not exist". A file that is
    not valid UTF-8 raises BadEncoding (named, with a real status) rather than a bare
    UnicodeDecodeError, which server.py's catch-all would otherwise turn into an unnamed 500."""
    path = Path(path)
    try:
        data = path.read_bytes()
    except FileNotFoundError:
        return "", ""
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise BadEncoding(f"{path.name} is not valid UTF-8 ({exc})") from None
    return text, sha256_bytes(data)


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
            fh.flush()
            os.fsync(fh.fileno())
        _replace_with_retry(tmp, path)
    except BaseException:
        # Best effort: a cleanup failure must not shadow the original exception.
        try:
            if os.path.exists(tmp):
                os.unlink(tmp)
        except OSError:
            pass
        raise


def _first_missing_ancestor(path: Path):
    """The topmost ancestor directory of `path` that does not currently exist, or None if
    `path`'s own parent already exists. A directory that does not exist cannot contain a file,
    so this also tells the caller the sha check is certain to see "" without touching disk."""
    missing = None
    p = path.parent
    while not p.exists():
        missing = p
        parent = p.parent
        if parent == p:
            break
        p = parent
    return missing


def update(path: Path, expect_sha: str, transform: Callable[[str], str]) -> str:
    """Apply `transform` to the file's current text and write the result atomically, but only
    if the file's sha still equals `expect_sha` ("" = the file must not exist yet).
    Returns the new sha. Raises StaleError (nothing written) on a mismatch; an exception from
    `transform` also leaves the file untouched. The whole read-check-write span is held under
    both the in-process lock and the cross-process advisory file lock (LockTimeout if another
    process does not free it in time).

    A refused write leaves no trace: if `path`'s parent directory does not exist yet, it is
    created only far enough to give the advisory lock file somewhere to live (the lock has to
    exist *before* the sha check, to close the create-race the lock exists for), and is removed
    again if the check fails and the write never happens. A directory created here that the
    write *does* go through is kept, same as always."""
    path = Path(path)
    first_missing = _first_missing_ancestor(path)
    if first_missing is not None:
        path.parent.mkdir(parents=True, exist_ok=True)
    wrote = False
    try:
        with _LOCK, _file_lock(path):
            current, sha = read_file(path)
            if sha != expect_sha:
                raise StaleError(
                    f"{path.name} changed on disk since it was read "
                    f"(expected sha {expect_sha[:12] or '(no file)'}, "
                    f"found {sha[:12] or '(no file)'})")
            data = transform(current).encode("utf-8")
            atomic_write_bytes(path, data)
            wrote = True
            return sha256_bytes(data)
    finally:
        if first_missing is not None and not wrote:
            # The lock file (inside this directory chain) is already gone by this point --
            # _file_lock's own finally ran first, on the way out of the `with` above -- so an
            # rmdir here succeeds exactly when nothing else got written into it either.
            p = path.parent
            while True:
                try:
                    p.rmdir()
                except OSError:
                    break
                if p == first_missing:
                    break
                p = p.parent
