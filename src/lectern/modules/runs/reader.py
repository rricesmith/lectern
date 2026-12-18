"""The built-in `markdown-runs` reader: one directory per run, holding its `run.md` record.

The directory's name is the run's id, so a run's own files (copies of its configs) can sit
beside its record. Directories without a `run.md`, and files directly in the runs directory
(thread files), are not runs. The reader only reads.
"""
from __future__ import annotations

from pathlib import Path, PureWindowsPath

from ... import safewrite
from ...address import valid_item_id
from ...errors import ConfigError, LecternError, NotFound
from ...files import relative_to_root
from ...plugins import read_options, reader
from . import records

DEFAULT_DIR = "lectern/runs"


@reader("markdown-runs", shape="run")
class MarkdownRuns:
    OPTIONS = {"dir": (str, DEFAULT_DIR)}

    def __init__(self, ctx, options: dict, where: str):
        opts = read_options(options, self.OPTIONS, where)
        rel = opts["dir"].strip()
        if (not rel or Path(rel).is_absolute() or rel.startswith(("/", "\\"))
                or PureWindowsPath(rel).drive or ".." in Path(rel).parts):
            raise ConfigError(f"{where}.dir: must be a relative path inside the project")
        self.ctx = ctx
        self.dir_rel = Path(rel).as_posix()
        self.dir = Path(ctx.root) / rel

    def _paths(self) -> list:
        if not self.dir.is_dir():
            return []
        return [p / records.RECORD_FILE for p in sorted(self.dir.iterdir())
                if p.is_dir() and valid_item_id(p.name) and (p / records.RECORD_FILE).is_file()]

    def _load(self, path: Path) -> records.Run:
        text, sha = safewrite.read_file(path)
        run = records.parse(text, path.parent.name)
        run.source, run.sha = path, sha
        return run

    def entries(self) -> list:
        out = []
        for path in self._paths():
            try:
                out.append(self._load(path))
            except LecternError:
                continue   # an unreadable record is reported by check()
        return out

    def get(self, run_id) -> records.Run:
        if not valid_item_id(run_id):
            raise NotFound(f"no run {run_id!r}")
        path = self.dir / run_id / records.RECORD_FILE
        if not path.is_file():
            raise NotFound(f"no run {run_id!r}")
        return self._load(path)

    def check(self) -> list:
        problems = []
        for path in self._paths():
            label = relative_to_root(path, self.ctx.root)
            try:
                run = self._load(path)
            except LecternError as exc:
                problems.append(f"{label}: {exc}")
                continue
            problems.extend(f"{label}: {p}" for p in run.problems)
        return problems
