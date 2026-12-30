"""Fingerprints of what a run used: file hashes, the state of a git work tree, probe values.

Everything here only reads the trees it fingerprints. Git is called with `--no-optional-locks`
(and GIT_OPTIONAL_LOCKS=0), so not even `git diff` refreshes the index of the repository it looks
at, and only read commands are used: `rev-parse`, `diff`, `rev-list`. The one directory written
is lectern's own cache, `.<name>/cache/` in the project: the last-seen size, mtime and hash of
every file hashed, and the latest output of every probe. The cache is disposable; deleting it
only costs a re-hash.

A fingerprint written into a record is `sha256 <hex>`, the first FP_LEN hex digits of the
SHA-256; any prefix of eight digits or more compares against a full hash.
"""
from __future__ import annotations

import hashlib
import json
import os
import shlex
import subprocess
import threading
import time
from pathlib import Path

from ... import NAME, safewrite

FP_LEN = 16
CACHE_DIR = f".{NAME}/cache"
HASHES_FILE = "hashes.json"
PROBES_FILE = "probes.json"
GIT_TIMEOUT = 30
PROBE_TIMEOUT = 60
PROBE_INLINE = 80          # a probe's single output line up to this length is kept as it is
CHUNK = 1 << 20
MEMO_SECONDS = 2.0
# The launcher's servers run under `pythonw`, which has no console: without this flag Windows
# opens a console window for every command they start. Zero, the default, everywhere else.
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

_LOCK = threading.Lock()


def write_cache(path: Path, data: bytes) -> None:
    """Writes a cache file. The cache directory ignores itself (a `.gitignore` of `*`), so a
    project kept in git never commits it."""
    ignore = path.parent / ".gitignore"
    try:
        if not ignore.exists():
            safewrite.atomic_write_bytes(ignore, b"*\n")
        safewrite.atomic_write_bytes(path, data)
    except OSError:
        pass          # a cache that cannot be written only costs a re-hash next time


def short(digest: str) -> str:
    return digest[:FP_LEN]


def matches(recorded: str, current: str) -> bool:
    """A recorded fingerprint (a prefix) against a current full hash."""
    return bool(recorded) and bool(current) and current.startswith(recorded.lower())


def _sha_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        while True:
            chunk = fh.read(CHUNK)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


class HashCache:
    """sha256 of files and directories, re-hashing a file only when its size or mtime moved.
    One instance per project; `save()` writes the cache back when anything was hashed."""

    def __init__(self, project_root: Path):
        self.path = Path(project_root) / CACHE_DIR / HASHES_FILE
        self._entries = None
        self._dirty = False

    def _load(self) -> dict:
        if self._entries is None:
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                self._entries = data if isinstance(data, dict) else {}
            except (OSError, ValueError):
                self._entries = {}
        return self._entries

    def file(self, path: Path) -> str:
        st = path.stat()
        key = str(path)
        with _LOCK:
            entry = self._load().get(key)
            if (isinstance(entry, list) and len(entry) == 3 and entry[0] == st.st_size
                    and entry[1] == st.st_mtime_ns):
                return entry[2]
        digest = _sha_file(path)
        with _LOCK:
            self._load()[key] = [st.st_size, st.st_mtime_ns, digest]
            self._dirty = True
        return digest

    def tree(self, path: Path) -> tuple:
        """(sha256, file count) of a directory: every file under it, by relative path."""
        h = hashlib.sha256()
        count = 0
        for p in sorted(path.rglob("*")):
            if p.is_file():
                rel = p.relative_to(path).as_posix()
                h.update(rel.encode("utf-8") + b"\0" + self.file(p).encode("ascii") + b"\n")
                count += 1
        return h.hexdigest(), count

    def any(self, path: Path) -> tuple:
        """(sha256, file count or None) of a file or a directory."""
        if path.is_dir():
            return self.tree(path)
        return self.file(path), None

    def save(self) -> None:
        with _LOCK:
            if not self._dirty:
                return
            data = json.dumps(self._entries, sort_keys=True).encode("utf-8")
            self._dirty = False
        write_cache(self.path, data)


# -- git --------------------------------------------------------------------------------------
class GitError(Exception):
    pass


_memo = {}


def git(cwd: Path, *args: str) -> str:
    """stdout of a read-only git command run in `cwd`; GitError when git is missing or fails.
    Results are reused for a moment, so one page load asks each question once."""
    key = (str(cwd),) + args
    now = time.monotonic()
    with _LOCK:
        hit = _memo.get(key)
        if hit is not None and now - hit[0] < MEMO_SECONDS:
            if isinstance(hit[1], GitError):
                raise hit[1]
            return hit[1]
    env = dict(os.environ, GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0")
    try:
        proc = subprocess.run(["git", "--no-optional-locks", *args], cwd=str(cwd), env=env,
                              capture_output=True, timeout=GIT_TIMEOUT,
                              creationflags=NO_WINDOW)
    except FileNotFoundError:
        result = GitError("git is not installed")
    except (OSError, subprocess.TimeoutExpired) as exc:
        result = GitError(f"git failed: {exc}")
    else:
        if proc.returncode != 0:
            message = proc.stderr.decode("utf-8", "replace").strip().splitlines()
            result = GitError(message[-1] if message else f"git {args[0]} failed")
        else:
            result = proc.stdout.decode("utf-8", "replace")
    with _LOCK:
        if len(_memo) > 512:
            _memo.clear()
        _memo[key] = (now, result)
    if isinstance(result, GitError):
        raise result
    return result


def forget() -> None:
    """Drops the remembered git answers (a test that changes a tree between two reads)."""
    with _LOCK:
        _memo.clear()


def head(cwd: Path) -> str:
    return git(cwd, "rev-parse", "HEAD").strip()


def resolve_commit(cwd: Path, commit: str) -> str:
    return git(cwd, "rev-parse", "--verify", "--quiet", commit + "^{commit}").strip()


def _pathspec(paths) -> list:
    return ["--", *paths] if paths else ["--", "."]


def diff_digest(cwd: Path, commit: str, paths) -> str:
    """"" when the work tree under `paths` matches `commit`, else the sha256 of the difference
    (committed and uncommitted changes to tracked files alike). New files git does not track
    are not seen."""
    out = git(cwd, "diff", "--no-color", "--no-ext-diff", "--no-textconv", "--binary", commit,
              *_pathspec(paths))
    return hashlib.sha256(out.encode("utf-8")).hexdigest() if out else ""


def changed_files(cwd: Path, commit: str, paths) -> list:
    out = git(cwd, "diff", "--name-only", "--no-ext-diff", commit, *_pathspec(paths))
    return [line for line in out.split("\n") if line]


def commits_since(cwd: Path, commit: str, paths) -> int:
    out = git(cwd, "rev-list", "--count", f"{commit}..HEAD", *_pathspec(paths))
    try:
        return int(out.strip())
    except ValueError:
        return 0


# -- probes -----------------------------------------------------------------------------------
def probe_value(output: str) -> str:
    """What a probe's output is recorded as: its one short line, or a fingerprint."""
    text = output.strip()
    if text and "\n" not in text and len(text) <= PROBE_INLINE and "`" not in text \
            and ";" not in text:
        return text
    return "sha256 " + short(hashlib.sha256(text.encode("utf-8")).hexdigest())


def run_probe(command: str, cwd: Path) -> str:
    """The value of one probe command (split like a shell would, never run through one)."""
    try:
        argv = shlex.split(command, posix=os.name != "nt")
        proc = subprocess.run(argv, cwd=str(cwd), capture_output=True, timeout=PROBE_TIMEOUT,
                              creationflags=NO_WINDOW)
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        return f"error: {type(exc).__name__}"
    out = proc.stdout.decode("utf-8", "replace") + proc.stderr.decode("utf-8", "replace")
    if proc.returncode != 0:
        return f"error: exit {proc.returncode}"
    return probe_value(out)


class ProbeCache:
    """The latest value of each probe command: {command: {"value", "at"}}."""

    def __init__(self, project_root: Path):
        self.path = Path(project_root) / CACHE_DIR / PROBES_FILE

    def read(self) -> dict:
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return data if isinstance(data, dict) else {}

    def value(self, command: str):
        entry = self.read().get(command)
        return entry.get("value") if isinstance(entry, dict) else None

    def refresh(self, commands, cwd: Path, when: str) -> dict:
        values = {c: run_probe(c, cwd) for c in commands}
        with _LOCK:
            data = self.read()
            for command, value in values.items():
                data[command] = {"value": value, "at": when}
            write_cache(self.path, json.dumps(data, sort_keys=True, indent=1).encode("utf-8"))
        return values
