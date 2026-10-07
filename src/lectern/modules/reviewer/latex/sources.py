"""The files a LaTeX project is read from (P4 spec §3.1): each one loaded and tokenized once,
indexed by `Token.src`, and only when it resolves inside the project root."""
from __future__ import annotations

from pathlib import Path, PureWindowsPath

from ....files import relative_to_root
from .lexer import prepare, tokenize


class FileSet:
    """Every file the conversion reads, by index (`Token.src`). A file must resolve inside the
    project root after resolving links (spec §3.1); `read` records (path -> stat signature or
    None) for the reader's cache, `problems` (src -> problem) the files that are not valid
    UTF-8, so a file loaded again still says so."""

    def __init__(self, root: Path, main_dir: Path):
        self.root = Path(root)
        self.main_dir = Path(main_dir)
        self.paths, self.tokens = [], []
        self.index = {}
        self.read = {}
        self.problems = {}

    def rel(self, src) -> str:
        return relative_to_root(self.paths[src], self.root)

    def rel_path(self, path) -> str:
        return relative_to_root(path, self.root)

    def inside(self, path: Path) -> bool:
        try:
            return path.resolve().is_relative_to(self.root.resolve())
        except (OSError, RuntimeError, ValueError):
            return False

    @staticmethod
    def stat(path: Path):
        """(mtime_ns, size), or None for a file that is not there."""
        try:
            st = path.stat()
            return (st.st_mtime_ns, st.st_size)
        except OSError:
            return None

    def load(self, path: Path):
        """(src index, None), (src index, decode problem) or (None, problem)."""
        path = Path(path)
        key = str(path.resolve()) if path.exists() else str(path)
        if key in self.index:
            src = self.index[key]
            return src, self.problems.get(src)
        self.read[path] = self.stat(path)
        if not self.inside(path):
            return None, f"{self.rel_path(path)} is outside the project root; not read"
        if not path.is_file():
            return None, f"{self.rel_path(path)} not found"
        try:
            raw = path.read_bytes()
        except OSError as exc:
            return None, f"{self.rel_path(path)} could not be read ({why_unreadable(exc)})"
        try:
            text = raw.decode("utf-8")
            problem = None
        except UnicodeDecodeError:
            text = raw.decode("utf-8", errors="replace")
            problem = f"{self.rel_path(path)} is not valid UTF-8; undecodable bytes replaced"
        src = len(self.paths)
        self.paths.append(path)
        self.tokens.append(tokenize(prepare(text), src))
        self.index[key] = src
        if problem:
            self.problems[src] = problem
        return src, problem


def why_unreadable(exc: OSError) -> str:
    """Why a file could not be read, without its absolute path ("Permission denied")."""
    return exc.strerror or type(exc).__name__


def resolve_input(name: str, base: Path):
    """Candidate paths for \\input{name}: name.tex first unless it already ends in .tex, then
    name as written. None for an absolute, drive or UNC name (never touched on disk)."""
    name = name.strip()
    pure = PureWindowsPath(name)
    if not name or "\x00" in name or pure.drive or pure.root or name.startswith(("/", "\\")):
        return None
    if name.endswith(".tex"):
        return [base / name]
    return [base / (name + ".tex"), base / name]
