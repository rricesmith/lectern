# lectern P1 (core + reviewer) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build lectern's core (config, plugins, addresses, safe writes, thread service, HTTP API, CLI, browser shell, shared thread panel) and the reviewer module at parity with the reference review tool, then switch the first adopting project over to it.

**Architecture:** A stdlib `ThreadingHTTPServer` serves a no-build ES-module front end and a JSON API; the CLI and the API call the same service layer; project state lives in plain files (markdown thread files, the project's documents), read on every request. The reviewer module ports the reference tool's parsers, anchor resolver and gutter-v2 front end, generalised so paths, speakers and file formats come from `lectern.toml` and plugin readers.

**Tech Stack:** Python ≥ 3.11 (dev: 3.14 at `C:\Python314`), `Markdown` (only runtime dependency), `pytest` (dev), plain ES modules, vendored KaTeX 0.16.11, Node 24 (tests only), headless Microsoft Edge over the DevTools protocol (end-to-end check only).

**Specs (read before starting any task):**
- Architecture: `C:/Users/17146/Code/lectern/docs/specs/2026-09-24-architecture.md`
- Adoption (Tasks 18–21 only): `C:/Users/17146/Code/reflected-air-showers-workspace/docs/superpowers/specs/2026-09-24-lectern-adoption-design.md`
- Thread-panel behaviour: `C:/Users/17146/Code/reflected-air-showers-workspace/docs/superpowers/specs/2026-09-23-review-gutter-v2-design.md`

**Reference implementation** (ported; paths used in "copy … then change" steps). `REF` = `C:/Users/17146/Code/reflected-air-showers-workspace`:
- `REF/tools/review_lib/review_model.py`, `anchors.py`, `draft_model.py`, `figures.py`, `page.py`
- `REF/tools/review_server.py`
- `REF/site/assets/review/app.js`, `app.css`, `REF/site/assets/site.css`, `REF/site/assets/review/katex/`
- `REF/tools/test_review_tool.py`, `REF/tools/review_browser_check.py`, `REF/tools/review_browser_check.js`

**Dry run:** the code blocks of Tasks 1–17 were assembled into a scratch tree and run on this
machine before the plan was committed: the pytest suite passed (198 tests), a wheel built with
all web assets, and all 18 browser checks passed against the example project and against a
copy of the adopting project's drafts (Tasks 18–20 config, plugin and adoption checks
included). A failure during execution therefore most likely means a step was applied
differently from the text; compare with the plan before changing a test.

## Global Constraints

- Python `requires-python = ">=3.11"`; one runtime dependency `Markdown>=3.4`; dev dependency `pytest>=8`. No other third-party package, no JS build step, no framework, no network access at runtime (no CDN).
- The name lives in one place: `src/lectern/__init__.py: NAME = "lectern"`. Derived: `CONFIG_FILENAME = f"{NAME}.toml"`, `AGENT_GUIDE_FILENAME = f"{NAME.upper()}.md"`. The package directory and `pyproject.toml` (name + console script) are the only other places the name is spelled. Template files are named neutrally (`templates/config.toml`, `templates/agent-guide.md`).
- **No paper-, person- or harness-specific names** in lectern's code, tests, fixtures or docs. The example project is invented content with invented people: reviewer `AB` ("A. Researcher"), agent `AI` ("Assistant"). Paper specifics appear only in Tasks 18–21, which run in the workspace repo.
- Shell: Git Bash only (never multi-statement PowerShell). Run Python as `python` (= `C:\Python314\python.exe`), lectern as `python -m lectern` (works whether or not `Scripts/` is on PATH).
- Git: Tasks 1–17 commit in `C:/Users/17146/Code/lectern` on branch `p1` (created in Task 1). Tasks 18–21 commit in `C:/Users/17146/Code/reflected-air-showers-workspace` on its current branch `main`, adding only the files the task names (the workspace has unrelated uncommitted changes in `.claude/settings.local.json` and `.obsidian/workspace.json`: never stage them). Every commit message ends with the line `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. No pushes.
- The hermetic suite (`python -m pytest` in the lectern repo) must be green at the end of every task. Tests that execute JavaScript need `node`; when `node` is missing they **fail** with a message saying so (never skip silently).
- Line endings: thread files are read as bytes and decoded as UTF-8 **without newline translation**; parse→serialize is byte-identical; text appended to a file uses that file's newline (`\r\n` if the file contains `\r\n`, else `\n`); lines are split on `\n` only (never `str.splitlines`, which also splits on `\x0c`, `\x1c`–`\x1e`, `\x85`, `\u2028`, `\u2029`). Documents (read-only) may use `read_text(encoding="utf-8")`.
- `os.replace` can raise a transient `PermissionError` on this machine (indexer/AV): every atomic write retries the rename 5 times with a 20 ms delay doubling each time, then re-raises.
- Path containment for `/files/<root>/…` and figure resolution is checked **per root after resolving symlinks/junctions** (`resolve()` both sides), never against the project root alone: a configured root may be a junction to a directory outside the project.
- Server binds `127.0.0.1` only. Every response carries `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`. MIME types come from an explicit table (Windows' registry can map `.js` to `text/plain`, which breaks ES modules).
- KaTeX renders with `output: "html"` only; anchor text excludes rendered math, so selection offsets and server-side block text agree.

### Decisions this plan makes where the specs leave details open

1. `plugins` is a key of `[project]` (spec §4's example writes `plugins =` after `[people.AI]`, which TOML assigns to `people.AI`; the loader rejects that with a hint).
2. A top-level `[roots]` table names the file roots served at `/files/<name>/…` and searched for figures, in declared order; default `{ project = "." }`.
3. A module is enabled iff its `[modules.<name>]` table exists and `enabled` (default: the module class's `default_enabled`) is true.
4. Reviewer options: `reader` (default `markdown-documents`), `[modules.reviewer.meta]` (sub-table: `reader` + that reader's options), `[modules.reviewer.threads]` (`live`/`archive`/`create`), `figure_roots` (root names; default all roots). Every other key goes to the document reader, which rejects unknown keys.
5. Thread-store patterns support `{item}` and `{stem}` (the item's source-file stem). `create` defaults to `live` when `live` has no glob characters. Creating a file for an item with no source file when `create` uses `{stem}` is a 400.
6. `sha: ""` means "the thread file does not exist yet". A file created by lectern starts with `<!-- lectern threads for <address> -->`.
7. Block pids are `<item id>-p<n>`; document ids must match `[A-Za-z0-9_-]+`.
8. `Block.text` equals the browser's `blockText()` of the rendered block: whitespace between top-level blocks and the contents of `span.math` are excluded.
9. A `[pending…]` placeholder is replaced only by a reply from the person who wrote it; a thread whose last entry is a placeholder is waiting on that speaker only.
10. A verdict is written `APPROVED` or `APPROVED — reason` (`REJECTED` likewise).
11. The comment-text guard also rejects `<!-- anchor:` and an odd number of fence lines (an unclosed fence would hide every later thread).
12. Anchor JSON in a thread file escapes `-->` as `--\u003e`.
13. Default thread headers collapse whitespace in the quote (a quote spanning a soft line break would otherwise put a newline in the header and be refused).
14. The server also rejects a `Host` header that is not `127.0.0.1:<port>` or `localhost:<port>` (403), closing DNS rebinding for reads.
15. POST bodies may carry `"author"`; default is the config's reviewer; an unknown author is a 400.
16. `GET /api/threads` accepts `target` repeatedly and returns `{"threads": [...], "targets": [{"address","file","sha"}]}`; the CLI's `--json` prints the same object.
17. View contract details: `threadTargets(route)` returns `[{address, title}]`; `locate(anchor, address)` returns `{status, res, range, target}`; `orderKey(thread, loc)`; optional `reveal(address)` expands a collapsed item before the panel scrolls to it. Views mark scroll panes with `data-scroll-key` and their main pane with `data-primary-pane`; the shell saves/restores pane positions across reloads.
18. `safewrite` holds one process-wide lock around check-and-write, so two concurrent requests cannot both pass the sha check.
19. Galleries list `*.png` only (reference behaviour).
20. Node tests copy the JS into a temp tree that mirrors the URL layout (`web/…`, `modules/reviewer/…`) plus a `package.json` with `"type": "module"`.
21. The browser-check harness takes `--project DIR --copy PATH…`: it copies the config and the listed paths into a temp project and points every `[roots]` entry at the original project, so figures resolve while thread writes stay in the copy.
22. `LECTERN.md` v0 lists only the actions whose commands exist in P1 (session start, reply to waiting threads, add a figure); the checkpoint and artifact actions arrive with P2 and P4.
23. `lectern init` treats `--root` as the directory to initialise (no upward search); every other command searches upward for `lectern.toml`. Files lectern writes are UTF-8 with `\n` newlines, except thread files, which keep their own newline style.
24. The CLI reconfigures stdout/stderr to UTF-8 (the Windows console default, cp1252, cannot print `¶` or curly quotes).

---

## File map

lectern repo (`C:/Users/17146/Code/lectern`, branch `p1`):

```
pyproject.toml                         T1   package metadata, console script, package data, pytest config
.gitattributes / .gitignore            T1
README.md                              T1 (T13 extends)   human quick start
AGENTS.md                              T1   for agents developing lectern
docs/api.md                            T13  HTTP + CLI reference
src/lectern/
  __init__.py                          T1   NAME, __version__
  __main__.py                          T1   python -m lectern
  errors.py                            T1   LecternError / ConfigError / BadRequest / Forbidden / NotFound / Conflict
  address.py                           T2   Address, ThreadId, parse/format
  safewrite.py                         T2   read_file, update (sha-checked atomic write), retrying replace
  config.py                            T3   Config, Person, ModuleConfig, find_config, load_config
  threads/__init__.py                  T4
  threads/model.py                     T4   Entry, Thread, ThreadFile
  threads/mdstore.py                   T4   parse / append_thread / append_entry / guards
  threads/anchors.py                   T5   make_anchor, resolve, default_header
  plugins.py                           T6   reader/module markers, Registry, read_options, load_plugins
  threads/store.py                     T6   ThreadStore (live/archive/create mapping)
  modules/__init__.py, modules/base.py T6   Module, Route
  context.py                           T6 (T7 edits)   Context, load_context
  threads/service.py                   T7   ThreadService, compute_waiting_on
  files.py                             T8   resolve_in_root, file_url, resolve_file_url
  http/__init__.py, server.py, routes.py  T8   HTTP layer
  web/index.html                       T8 placeholder, T14 real
  check.py                             T9   check_project
  cli.py                               T1 stub, T9 real (T13 adds init)
  modules/reviewer/__init__.py         T10
  modules/reviewer/protect.py          T10  math/cite protection (shared by blocks and captions)
  modules/reviewer/figures.py          T10  figure-list parser, brace expansion, slot resolution
  modules/reviewer/documents.py        T11  markdown-documents reader
  modules/reviewer/module.py           T12  ReviewerModule
  guide.py                             T13  render the agent guide and the starter config
  templates/config.toml, agent-guide.md  T13
  web/theme.css, api.js, math.js, shell.js, katex/   T14
  web/anchors.js                       T5
  web/threads.js                       T15  the shared thread panel
  modules/reviewer/static/text.js, view.js, view.css  T16
tests/
  helpers.py                           T8   raw HTTP helper, running-server context manager
  jsharness.py                         T5   stage JS into a URL-shaped temp tree, run Node
  conftest.py                          T6 (T12 extends)   notes_project, example_project fixtures
  test_*.py                            every task
  fixtures/example-project/            T12  generic example project
  browser/run_check.py, check.js       T17  end-to-end check (parity gate)
```

Workspace repo (`C:/Users/17146/Code/reflected-air-showers-workspace`, branch `main`):

```
lectern.toml                           T18
.lectern/plugins/paper.py              T18  sections-table reader (document-meta)
LECTERN.md                             T18  generated by `python -m lectern init`
tools/test_lectern_adoption.py         T19
CLAUDE.md                              T20  "Draft review tool" section rewritten
tools/review_server.py, tools/review_lib/, tools/test_review_tool.py,
tools/review_browser_check.py/.js, site/assets/review/    T21 deleted
```

---

### Task 1: Repository scaffold

**Files:**
- Create: `C:/Users/17146/Code/lectern/pyproject.toml`, `.gitattributes`, `.gitignore`, `README.md`, `AGENTS.md`
- Create: `src/lectern/__init__.py`, `src/lectern/__main__.py`, `src/lectern/errors.py`, `src/lectern/cli.py`
- Test: `tests/test_package.py`

**Interfaces:**
- Produces: `lectern.NAME: str == "lectern"`, `lectern.__version__ == "0.1.0"`; `lectern.errors.{LecternError, ConfigError, BadRequest, Forbidden, NotFound, Conflict}` each with class attribute `status: int` (500, 500, 400, 403, 404, 409); `lectern.cli.main(argv: list[str] | None = None) -> int` (stub; replaced in Task 9).

- [ ] **Step 1: Create the branch**

```bash
cd C:/Users/17146/Code/lectern
git checkout -b p1
```

- [ ] **Step 2: Write the packaging and repo files**

`pyproject.toml`:

```toml
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "lectern"
version = "0.1.0"
description = "A local web workspace for AI-assisted research projects"
readme = "README.md"
requires-python = ">=3.11"
dependencies = ["Markdown>=3.4"]

[project.optional-dependencies]
dev = ["pytest>=8"]

[project.scripts]
lectern = "lectern.cli:main"

[tool.setuptools.packages.find]
where = ["src"]

[tool.setuptools.package-data]
lectern = [
  "web/*",
  "web/katex/*",
  "web/katex/fonts/*",
  "templates/*",
  "modules/*/static/*",
]

[tool.pytest.ini_options]
testpaths = ["tests"]
norecursedirs = ["fixtures", "browser"]
addopts = "-q"
```

`.gitattributes`:

```
* text=auto eol=lf
*.png binary
*.woff binary
*.woff2 binary
*.ttf binary
```

`.gitignore`:

```
__pycache__/
*.egg-info/
.pytest_cache/
build/
dist/
*.tmp
```

`README.md`:

```markdown
# lectern

A local web workspace for a research project run by one human with one or more AI agents. The
human reads the project's documents in a browser and comments on them; agents read and answer the
same threads through the CLI, the HTTP API or the files.

## Quick start

    pip install -e <path-to-lectern>
    cd <your project>
    python -m lectern init        # writes lectern.toml and LECTERN.md (never overwrites)
    python -m lectern check       # validates the config, readers and paths
    python -m lectern serve --open

Everything lectern knows is in plain files under your project. It binds 127.0.0.1 only.
```

`AGENTS.md`:

```markdown
# Working on lectern

lectern is project-agnostic: no field, paper, person or harness is named in its code, tests,
fixtures or docs. Paper- or project-specific behaviour belongs in the adopting project's
`lectern.toml` and plugin readers.

## Layout

- `src/lectern/` — the package. `config.py`, `plugins.py`, `context.py`, `address.py`,
  `safewrite.py`, `threads/` (thread format, anchors, store, service), `http/` (server + routes),
  `cli.py`, `check.py`, `guide.py`, `templates/`, `modules/` (one package per module), `web/`
  (shell, API client, thread panel, anchors mirror, theme, vendored KaTeX).
- `tests/` — pytest, hermetic. `tests/fixtures/example-project/` is the generic example project.
- `tests/browser/` — headless-browser end-to-end check (`python tests/browser/run_check.py`).
- `docs/specs/` — design specs; `docs/plans/` — implementation plans; `docs/api.md` — API + CLI.

## Tests

    python -m pip install -e ".[dev]"
    python -m pytest
    python tests/browser/run_check.py      # after any change under web/ or a module's static/

JS tests need `node` (22+); they fail, never skip, when it is missing.

## Conventions

- Runtime: stdlib + `Markdown` only. Browser: plain ES modules, no build step, no CDN.
- Files are the database: never keep state that is not on disk.
- Writes go through `safewrite.update` (sha-checked, atomic, retrying replace).
- Thread files round-trip byte-for-byte; keep the file's own newline style.
- `threads/anchors.py` and `web/anchors.js` are mirrors; change both and keep
  `tests/test_anchor_parity.py` green.
- Never call `scrollIntoView` in the front end; scroll the specific pane (`scrollToCenter`).

## Adding a reader or a module

- Reader: a class decorated `@reader("name", shape="document" | "document-meta" | …)` whose
  `__init__(self, ctx, options, where)` validates its options with `plugins.read_options`.
  Built-ins are listed in `plugins._builtin_classes()`; a project adds its own in a `*.py` file
  under the directory named by `[project] plugins`.
- Module: subclass `modules.base.Module`, decorate with `@module`, set `name`, `title`,
  `default_enabled`, `static_dir` (holding `view.js`), implement `items()` and `item(id)`.

## Renaming

The name is spelled in: `src/lectern/__init__.py` (`NAME`), the package directory `src/lectern/`,
`pyproject.toml` (`name`, the console script), and the `lectern` references in `README.md`,
`AGENTS.md`, `docs/`. The config file name and the agent-guide file name derive from `NAME`.
```

- [ ] **Step 3: Write the failing test**

`tests/test_package.py`:

```python
import subprocess
import sys

import pytest

import lectern
from lectern import errors
from lectern.cli import main


def test_name_constant():
    assert lectern.NAME == "lectern"
    assert lectern.__version__ == "0.1.0"


def test_error_statuses():
    assert errors.LecternError.status == 500
    assert errors.ConfigError.status == 500
    assert errors.BadRequest.status == 400
    assert errors.Forbidden.status == 403
    assert errors.NotFound.status == 404
    assert errors.Conflict.status == 409
    assert issubclass(errors.Conflict, errors.LecternError)


def test_version_flag():
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0


def test_module_entry_point():
    out = subprocess.run([sys.executable, "-m", "lectern", "--version"],
                         capture_output=True, text=True, timeout=60)
    assert out.returncode == 0
    assert out.stdout.strip() == "lectern 0.1.0"
```

- [ ] **Step 4: Write the package files**

`src/lectern/__init__.py`:

```python
"""A local web workspace for AI-assisted research projects."""

NAME = "lectern"
__version__ = "0.1.0"
```

`src/lectern/errors.py`:

```python
"""Exception types. `status` is the HTTP status the server answers with."""


class LecternError(Exception):
    status = 500


class ConfigError(LecternError):
    status = 500


class BadRequest(LecternError):
    status = 400


class Forbidden(LecternError):
    status = 403


class NotFound(LecternError):
    status = 404


class Conflict(LecternError):
    status = 409
```

`src/lectern/__main__.py`:

```python
from .cli import main

raise SystemExit(main())
```

`src/lectern/cli.py` (stub; Task 9 replaces the whole file):

```python
"""Command-line interface."""
from __future__ import annotations

import argparse

from . import NAME, __version__


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog=NAME)
    parser.add_argument("--version", action="version", version=f"{NAME} {__version__}")
    parser.parse_args(argv)
    parser.print_help()
    return 0
```

- [ ] **Step 5: Install and run the tests**

```bash
cd C:/Users/17146/Code/lectern
python -m pip install -e ".[dev]"
python -m pytest
```

Expected: `4 passed`.

- [ ] **Step 6: Commit**

```bash
cd C:/Users/17146/Code/lectern
git add pyproject.toml .gitattributes .gitignore README.md AGENTS.md src tests
git commit -m "Scaffold the lectern package, packaging and agent guide

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---
### Task 2: Addresses and safe writes

**Files:**
- Create: `src/lectern/address.py`, `src/lectern/safewrite.py`
- Test: `tests/test_address.py`, `tests/test_safewrite.py`

**Interfaces:**
- Consumes: `lectern.errors.BadRequest`, `lectern.errors.Conflict`.
- Produces:
  - `address.Address(module: str, item: str)` (frozen dataclass; `str(a) == "module/item"`)
  - `address.ThreadId(address: Address, index: int, archived: bool)` (`str(t)` = `"mod/item#3"` or `"mod/item#a3"`)
  - `address.parse_address(text: str) -> Address` (raises `BadRequest`)
  - `address.format_address(module: str, item: str) -> str`
  - `address.valid_item_id(item: str) -> bool`, `address.valid_module_name(name: str) -> bool`
  - `address.parse_thread_id(text: str) -> ThreadId` (raises `BadRequest`)
  - `safewrite.StaleError(Conflict)`
  - `safewrite.sha256_bytes(data: bytes) -> str`
  - `safewrite.read_file(path: Path) -> tuple[str, str]` — `(text, sha)`; a missing file is `("", "")`
  - `safewrite.atomic_write_bytes(path: Path, data: bytes) -> None`
  - `safewrite.update(path: Path, expect_sha: str, transform: Callable[[str], str]) -> str` — returns the new sha
  - module constants `REPLACE_ATTEMPTS = 5`, `REPLACE_BASE_DELAY = 0.02`

- [ ] **Step 1: Write the failing tests**

`tests/test_address.py`:

```python
import pytest

from lectern.address import (Address, ThreadId, format_address, parse_address,
                             parse_thread_id, valid_item_id)
from lectern.errors import BadRequest


def test_parse_and_format_round_trip():
    a = parse_address("reviewer/07")
    assert a == Address("reviewer", "07")
    assert str(a) == "reviewer/07"
    assert format_address("figures", "rate-bands.v2") == "figures/rate-bands.v2"


@pytest.mark.parametrize("bad", [
    "", "reviewer", "reviewer/", "/07", "reviewer/07/x", "Reviewer/07", "reviewer/*",
    "reviewer/..", "reviewer/.", "reviewer/a b", "reviewer/07 ", "reviewer/a#b", None, 7,
])
def test_parse_address_rejects(bad):
    with pytest.raises(BadRequest):
        parse_address(bad)


def test_valid_item_id_rejects_dot_only_names():
    assert valid_item_id("a.b")
    assert not valid_item_id(".")
    assert not valid_item_id("..")
    assert not valid_item_id("...")


def test_thread_ids():
    live = parse_thread_id("reviewer/07#3")
    assert live == ThreadId(Address("reviewer", "07"), 3, False)
    assert str(live) == "reviewer/07#3"
    arch = parse_thread_id("reviewer/07#a2")
    assert arch.archived and arch.index == 2
    assert str(arch) == "reviewer/07#a2"


@pytest.mark.parametrize("bad", ["reviewer/07", "reviewer/07#", "reviewer/07#x",
                                 "reviewer/07#-1", "reviewer/07#1#2", "reviewer#1"])
def test_parse_thread_id_rejects(bad):
    with pytest.raises(BadRequest):
        parse_thread_id(bad)
```

`tests/test_safewrite.py`:

```python
import os
import threading

import pytest

from lectern import safewrite


def test_read_file_is_lossless_and_missing_reads_empty(tmp_path):
    p = tmp_path / "a.md"
    p.write_bytes(b"one\r\ntwo\n")
    text, sha = safewrite.read_file(p)
    assert text == "one\r\ntwo\n"
    assert sha == safewrite.sha256_bytes(b"one\r\ntwo\n")
    assert safewrite.read_file(tmp_path / "missing.md") == ("", "")


def test_update_writes_and_returns_new_sha(tmp_path):
    p = tmp_path / "sub" / "a.md"
    new_sha = safewrite.update(p, "", lambda cur: cur + "hello\n")
    assert p.read_bytes() == b"hello\n"
    assert new_sha == safewrite.sha256_bytes(b"hello\n")
    again = safewrite.update(p, new_sha, lambda cur: cur + "more\n")
    assert p.read_bytes() == b"hello\nmore\n"
    assert again == safewrite.sha256_bytes(b"hello\nmore\n")


def test_stale_sha_is_refused_and_nothing_written(tmp_path):
    p = tmp_path / "a.md"
    p.write_text("x\n", encoding="utf-8")
    with pytest.raises(safewrite.StaleError):
        safewrite.update(p, "deadbeef", lambda cur: "y\n")
    assert p.read_text(encoding="utf-8") == "x\n"
    with pytest.raises(safewrite.StaleError):
        safewrite.update(p, "", lambda cur: "y\n")


def test_transform_error_writes_nothing(tmp_path):
    p = tmp_path / "a.md"
    p.write_text("x\n", encoding="utf-8")
    _, sha = safewrite.read_file(p)

    def boom(cur):
        raise ValueError("refused")

    with pytest.raises(ValueError):
        safewrite.update(p, sha, boom)
    assert p.read_text(encoding="utf-8") == "x\n"
    assert os.listdir(tmp_path) == ["a.md"]


def test_no_temp_file_left_behind(tmp_path):
    p = tmp_path / "a.md"
    safewrite.update(p, "", lambda cur: "content\n")
    assert os.listdir(tmp_path) == ["a.md"]


def test_replace_retries_transient_permission_errors(tmp_path, monkeypatch):
    p = tmp_path / "a.md"
    p.write_text("old\n", encoding="utf-8")
    real = os.replace
    calls = {"n": 0}

    def flaky(src, dst):
        calls["n"] += 1
        if calls["n"] < 3:
            raise PermissionError("simulated transient lock")
        return real(src, dst)

    monkeypatch.setattr(safewrite.os, "replace", flaky)
    monkeypatch.setattr(safewrite, "REPLACE_BASE_DELAY", 0.001)
    safewrite.atomic_write_bytes(p, b"new\n")
    assert calls["n"] == 3
    assert p.read_bytes() == b"new\n"


def test_replace_exhausted_raises_and_cleans_up(tmp_path, monkeypatch):
    p = tmp_path / "a.md"
    p.write_bytes(b"old\n")

    def always(src, dst):
        raise PermissionError("simulated permanent lock")

    monkeypatch.setattr(safewrite.os, "replace", always)
    monkeypatch.setattr(safewrite, "REPLACE_BASE_DELAY", 0.001)
    with pytest.raises(PermissionError):
        safewrite.atomic_write_bytes(p, b"new\n")
    assert p.read_bytes() == b"old\n"
    assert os.listdir(tmp_path) == ["a.md"]


def test_cleanup_failure_does_not_shadow_original_error(tmp_path, monkeypatch):
    p = tmp_path / "a.md"
    p.write_text("old\n", encoding="utf-8")

    def fail_replace(src, dst):
        raise PermissionError("simulated permanent lock on replace")

    def fail_unlink(path):
        raise OSError("simulated lock on cleanup unlink")

    monkeypatch.setattr(safewrite.os, "replace", fail_replace)
    monkeypatch.setattr(safewrite.os, "unlink", fail_unlink)
    monkeypatch.setattr(safewrite, "REPLACE_BASE_DELAY", 0.001)
    with pytest.raises(PermissionError) as exc:
        safewrite.atomic_write_bytes(p, b"new\n")
    assert "replace" in str(exc.value)


def test_concurrent_updates_with_the_same_sha_cannot_both_win(tmp_path):
    p = tmp_path / "a.md"
    p.write_text("base\n", encoding="utf-8")
    _, sha = safewrite.read_file(p)
    results = []
    barrier = threading.Barrier(2)

    def worker(tag):
        barrier.wait()
        try:
            safewrite.update(p, sha, lambda cur: cur + tag + "\n")
            results.append("ok")
        except safewrite.StaleError:
            results.append("stale")

    ts = [threading.Thread(target=worker, args=(t,)) for t in ("a", "b")]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert sorted(results) == ["ok", "stale"]
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_address.py tests/test_safewrite.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'lectern.address'` (and `lectern.safewrite`).

- [ ] **Step 3: Implement `src/lectern/address.py`**

```python
"""Addresses (`module/item`) and thread ids (`module/item#3`, archived `module/item#a3`)."""
from __future__ import annotations

import re
from dataclasses import dataclass

from .errors import BadRequest

MODULE_RE = re.compile(r"^[a-z][a-z0-9-]*$")
ITEM_RE = re.compile(r"^[A-Za-z0-9._-]+$")
INDEX_RE = re.compile(r"^(a?)(\d+)$")


@dataclass(frozen=True)
class Address:
    module: str
    item: str

    def __str__(self) -> str:
        return f"{self.module}/{self.item}"


@dataclass(frozen=True)
class ThreadId:
    address: Address
    index: int
    archived: bool

    def __str__(self) -> str:
        return f"{self.address}#{'a' if self.archived else ''}{self.index}"


def valid_module_name(name) -> bool:
    return isinstance(name, str) and bool(MODULE_RE.match(name))


def valid_item_id(item) -> bool:
    """URL-safe and never '.', '..' or any other dots-only name (those would walk a path)."""
    return isinstance(item, str) and bool(ITEM_RE.match(item)) and set(item) != {"."}


def parse_address(text) -> Address:
    if not isinstance(text, str) or text.count("/") != 1:
        raise BadRequest(f"invalid address {text!r}: expected module/item")
    module, item = text.split("/")
    if not valid_module_name(module):
        raise BadRequest(f"invalid address {text!r}: module must match {MODULE_RE.pattern}")
    if not valid_item_id(item):
        raise BadRequest(f"invalid address {text!r}: item must match {ITEM_RE.pattern} "
                         "and not be dots only")
    return Address(module, item)


def format_address(module: str, item: str) -> str:
    return str(parse_address(f"{module}/{item}"))


def parse_thread_id(text) -> ThreadId:
    if not isinstance(text, str) or text.count("#") != 1:
        raise BadRequest(f"invalid thread id {text!r}: expected module/item#N")
    addr, index = text.split("#")
    m = INDEX_RE.match(index)
    if not m:
        raise BadRequest(f"invalid thread id {text!r}: index must be N or aN")
    return ThreadId(parse_address(addr), int(m.group(2)), m.group(1) == "a")
```

- [ ] **Step 4: Implement `src/lectern/safewrite.py`**

```python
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
```

- [ ] **Step 5: Run the tests**

Run: `python -m pytest`
Expected: all pass, 0 failed.

- [ ] **Step 6: Commit**

```bash
cd C:/Users/17146/Code/lectern
git add src/lectern/address.py src/lectern/safewrite.py tests/test_address.py tests/test_safewrite.py
git commit -m "Add addresses, thread ids and sha-checked atomic writes

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: Configuration loading and validation

**Files:**
- Create: `src/lectern/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Consumes: `lectern.NAME`, `lectern.errors.ConfigError`.
- Produces:
  - `config.CONFIG_FILENAME == "lectern.toml"`, `config.AGENT_GUIDE_FILENAME == "LECTERN.md"`, `config.ROLES == ("reviewer", "agent")`
  - `config.Person(key: str, name: str, role: str)` with `to_json() -> dict` (`{"key","name","role"}`)
  - `config.ModuleConfig(name: str, enabled: bool | None, options: dict)` — `options` excludes `enabled`
  - `config.Config(path: Path, root: Path, title: str, people: dict[str, Person], plugins: Path | None, roots: dict[str, Path], modules: dict[str, ModuleConfig])` with properties `reviewer -> Person`, `speakers -> list[str]`
  - `config.find_config(start: Path) -> Path` (walks up; raises `ConfigError`)
  - `config.load_config(path: Path) -> Config` (raises `ConfigError` naming the key path)

- [ ] **Step 1: Write the failing tests**

`tests/test_config.py`:

```python
import pytest

from lectern.config import (AGENT_GUIDE_FILENAME, CONFIG_FILENAME, find_config,
                            load_config)
from lectern.errors import ConfigError

GOOD = """
[project]
title = "Example"
plugins = ".lectern/plugins"

[people.AB]
name = "A. Researcher"
role = "reviewer"

[people.AI]
name = "Assistant"
role = "agent"

[roots]
project = "."
figures = "figures"

[modules.reviewer]
reader = "markdown-documents"
documents = "docs/*.md"

[modules.reviewer.threads]
live = "reviews/{item}.md"

[modules.questions]
enabled = false
"""


def write(tmp_path, text):
    p = tmp_path / CONFIG_FILENAME
    p.write_text(text, encoding="utf-8")
    return p


def test_filenames_derive_from_name():
    assert CONFIG_FILENAME == "lectern.toml"
    assert AGENT_GUIDE_FILENAME == "LECTERN.md"


def test_good_config_loads(tmp_path):
    cfg = load_config(write(tmp_path, GOOD))
    assert cfg.root == tmp_path.resolve()
    assert cfg.title == "Example"
    assert cfg.plugins == tmp_path.resolve() / ".lectern" / "plugins"
    assert list(cfg.people) == ["AB", "AI"]
    assert cfg.reviewer.key == "AB"
    assert cfg.speakers == ["AB", "AI"]
    assert cfg.people["AI"].to_json() == {"key": "AI", "name": "Assistant", "role": "agent"}
    assert list(cfg.roots) == ["project", "figures"]
    assert cfg.roots["figures"] == tmp_path.resolve() / "figures"
    rv = cfg.modules["reviewer"]
    assert rv.enabled is None
    assert rv.options["documents"] == "docs/*.md"
    assert rv.options["threads"] == {"live": "reviews/{item}.md"}
    assert cfg.modules["questions"].enabled is False
    assert "enabled" not in cfg.modules["questions"].options


def test_defaults(tmp_path):
    cfg = load_config(write(tmp_path, '[people.AB]\nname = "A"\nrole = "reviewer"\n'))
    assert cfg.title == tmp_path.name
    assert cfg.plugins is None
    assert cfg.roots == {"project": tmp_path.resolve()}
    assert cfg.modules == {}


def test_plugins_after_a_people_table_gets_a_hint(tmp_path):
    text = ('[people.AB]\nname = "A"\nrole = "reviewer"\n\n'
            '[people.AI]\nname = "B"\nrole = "agent"\nplugins = ".lectern/plugins"\n')
    with pytest.raises(ConfigError) as exc:
        load_config(write(tmp_path, text))
    assert "people.AI.plugins" in str(exc.value)
    assert "[project]" in str(exc.value)


@pytest.mark.parametrize("text, fragment", [
    ('[people.AB]\nname = "A"\nrole = "agent"\n', "exactly one"),
    ('[people.AB]\nname = "A"\nrole = "reviewer"\n[people.AC]\nname = "C"\nrole = "reviewer"\n',
     "exactly one"),
    ('[people.AB]\nname = "A"\nrole = "boss"\n', "people.AB.role"),
    ('[people.AB]\nrole = "reviewer"\n', "people.AB.name"),
    ('[people."A B"]\nname = "A"\nrole = "reviewer"\n', "speaker labels"),
    ('extra = 1\n[people.AB]\nname = "A"\nrole = "reviewer"\n', "unknown top-level"),
    ('[project]\ncolour = "red"\n[people.AB]\nname = "A"\nrole = "reviewer"\n', "project.colour"),
    ('[people.AB]\nname = "A"\nrole = "reviewer"\n[roots]\nabs = "C:/Windows"\n', "roots.abs"),
    ('[people.AB]\nname = "A"\nrole = "reviewer"\n[roots]\nslash = "/etc"\n', "roots.slash"),
    ('[people.AB]\nname = "A"\nrole = "reviewer"\n[modules.reviewer]\nenabled = "yes"\n',
     "modules.reviewer.enabled"),
    ('[people.AB]\nname = "A"\nrole = "reviewer"\n[modules.Bad]\n', "modules.Bad"),
    ('[people.AB\n', CONFIG_FILENAME),
])
def test_invalid_configs(tmp_path, text, fragment):
    with pytest.raises(ConfigError) as exc:
        load_config(write(tmp_path, text))
    assert fragment in str(exc.value)


def test_find_config_walks_up(tmp_path):
    p = write(tmp_path, GOOD)
    deep = tmp_path / "a" / "b"
    deep.mkdir(parents=True)
    assert find_config(deep) == p.resolve()


def test_find_config_fails_without_a_config(tmp_path):
    lonely = tmp_path / "lonely"
    lonely.mkdir()
    # Only meaningful if no ancestor of tmp_path carries a lectern.toml (true on a clean machine).
    with pytest.raises(ConfigError):
        find_config(lonely)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_config.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'lectern.config'`.

- [ ] **Step 3: Implement `src/lectern/config.py`**

```python
"""Load and validate the project's configuration file (`lectern.toml` at the project root)."""
from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from . import NAME
from .errors import ConfigError

CONFIG_FILENAME = f"{NAME}.toml"
AGENT_GUIDE_FILENAME = f"{NAME.upper()}.md"
ROLES = ("reviewer", "agent")
SPEAKER_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")
ROOT_NAME_RE = re.compile(r"^[A-Za-z0-9._-]+$")
MODULE_NAME_RE = re.compile(r"^[a-z][a-z0-9-]*$")
TOP_LEVEL_KEYS = ("project", "people", "roots", "modules")
PROJECT_KEYS = ("title", "plugins")
PERSON_KEYS = ("name", "role")


@dataclass(frozen=True)
class Person:
    key: str
    name: str
    role: str

    def to_json(self) -> dict:
        return {"key": self.key, "name": self.name, "role": self.role}


@dataclass(frozen=True)
class ModuleConfig:
    name: str
    enabled: bool | None  # None: not stated, the module class's default applies
    options: dict


@dataclass(frozen=True)
class Config:
    path: Path
    root: Path
    title: str
    people: dict
    plugins: Path | None
    roots: dict
    modules: dict

    @property
    def reviewer(self) -> Person:
        return next(p for p in self.people.values() if p.role == "reviewer")

    @property
    def speakers(self) -> list:
        return list(self.people)


def find_config(start: Path) -> Path:
    here = Path(start).resolve()
    for folder in (here, *here.parents):
        candidate = folder / CONFIG_FILENAME
        if candidate.is_file():
            return candidate
    raise ConfigError(f"no {CONFIG_FILENAME} in {here} or any parent directory")


def _table(value, where: str) -> dict:
    if not isinstance(value, dict):
        raise ConfigError(f"{where}: must be a table")
    return value


def _string(value, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{where}: must be a non-empty string")
    return value


def _relative(root: Path, value, where: str) -> Path:
    text = _string(value, where)
    if Path(text).is_absolute() or text.startswith(("/", "\\")):
        raise ConfigError(f"{where}: must be a path relative to the project root, got {text!r}")
    return root / text


def load_config(path: Path) -> Config:
    path = Path(path).resolve()
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise ConfigError(f"{path}: not found") from None
    except tomllib.TOMLDecodeError as exc:
        raise ConfigError(f"{path.name}: {exc}") from None
    root = path.parent

    unknown = [k for k in data if k not in TOP_LEVEL_KEYS]
    if unknown:
        raise ConfigError(f"{path.name}: unknown top-level key(s) {', '.join(unknown)}; "
                          f"allowed: {', '.join(TOP_LEVEL_KEYS)}")

    project = _table(data.get("project", {}), "project")
    for key in project:
        if key not in PROJECT_KEYS:
            raise ConfigError(f"project.{key}: unknown key; allowed: {', '.join(PROJECT_KEYS)}")
    title = _string(project["title"], "project.title") if "title" in project else root.name
    plugins = (_relative(root, project["plugins"], "project.plugins")
               if "plugins" in project else None)

    people = {}
    for key, entry in _table(data.get("people", {}), "people").items():
        where = f"people.{key}"
        if not SPEAKER_RE.match(key):
            raise ConfigError(f"{where}: speaker labels must match {SPEAKER_RE.pattern}")
        entry = _table(entry, where)
        for k in entry:
            if k not in PERSON_KEYS:
                hint = (" (put 'plugins' under [project]: TOML assigns a key written after a "
                        "table header to that table)") if k == "plugins" else ""
                raise ConfigError(f"{where}.{k}: unknown key; allowed: name, role{hint}")
        name = _string(entry.get("name"), f"{where}.name")
        role = entry.get("role")
        if role not in ROLES:
            raise ConfigError(f"{where}.role: must be one of {', '.join(ROLES)}")
        people[key] = Person(key, name, role)
    reviewers = [p for p in people.values() if p.role == "reviewer"]
    if len(reviewers) != 1:
        raise ConfigError(f"people: exactly one person must have role \"reviewer\", "
                          f"found {len(reviewers)}")

    roots = {}
    for name, value in _table(data.get("roots", {"project": "."}), "roots").items():
        if not ROOT_NAME_RE.match(name):
            raise ConfigError(f"roots.{name}: root names must match {ROOT_NAME_RE.pattern}")
        roots[name] = _relative(root, value, f"roots.{name}")

    modules = {}
    for name, entry in _table(data.get("modules", {}), "modules").items():
        where = f"modules.{name}"
        if not MODULE_NAME_RE.match(name):
            raise ConfigError(f"{where}: module names must match {MODULE_NAME_RE.pattern}")
        options = dict(_table(entry, where))
        enabled = options.pop("enabled", None)
        if enabled is not None and not isinstance(enabled, bool):
            raise ConfigError(f"{where}.enabled: must be true or false")
        modules[name] = ModuleConfig(name, enabled, options)

    return Config(path=path, root=root, title=title, people=people, plugins=plugins,
                  roots=roots, modules=modules)
```

- [ ] **Step 4: Run the tests**

Run: `python -m pytest`
Expected: all pass, 0 failed.

- [ ] **Step 5: Commit**

```bash
cd C:/Users/17146/Code/lectern
git add src/lectern/config.py tests/test_config.py
git commit -m "Load and validate lectern.toml

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: The thread file format

Ports `REF/tools/review_model.py` (parser, resolution rules, write path, injection guard) as pure
text functions with the speaker list as a parameter, and fixes four reference gaps: CRLF files
are kept CRLF (the reference wrote them back as LF); lines are split on `\n` only; a bare
`REJECT` resolves a thread (the reference regex `REJECTED?` required `REJECTE`); and the
separator rule that closes a thread is no longer shown as part of its last entry. A reply
written after a closing rule no longer leaves an extra blank line before it.

**Files:**
- Create: `src/lectern/threads/__init__.py` (empty), `src/lectern/threads/model.py`, `src/lectern/threads/mdstore.py`
- Test: `tests/test_mdstore.py`

**Interfaces:**
- Consumes: `lectern.errors.BadRequest`, `lectern.errors.NotFound`.
- Produces:
  - `model.Entry(speaker: str, text: str, verdict: str | None = None)` with property `placeholder -> bool` and `to_json() -> dict` (`{"speaker","text"}` plus `"verdict"` when set)
  - `model.Thread(header: str, raw: str, anchor: dict | None = None, entries: list[Entry] = [], resolved: bool = False, archived: bool = False)` with property `pending -> bool`
  - `model.ThreadFile(preamble: str, threads: list[Thread], newline: str = "\n")` with `serialize() -> str`
  - `mdstore.parse(text: str, speakers: list[str], archived: bool = False) -> ThreadFile`
  - `mdstore.append_thread(text: str, *, header: str, anchor: dict | None, body: str, author: str, speakers: list[str]) -> str`
  - `mdstore.append_entry(text: str, index: int, *, body: str, author: str, speakers: list[str], verdict: str | None = None) -> str` (`verdict` ∈ `{"approved", "rejected"}`)
  - `mdstore.check_header(header: str) -> None`, `mdstore.check_comment_text(text: str, speakers: list[str]) -> None` (raise `BadRequest`)
  - `mdstore.split_lines(text: str) -> list[str]`, `mdstore.newline_of(text: str) -> str`, `mdstore.verdict_of(text: str) -> str | None`, `mdstore.ends_with_rule(text: str) -> bool`, `mdstore.anchor_comment(anchor: dict) -> str`
  - regexes `HEADER_RE`, `VERDICT_RE`, `RESOLVED_NOTE_RE`

- [ ] **Step 1: Write the failing tests**

`tests/test_mdstore.py` (the three-backtick fence is built as `BT` so this file never contains a literal fence):

```python
import re

import pytest

from lectern.errors import BadRequest, NotFound
from lectern.threads import mdstore

SPEAKERS = ["AB", "AI"]
BT = "`" * 3

FIXTURE = (
    "# Threads for docs/results.md\n\n"
    "**Annotation format:**\n\n"
    f"{BT}\n"
    "## ¶N, optional location hint\n\n"
    "**AB:** your comment\n"
    "**AI:** the reply\n"
    "**AB:** APPROVED / REJECTED + reason\n"
    f"{BT}\n\n"
    "---\n\n"
    "## ¶3 · \"the onset date\"\n"
    '<!-- anchor: {"pid": "03-p3", "quote": "the onset date", "prefix": "", "suffix": ""} -->\n\n'
    "**AB:** Is this the median or the mean?\n\n"
    "**AI:** The median; I will say so.\n\n"
    "**AB:** [pending]\n\n"
    "---\n\n"
    "## ¶5, second sentence\n\n"
    "**AB**: Alternative spelling of the marker.\n\n"
    "**AI:** Fixed.\n\n"
    "**AB:** APPROVED\n\n"
    "----------\n\n"
    "## General comment\n\n"
    "**AB:** Mid-entry words do not count: I would not have APPROVED that.\n"
)


def independent_headers(text):
    """Re-derive '## ' headers with a separate, simple fence scan (not mdstore's code)."""
    in_fence, out = False, []
    for line in text.replace("\r\n", "\n").split("\n"):
        if line.strip().startswith((BT, "~~~")):
            in_fence = not in_fence
            continue
        if not in_fence:
            m = re.match(r"^##\s+(.*)$", line)
            if m:
                out.append(m.group(1).strip())
    return out


@pytest.mark.parametrize("text", [FIXTURE, FIXTURE.replace("\n", "\r\n")])
def test_round_trip_is_byte_identical_and_boundaries_are_right(text):
    tf = mdstore.parse(text, SPEAKERS)
    assert tf.serialize() == text
    assert [t.header for t in tf.threads] == independent_headers(text)


def test_fenced_example_is_not_a_thread():
    tf = mdstore.parse(FIXTURE, SPEAKERS)
    assert [t.header for t in tf.threads] == [
        '¶3 · "the onset date"', "¶5, second sentence", "General comment"]
    assert "Annotation format" in tf.preamble


def test_fence_inside_a_thread_yields_no_fabricated_entries():
    text = ("## Standing constraints\n\n- keep the scope small\n\n"
            f"{BT}\n## ¶N, hint\n\n**AB:** your comment\n**AI:** reply\n**AB:** APPROVED\n{BT}\n")
    tf = mdstore.parse(text, SPEAKERS)
    assert len(tf.threads) == 1
    assert tf.threads[0].entries == []
    assert tf.threads[0].resolved is False


def test_entries_and_both_speaker_spellings():
    tf = mdstore.parse(FIXTURE, SPEAKERS)
    assert [e.speaker for e in tf.threads[0].entries] == ["AB", "AI", "AB"]
    assert tf.threads[1].entries[0].speaker == "AB"
    assert tf.threads[1].entries[0].text == "Alternative spelling of the marker."


def test_unknown_speaker_line_is_continuation_text():
    tf = mdstore.parse("## t\n\n**AB:** first\n**ZZ:** not a person\n", SPEAKERS)
    assert len(tf.threads[0].entries) == 1
    assert "**ZZ:** not a person" in tf.threads[0].entries[0].text


def test_resolution_of_the_fixture():
    t0, t1, t2 = mdstore.parse(FIXTURE, SPEAKERS).threads
    assert t0.pending and not t0.resolved
    assert t0.entries[-1].text == "[pending]"      # the closing "---" is not entry text
    assert t1.entries[-1].text == "APPROVED"       # nor is a longer "----------" rule
    assert t1.resolved and t1.entries[-1].verdict == "approved"
    assert not t2.resolved


@pytest.mark.parametrize("last, resolved, verdict", [
    ("APPROVE", True, "approved"),
    ("APPROVED", True, "approved"),
    ("approved — reads well", True, "approved"),
    ("**APPROVED**", True, "approved"),
    ("REJECT", True, "rejected"),
    ("REJECTED — wrong figure", True, "rejected"),
    ("RESOLVED 2026-06-14", True, None),
    ("Correct interpretation, APPROVED", False, None),
    ("I agree with your take. APPROVE", False, None),
])
def test_resolution_rules(last, resolved, verdict):
    tf = mdstore.parse(f"## t\n\n**AI:** a question\n\n**AB:** {last}\n", SPEAKERS)
    assert tf.threads[0].resolved is resolved
    assert tf.threads[0].entries[-1].verdict == verdict


def test_anchor_parsing():
    tf = mdstore.parse(FIXTURE, SPEAKERS)
    assert tf.threads[0].anchor == {"pid": "03-p3", "quote": "the onset date",
                                    "prefix": "", "suffix": ""}
    bad = mdstore.parse("## t\n<!-- anchor: {not json} -->\n\n**AB:** x\n", SPEAKERS)
    assert bad.threads[0].anchor is None


def test_crlf_text_is_normalised_in_entries_and_headers():
    tf = mdstore.parse(FIXTURE.replace("\n", "\r\n"), SPEAKERS)
    assert tf.newline == "\r\n"
    for t in tf.threads:
        assert "\r" not in t.header
        assert all("\r" not in e.text for e in t.entries)


def test_only_newline_ends_a_line():
    text = "## a\n\n**AB:** x\u2028## not a header\x0c## nor this\n"
    tf = mdstore.parse(text, SPEAKERS)
    assert len(tf.threads) == 1
    assert tf.serialize() == text


def test_append_thread():
    out = mdstore.append_thread(FIXTURE, header='¶7 · "peak"', body="Only at high SNR?",
                                anchor={"pid": "03-p7", "quote": "peak", "prefix": "",
                                        "suffix": ""},
                                author="AB", speakers=SPEAKERS)
    tf = mdstore.parse(out, SPEAKERS)
    before = mdstore.parse(FIXTURE, SPEAKERS)
    assert len(tf.threads) == len(before.threads) + 1
    assert tf.preamble == before.preamble
    added = tf.threads[-1]
    assert added.header == '¶7 · "peak"'
    assert added.anchor["pid"] == "03-p7"
    assert [(e.speaker, e.text) for e in added.entries] == [("AB", "Only at high SNR?")]
    assert tf.serialize() == out
    assert out.startswith(FIXTURE)
    assert "\n\n---\n\n## ¶7" in out


def test_append_thread_reuses_an_existing_rule():
    for rule in ("---", "----------"):
        text = f"# F\n\n## one\n\n**AI:** a comment.\n\n{rule}\n"
        out = mdstore.append_thread(text, header="two", anchor=None, body="text",
                                    author="AB", speakers=SPEAKERS)
        assert out == text + "\n## two\n\n**AB:** text\n"


def test_append_thread_to_a_file_with_no_threads():
    text = "# F\n\nJust a preamble.\n"
    out = mdstore.append_thread(text, header="first", anchor=None, body="text",
                                author="AB", speakers=SPEAKERS)
    assert out == text + "\n## first\n\n**AB:** text\n"


def test_append_thread_keeps_crlf():
    crlf = FIXTURE.replace("\n", "\r\n")
    out = mdstore.append_thread(crlf, header="h", anchor={"pid": "p", "quote": "q",
                                                          "prefix": "", "suffix": ""},
                                body="line one\nline two", author="AB", speakers=SPEAKERS)
    assert out.count("\n") == out.count("\r\n")
    assert out.startswith(crlf)


def test_anchor_with_comment_terminator_round_trips():
    anchor = {"pid": "p", "quote": "a --> b }", "prefix": "", "suffix": ""}
    out = mdstore.append_thread("", header="h", anchor=anchor, body="x", author="AB",
                                speakers=SPEAKERS)
    assert mdstore.parse(out, SPEAKERS).threads[0].anchor == anchor
    line = next(ln for ln in out.split("\n") if ln.startswith("<!-- anchor:"))
    assert line.count("-->") == 1


def test_reply_replaces_the_authors_own_placeholder_and_keeps_the_rule():
    out = mdstore.append_entry(FIXTURE, 0, body="Thanks, fine.", author="AB", speakers=SPEAKERS)
    t0 = mdstore.parse(out, SPEAKERS).threads[0]
    assert "[pending]" not in t0.raw
    assert not t0.pending
    assert [e.speaker for e in t0.entries] == ["AB", "AI", "AB"]
    assert "**AB:** Thanks, fine.\n\n---\n\n## ¶5" in out
    assert mdstore.parse(out, SPEAKERS).serialize() == out


def test_reply_by_someone_else_keeps_the_placeholder():
    out = mdstore.append_entry(FIXTURE, 0, body="Noted.", author="AI", speakers=SPEAKERS)
    t0 = mdstore.parse(out, SPEAKERS).threads[0]
    assert [e.speaker for e in t0.entries] == ["AB", "AI", "AB", "AI"]
    assert t0.entries[2].placeholder


def test_verdicts():
    out = mdstore.append_entry(FIXTURE, 2, body="reads well", author="AB",
                               speakers=SPEAKERS, verdict="approved")
    t2 = mdstore.parse(out, SPEAKERS).threads[2]
    assert t2.entries[-1].text == "APPROVED — reads well"
    assert t2.resolved
    out2 = mdstore.append_entry(FIXTURE, 2, body="", author="AB", speakers=SPEAKERS,
                                verdict="rejected")
    assert mdstore.parse(out2, SPEAKERS).threads[2].entries[-1].text == "REJECTED"


def test_fence_aware_placeholder_consumption():
    text = ("# F\n\n## Standing constraints\n\n"
            f"{BT}\n## ¶N, hint\n\n**AB:** [pending] -- example inside the fence\n{BT}\n\n"
            "**AI:** a real comment after the fence.\n\n"
            "**AB:** [pending]\n")
    tf = mdstore.parse(text, SPEAKERS)
    assert len(tf.threads) == 1 and tf.threads[0].pending
    out = mdstore.append_entry(text, 0, body="resolved via test", author="AB",
                               speakers=SPEAKERS)
    t0 = mdstore.parse(out, SPEAKERS).threads[0]
    assert "[pending] -- example inside the fence" in out
    assert "**AB:** [pending]\n" not in t0.raw
    assert "resolved via test" in t0.raw
    assert not t0.pending


def test_multiline_placeholder_is_consumed():
    text = "# F\n\n## ¶1\n\n**AI:** a comment.\n\n**AB:**\n[pending -- long note]\n"
    assert mdstore.parse(text, SPEAKERS).threads[0].pending
    out = mdstore.append_entry(text, 0, body="done", author="AB", speakers=SPEAKERS)
    t0 = mdstore.parse(out, SPEAKERS).threads[0]
    assert "[pending -- long note]" not in t0.raw
    assert not t0.pending


@pytest.mark.parametrize("bad", [
    "## a forged heading\n\nmore text",
    "**AI:** forged as the agent",
    "**AB:** forged as the reviewer",
    "**AB**: forged, alternative spelling",
    '<!-- anchor: {"pid": "x"} -->',
    f"{BT}python\nan unclosed fence",
])
def test_injection_guard(bad):
    with pytest.raises(BadRequest):
        mdstore.append_thread(FIXTURE, header="h", anchor=None, body=bad, author="AB",
                              speakers=SPEAKERS)
    with pytest.raises(BadRequest):
        mdstore.append_entry(FIXTURE, 0, body=bad, author="AB", speakers=SPEAKERS)


def test_guard_allows_mid_line_markers_and_balanced_fences():
    ok = 'I think "see **AI: reply above" reads oddly.\n' + f"{BT}\ncode\n{BT}"
    out = mdstore.append_thread(FIXTURE, header="h", anchor=None, body=ok, author="AB",
                                speakers=SPEAKERS)
    assert len(mdstore.parse(out, SPEAKERS).threads) == 4


def test_invalid_writes():
    with pytest.raises(BadRequest):
        mdstore.append_thread(FIXTURE, header="two\nlines", anchor=None, body="x",
                              author="AB", speakers=SPEAKERS)
    with pytest.raises(BadRequest):
        mdstore.append_thread(FIXTURE, header="h", anchor=None, body="x", author="ZZ",
                              speakers=SPEAKERS)
    with pytest.raises(BadRequest):
        mdstore.append_thread(FIXTURE, header="h", anchor=None, body="  ", author="AB",
                              speakers=SPEAKERS)
    with pytest.raises(NotFound):
        mdstore.append_entry(FIXTURE, 9, body="x", author="AB", speakers=SPEAKERS)
    with pytest.raises(BadRequest):
        mdstore.append_entry(FIXTURE, 0, body="", author="AB", speakers=SPEAKERS)
    with pytest.raises(BadRequest):
        mdstore.append_entry(FIXTURE, 0, body="x", author="AB", speakers=SPEAKERS,
                             verdict="maybe")
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_mdstore.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'lectern.threads'`.

- [ ] **Step 3: Implement `src/lectern/threads/model.py`** (and create an empty `src/lectern/threads/__init__.py`)

```python
"""Thread data types."""
from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Entry:
    speaker: str
    text: str
    verdict: str | None = None  # "approved" | "rejected" | None

    @property
    def placeholder(self) -> bool:
        """An entry that only says its speaker owes the next move: '[pending ...]'."""
        return self.text.lstrip().startswith("[pending")

    def to_json(self) -> dict:
        out = {"speaker": self.speaker, "text": self.text}
        if self.verdict:
            out["verdict"] = self.verdict
        return out


@dataclass
class Thread:
    header: str
    raw: str
    anchor: dict | None = None
    entries: list = field(default_factory=list)
    resolved: bool = False
    archived: bool = False

    @property
    def pending(self) -> bool:
        return bool(self.entries) and self.entries[-1].placeholder


@dataclass
class ThreadFile:
    preamble: str
    threads: list
    newline: str = "\n"

    def serialize(self) -> str:
        return self.preamble + "".join(t.raw for t in self.threads)
```

- [ ] **Step 4: Implement `src/lectern/threads/mdstore.py`**

````python
"""The markdown thread format: parse, serialize and append, losslessly.

    ## ¶12 · "quoted text"
    <!-- anchor: {"pid": "...", "quote": "...", "prefix": "...", "suffix": "..."} -->

    **AB:** a comment

    **AI:** a reply

A thread is a `## ` header line plus `**<speaker>:**` entries (the `**<speaker>**:` spelling also
parses); speakers are the keys of [people]. Text before the first header is a free-form preamble.
Header and entry scans are fence-aware: lines inside ``` or ~~~ fences never count, so a fenced
example of the format (common in a file's preamble) is not mistaken for real threads.

A thread is resolved when its last entry begins -- at the very start -- with a verdict
(APPROVE, APPROVED, REJECT, REJECTED, optionally bold) or a closing note (RESOLVED ...). A verdict
word in the middle of an entry does not count: "I would not have APPROVED that" is not a verdict.

Thread.raw is a verbatim slice of the file and serialize() concatenates the slices, so an
untouched file round-trips byte for byte, CRLF included. Lines are split on "\\n" only.
"""
from __future__ import annotations

import json
import re

from ..errors import BadRequest, NotFound
from .model import Entry, Thread, ThreadFile

HEADER_RE = re.compile(r"^##\s+(.*)$")
ANCHOR_RE = re.compile(r"<!--\s*anchor:\s*(\{.*?\})\s*-->", re.DOTALL)
ANCHOR_MARK_RE = re.compile(r"<!--\s*anchor:", re.IGNORECASE)
# "APPROVE"/"APPROVED" and "REJECT"/"REJECTED". (The reference wrote REJECTED?, which never
# matched a bare "REJECT".)
VERDICT_RE = re.compile(r"^\s*(?:\*\*)?(APPROVED?|REJECT(?:ED)?)\b", re.IGNORECASE)
RESOLVED_NOTE_RE = re.compile(r"^\s*RESOLVED\b", re.IGNORECASE)
RULE_LINE_RE = re.compile(r"^-{3,}$")
TRAILING_RULE_RE = re.compile(r"(?:\r?\n)+-{3,}[ \t]*(?:\r?\n)*\Z")
ENTRY_TRAILING_RULE_RE = re.compile(r"(?:\n[ \t]*-{3,}[ \t]*)+\Z")
FENCES = ("```", "~~~")
VERDICT_WORDS = {"approved": "APPROVED", "rejected": "REJECTED"}


def entry_re(speakers) -> re.Pattern:
    names = sorted(speakers, key=len, reverse=True)
    if not names:
        return re.compile(r"(?!)")
    alternatives = "|".join(re.escape(s) for s in names)
    return re.compile(r"^\*\*(%s)(?::\*\*|\*\*:)[ \t]?(.*)$" % alternatives)


def split_lines(text: str) -> list:
    """Lines with their terminators. Only "\\n" ends a line (str.splitlines would also split
    on \\x0c, \\x1c-\\x1e, \\x85, \\u2028 and \\u2029, which markdown does not)."""
    parts = text.split("\n")
    lines = [p + "\n" for p in parts[:-1]]
    if parts[-1]:
        lines.append(parts[-1])
    return lines


def _content(line: str) -> str:
    if line.endswith("\r\n"):
        return line[:-2]
    if line.endswith("\n"):
        return line[:-1]
    return line


def newline_of(text: str) -> str:
    return "\r\n" if "\r\n" in text else "\n"


def _unfenced(lines):
    """(index, line) for lines outside ``` / ~~~ fences; fence lines themselves are skipped.
    Assumes fences do not nest."""
    in_fence = False
    for i, line in enumerate(lines):
        if _content(line).strip().startswith(FENCES):
            in_fence = not in_fence
            continue
        if not in_fence:
            yield i, line


def _iter_entries(lines, ere):
    """(speaker, text, start_index) per entry, fence-aware. An entry runs from its marker line
    to the next marker line, so multi-paragraph entries stay whole. start_index is the marker
    line's index in `lines`. The one scan that both parsing and placeholder removal use."""
    current = None
    for i, line in _unfenced(lines):
        m = ere.match(_content(line))
        if m:
            if current:
                yield _finish(current)
            current = (m.group(1), [m.group(2) + "\n"], i)
        elif current:
            current[1].append(line)
    if current:
        yield _finish(current)


def _finish(current):
    """An entry runs to the next marker or header, so the separator rule that closes a thread
    lands at the end of its last entry; it is dropped from the displayed text (raw is kept)."""
    speaker, parts, start = current
    text = "".join(parts).replace("\r\n", "\n").strip()
    return speaker, ENTRY_TRAILING_RULE_RE.sub("", text).strip(), start


def verdict_of(text: str):
    m = VERDICT_RE.match(text)
    if not m:
        return None
    return "approved" if m.group(1).upper().startswith("APPROVE") else "rejected"


def _anchor(raw: str):
    m = ANCHOR_RE.search(raw)
    if not m:
        return None
    try:
        value = json.loads(m.group(1))
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def parse(text: str, speakers, archived: bool = False) -> ThreadFile:
    ere = entry_re(speakers)
    lines = split_lines(text)
    newline = newline_of(text)
    starts = [i for i, line in _unfenced(lines) if HEADER_RE.match(_content(line))]
    if not starts:
        return ThreadFile(preamble=text, threads=[], newline=newline)
    preamble = "".join(lines[:starts[0]])
    bounds = starts + [len(lines)]
    threads = []
    for a, b in zip(bounds, bounds[1:]):
        raw = "".join(lines[a:b])
        header = HEADER_RE.match(_content(lines[a])).group(1).strip()
        entries = [Entry(s, t, verdict_of(t))
                   for s, t, _ in _iter_entries(split_lines(raw), ere)]
        last = entries[-1].text if entries else ""
        resolved = bool(entries) and bool(VERDICT_RE.match(last) or RESOLVED_NOTE_RE.match(last))
        threads.append(Thread(header=header, raw=raw, anchor=_anchor(raw), entries=entries,
                              resolved=resolved, archived=archived))
    return ThreadFile(preamble=preamble, threads=threads, newline=newline)


# --- write path -------------------------------------------------------------------------


def check_header(header) -> None:
    if not isinstance(header, str) or not header.strip():
        raise BadRequest("header: must be a non-empty string")
    if "\n" in header or "\r" in header:
        raise BadRequest("header: may not contain a newline")


def check_comment_text(text, speakers) -> None:
    """Refuse text that would change the file's structure when parsed back: a line that is a
    '## ' header or an entry marker (checked with the parser's own regexes), an anchor comment,
    or an unclosed fence (which would hide every later thread). Markers in mid-line are fine."""
    if not isinstance(text, str):
        raise BadRequest("text: must be a string")
    ere = entry_re(speakers)
    fences = 0
    for line in text.replace("\r\n", "\n").split("\n"):
        if HEADER_RE.match(line):
            raise BadRequest("text: a line looks like a '## ' thread header and would be "
                             f"misparsed as one: {line[:60]!r}")
        if ere.match(line):
            raise BadRequest("text: a line looks like an entry marker and would be misparsed "
                             f"as a new entry: {line[:60]!r}")
        if line.strip().startswith(FENCES):
            fences += 1
    if ANCHOR_MARK_RE.search(text):
        raise BadRequest("text: contains an '<!-- anchor:' comment")
    if fences % 2:
        raise BadRequest("text: opens a code fence without closing it; that would hide every "
                         "later thread in the file")


def ends_with_rule(text: str) -> bool:
    """True if `text`, ignoring trailing blank lines, ends in a thematic break of 3+ dashes."""
    trimmed = text.rstrip()
    if not trimmed:
        return False
    return bool(RULE_LINE_RE.match(trimmed.split("\n")[-1].strip()))


def anchor_comment(anchor: dict) -> str:
    body = json.dumps(anchor, ensure_ascii=False).replace("-->", "--\\u003e")
    return f"<!-- anchor: {body} -->"


def _with_newlines(text: str, newline: str) -> str:
    return text.replace("\r\n", "\n").replace("\n", newline)


def _check_author(author, speakers) -> None:
    if author not in speakers:
        raise BadRequest(f"author: {author!r} is not in [people]")


def append_thread(text: str, *, header: str, anchor, body: str, author: str, speakers) -> str:
    check_header(header)
    check_comment_text(body, speakers)
    _check_author(author, speakers)
    if not body.strip():
        raise BadRequest("text: must not be empty")
    tf = parse(text, speakers)
    nl = tf.newline
    out = tf.serialize()
    if out and not out.endswith("\n"):
        out += nl
    if tf.threads and not ends_with_rule(out):
        out += nl + "---" + nl
    out += nl + "## " + header.strip() + nl
    if anchor:
        out += anchor_comment(anchor) + nl
    out += nl + f"**{author}:** " + _with_newlines(body.strip(), nl) + nl
    return out


def _strip_last_entry(raw: str, speakers) -> str:
    lines = split_lines(raw)
    last = None
    for _speaker, _text, start in _iter_entries(lines, entry_re(speakers)):
        last = start
    return raw if last is None else "".join(lines[:last])


def append_entry(text: str, index: int, *, body: str, author: str, speakers,
                 verdict: str | None = None) -> str:
    """Append an entry to thread `index`. A trailing '[pending' placeholder written by the
    same author is replaced, not stacked under. A separator rule closing the thread is kept."""
    body = body or ""
    check_comment_text(body, speakers)
    _check_author(author, speakers)
    if verdict is not None and verdict not in VERDICT_WORDS:
        raise BadRequest("verdict: must be 'approved' or 'rejected'")
    tf = parse(text, speakers)
    if not 0 <= index < len(tf.threads):
        raise NotFound(f"no thread at index {index}")
    payload = body.strip()
    if verdict:
        payload = VERDICT_WORDS[verdict] + (" — " + payload if payload else "")
    if not payload:
        raise BadRequest("text: required unless a verdict is given")
    nl = tf.newline
    thread = tf.threads[index]
    raw = thread.raw
    trailing = ""
    m = TRAILING_RULE_RE.search(raw)
    if m:
        trailing = m.group(0)
        raw = raw[:m.start()]
    if thread.entries and thread.entries[-1].placeholder \
            and thread.entries[-1].speaker == author:
        raw = _strip_last_entry(raw, speakers)
    thread.raw = (raw.rstrip("\r\n") + nl + nl + f"**{author}:** "
                  + _with_newlines(payload, nl) + (trailing if trailing else nl))
    return tf.serialize()
````

- [ ] **Step 5: Run the tests**

Run: `python -m pytest`
Expected: all pass, 0 failed.

- [ ] **Step 6: Commit**

```bash
cd C:/Users/17146/Code/lectern
git add src/lectern/threads tests/test_mdstore.py
git commit -m "Add the lossless, fence-aware markdown thread format

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Anchors — Python resolver, JS mirror, parity test

Ports `REF/tools/review_lib/anchors.py` unchanged in behaviour and extracts the anchor half of
`REF/site/assets/review/app.js` (`makeAnchor`, `resolveAnchor` and helpers, `pidOrdinal`,
`threadSortKey`, `compareSortKeys`) into an ES module. Adds `default_header`/`defaultHeader`,
which collapse whitespace in the quote (a quote spanning a soft line break used to produce a
header with a newline, which the server refuses).

**Files:**
- Create: `src/lectern/threads/anchors.py`, `src/lectern/web/anchors.js`
- Create: `tests/jsharness.py`
- Test: `tests/test_anchors.py`, `tests/test_anchor_parity.py`

**Interfaces:**
- Produces (Python, `lectern.threads.anchors`):
  - `CONTEXT = 32`
  - `Resolution(pid: str | None, start: int, end: int, status: str)` dataclass; status ∈ `block | exact | context | normalized | section | orphan`
  - `make_anchor(pid: str, block_text: str, start: int, end: int) -> dict`
  - `resolve(anchor: dict, blocks: list[tuple[str, str]]) -> Resolution`
  - `paragraph_number(pid: str | None) -> str`, `truncate(text: str, n: int) -> str`, `default_header(anchor: dict | None) -> str`
- Produces (JS, `/web/anchors.js`, ES module exports): `CONTEXT`, `makeAnchor(pid, text, start, end)`, `resolveAnchor(anchor, blocks)` (blocks: `[{pid, text}]`, returns `{pid, start, end, status}`), `paragraphNumber(pid)`, `pidOrdinal(pid)`, `NO_POSITION` (`[Infinity, 0]`, frozen), `threadSortKey(res, anchor)`, `compareSortKeys(a, b)`, `defaultHeader(anchor)`
- Produces (tests): `tests/jsharness.py` with `require_node() -> str`, `stage(tmp: Path) -> Path`, `run_node(tmp: Path, script: str, payload=None)` (script is an ES-module driver written to `tmp/driver.js`; it reads the payload from the JSON file at `process.argv[2]` and prints JSON to stdout).

- [ ] **Step 1: Write the test harness `tests/jsharness.py`**

```python
"""Run the browser's ES modules under Node for tests.

The JS is copied into a temp tree that mirrors the server's URL layout (web/...,
modules/reviewer/...) with a package.json marking .js files as ES modules, so the modules'
own relative imports resolve exactly as they do in the browser. A missing `node` FAILS the test
(it never skips), so a run that could not execute the JS never looks like a pass."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

import lectern

PKG = Path(lectern.__file__).resolve().parent
WEB = PKG / "web"
REVIEWER_STATIC = PKG / "modules" / "reviewer" / "static"


def require_node() -> str:
    node = shutil.which("node")
    if node is None:
        pytest.fail("`node` is not on PATH: the JavaScript checks did not run. "
                    "Install Node.js 22+ to restore this coverage.")
    return node


def stage(tmp: Path) -> Path:
    (tmp / "web").mkdir(parents=True, exist_ok=True)
    for f in WEB.glob("*.js"):
        shutil.copy(f, tmp / "web" / f.name)
    if REVIEWER_STATIC.is_dir():
        dest = tmp / "modules" / "reviewer"
        dest.mkdir(parents=True, exist_ok=True)
        for f in REVIEWER_STATIC.glob("*.js"):
            shutil.copy(f, dest / f.name)
    katex = WEB / "katex" / "katex.min.js"
    if katex.is_file():
        shutil.copy(katex, tmp / "katex.cjs")  # UMD bundle: load it with require()
    (tmp / "package.json").write_text('{"type": "module"}\n', encoding="utf-8")
    return tmp


def run_node(tmp: Path, script: str, payload=None):
    node = require_node()
    stage(tmp)
    (tmp / "driver.js").write_text(script, encoding="utf-8")
    (tmp / "input.json").write_text(json.dumps({} if payload is None else payload),
                                    encoding="utf-8")
    result = subprocess.run([node, str(tmp / "driver.js"), str(tmp / "input.json")],
                            capture_output=True, text=True, encoding="utf-8", timeout=60,
                            cwd=str(tmp))
    if result.returncode != 0:
        raise AssertionError(f"node failed (exit {result.returncode}):\n{result.stderr}")
    return json.loads(result.stdout)
```

- [ ] **Step 2: Write the failing tests**

`tests/test_anchors.py` (ported from `test_anchors()` in the reference suite; pids are generic):

```python
from lectern.threads import anchors

PARA = ("It also cannot be constrained by matching: the score is a peak-normalized "
        "cross-correlation, so a flat magnitude rescaling of the trace leaves it unchanged.")
BLOCKS = [("03-p1", "An earlier paragraph."), ("03-p2", PARA)]
QUOTE = "peak-normalized cross-correlation"
START = PARA.index(QUOTE)
A = anchors.make_anchor("03-p2", PARA, START, START + len(QUOTE))

GOOD_CONTEXT = "Some prefix words. the rate rises and then a specific suffix marker XYZ."
DUP = "the rate rises"


def test_make_anchor_and_exact():
    assert A["quote"] == QUOTE
    r = anchors.resolve(A, BLOCKS)
    assert (r.pid, r.status) == ("03-p2", "exact")
    assert PARA[r.start:r.end] == QUOTE


def test_duplicate_in_block_disambiguated_by_context():
    dup = "the rate rises. Then the rate rises again."
    second = dup.rindex(DUP)
    a = anchors.make_anchor("03-p9", dup, second, second + len(DUP))
    r = anchors.resolve(a, [("03-p9", dup)])
    assert (r.status, r.start) == ("context", second)


def test_whitespace_change_inside_quote_is_normalized():
    rewrapped = PARA.replace(QUOTE, "peak-normalized   cross-correlation")
    assert anchors.resolve(A, [("03-p2", rewrapped)]).status == "normalized"


def test_inserted_paragraph_falls_back_to_section_search():
    shifted = [("03-p1", "Brand new paragraph."), ("03-p2", "An earlier paragraph."),
               ("03-p3", PARA)]
    r = anchors.resolve(A, shifted)
    assert r.pid == "03-p3" and r.status == "section"
    assert (r.start, r.end) == (START, START + len(QUOTE))


def test_deleted_quote_orphans_with_contractual_zeros():
    r = anchors.resolve(A, [("03-p2", "This paragraph was rewritten entirely.")])
    assert (r.pid, r.start, r.end, r.status) == (None, 0, 0, "orphan")


def test_cross_block_search_scores_globally():
    gstart = GOOD_CONTEXT.index(DUP)
    a = anchors.make_anchor("03-p9", GOOD_CONTEXT, gstart, gstart + len(DUP))
    r = anchors.resolve(a, [("03-p2", "...the rate rises here too, coincidentally."),
                            ("03-p12", GOOD_CONTEXT)])
    assert (r.pid, r.status) == ("03-p12", "section")
    assert GOOD_CONTEXT[r.start:r.end] == DUP


def test_zero_score_cross_block_tie_orphans():
    src = "PREFIX_END_UNIQUEZ the rate rises SUFFIX_START_UNIQUEQ"
    s = src.index(DUP)
    a = anchors.make_anchor("03-p9", src, s, s + len(DUP))
    r = anchors.resolve(a, [("03-p2", "Xthe rate risesY"), ("03-p12", "Wthe rate risesV")])
    assert (r.pid, r.start, r.end, r.status) == (None, 0, 0, "orphan")


def test_nonzero_cross_block_tie_orphans():
    src = "Common prefix here. the rate rises common suffix here."
    s = src.index(DUP)
    a = anchors.make_anchor("03-p9", src, s, s + len(DUP))
    r = anchors.resolve(a, [("03-p2", src), ("03-p5", src), ("03-p12", src)])
    assert r.status == "orphan"


def test_clear_winner_is_not_orphaned():
    gstart = GOOD_CONTEXT.index(DUP)
    a = anchors.make_anchor("03-p9", GOOD_CONTEXT, gstart, gstart + len(DUP))
    r = anchors.resolve(a, [
        ("03-p1", "Nothing similar here at all before the rate rises quite different."),
        ("03-p2", GOOD_CONTEXT),
        ("03-p3", "Another totally unrelated context the rate rises trailing off oddly."),
    ])
    assert (r.pid, r.status) == ("03-p2", "section")


def test_block_level_anchor():
    a = anchors.make_anchor("03-p2", PARA, 0, 0)
    assert a["quote"] == ""
    r = anchors.resolve(a, BLOCKS)
    assert (r.pid, r.start, r.end, r.status) == ("03-p2", 0, 0, "block")
    gone = anchors.resolve({"pid": "nope", "quote": ""}, BLOCKS)
    assert gone.status == "orphan"


def test_default_header():
    assert anchors.default_header(None) == "General comment"
    assert anchors.default_header({"pid": "03-p12", "quote": ""}) == "¶12"
    assert anchors.default_header({"pid": "03-p12", "quote": "the rate\n  rises"}) == \
        "¶12 · “the rate rises”"
    long = "x" * 80
    assert anchors.default_header({"pid": "03-p1", "quote": long}) == \
        "¶1 · “" + "x" * 59 + "…”"
    assert anchors.default_header({"pid": "odd", "quote": ""}) == "¶odd"
```

`tests/test_anchor_parity.py` (ported from `_anchor_parity_cases`, `test_js_anchor_parity`, `test_js_mirror` and the sort-key half of `test_js_gutter_helpers`):

```python
from pathlib import Path

from jsharness import WEB, run_node
from lectern.threads import anchors

DUP = "the rate rises"
PARA = ("It also cannot be constrained by matching: the score is a peak-normalized "
        "cross-correlation, so a flat magnitude rescaling of the trace leaves it unchanged.")
GOOD = "Some prefix words. the rate rises and then a specific suffix marker XYZ."


def cases():
    out = []
    blocks = [["03-p1", "An earlier paragraph."], ["03-p2", PARA]]
    q = "peak-normalized cross-correlation"
    s = PARA.index(q)
    a = anchors.make_anchor("03-p2", PARA, s, s + len(q))
    out.append(("exact", a, blocks))
    dup = "the rate rises. Then the rate rises again."
    second = dup.rindex(DUP)
    out.append(("context-dup", anchors.make_anchor("03-p9", dup, second, second + len(DUP)),
                [["03-p9", dup]]))
    out.append(("normalized", a, [["03-p2", PARA.replace(q, "peak-normalized   "
                                                            "cross-correlation")]]))
    out.append(("shifted-fallback", a, [["03-p1", "Brand new paragraph."],
                                        ["03-p2", "An earlier paragraph."], ["03-p3", PARA]]))
    out.append(("orphan-deleted", a, [["03-p2", "This paragraph was rewritten entirely."]]))
    g = GOOD.index(DUP)
    a3 = anchors.make_anchor("03-p9", GOOD, g, g + len(DUP))
    out.append(("crossblock-clear", a3, [["03-p2", "...the rate rises here too, "
                                                   "coincidentally."], ["03-p12", GOOD]]))
    src = "PREFIX_END_UNIQUEZ the rate rises SUFFIX_START_UNIQUEQ"
    s2 = src.index(DUP)
    out.append(("crossblock-ambiguous-zero",
                anchors.make_anchor("03-p9", src, s2, s2 + len(DUP)),
                [["03-p2", "Xthe rate risesY"], ["03-p12", "Wthe rate risesV"]]))
    out.append(("block-level", anchors.make_anchor("03-p2", PARA, 0, 0), blocks))
    out.append(("block-orphan", {"pid": "does-not-exist", "quote": "", "prefix": "",
                                 "suffix": ""}, blocks))
    tie = "Common prefix here. the rate rises common suffix here."
    t = tie.index(DUP)
    out.append(("crossblock-tie-nonzero", anchors.make_anchor("03-p9", tie, t, t + len(DUP)),
                [["03-p2", tie], ["03-p5", tie], ["03-p12", tie]]))
    out.append(("crossblock-clearwinner", a3, [
        ["03-p1", "Nothing similar here at all before the rate rises quite different."],
        ["03-p2", GOOD],
        ["03-p3", "Another totally unrelated context the rate rises trailing off oddly."]]))
    out.append(("in-block-tie", {"pid": "03-p9", "quote": DUP, "prefix": "ZZZZ_NOMATCH_",
                                 "suffix": "_NOMATCH_ZZZZ"},
                [["03-p9", "Prefix1 the rate rises Suffix1. Prefix2 the rate rises Suffix2."]]))
    out.append(("crossblock-normalized-fallback",
                {"pid": "does-not-exist", "quote": DUP, "prefix": "", "suffix": ""},
                [["03-p1", "An unrelated first paragraph with nothing relevant."],
                 ["03-p2", "This block has   the rate   rises spread with odd spacing."]]))
    return out


DRIVER = """
import fs from "node:fs";
import * as A from "./web/anchors.js";
const input = JSON.parse(fs.readFileSync(process.argv[2], "utf-8"));
const inf = (x) => (x === Infinity ? "Infinity" : x);
const out = { resolve: {}, headers: [], keys: {}, order: [] };
for (const [name, anchor, blocks] of input.cases) {
  out.resolve[name] = A.resolveAnchor(anchor, blocks.map(([pid, text]) => ({ pid, text })));
}
out.headers = input.headers.map((a) => A.defaultHeader(a));
for (const [name, res, anchor] of input.keys) {
  const k = A.threadSortKey(res, anchor);
  out.keys[name] = [inf(k[0]), inf(k[1])];
}
const items = input.order.map(([name, res, anchor]) => ({ name, key: A.threadSortKey(res, anchor) }));
items.sort((a, b) => A.compareSortKeys(a.key, b.key));
out.order = items.map((x) => x.name);
process.stdout.write(JSON.stringify(out));
"""

HEADER_ANCHORS = [None, {"pid": "03-p12", "quote": ""},
                  {"pid": "03-p12", "quote": "the rate\n  rises"},
                  {"pid": "03-p1", "quote": "x" * 80}, {"pid": "odd", "quote": ""}]


def test_js_mirror_is_structurally_complete():
    js = (WEB / "anchors.js").read_text(encoding="utf-8")
    for name in ("makeAnchor", "resolveAnchor", "normalizeText", "bestByContext",
                 "threadSortKey", "compareSortKeys", "defaultHeader"):
        assert name in js
    for status in ("exact", "context", "normalized", "section", "orphan", "block"):
        assert f'"{status}"' in js


def test_python_and_js_agree(tmp_path: Path):
    cs = cases()
    payload = {
        "cases": cs,
        "headers": HEADER_ANCHORS,
        "keys": [
            ["span", {"pid": "03-p12", "start": 57, "end": 80, "status": "exact"},
             {"pid": "03-p12", "quote": "x"}],
            ["moved", {"pid": "03-p3", "start": 5, "end": 9, "status": "section"},
             {"pid": "03-p2", "quote": "x"}],
            ["orphan", {"pid": None, "start": 0, "end": 0, "status": "orphan"},
             {"pid": "03-p9", "quote": "gone"}],
            ["block", {"pid": "03-p4", "start": 0, "end": 0, "status": "block"},
             {"pid": "03-p4", "quote": ""}],
            ["paragraph", None, {"pid": "03-p4", "quote": ""}],
            ["legacy", None, {}],
            ["odd-pid", None, {"pid": "weird"}],
        ],
        "order": [
            ["legacy-a", None, {}],
            ["p12-span57", {"pid": "03-p12", "start": 57, "end": 60, "status": "exact"},
             {"pid": "03-p12"}],
            ["p4-paragraph", None, {"pid": "03-p4", "quote": ""}],
            ["p12-span3", {"pid": "03-p12", "start": 3, "end": 6, "status": "context"},
             {"pid": "03-p12"}],
            ["p9-orphan", {"pid": None, "start": 0, "end": 0, "status": "orphan"},
             {"pid": "03-p9"}],
            ["p12-paragraph", None, {"pid": "03-p12", "quote": ""}],
            ["legacy-b", None, {}],
        ],
    }
    out = run_node(tmp_path, DRIVER, payload)
    for name, anchor, blocks in cs:
        r = anchors.resolve(anchor, [tuple(b) for b in blocks])
        js = out["resolve"][name]
        assert (js["pid"], js["start"], js["end"], js["status"]) == \
            (r.pid, r.start, r.end, r.status), name
    assert out["headers"] == [anchors.default_header(a) for a in HEADER_ANCHORS]
    assert out["keys"] == {"span": [12, 57], "moved": [3, 5], "orphan": [9, -1],
                           "block": [4, -1], "paragraph": [4, -1],
                           "legacy": ["Infinity", 0], "odd-pid": ["Infinity", -1]}
    assert out["order"] == ["p4-paragraph", "p9-orphan", "p12-paragraph", "p12-span3",
                            "p12-span57", "legacy-a", "legacy-b"]
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `python -m pytest tests/test_anchors.py tests/test_anchor_parity.py`
Expected: FAIL — `ImportError` for `lectern.threads.anchors` / missing `web/anchors.js`.

- [ ] **Step 4: Create `src/lectern/threads/anchors.py`**

Copy `REF/tools/review_lib/anchors.py` to `src/lectern/threads/anchors.py`, then make exactly these changes:

1. Replace the module docstring's final paragraph

   ```
   This module is pure. site/assets/review/app.js mirrors it, and
   tools/test_review_tool.py tests both against the same fixtures.
   ```

   with

   ```
   This module is pure. web/anchors.js mirrors it; tests/test_anchor_parity.py runs both over
   the same fixtures and requires identical results.
   ```

2. In the same docstring, replace `Task 11's app.js mirrors these` with `web/anchors.js mirrors these`, and replace every `section` used as a place name ("a section-wide search", "elsewhere in the section") with `document` (e.g. `found elsewhere in the document via a context-scored search`). Leave the status name `"section"` itself unchanged.

3. Add `import re` below `from dataclasses import dataclass`, and append these functions at the end of the file:

```python
def paragraph_number(pid) -> str:
    """'03-p12' -> '12'; any other shape is returned whole (or '' for None)."""
    m = re.search(r"-p(\d+)$", pid or "")
    return m.group(1) if m else (pid or "")


def truncate(text: str, n: int) -> str:
    return text if len(text) <= n else text[:n - 1] + "…"


def default_header(anchor) -> str:
    """The thread header written when a comment gives none; mirrored by defaultHeader() in
    web/anchors.js. Whitespace in the quote is collapsed so the header is one line."""
    if not anchor or not anchor.get("pid"):
        return "General comment"
    number = paragraph_number(anchor["pid"])
    quote = " ".join((anchor.get("quote") or "").split())
    if quote:
        return f"¶{number} · “{truncate(quote, 60)}”"
    return f"¶{number}"
```

- [ ] **Step 5: Create `src/lectern/web/anchors.js`**

```js
/* Quote + context anchors: a mirror of lectern/threads/anchors.py. Change one, change the
   other; tests/test_anchor_parity.py runs both over the same fixtures.

   Resolution.status is one of six values:
     "block"      - empty-quote (paragraph-level) comment; the named pid's block, no span.
     "exact"      - the quote occurs exactly once in the named block.
     "context"    - it occurs more than once there; prefix/suffix picked the occurrence.
     "normalized" - not found verbatim, found after collapsing whitespace runs.
     "section"    - not (uniquely) found in the named block; found elsewhere in the document by
                    a context-scored search across every block, with one best-scoring block.
     "orphan"     - not found anywhere, or the best cross-block score is tied across more than
                    one distinct block (at any score, zero included): never guess. */

export const CONTEXT = 32;

export function makeAnchor(pid, text, start, end) {
  return {
    pid: pid,
    quote: text.slice(start, end),
    prefix: text.slice(Math.max(0, start - CONTEXT), start),
    suffix: text.slice(end, end + CONTEXT),
  };
}

function allOccurrences(hay, needle) {
  const out = [];
  let i = hay.indexOf(needle);
  while (i !== -1) { out.push(i); i = hay.indexOf(needle, i + 1); }
  return out;
}

function commonPrefix(a, b) {
  let n = 0;
  while (n < Math.min(a.length, b.length) && a[n] === b[n]) n++;
  return n;
}

function commonSuffix(a, b) {
  let n = 0;
  while (n < Math.min(a.length, b.length) && a[a.length - 1 - n] === b[b.length - 1 - n]) n++;
  return n;
}

/* How much of the anchor's prefix/suffix the text around [start, end) reproduces. Shared by
   in-block disambiguation and the cross-block search, as in anchors.py's _score_at. */
function scoreAt(text, start, end, prefix, suffix) {
  const before = text.slice(Math.max(0, start - CONTEXT), start);
  const after = text.slice(end, end + CONTEXT);
  return commonSuffix(before, prefix) + commonPrefix(after, suffix);
}

function bestByContext(text, hits, quote, prefix, suffix) {
  let best = hits[0], bestScore = -1;
  hits.forEach((i) => {
    const score = scoreAt(text, i, i + quote.length, prefix, suffix);
    if (score > bestScore) { best = i; bestScore = score; }
  });
  return best;
}

/* Collapse whitespace runs, keeping a map back to original offsets. */
function normalizeText(text) {
  const out = [], map = [];
  let prevSpace = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (/\s/.test(ch)) {
      if (prevSpace) continue;
      out.push(" "); map.push(i); prevSpace = true;
    } else {
      out.push(ch); map.push(i); prevSpace = false;
    }
  }
  map.push(text.length);
  return { text: out.join(""), map: map };
}

function findNormalized(text, quote) {
  const n = normalizeText(text);
  const q = normalizeText(quote).text.trim();
  if (!q) return null;
  const i = n.text.indexOf(q);
  if (i === -1) return null;
  return { start: n.map[i], end: n.map[Math.min(i + q.length, n.map.length - 1)] };
}

export function resolveAnchor(anchor, blocks) {
  const quote = (anchor && anchor.quote) || "";
  const pid = anchor && anchor.pid;
  const prefix = (anchor && anchor.prefix) || "";
  const suffix = (anchor && anchor.suffix) || "";
  const byPid = Object.create(null);
  blocks.forEach((b) => { byPid[b.pid] = b.text; });

  if (!quote) {
    return (pid in byPid)
      ? { pid: pid, start: 0, end: 0, status: "block" }
      : { pid: null, start: 0, end: 0, status: "orphan" };
  }

  const text = byPid[pid];
  if (text !== undefined) {
    const hits = allOccurrences(text, quote);
    if (hits.length === 1) return { pid: pid, start: hits[0], end: hits[0] + quote.length, status: "exact" };
    if (hits.length > 1) {
      const i = bestByContext(text, hits, quote, prefix, suffix);
      return { pid: pid, start: i, end: i + quote.length, status: "context" };
    }
    const norm = findNormalized(text, quote);
    if (norm) return { pid: pid, start: norm.start, end: norm.end, status: "normalized" };
  }

  /* Score every candidate span in every block globally: a first-block-wins search would let an
     exact quote with the wrong context beat a perfect-context match later on. */
  const candidates = [];
  blocks.forEach((b) => {
    const hits = allOccurrences(b.text, quote);
    if (hits.length) {
      hits.forEach((i) => {
        const end = i + quote.length;
        candidates.push({ pid: b.pid, start: i, end: end, score: scoreAt(b.text, i, end, prefix, suffix) });
      });
    } else {
      const nn = findNormalized(b.text, quote);
      if (nn) candidates.push({ pid: b.pid, start: nn.start, end: nn.end,
                                score: scoreAt(b.text, nn.start, nn.end, prefix, suffix) });
    }
  });
  if (candidates.length) {
    const bestScore = candidates.reduce((m, c) => Math.max(m, c.score), -Infinity);
    const best = candidates.filter((c) => c.score === bestScore);
    const distinct = new Set(best.map((c) => c.pid));
    if (distinct.size > 1) return { pid: null, start: 0, end: 0, status: "orphan" };
    return { pid: best[0].pid, start: best[0].start, end: best[0].end, status: "section" };
  }
  return { pid: null, start: 0, end: 0, status: "orphan" };
}

/* ------------------------------------------------ document order for the thread panel */

export function paragraphNumber(pid) {
  const m = /-p(\d+)$/.exec(pid || "");
  return m ? m[1] : (pid || "");
}

/* "03-p12" -> 12. Pids are stamped in document order; any other shape sorts last. */
export function pidOrdinal(pid) {
  const m = /-p(\d+)$/.exec(pid || "");
  return m ? parseInt(m[1], 10) : Infinity;
}

export const NO_POSITION = Object.freeze([Infinity, 0]);

/* A card's place in document order: [paragraph ordinal, char offset]. `res` is
   resolveAnchor()'s result, or null when no resolution ran. A painted span keys on where it
   resolved; an orphan, block or unresolved anchor keys on its pid hint at -1 (ahead of span
   comments in the same paragraph); with nothing known it goes last. */
export function threadSortKey(res, anchor) {
  if (res && res.pid && res.status !== "orphan" && res.status !== "block") {
    return [pidOrdinal(res.pid), res.start];
  }
  if (anchor && anchor.pid) return [pidOrdinal(anchor.pid), -1];
  return NO_POSITION.slice();
}

/* Explicit comparisons (Infinity - Infinity is NaN). Ties return 0 and sort is stable, so
   equal keys keep file order. */
export function compareSortKeys(a, b) {
  if (a[0] !== b[0]) return a[0] < b[0] ? -1 : 1;
  if (a[1] !== b[1]) return a[1] < b[1] ? -1 : 1;
  return 0;
}

/* Mirrors anchors.py default_header(). */
export function defaultHeader(anchor) {
  if (!anchor || !anchor.pid) return "General comment";
  const n = paragraphNumber(anchor.pid);
  const quote = (anchor.quote || "").split(/\s+/).filter(Boolean).join(" ");
  if (!quote) return "¶" + n;
  const cut = quote.length > 60 ? quote.slice(0, 59) + "…" : quote;
  return "¶" + n + " · “" + cut + "”";
}
```

- [ ] **Step 6: Run the tests**

Run: `python -m pytest`
Expected: all pass, 0 failed (the parity test runs Node).

- [ ] **Step 7: Commit**

```bash
cd C:/Users/17146/Code/lectern
git add src/lectern/threads/anchors.py src/lectern/web/anchors.js tests/jsharness.py tests/test_anchors.py tests/test_anchor_parity.py
git commit -m "Port the quote+context anchor resolver with its JS mirror and parity test

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: Plugins, module base, thread store and context

**Files:**
- Create: `src/lectern/plugins.py`, `src/lectern/threads/store.py`, `src/lectern/modules/__init__.py` (empty), `src/lectern/modules/base.py`, `src/lectern/context.py`
- Create: `tests/conftest.py`
- Test: `tests/test_plugins.py`, `tests/test_store.py`, `tests/test_context.py`

**Interfaces:**
- Consumes: `config.load_config`, `config.find_config`, `config.Config`; `errors.ConfigError/BadRequest/NotFound`.
- Produces:
  - `plugins.SHAPES` (tuple), `plugins.REQUIRED` (sentinel)
  - `plugins.reader(name: str, *, shape: str)` — class decorator; sets `reader_name`, `reader_shape`
  - `plugins.module(cls)` — class decorator; sets `is_lectern_module = True`
  - `plugins.read_options(options: dict, schema: dict[str, tuple[type | tuple, object]], where: str) -> dict`
  - `plugins.Registry` with `readers: dict`, `modules: dict`, `Registry.with_builtins() -> Registry`, `add(klass, origin: str) -> None`, `reader(name: str, shape: str) -> type`, `module(name: str) -> type`
  - `plugins._builtin_classes() -> list[type]` (returns `[]` now; Tasks 11 and 12 extend it)
  - `plugins.load_plugins(directory: Path, registry: Registry) -> list[Path]`
  - `store.ThreadStore(root: Path, live: str, create: str | None = None, archive: str | None = None, stem: Callable[[str], Path | None] | None = None, where: str = "threads")` with `from_options(root, module_name, options, where, stem=None)` (classmethod), `live_path(item_id) -> Path | None`, `archive_path(item_id) -> Path | None`, `create_path(item_id) -> Path`
  - `base.Route(method: str, pattern: str, handler: Callable)` (frozen dataclass; `pattern` is matched with `re.fullmatch` against the URL path; `handler(request, match) -> Response`)
  - `base.Module` with class attrs `name`, `title`, `default_enabled`, `static_dir`; `__init__(self, ctx, options: dict)`; methods `items() -> list[dict]`, `item(item_id) -> dict`, `item_ids() -> list[str]`, `has_item(item_id) -> bool`, `item_source(item_id) -> Path | None`, `routes() -> list[Route]`, `thread_store() -> ThreadStore`, `home_card() -> dict | None`, `check() -> list[str]`
  - `context.Context(config, registry, roots: dict[str, Path], modules: dict = {}, threads = None)` with properties `root`, `people`, method `module(name) -> Module` (raises `NotFound`)
  - `context.load_context(start: Path | None = None, *, roots_override: dict | None = None) -> Context` (`start` may be a project directory, any directory below it, or the config file)
  - `tests/conftest.py` fixture `notes_project(tmp_path) -> Path`: a project with a plugin module `notes` (items `alpha`, `beta`) and a plugin reader `notes-meta`; used by Tasks 6–9.

- [ ] **Step 1: Write the shared test fixture `tests/conftest.py`**

```python
from pathlib import Path

import pytest

NOTES_CONFIG = """\
[project]
title = "Notes test"
plugins = ".lectern/plugins"

[people.AB]
name = "A. Researcher"
role = "reviewer"

[people.AI]
name = "Assistant"
role = "agent"

[roots]
project = "."
data = "data"

[modules.notes]
enabled = true
"""

NOTES_PLUGIN = '''\
"""A tiny test module: two items, no text blocks."""
from pathlib import Path

from lectern.errors import NotFound
from lectern.modules.base import Module
from lectern.plugins import module, reader


@module
class NotesModule(Module):
    name = "notes"
    title = "Notes"
    static_dir = Path(__file__).parent / "notes_static"

    def items(self):
        return [{"address": f"notes/{i}", "module": "notes", "id": i, "title": i.title(),
                 "badges": []} for i in ("alpha", "beta")]

    def item(self, item_id):
        for summary in self.items():
            if summary["id"] == item_id:
                return dict(summary, body=f"The {item_id} note.")
        raise NotFound(f"no note {item_id!r}")


@reader("notes-meta", shape="document-meta")
class NotesMeta:
    def __init__(self, ctx, options, where):
        self.options = options

    def entries(self):
        return []

    def check(self):
        return []
'''


@pytest.fixture
def notes_project(tmp_path) -> Path:
    root = tmp_path / "notes-project"
    plugins = root / ".lectern" / "plugins"
    (plugins / "notes_static").mkdir(parents=True)
    (root / "data").mkdir()
    (root / "data" / "table.csv").write_bytes(b"a,b\n1,2\n")
    (root / "lectern.toml").write_text(NOTES_CONFIG, encoding="utf-8")
    (plugins / "notes.py").write_text(NOTES_PLUGIN, encoding="utf-8")
    (plugins / "notes_static" / "view.js").write_text("export default {};\n", encoding="utf-8")
    return root
```

- [ ] **Step 2: Write the failing tests**

`tests/test_plugins.py`:

```python
import pytest

from lectern.errors import ConfigError
from lectern.plugins import REQUIRED, Registry, load_plugins, module, read_options, reader


def test_markers():
    @reader("x-docs", shape="document")
    class R:
        pass

    assert (R.reader_name, R.reader_shape) == ("x-docs", "document")
    with pytest.raises(ValueError):
        reader("bad", shape="nonsense")

    @module
    class M:
        name = "m"

    assert M.is_lectern_module is True


def test_read_options():
    schema = {"documents": (str, REQUIRED), "exclude": (list, []), "flag": (bool, False)}
    assert read_options({"documents": "a/*.md"}, schema, "modules.x") == \
        {"documents": "a/*.md", "exclude": [], "flag": False}
    with pytest.raises(ConfigError, match="modules.x.documents: required"):
        read_options({}, schema, "modules.x")
    with pytest.raises(ConfigError, match="modules.x.colour: unknown option"):
        read_options({"documents": "a", "colour": 1}, schema, "modules.x")
    with pytest.raises(ConfigError, match="modules.x.exclude: must be list"):
        read_options({"documents": "a", "exclude": "b"}, schema, "modules.x")


def test_load_plugins_registers_readers_and_modules(notes_project):
    registry = Registry.with_builtins()
    loaded = load_plugins(notes_project / ".lectern" / "plugins", registry)
    assert [p.name for p in loaded] == ["notes.py"]
    assert registry.module("notes").title == "Notes"
    assert registry.reader("notes-meta", "document-meta").__name__ == "NotesMeta"
    with pytest.raises(ConfigError, match="shape"):
        registry.reader("notes-meta", "document")
    with pytest.raises(ConfigError, match="no reader named"):
        registry.reader("missing", "document")
    with pytest.raises(ConfigError, match="no module named"):
        registry.module("missing")


def test_duplicate_registration_is_an_error(notes_project):
    registry = Registry()
    load_plugins(notes_project / ".lectern" / "plugins", registry)
    with pytest.raises(ConfigError, match="already registered"):
        load_plugins(notes_project / ".lectern" / "plugins", registry)


def test_imported_classes_are_not_registered_twice(tmp_path, notes_project):
    registry = Registry()
    load_plugins(notes_project / ".lectern" / "plugins", registry)
    extra = tmp_path / "extra"
    extra.mkdir()
    (extra / "reuse.py").write_text(
        "from lectern.modules.base import Module\nX = Module\n", encoding="utf-8")
    load_plugins(extra, registry)  # Module is imported, not defined here: nothing to add
    assert list(registry.modules) == ["notes"]


def test_broken_plugin_reports_its_file(tmp_path):
    (tmp_path / "broken.py").write_text("raise RuntimeError('boom')\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="broken.py"):
        load_plugins(tmp_path, Registry())
```

`tests/test_store.py`:

```python
from pathlib import Path

import pytest

from lectern.errors import BadRequest, ConfigError
from lectern.threads.store import ThreadStore


def make(tmp_path, files):
    for rel in files:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x\n", encoding="utf-8")
    return tmp_path


def test_default_mapping(tmp_path):
    s = ThreadStore.from_options(tmp_path, "notes", None, "modules.notes.threads")
    assert s.live_path("alpha") is None
    assert s.create_path("alpha") == tmp_path / "reviews" / "notes" / "alpha.md"
    make(tmp_path, ["reviews/notes/alpha.md"])
    assert s.live_path("alpha") == tmp_path / "reviews" / "notes" / "alpha.md"


def test_glob_live_with_archive_and_stem_create(tmp_path):
    make(tmp_path, ["chapters/chapter-07-topic-review.md",
                    "chapters/chapter-07-topic-review-archive.md"])
    sources = {"07": tmp_path / "chapters" / "chapter-07-topic.md",
               "09": None}
    s = ThreadStore.from_options(
        tmp_path, "reviewer",
        {"live": "chapters/chapter-{item}-*-review.md",
         "archive": "chapters/chapter-{item}-*-review-archive.md",
         "create": "chapters/{stem}-review.md"},
        "modules.reviewer.threads", stem=lambda item: sources.get(item))
    assert s.live_path("07").name == "chapter-07-topic-review.md"
    assert s.archive_path("07").name == "chapter-07-topic-review-archive.md"
    assert s.create_path("07") == tmp_path / "chapters" / "chapter-07-topic-review.md"
    with pytest.raises(BadRequest, match="no source file"):
        s.create_path("09")


def test_live_glob_matching_two_files_is_a_config_error(tmp_path):
    make(tmp_path, ["r/a-1.md", "r/a-2.md"])
    s = ThreadStore.from_options(tmp_path, "m", {"live": "r/{item}-*.md",
                                                 "create": "r/{item}-new.md"}, "t")
    with pytest.raises(ConfigError, match="matches 2 files"):
        s.live_path("a")


def test_glob_live_without_create_cannot_create(tmp_path):
    s = ThreadStore.from_options(tmp_path, "m", {"live": "r/{item}-*.md"}, "t")
    with pytest.raises(BadRequest, match="create"):
        s.create_path("a")


@pytest.mark.parametrize("options, fragment", [
    ({"live": "r/{other}.md"}, "unknown placeholder"),
    ({"live": "r/fixed.md"}, "must contain {item} or {stem}"),
    ({"live": "../outside/{item}.md"}, "inside the project"),
    ({"live": "C:/abs/{item}.md"}, "inside the project"),
    ({"live": "r/{item}.md", "create": "r/{item}-*.md"}, "glob"),
    ({"colour": "red"}, "unknown key"),
])
def test_invalid_store_options(tmp_path, options, fragment):
    with pytest.raises(ConfigError, match=fragment):
        ThreadStore.from_options(tmp_path, "m", options, "t")


def test_item_glob_characters_are_escaped(tmp_path):
    make(tmp_path, ["r/a.md"])
    s = ThreadStore.from_options(tmp_path, "m", {"live": "r/{item}.md"}, "t")
    assert s.live_path("a") is not None
    assert s.live_path("[a]") is None
```

`tests/test_context.py`:

```python
import pytest

from lectern.context import load_context
from lectern.errors import ConfigError, NotFound


def test_load_context_from_dir_subdir_and_file(notes_project):
    for start in (notes_project, notes_project / "data", notes_project / "lectern.toml"):
        ctx = load_context(start)
        assert ctx.root == notes_project.resolve()
        assert list(ctx.modules) == ["notes"]
        assert ctx.module("notes").item("alpha")["body"] == "The alpha note."
    with pytest.raises(NotFound):
        ctx.module("reviewer")


def test_module_defaults_and_disabling(notes_project):
    cfg = notes_project / "lectern.toml"
    cfg.write_text(cfg.read_text(encoding="utf-8").replace("enabled = true", "enabled = false"),
                   encoding="utf-8")
    assert load_context(notes_project).modules == {}


def test_unknown_module_is_a_config_error(notes_project):
    cfg = notes_project / "lectern.toml"
    cfg.write_text(cfg.read_text(encoding="utf-8") + "\n[modules.nonesuch]\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="nonesuch"):
        load_context(notes_project)


def test_missing_plugins_dir_is_a_config_error(notes_project):
    import shutil
    shutil.rmtree(notes_project / ".lectern")
    with pytest.raises(ConfigError, match="project.plugins"):
        load_context(notes_project)


def test_roots_override(notes_project, tmp_path):
    other = tmp_path / "elsewhere"
    other.mkdir()
    ctx = load_context(notes_project, roots_override={"data": other})
    assert ctx.roots["data"] == other
    assert ctx.roots["project"] == notes_project.resolve()


def test_module_thread_store_uses_default_mapping(notes_project):
    ctx = load_context(notes_project)
    store = ctx.module("notes").thread_store()
    assert store.create_path("alpha") == notes_project.resolve() / "reviews" / "notes" / "alpha.md"
    assert ctx.module("notes").item_ids() == ["alpha", "beta"]
    assert ctx.module("notes").has_item("beta") and not ctx.module("notes").has_item("gamma")
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `python -m pytest tests/test_plugins.py tests/test_store.py tests/test_context.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'lectern.plugins'`.

- [ ] **Step 4: Implement `src/lectern/plugins.py`**

```python
"""Reader and module registration, and loading of project-local plugins.

Decorators only mark a class; registration is explicit (Registry.add), so every context gets a
fresh registry and loading the same plugin twice in one process (tests) cannot leak state.
"""
from __future__ import annotations

import hashlib
import importlib.util
import sys
from pathlib import Path

from . import NAME
from .errors import ConfigError

SHAPES = ("document", "document-meta", "thread-store", "checkpoint", "figure", "artifact",
          "question")
REQUIRED = object()


def reader(name: str, *, shape: str):
    if shape not in SHAPES:
        raise ValueError(f"unknown reader shape {shape!r}; expected one of {', '.join(SHAPES)}")

    def mark(cls):
        cls.reader_name = name
        cls.reader_shape = shape
        return cls
    return mark


def module(cls):
    cls.is_lectern_module = True
    return cls


def _type_name(kind) -> str:
    if isinstance(kind, tuple):
        return " or ".join(k.__name__ for k in kind)
    return kind.__name__


def read_options(options: dict, schema: dict, where: str) -> dict:
    """Validate a reader's options. `schema` maps key -> (type or tuple of types, default);
    a default of REQUIRED makes the key mandatory. Unknown keys are errors."""
    for key in options:
        if key not in schema:
            raise ConfigError(f"{where}.{key}: unknown option; allowed: "
                              f"{', '.join(schema) or '(none)'}")
    out = {}
    for key, (kind, default) in schema.items():
        if key in options:
            value = options[key]
            if not isinstance(value, kind):
                raise ConfigError(f"{where}.{key}: must be {_type_name(kind)}")
            out[key] = value
        elif default is REQUIRED:
            raise ConfigError(f"{where}.{key}: required")
        else:
            out[key] = default
    return out


def _builtin_classes() -> list:
    """Built-in readers and modules. Imported here, not at module level, to avoid cycles."""
    return []


class Registry:
    def __init__(self):
        self.readers = {}
        self.modules = {}
        self._origins = {}

    @classmethod
    def with_builtins(cls) -> "Registry":
        registry = cls()
        for klass in _builtin_classes():
            registry.add(klass, "built-in")
        return registry

    def add(self, klass, origin: str) -> None:
        if "reader_name" in klass.__dict__:
            self._put(self.readers, "reader", klass.reader_name, klass, origin)
        if klass.__dict__.get("is_lectern_module"):
            name = getattr(klass, "name", "")
            if not name:
                raise ConfigError(f"{origin}: module class {klass.__name__} has no name")
            self._put(self.modules, "module", name, klass, origin)

    def _put(self, table: dict, kind: str, name: str, klass, origin: str) -> None:
        if name in table:
            raise ConfigError(f"{origin}: {kind} {name!r} is already registered by "
                              f"{self._origins[(kind, name)]}")
        table[name] = klass
        self._origins[(kind, name)] = origin

    def reader(self, name: str, shape: str):
        klass = self.readers.get(name)
        if klass is None:
            raise ConfigError(f"no reader named {name!r}; registered: "
                              f"{', '.join(sorted(self.readers)) or '(none)'}")
        if klass.reader_shape != shape:
            raise ConfigError(f"reader {name!r} has shape {klass.reader_shape!r}, "
                              f"but {shape!r} is needed here")
        return klass

    def module(self, name: str):
        klass = self.modules.get(name)
        if klass is None:
            raise ConfigError(f"modules.{name}: no module named {name!r}; registered: "
                              f"{', '.join(sorted(self.modules)) or '(none)'}")
        return klass


def load_plugins(directory: Path, registry: Registry) -> list:
    """Import every *.py in `directory` (sorted) and register the readers and modules each one
    defines. Classes a plugin merely imports are not registered again."""
    directory = Path(directory)
    digest = hashlib.sha1(str(directory.resolve()).encode("utf-8")).hexdigest()[:8]
    loaded = []
    for path in sorted(directory.glob("*.py")):
        mod_name = f"{NAME}_plugin_{digest}_{path.stem}"
        spec = importlib.util.spec_from_file_location(mod_name, path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = mod
        try:
            spec.loader.exec_module(mod)
        except Exception as exc:
            sys.modules.pop(mod_name, None)
            raise ConfigError(f"plugin {path.name} failed to import: {exc!r}") from exc
        for value in list(vars(mod).values()):
            if isinstance(value, type) and value.__module__ == mod_name:
                registry.add(value, f"plugin {path.name}")
        loaded.append(path)
    return loaded
```

- [ ] **Step 5: Implement `src/lectern/threads/store.py`**

```python
"""Map an item to its thread files: live (read/write), archive (read-only), create."""
from __future__ import annotations

import glob as globlib
import string
from pathlib import Path
from typing import Callable

from ..errors import BadRequest, ConfigError

PLACEHOLDERS = ("item", "stem")
STORE_KEYS = ("live", "archive", "create")


def _has_glob(pattern: str) -> bool:
    return any(c in pattern for c in "*?[")


def _placeholders(pattern: str, where: str) -> set:
    names = set()
    try:
        for _text, field, _spec, _conv in string.Formatter().parse(pattern):
            if field is not None:
                names.add(field)
    except ValueError as exc:
        raise ConfigError(f"{where}: {exc}") from None
    unknown = names - set(PLACEHOLDERS)
    if unknown:
        raise ConfigError(f"{where}: unknown placeholder(s) "
                          f"{', '.join('{' + n + '}' for n in sorted(unknown))}; "
                          "allowed: {item}, {stem}")
    return names


class ThreadStore:
    def __init__(self, root: Path, live: str, create: str | None = None,
                 archive: str | None = None,
                 stem: Callable[[str], Path | None] | None = None, where: str = "threads"):
        self.root = Path(root)
        self.live = live
        self.create = create
        self.archive = archive
        self.stem = stem or (lambda item_id: None)
        self.where = where
        for key, pattern in (("live", live), ("archive", archive), ("create", create)):
            if pattern is None:
                continue
            here = f"{where}.{key}"
            if not isinstance(pattern, str) or not pattern.strip():
                raise ConfigError(f"{here}: must be a non-empty string")
            if Path(pattern).is_absolute() or pattern.startswith(("/", "\\")) \
                    or ".." in Path(pattern).parts:
                raise ConfigError(f"{here}: must be a relative path inside the project")
            names = _placeholders(pattern, here)
            if not names:
                raise ConfigError(f"{here}: must contain {{item}} or {{stem}}")
        if create is not None and _has_glob(create):
            raise ConfigError(f"{where}.create: must not contain glob characters")

    @classmethod
    def from_options(cls, root, module_name: str, options, where: str, stem=None):
        options = {} if options is None else options
        if not isinstance(options, dict):
            raise ConfigError(f"{where}: must be a table")
        for key in options:
            if key not in STORE_KEYS:
                raise ConfigError(f"{where}.{key}: unknown key; allowed: live, archive, create")
        live = options.get("live", f"reviews/{module_name}/{{item}}.md")
        create = options.get("create")
        if create is None and isinstance(live, str) and not _has_glob(live):
            create = live
        return cls(root, live, create=create, archive=options.get("archive"), stem=stem,
                   where=where)

    def _expand(self, pattern: str, item_id: str, *, for_glob: bool):
        value = pattern
        if "{stem}" in value:
            source = self.stem(item_id)
            if source is None:
                return None
            stem = Path(source).stem
            value = value.replace("{stem}", globlib.escape(stem) if for_glob else stem)
        return value.replace("{item}", globlib.escape(item_id) if for_glob else item_id)

    def _inside_root(self, path: Path) -> bool:
        try:
            return path.resolve().is_relative_to(self.root.resolve())
        except (OSError, RuntimeError, ValueError):
            return False

    def _one(self, pattern, item_id: str, key: str):
        if pattern is None:
            return None
        expanded = self._expand(pattern, item_id, for_glob=True)
        if expanded is None:
            return None
        matches = sorted(p for p in self.root.glob(expanded) if p.is_file())
        if len(matches) > 1:
            raise ConfigError(f"{self.where}.{key} matches {len(matches)} files for "
                              f"{item_id!r}: {', '.join(m.name for m in matches)}; "
                              "it must match at most one")
        if not matches:
            return None
        if not self._inside_root(matches[0]):
            raise ConfigError(f"{self.where}.{key}: {matches[0]} is outside the project root")
        return matches[0]

    def live_path(self, item_id: str):
        return self._one(self.live, item_id, "live")

    def archive_path(self, item_id: str):
        return self._one(self.archive, item_id, "archive")

    def create_path(self, item_id: str) -> Path:
        if self.create is None:
            raise BadRequest(f"no thread file exists for {item_id!r} and {self.where}.create "
                             "is not configured")
        expanded = self._expand(self.create, item_id, for_glob=False)
        if expanded is None:
            raise BadRequest(f"cannot create a thread file for {item_id!r}: "
                             f"{self.where}.create uses {{stem}} and this item has no "
                             "source file")
        path = self.root / expanded
        if not self._inside_root(path):
            raise BadRequest(f"{self.where}.create resolves outside the project for {item_id!r}")
        return path
```

- [ ] **Step 6: Implement `src/lectern/modules/base.py`** (and create an empty `src/lectern/modules/__init__.py`)

```python
"""The Python half of the module contract."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from ..threads.store import ThreadStore


@dataclass(frozen=True)
class Route:
    method: str
    pattern: str        # regex, matched with re.fullmatch against the URL path
    handler: Callable   # handler(request, match) -> Response


class Module:
    name = ""
    title = ""
    default_enabled = True
    static_dir: Path | None = None  # holds view.js (+ view.css)

    def __init__(self, ctx, options: dict):
        self.ctx = ctx
        self.options = dict(options)
        self._store = None

    def items(self) -> list:
        raise NotImplementedError

    def item(self, item_id: str) -> dict:
        raise NotImplementedError

    def item_ids(self) -> list:
        """Cheap list of item ids. Override when items() is expensive."""
        return [summary["id"] for summary in self.items()]

    def has_item(self, item_id: str) -> bool:
        return item_id in self.item_ids()

    def item_source(self, item_id: str):
        """The file an item is read from, if any (used for the {stem} placeholder)."""
        return None

    def routes(self) -> list:
        return []

    def thread_store(self) -> ThreadStore:
        if self._store is None:
            self._store = ThreadStore.from_options(
                self.ctx.root, self.name, self.options.get("threads"),
                f"modules.{self.name}.threads", stem=self.item_source)
        return self._store

    def home_card(self):
        return None

    def check(self) -> list:
        return []
```

- [ ] **Step 7: Implement `src/lectern/context.py`**

```python
"""Context: the loaded project -- config, registry, file roots, enabled modules, threads."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .config import Config, find_config, load_config
from .errors import ConfigError, NotFound
from .plugins import Registry, load_plugins


@dataclass
class Context:
    config: Config
    registry: Registry
    roots: dict
    modules: dict = field(default_factory=dict)
    threads: object = None

    @property
    def root(self) -> Path:
        return self.config.root

    @property
    def people(self) -> dict:
        return self.config.people

    def module(self, name: str):
        found = self.modules.get(name)
        if found is None:
            raise NotFound(f"no module named {name!r} is enabled")
        return found


def load_context(start=None, *, roots_override=None) -> Context:
    start = Path.cwd() if start is None else Path(start)
    config_path = start if start.is_file() else find_config(start)
    config = load_config(config_path)
    registry = Registry.with_builtins()
    if config.plugins is not None:
        if not config.plugins.is_dir():
            raise ConfigError(f"project.plugins: {config.plugins} is not a directory")
        load_plugins(config.plugins, registry)
    roots = dict(config.roots)
    roots.update({name: Path(path) for name, path in (roots_override or {}).items()})
    ctx = Context(config=config, registry=registry, roots=roots)
    for name, module_config in config.modules.items():
        klass = registry.module(name)
        enabled = klass.default_enabled if module_config.enabled is None else module_config.enabled
        if enabled:
            ctx.modules[name] = klass(ctx, module_config.options)
    return ctx
```

- [ ] **Step 8: Run the tests**

Run: `python -m pytest`
Expected: all pass, 0 failed.

- [ ] **Step 9: Commit**

```bash
cd C:/Users/17146/Code/lectern
git add src/lectern/plugins.py src/lectern/threads/store.py src/lectern/modules src/lectern/context.py tests/conftest.py tests/test_plugins.py tests/test_store.py tests/test_context.py
git commit -m "Add the plugin registry, module base, thread store mapping and context

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: The thread service

**Files:**
- Create: `src/lectern/threads/service.py`
- Modify: `src/lectern/context.py` (attach the service)
- Test: `tests/test_service.py`

**Interfaces:**
- Consumes: `mdstore.parse/append_thread/append_entry/check_header`, `anchors.default_header`, `safewrite.read_file/update`, `address.parse_address/parse_thread_id`, `Context.module()`, `Module.thread_store()/has_item()/item_ids()`.
- Produces:
  - `service.compute_waiting_on(thread: Thread, people: dict[str, Person]) -> list[str]`
  - `service.clean_anchor(anchor) -> dict | None`
  - `service.ThreadService(ctx)` with
    - `list_threads(targets: list[str] | None = None, waiting_on: str | None = None, state: str = "all") -> dict` → `{"threads": [Thread JSON], "targets": [{"address", "file", "sha"}]}`
    - `target(address: str) -> dict` → `{"address", "file": str | None, "sha": str}` (`sha == ""` when no live file)
    - `load_item(module, item_id: str) -> tuple[list[dict], dict]`
    - `open_count(module, item_id: str) -> int`
    - `create(target: str, *, text: str, author: str, sha: str, anchor: dict | None = None, header: str | None = None) -> dict` → `{"thread_id", "sha", "file"}`
    - `reply(thread_id: str, *, author: str, sha: str, text: str = "", verdict: str | None = None) -> dict` → `{"thread_id", "sha", "file"}`
  - Thread JSON: `{"thread_id", "address", "index", "header", "anchor", "entries": [{"speaker","text"[,"verdict"]}], "state": "open"|"resolved", "archived", "pending", "waiting_on", "file", "sha"}`
  - `Context.threads` is a `ThreadService` after `load_context`.

- [ ] **Step 1: Write the failing tests**

`tests/test_service.py`:

```python
import pytest

from lectern.context import load_context
from lectern.errors import BadRequest, Conflict, NotFound
from lectern.threads import mdstore
from lectern.threads.service import clean_anchor, compute_waiting_on

ARCHIVE_TABLE = """
[modules.notes.threads]
live = "reviews/notes/{item}.md"
archive = "reviews/notes/{item}-archive.md"
"""


@pytest.fixture
def ctx(notes_project):
    return load_context(notes_project)


def one(text, ctx, archived=False):
    return mdstore.parse(text, list(ctx.people), archived=archived).threads[0]


def test_waiting_on_rules(ctx):
    people = ctx.people
    assert compute_waiting_on(one("## t\n\n**AB:** a question\n", ctx), people) == ["AI"]
    assert compute_waiting_on(one("## t\n\n**AB:** q\n\n**AI:** answer\n", ctx), people) == ["AB"]
    assert compute_waiting_on(one("## t\n\n**AI:** q\n\n**AB:** [pending]\n", ctx), people) == ["AB"]
    assert compute_waiting_on(one("## t\n\n**AB:** q\n\n**AB:** APPROVED\n", ctx), people) == []
    assert compute_waiting_on(one("## t\n\nno entries\n", ctx), people) == []
    assert compute_waiting_on(one("## t\n\n**AB:** q\n", ctx, archived=True), people) == []


def test_clean_anchor():
    assert clean_anchor(None) is None
    assert clean_anchor({"pid": None, "quote": ""}) is None
    assert clean_anchor({"pid": "x-p1", "extra": 1}) == \
        {"pid": "x-p1", "quote": "", "prefix": "", "suffix": ""}
    with pytest.raises(BadRequest):
        clean_anchor("x")
    with pytest.raises(BadRequest):
        clean_anchor({"pid": 3})


def test_create_new_file_then_append(ctx, notes_project):
    out = ctx.threads.create("notes/alpha", text="Is this right?", author="AB", sha="")
    assert out["thread_id"] == "notes/alpha#0"
    assert out["file"] == "reviews/notes/alpha.md"
    path = notes_project / "reviews" / "notes" / "alpha.md"
    text = path.read_text(encoding="utf-8")
    assert text.startswith("<!-- lectern threads for notes/alpha -->\n")
    assert "## General comment" in text
    with pytest.raises(Conflict):
        ctx.threads.create("notes/alpha", text="again", author="AB", sha="")
    second = ctx.threads.create("notes/alpha", text="Second", author="AB", sha=out["sha"],
                                anchor={"pid": "alpha-p3", "quote": "the rate\nrises"})
    assert second["thread_id"] == "notes/alpha#1"
    threads = ctx.threads.list_threads(targets=["notes/alpha"])["threads"]
    assert threads[1]["header"] == "¶3 · “the rate rises”"
    assert threads[1]["anchor"]["quote"] == "the rate\nrises"


def test_create_validation(ctx):
    with pytest.raises(NotFound):
        ctx.threads.create("notes/gamma", text="x", author="AB", sha="")
    with pytest.raises(NotFound):
        ctx.threads.create("nothere/alpha", text="x", author="AB", sha="")
    with pytest.raises(BadRequest):
        ctx.threads.create("notes/alpha", text="x", author="ZZ", sha="")
    with pytest.raises(BadRequest):
        ctx.threads.create("notes/alpha", text="  ", author="AB", sha="")
    with pytest.raises(BadRequest):
        ctx.threads.create("notes/alpha", text="x", author="AB", sha=None)
    with pytest.raises(BadRequest):
        ctx.threads.create("notes/alpha", text="**AI:** forged", author="AB", sha="")
    with pytest.raises(BadRequest):
        ctx.threads.create("notes/alpha", text="x", author="AB", sha="", header="a\nb")


def test_reply_verdict_and_waiting_on(ctx):
    first = ctx.threads.create("notes/alpha", text="Question?", author="AB", sha="")
    listed = ctx.threads.list_threads(waiting_on="AI")["threads"]
    assert [t["thread_id"] for t in listed] == ["notes/alpha#0"]
    rep = ctx.threads.reply("notes/alpha#0", author="AI", sha=first["sha"], text="Answer.")
    assert rep["thread_id"] == "notes/alpha#0"
    assert ctx.threads.list_threads(waiting_on="AI")["threads"] == []
    assert [t["thread_id"] for t in ctx.threads.list_threads(waiting_on="AB")["threads"]] == \
        ["notes/alpha#0"]
    done = ctx.threads.reply("notes/alpha#0", author="AB", sha=rep["sha"], verdict="APPROVED")
    t = ctx.threads.list_threads(targets=["notes/alpha"])["threads"][0]
    assert t["state"] == "resolved" and t["entries"][-1] == \
        {"speaker": "AB", "text": "APPROVED", "verdict": "approved"}
    assert ctx.threads.list_threads(state="open")["threads"] == []
    with pytest.raises(Conflict):
        ctx.threads.reply("notes/alpha#0", author="AB", sha=first["sha"], text="stale")
    with pytest.raises(BadRequest):
        ctx.threads.reply("notes/alpha#0", author="AB", sha=done["sha"])
    with pytest.raises(BadRequest):
        ctx.threads.reply("notes/alpha#0", author="AB", sha=done["sha"], verdict="maybe")
    with pytest.raises(NotFound):
        ctx.threads.reply("notes/alpha#7", author="AB", sha=done["sha"], text="x")
    with pytest.raises(NotFound):
        ctx.threads.reply("notes/beta#0", author="AB", sha="", text="x")
    with pytest.raises(BadRequest):
        ctx.threads.list_threads(state="closed")
    with pytest.raises(BadRequest):
        ctx.threads.list_threads(waiting_on="ZZ")


def test_targets_and_open_count(ctx):
    ctx.threads.create("notes/alpha", text="Q1", author="AB", sha="")
    data = ctx.threads.list_threads()
    by_address = {t["address"]: t for t in data["targets"]}
    assert by_address["notes/alpha"]["file"] == "reviews/notes/alpha.md"
    assert by_address["notes/alpha"]["sha"]
    assert by_address["notes/beta"] == {"address": "notes/beta", "file": None, "sha": ""}
    assert ctx.threads.target("notes/beta")["sha"] == ""
    assert ctx.threads.open_count(ctx.module("notes"), "alpha") == 1
    assert ctx.threads.open_count(ctx.module("notes"), "beta") == 0


def test_archived_threads_are_namespaced_and_read_only(notes_project):
    cfg = notes_project / "lectern.toml"
    cfg.write_text(cfg.read_text(encoding="utf-8") + ARCHIVE_TABLE, encoding="utf-8")
    reviews = notes_project / "reviews" / "notes"
    reviews.mkdir(parents=True)
    (reviews / "alpha.md").write_text("## live\n\n**AB:** open question\n", encoding="utf-8")
    (reviews / "alpha-archive.md").write_text(
        "## old one\n\n**AB:** q\n\n**AI:** a\n\n## old two\n\n**AB:** trailed off\n",
        encoding="utf-8")
    ctx = load_context(notes_project)
    threads = ctx.threads.list_threads(targets=["notes/alpha"])["threads"]
    assert [t["thread_id"] for t in threads] == ["notes/alpha#0", "notes/alpha#a0",
                                                 "notes/alpha#a1"]
    arch = threads[2]
    assert arch["archived"] and arch["state"] == "resolved" and arch["waiting_on"] == []
    assert arch["file"] == "reviews/notes/alpha-archive.md"
    with pytest.raises(BadRequest, match="read-only"):
        ctx.threads.reply("notes/alpha#a0", author="AB", sha=arch["sha"], text="x")


def test_crlf_file_stays_crlf(ctx, notes_project):
    reviews = notes_project / "reviews" / "notes"
    reviews.mkdir(parents=True)
    path = reviews / "alpha.md"
    path.write_bytes(b"# Threads\r\n\r\n## one\r\n\r\n**AB:** q\r\n\r\n**AI:** [pending]\r\n")
    sha = ctx.threads.target("notes/alpha")["sha"]
    out = ctx.threads.reply("notes/alpha#0", author="AI", sha=sha, text="line one\nline two")
    ctx.threads.create("notes/alpha", text="new", author="AB", sha=out["sha"])
    data = path.read_bytes()
    assert data.count(b"\n") == data.count(b"\r\n")
    assert b"[pending]" not in data
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_service.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'lectern.threads.service'`.

- [ ] **Step 3: Implement `src/lectern/threads/service.py`**

```python
"""The thread service: list threads, compute who owes the next move, create and reply.

Everything is read from disk on every call (files are the database). Writes go through
safewrite.update, so a stale sha is refused with 409 and nothing is written.
"""
from __future__ import annotations

from pathlib import Path

from .. import NAME, safewrite
from ..address import parse_address, parse_thread_id
from ..errors import BadRequest, NotFound
from . import mdstore
from .anchors import default_header

COUNTERPART = {"reviewer": "agent", "agent": "reviewer"}
STATES = ("open", "resolved", "all")


def compute_waiting_on(thread, people: dict) -> list:
    """People who owe the next entry. Open threads only. A '[pending' placeholder waits on
    whoever wrote it; otherwise the thread waits on the counterpart role (reviewer <-> agent)
    of the last speaker."""
    if thread.archived or thread.resolved or not thread.entries:
        return []
    last = thread.entries[-1]
    if last.placeholder:
        return [last.speaker] if last.speaker in people else []
    speaker = people.get(last.speaker)
    if speaker is None:
        return []
    wanted = COUNTERPART.get(speaker.role)
    return [p.key for p in people.values() if p.key != last.speaker and p.role == wanted]


def clean_anchor(anchor):
    if anchor is None:
        return None
    if not isinstance(anchor, dict):
        raise BadRequest("anchor: must be an object or null")
    pid = anchor.get("pid")
    if pid is not None and not isinstance(pid, str):
        raise BadRequest("anchor.pid: must be a string")
    out = {"pid": pid}
    for key in ("quote", "prefix", "suffix"):
        value = anchor.get(key) or ""
        if not isinstance(value, str):
            raise BadRequest(f"anchor.{key}: must be a string")
        out[key] = value
    if not pid and not out["quote"]:
        return None
    return out


class ThreadService:
    def __init__(self, ctx):
        self.ctx = ctx

    @property
    def speakers(self) -> list:
        return list(self.ctx.people)

    def _rel(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.ctx.root.resolve()).as_posix()
        except ValueError:
            return path.resolve().as_posix()

    def _check_author(self, author) -> None:
        if author not in self.ctx.people:
            raise BadRequest(f"author: {author!r} is not in [people]")

    def _item(self, address: str):
        addr = parse_address(address)
        module = self.ctx.module(addr.module)
        if not module.has_item(addr.item):
            raise NotFound(f"no item {address!r}")
        return addr, module

    def _thread_json(self, thread, address: str, index: int, rel: str, sha: str) -> dict:
        prefix = "a" if thread.archived else ""
        return {
            "thread_id": f"{address}#{prefix}{index}",
            "address": address,
            "index": index,
            "header": thread.header,
            "anchor": thread.anchor,
            "entries": [e.to_json() for e in thread.entries],
            "state": "resolved" if (thread.resolved or thread.archived) else "open",
            "archived": thread.archived,
            "pending": thread.pending,
            "waiting_on": compute_waiting_on(thread, self.ctx.people),
            "file": rel,
            "sha": sha,
        }

    def load_item(self, module, item_id: str) -> tuple:
        address = f"{module.name}/{item_id}"
        store = module.thread_store()
        threads = []
        target = {"address": address, "file": None, "sha": ""}
        for path, archived in ((store.live_path(item_id), False),
                               (store.archive_path(item_id), True)):
            if path is None:
                continue
            text, sha = safewrite.read_file(path)
            rel = self._rel(path)
            if not archived:
                target = {"address": address, "file": rel, "sha": sha}
            parsed = mdstore.parse(text, self.speakers, archived=archived)
            threads.extend(self._thread_json(t, address, i, rel, sha)
                           for i, t in enumerate(parsed.threads))
        return threads, target

    def target(self, address: str) -> dict:
        addr, module = self._item(address)
        return self.load_item(module, addr.item)[1]

    def list_threads(self, targets=None, waiting_on=None, state: str = "all") -> dict:
        if state not in STATES:
            raise BadRequest("state: must be open, resolved or all")
        if waiting_on is not None and waiting_on not in self.ctx.people:
            raise BadRequest(f"waiting_on: {waiting_on!r} is not in [people]")
        pairs = []
        if targets:
            for address in targets:
                addr, module = self._item(address)
                pairs.append((module, addr.item))
        else:
            for module in self.ctx.modules.values():
                pairs.extend((module, item_id) for item_id in module.item_ids())
        threads, target_info = [], []
        for module, item_id in pairs:
            found, target = self.load_item(module, item_id)
            threads.extend(found)
            target_info.append(target)
        if state != "all":
            threads = [t for t in threads if t["state"] == state]
        if waiting_on is not None:
            threads = [t for t in threads if waiting_on in t["waiting_on"]]
        return {"threads": threads, "targets": target_info}

    def open_count(self, module, item_id: str) -> int:
        path = module.thread_store().live_path(item_id)
        if path is None:
            return 0
        text, _sha = safewrite.read_file(path)
        return sum(1 for t in mdstore.parse(text, self.speakers).threads if not t.resolved)

    def create(self, target: str, *, text, author, sha, anchor=None, header=None) -> dict:
        addr, module = self._item(target)
        self._check_author(author)
        if not isinstance(text, str) or not text.strip():
            raise BadRequest("text: required")
        if not isinstance(sha, str):
            raise BadRequest('sha: required (use "" when the thread file does not exist yet)')
        anchor = clean_anchor(anchor)
        if not header:
            header = default_header(anchor)
        mdstore.check_header(header)
        store = module.thread_store()
        path = store.live_path(addr.item)
        creating = path is None
        if creating:
            path = store.create_path(addr.item)
        result = {}

        def transform(current: str) -> str:
            base = current
            if creating and current == "":
                base = f"<!-- {NAME} threads for {addr} -->\n"
            out = mdstore.append_thread(base, header=header, anchor=anchor, body=text,
                                        author=author, speakers=self.speakers)
            result["index"] = len(mdstore.parse(out, self.speakers).threads) - 1
            return out

        new_sha = safewrite.update(path, sha, transform)
        return {"thread_id": f"{addr}#{result['index']}", "sha": new_sha,
                "file": self._rel(path)}

    def reply(self, thread_id: str, *, author, sha, text="", verdict=None) -> dict:
        tid = parse_thread_id(thread_id)
        if tid.archived:
            raise BadRequest("archived threads are read-only")
        _addr, module = self._item(str(tid.address))
        self._check_author(author)
        text = "" if text is None else text
        if not isinstance(text, str):
            raise BadRequest("text: must be a string")
        if verdict is not None:
            if not isinstance(verdict, str) or verdict.lower() not in ("approved", "rejected"):
                raise BadRequest("verdict: must be 'approved' or 'rejected'")
            verdict = verdict.lower()
        if not verdict and not text.strip():
            raise BadRequest("text: required unless a verdict is given")
        if not isinstance(sha, str):
            raise BadRequest("sha: required")
        path = module.thread_store().live_path(tid.address.item)
        if path is None:
            raise NotFound(f"no thread file for {tid.address}")
        new_sha = safewrite.update(
            path, sha,
            lambda current: mdstore.append_entry(current, tid.index, body=text, author=author,
                                                 speakers=self.speakers, verdict=verdict))
        return {"thread_id": str(tid), "sha": new_sha, "file": self._rel(path)}
```

- [ ] **Step 4: Attach the service in `src/lectern/context.py`**

Add the import below `from .plugins import Registry, load_plugins`:

```python
from .threads.service import ThreadService
```

and in `load_context`, replace

```python
    ctx = Context(config=config, registry=registry, roots=roots)
    for name, module_config in config.modules.items():
```

with

```python
    ctx = Context(config=config, registry=registry, roots=roots)
    ctx.threads = ThreadService(ctx)
    for name, module_config in config.modules.items():
```

- [ ] **Step 5: Run the tests**

Run: `python -m pytest`
Expected: all pass, 0 failed.

- [ ] **Step 6: Commit**

```bash
cd C:/Users/17146/Code/lectern
git add src/lectern/threads/service.py src/lectern/context.py tests/test_service.py
git commit -m "Add the thread service: list, waiting-on, create, reply

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: HTTP server and core routes

Ports the request hardening of `REF/tools/review_server.py` (bounded UTF-8 JSON bodies, exact
`application/json` Content-Type, Origin pinned to the server's own address, mandatory `sha`,
tracebacks never sent to the page) onto the generic routes of spec §9, and adds per-root
contained file serving at `/files/<root>/<path>`.

**Files:**
- Create: `src/lectern/files.py`, `src/lectern/http/__init__.py` (empty), `src/lectern/http/server.py`, `src/lectern/http/routes.py`
- Create: `src/lectern/web/index.html` (placeholder; Task 14 replaces it)
- Create: `tests/helpers.py`
- Test: `tests/test_files.py`, `tests/test_http.py`

**Interfaces:**
- Consumes: `Context`, `ThreadService.list_threads/create/reply`, `Module.items/item/static_dir/routes`, `address.valid_module_name/valid_item_id`, `errors.*`.
- Produces:
  - `files.resolve_in_root(root: Path, rel: str) -> Path | None` — the real path of an existing file or directory inside `root` after resolving links; `None` when it escapes or does not exist
  - `files.file_url(root_name: str, rel_posix: str) -> str` — `"/files/<root>/<quoted rel>"`
  - `files.resolve_file_url(ctx, href: str) -> Path | None` — an existing file for a `/files/...` href (fragment and query ignored)
  - `server.MAX_BODY_BYTES = 1 << 20`, `server.WEB_DIR: Path`, `server.content_type_for(path: Path) -> str`
  - `server.Request(method, path, query: dict[str, list[str]], headers, body, ctx)`, `server.Response(status: int, body: bytes, content_type: str)`
  - `server.json_response(obj, status: int = 200) -> Response`, `server.file_response(path: Path) -> Response`
  - `server.make_server(ctx, host: str = "127.0.0.1", port: int = 0) -> ThreadingHTTPServer`, `server.serve(ctx, port: int = 8765, open_browser: bool = False) -> int`
  - `routes.dispatch(request: Request) -> Response`
  - `tests/helpers.py`: `running_server(ctx)` (context manager yielding the port), `raw_request(port, method, path, headers=None, body=b"") -> tuple[int | None, dict, bytes]`, `get_json(port, path) -> tuple[int, object]`, `post_json(port, path, obj, headers=None) -> tuple[int | None, object]`
- API JSON:
  - `GET /api/project` → `{"name", "title", "reviewer", "people": [Person JSON], "modules": [{"name", "title"}]}`
  - `GET /api/<module>/items` → ItemSummary list; `GET /api/<module>/items/<id>` → Item
  - `GET /api/threads?target=A&target=B&waiting_on=P&state=S` → the `list_threads` object
  - `POST /api/threads` body `{target, text, sha, anchor?, header?, author?}` → `{thread_id, sha, file}`
  - `POST /api/threads/entries` body `{thread_id, sha, text?, verdict?, author?}` → `{thread_id, sha, file}`
  - Errors: JSON `{"error": message}` with 400/403/404/409; 500 answers `{"error": "internal error (see the server console)"}`

- [ ] **Step 1: Write the test helpers `tests/helpers.py`**

```python
"""HTTP helpers for tests: a running server and raw requests with explicit headers."""
from __future__ import annotations

import contextlib
import http.client
import json
import threading

from lectern.http.server import make_server


@contextlib.contextmanager
def running_server(ctx):
    srv = make_server(ctx, port=0)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    try:
        yield srv.server_address[1]
    finally:
        srv.shutdown()
        srv.server_close()


def raw_request(port, method, path, headers=None, body=b""):
    """(status, headers, body) with fully explicit headers (no urllib inference).
    status is None when the server dropped the connection without answering -- which is what
    an unguarded handler crash looks like, so it stays a countable test failure."""
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        conn.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
        hdrs = {"Host": f"127.0.0.1:{port}"}
        hdrs.update(headers or {})
        if method == "POST" and "Content-Length" not in hdrs:
            hdrs["Content-Length"] = str(len(body))
        for key, value in hdrs.items():
            if value is not None:
                conn.putheader(key, value)
        conn.endheaders()
        if body:
            conn.send(body)
        resp = conn.getresponse()
        return resp.status, dict(resp.getheaders()), resp.read()
    except (OSError, http.client.HTTPException):
        return None, {}, b""
    finally:
        conn.close()


def get_json(port, path):
    status, _headers, body = raw_request(port, "GET", path)
    return status, json.loads(body.decode("utf-8")) if body else None


def post_json(port, path, obj, headers=None):
    hdrs = {"Content-Type": "application/json"}
    hdrs.update(headers or {})
    status, _headers, body = raw_request(port, "POST", path, hdrs,
                                         json.dumps(obj).encode("utf-8"))
    try:
        return status, json.loads(body.decode("utf-8")) if body else None
    except ValueError:
        return status, None
```

- [ ] **Step 2: Write the failing tests**

`tests/test_files.py`:

```python
import subprocess
import sys

import pytest

from lectern.files import file_url, resolve_in_root


def test_resolve_in_root(tmp_path):
    root = tmp_path / "root"
    (root / "sub").mkdir(parents=True)
    (root / "sub" / "a b.png").write_bytes(b"x")
    (tmp_path / "secret.txt").write_text("no", encoding="utf-8")
    assert resolve_in_root(root, "sub/a b.png") == (root / "sub" / "a b.png").resolve()
    assert resolve_in_root(root, "sub") == (root / "sub").resolve()
    assert resolve_in_root(root, "../secret.txt") is None
    assert resolve_in_root(root, "sub/../../secret.txt") is None
    assert resolve_in_root(root, str(tmp_path / "secret.txt")) is None
    assert resolve_in_root(root, "missing.png") is None
    assert resolve_in_root(root, "") is None
    assert resolve_in_root(root, "a\x00b") is None


def make_link(link, target):
    if sys.platform == "win32":
        done = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                              capture_output=True)
        return done.returncode == 0
    link.symlink_to(target, target_is_directory=True)
    return True


def test_containment_is_per_root_after_resolving_a_junction(tmp_path):
    outside = tmp_path / "sibling-repo"
    (outside / "figs").mkdir(parents=True)
    (outside / "figs" / "plot.png").write_bytes(b"png")
    project = tmp_path / "project"
    project.mkdir()
    if not make_link(project / "linked", outside):
        pytest.fail("could not create a junction/symlink for this test")
    # Through the project root the junction leaves the root: refused.
    assert resolve_in_root(project, "linked/figs/plot.png") is None
    # With the junction as its own root, the same file is inside: allowed.
    assert resolve_in_root(project / "linked", "figs/plot.png") == \
        (outside / "figs" / "plot.png").resolve()
    assert resolve_in_root(project / "linked", "../project") is None


def test_file_url_quotes_segments():
    assert file_url("code", "out/a b#1.png") == "/files/code/out/a%20b%231.png"
```

`tests/test_http.py`:

```python
import json

import pytest

from helpers import get_json, post_json, raw_request, running_server
from lectern.context import load_context
from lectern.http.server import MAX_BODY_BYTES


@pytest.fixture
def served(notes_project):
    ctx = load_context(notes_project)
    with running_server(ctx) as port:
        yield ctx, port, notes_project


def test_project_and_items(served):
    ctx, port, _ = served
    status, body = get_json(port, "/api/project")
    assert status == 200
    assert body["title"] == "Notes test" and body["name"] == "lectern"
    assert body["reviewer"] == "AB"
    assert body["people"][1] == {"key": "AI", "name": "Assistant", "role": "agent"}
    assert body["modules"] == [{"name": "notes", "title": "Notes"}]
    assert get_json(port, "/api/notes/items")[1][0]["id"] == "alpha"
    assert get_json(port, "/api/notes/items/beta")[1]["body"] == "The beta note."
    assert get_json(port, "/api/notes/items/gamma")[0] == 404
    assert get_json(port, "/api/notes/items/..")[0] == 400
    assert get_json(port, "/api/nothere/items")[0] == 404
    assert get_json(port, "/api/nowhere")[0] == 404


def test_headers_on_every_response(served):
    _ctx, port, _ = served
    for path in ("/", "/api/project", "/api/notes/items", "/nope"):
        _status, headers, _body = raw_request(port, "GET", path)
        assert headers.get("Cache-Control") == "no-store", path
        assert headers.get("X-Content-Type-Options") == "nosniff", path


def test_static_and_module_assets(served):
    _ctx, port, _ = served
    status, headers, body = raw_request(port, "GET", "/")
    assert status == 200 and headers["Content-Type"].startswith("text/html")
    status, headers, _ = raw_request(port, "GET", "/modules/notes/view.js")
    assert status == 200 and headers["Content-Type"].startswith("text/javascript")
    assert raw_request(port, "GET", "/web/../../pyproject.toml")[0] == 404
    assert raw_request(port, "GET", "/web/%2e%2e/%2e%2e/pyproject.toml")[0] == 404
    assert raw_request(port, "GET", "/modules/notes/../notes.py")[0] == 404
    assert raw_request(port, "GET", "/modules/nothere/view.js")[0] == 404


def test_files_route_is_contained_per_root(served):
    _ctx, port, root = served
    status, headers, body = raw_request(port, "GET", "/files/data/table.csv")
    assert status == 200 and body == b"a,b\n1,2\n"
    assert raw_request(port, "GET", "/files/project/data/table.csv")[0] == 200
    assert raw_request(port, "GET", "/files/data/../lectern.toml")[0] == 404
    assert raw_request(port, "GET", "/files/data/%2e%2e/lectern.toml")[0] == 404
    assert raw_request(port, "GET", "/files/project/../../outside.txt")[0] == 404
    assert raw_request(port, "GET", "/files/nope/table.csv")[0] == 404
    assert raw_request(port, "GET", "/files/data/")[0] == 404


def test_host_header_is_checked(served):
    _ctx, port, _ = served
    assert raw_request(port, "GET", "/api/project", {"Host": f"evil.example:{port}"})[0] == 403
    assert raw_request(port, "GET", "/api/project", {"Host": f"localhost:{port}"})[0] == 200


def test_write_guards(served):
    ctx, port, root = served
    body = json.dumps({"target": "notes/alpha", "text": "should not be written",
                       "sha": ""}).encode("utf-8")
    for ctype in ("text/plain", "application/x-www-form-urlencoded", None):
        assert raw_request(port, "POST", "/api/threads", {"Content-Type": ctype}, body)[0] == 400
    assert raw_request(port, "POST", "/api/threads",
                       {"Content-Type": "application/json", "Origin": "http://evil.example"},
                       body)[0] == 403
    assert raw_request(port, "POST", "/api/threads",
                       {"Content-Type": "application/json",
                        "Content-Length": "not-a-number"})[0] == 400
    assert raw_request(port, "POST", "/api/threads",
                       {"Content-Type": "application/json",
                        "Content-Length": str(MAX_BODY_BYTES + 1)})[0] == 400
    assert raw_request(port, "POST", "/api/threads", {"Content-Type": "application/json"},
                       bytes((0x80, 0x80, 0x80, 0x80)))[0] == 400
    assert raw_request(port, "POST", "/api/threads", {"Content-Type": "application/json"},
                       b"[1, 2]")[0] == 400
    assert post_json(port, "/api/threads", {"target": "notes/alpha", "text": "x"})[0] == 400
    assert post_json(port, "/api/threads", {"target": "notes/alpha", "text": "x",
                                            "sha": None})[0] == 400
    assert post_json(port, "/api/threads", {"target": "notes/*", "text": "x",
                                            "sha": ""})[0] == 400
    assert post_json(port, "/api/threads", {"target": "notes/alpha", "text": "x", "sha": "",
                                            "author": "ZZ"})[0] == 400
    assert post_json(port, "/api/nowhere", {})[0] == 404
    assert not (root / "reviews").exists()


def test_same_origin_write_reaches_the_sha_check(served):
    _ctx, port, root = served
    (root / "reviews" / "notes").mkdir(parents=True)
    (root / "reviews" / "notes" / "alpha.md").write_text("## t\n\n**AB:** q\n",
                                                         encoding="utf-8")
    status, body = post_json(port, "/api/threads",
                             {"target": "notes/alpha", "text": "x", "sha": "deadbeef"},
                             {"Origin": f"http://127.0.0.1:{port}"})
    assert status == 409 and "changed on disk" in body["error"]


def test_create_reply_and_list_over_http(served):
    ctx, port, root = served
    status, created = post_json(port, "/api/threads",
                                {"target": "notes/alpha", "text": "reaches disk", "sha": "",
                                 "anchor": {"pid": "alpha-p2", "quote": "note"}})
    assert status == 200 and created["thread_id"] == "notes/alpha#0"
    text = (root / "reviews" / "notes" / "alpha.md").read_text(encoding="utf-8")
    assert "**AB:** reaches disk" in text
    status, listed = get_json(port, "/api/threads?target=notes/alpha&target=notes/beta")
    assert status == 200
    assert [t["address"] for t in listed["targets"]] == ["notes/alpha", "notes/beta"]
    assert listed["targets"][0]["sha"] == created["sha"]
    assert listed["threads"][0]["waiting_on"] == ["AI"]
    status, replied = post_json(port, "/api/threads/entries",
                                {"thread_id": "notes/alpha#0", "text": "agent reply",
                                 "sha": created["sha"], "author": "AI"})
    assert status == 200
    status, verdict = post_json(port, "/api/threads/entries",
                                {"thread_id": "notes/alpha#0", "verdict": "approved",
                                 "sha": replied["sha"]})
    assert status == 200
    status, listed = get_json(port, "/api/threads?state=resolved")
    assert [t["thread_id"] for t in listed["threads"]] == ["notes/alpha#0"]
    assert get_json(port, "/api/threads?waiting_on=ZZ")[0] == 400
    assert post_json(port, "/api/threads/entries",
                     {"thread_id": "notes/alpha#a0", "text": "x",
                      "sha": verdict["sha"]})[0] == 400
    assert post_json(port, "/api/threads/entries",
                     {"thread_id": "notes/alpha#0", "text": "x", "sha": "stale"})[0] == 409


def test_internal_errors_do_not_leak(served, monkeypatch):
    ctx, port, _ = served

    def boom(*args, **kwargs):
        raise RuntimeError("secret detail")

    monkeypatch.setattr(ctx.threads, "list_threads", boom)
    status, _headers, body = raw_request(port, "GET", "/api/threads")
    assert status == 500
    assert b"secret detail" not in body and b"Traceback" not in body
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `python -m pytest tests/test_files.py tests/test_http.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'lectern.files'` / `lectern.http`.

- [ ] **Step 4: Implement `src/lectern/files.py`**

```python
"""File roots: contained resolution and /files/ URLs.

Containment is checked per root after resolving symlinks and junctions on both sides. A root
may itself be a junction to a directory outside the project; checking against the project root
alone would refuse every file under it."""
from __future__ import annotations

import urllib.parse
from pathlib import Path


def resolve_in_root(root: Path, rel: str):
    if not isinstance(rel, str) or not rel or "\x00" in rel:
        return None
    try:
        base = Path(root).resolve()
        target = (Path(root) / rel).resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    if target != base and not target.is_relative_to(base):
        return None
    if not target.exists():
        return None
    return target


def file_url(root_name: str, rel_posix: str) -> str:
    return ("/files/" + urllib.parse.quote(root_name, safe="") + "/"
            + urllib.parse.quote(rel_posix, safe="/"))


def resolve_file_url(ctx, href: str):
    path = urllib.parse.urlsplit(href).path
    if not path.startswith("/files/"):
        return None
    name, _, rel = path[len("/files/"):].partition("/")
    root = ctx.roots.get(urllib.parse.unquote(name))
    if root is None:
        return None
    found = resolve_in_root(root, urllib.parse.unquote(rel))
    return found if found is not None and found.is_file() else None
```

- [ ] **Step 5: Implement `src/lectern/http/server.py`**

```python
"""Thin HTTP layer: 127.0.0.1 only, JSON API, static and contained file serving.

Cross-site safety: every request must carry a Host of 127.0.0.1:<port> or localhost:<port>
(closes DNS rebinding); writes additionally need Content-Type application/json (a plain HTML
form cannot send it) and, when an Origin is sent, the server's own origin -- compared with the
server's bind address, never with the client-supplied Host."""
from __future__ import annotations

import json
import mimetypes
import sys
import traceback
import urllib.parse
import webbrowser
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .. import NAME, __version__
from ..errors import BadRequest, Forbidden, LecternError

MAX_BODY_BYTES = 1 << 20
WEB_DIR = Path(__file__).resolve().parent.parent / "web"

# Explicit table: the Windows registry can map .js to text/plain, which breaks ES modules.
MIME = {
    ".html": "text/html; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".json": "application/json",
    ".md": "text/markdown; charset=utf-8",
    ".txt": "text/plain; charset=utf-8",
    ".csv": "text/csv; charset=utf-8",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".gif": "image/gif",
    ".pdf": "application/pdf",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
    ".ttf": "font/ttf",
}


def content_type_for(path: Path) -> str:
    suffix = Path(path).suffix.lower()
    return MIME.get(suffix) or mimetypes.guess_type(str(path))[0] or "application/octet-stream"


@dataclass
class Request:
    method: str
    path: str
    query: dict
    headers: object
    body: object
    ctx: object


@dataclass
class Response:
    status: int
    body: bytes
    content_type: str = "application/json"


def json_response(obj, status: int = 200) -> Response:
    return Response(status, json.dumps(obj, ensure_ascii=False).encode("utf-8"),
                    "application/json; charset=utf-8")


def file_response(path: Path) -> Response:
    return Response(200, Path(path).read_bytes(), content_type_for(path))


def make_handler(ctx):
    from . import routes

    class Handler(BaseHTTPRequestHandler):
        server_version = f"{NAME}/{__version__}"

        def log_message(self, fmt, *args):
            sys.stderr.write("  %s\n" % (fmt % args))

        def _port(self) -> int:
            return self.server.server_address[1]

        def _host_ok(self) -> bool:
            host = self.headers.get("Host")
            return host is None or host in (f"127.0.0.1:{self._port()}",
                                            f"localhost:{self._port()}")

        def _origin_ok(self) -> bool:
            origin = self.headers.get("Origin")
            return origin is None or origin in (f"http://127.0.0.1:{self._port()}",
                                                f"http://localhost:{self._port()}")

        def _json_body(self):
            ctype = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
            if ctype != "application/json":
                raise BadRequest("Content-Type must be application/json")
            raw_len = self.headers.get("Content-Length")
            try:
                n = int(raw_len) if raw_len is not None else 0
            except ValueError:
                raise BadRequest("invalid Content-Length") from None
            if n < 0 or n > MAX_BODY_BYTES:
                raise BadRequest(f"request body missing or larger than {MAX_BODY_BYTES} bytes")
            raw = self.rfile.read(n) if n else b"{}"
            try:
                data = json.loads(raw.decode("utf-8"))
            except UnicodeDecodeError:
                raise BadRequest("request body is not valid UTF-8") from None
            except ValueError as exc:
                raise BadRequest(f"request body is not valid JSON: {exc}") from None
            if not isinstance(data, dict):
                raise BadRequest("request body must be a JSON object")
            return data

        def _dispatch(self, method: str) -> None:
            try:
                if not self._host_ok():
                    raise Forbidden("unexpected Host header")
                parsed = urllib.parse.urlsplit(self.path)
                body = None
                if method == "POST":
                    if not self._origin_ok():
                        raise Forbidden("cross-origin request refused")
                    body = self._json_body()
                request = Request(method, parsed.path,
                                  urllib.parse.parse_qs(parsed.query, keep_blank_values=True),
                                  self.headers, body, ctx)
                response = routes.dispatch(request)
            except LecternError as exc:
                response = json_response({"error": str(exc)}, exc.status)
            except Exception:
                traceback.print_exc()
                response = json_response({"error": "internal error (see the server console)"},
                                         500)
            self._send(response)

        def _send(self, response: Response) -> None:
            self.send_response(response.status)
            self.send_header("Content-Type", response.content_type)
            self.send_header("Content-Length", str(len(response.body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(response.body)

        def do_GET(self):
            self._dispatch("GET")

        def do_POST(self):
            self._dispatch("POST")

    return Handler


def make_server(ctx, host: str = "127.0.0.1", port: int = 0) -> ThreadingHTTPServer:
    return ThreadingHTTPServer((host, port), make_handler(ctx))


def serve(ctx, port: int = 8765, open_browser: bool = False) -> int:
    try:
        srv = make_server(ctx, port=port)
    except OSError as exc:
        print(f"{NAME}: cannot listen on 127.0.0.1:{port} ({exc}); pass --port N",
              file=sys.stderr)
        return 1
    url = f"http://127.0.0.1:{srv.server_address[1]}/"
    print(f"{NAME} serving {ctx.config.title} on {url}  (project: {ctx.root})")
    print("Ctrl-C to stop.")
    if open_browser:
        webbrowser.open(url)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        srv.server_close()
    return 0
```

- [ ] **Step 6: Implement `src/lectern/http/routes.py`**

```python
"""Core routes (spec §9). Module routes are tried after these."""
from __future__ import annotations

import re
import urllib.parse
from pathlib import Path

from .. import NAME
from ..address import valid_item_id, valid_module_name
from ..errors import BadRequest, NotFound
from ..files import resolve_in_root
from .server import WEB_DIR, file_response, json_response

MODULE_STATIC_RE = re.compile(r"/modules/([^/]+)/(.+)")
FILES_RE = re.compile(r"/files/([^/]+)/(.+)")
ITEMS_RE = re.compile(r"/api/([^/]+)/items")
ITEM_RE = re.compile(r"/api/([^/]+)/items/([^/]+)")


def _static(base: Path, rel: str):
    target = resolve_in_root(base, urllib.parse.unquote(rel))
    if target is None or not target.is_file():
        raise NotFound("not found")
    return file_response(target)


def _module(ctx, name: str):
    if not valid_module_name(name):
        raise NotFound(f"no module named {name!r} is enabled")
    return ctx.module(name)


def _project(ctx):
    return json_response({
        "name": NAME,
        "title": ctx.config.title,
        "reviewer": ctx.config.reviewer.key,
        "people": [p.to_json() for p in ctx.people.values()],
        "modules": [{"name": m.name, "title": m.title} for m in ctx.modules.values()],
    })


def _one(query: dict, key: str):
    values = query.get(key)
    return values[-1] if values else None


def _author(ctx, body: dict) -> str:
    author = body.get("author")
    if author is None:
        return ctx.config.reviewer.key
    if author not in ctx.people:
        raise BadRequest(f"author: {author!r} is not in [people]")
    return author


def _require_sha(body: dict) -> str:
    sha = body.get("sha")
    if not isinstance(sha, str):
        raise BadRequest('sha: required (use "" when the thread file does not exist yet)')
    return sha


def _string(body: dict, key: str, required: bool) -> str | None:
    value = body.get(key)
    if value is None:
        if required:
            raise BadRequest(f"{key}: required")
        return None
    if not isinstance(value, str):
        raise BadRequest(f"{key}: must be a string")
    return value


def _get(req):
    ctx, p = req.ctx, req.path
    if p in ("/", "/index.html"):
        return file_response(WEB_DIR / "index.html")
    if p.startswith("/web/"):
        return _static(WEB_DIR, p[len("/web/"):])
    m = MODULE_STATIC_RE.fullmatch(p)
    if m:
        module = _module(ctx, m.group(1))
        if module.static_dir is None:
            raise NotFound("not found")
        return _static(Path(module.static_dir), m.group(2))
    m = FILES_RE.fullmatch(p)
    if m:
        root = ctx.roots.get(urllib.parse.unquote(m.group(1)))
        if root is None:
            raise NotFound("no such file root")
        return _static(root, m.group(2))
    if p == "/api/project":
        return _project(ctx)
    if p == "/api/threads":
        q = req.query
        return json_response(ctx.threads.list_threads(
            targets=q.get("target") or None, waiting_on=_one(q, "waiting_on"),
            state=_one(q, "state") or "all"))
    m = ITEMS_RE.fullmatch(p)
    if m:
        return json_response(_module(ctx, m.group(1)).items())
    m = ITEM_RE.fullmatch(p)
    if m:
        module = _module(ctx, m.group(1))
        item_id = urllib.parse.unquote(m.group(2))
        if not valid_item_id(item_id):
            raise BadRequest(f"invalid item id {item_id!r}")
        return json_response(module.item(item_id))
    return None


def _post(req):
    ctx, p, body = req.ctx, req.path, req.body
    if p == "/api/threads":
        return json_response(ctx.threads.create(
            _string(body, "target", True), text=_string(body, "text", True),
            author=_author(ctx, body), sha=_require_sha(body), anchor=body.get("anchor"),
            header=_string(body, "header", False)))
    if p == "/api/threads/entries":
        return json_response(ctx.threads.reply(
            _string(body, "thread_id", True), author=_author(ctx, body),
            sha=_require_sha(body), text=_string(body, "text", False) or "",
            verdict=_string(body, "verdict", False)))
    return None


def dispatch(req):
    response = _get(req) if req.method == "GET" else _post(req)
    if response is not None:
        return response
    for module in req.ctx.modules.values():
        for route in module.routes():
            if route.method != req.method:
                continue
            m = re.fullmatch(route.pattern, req.path)
            if m:
                return route.handler(req, m)
    raise NotFound(f"no route for {req.method} {req.path}")
```

- [ ] **Step 7: Create the placeholder `src/lectern/web/index.html`**

```html
<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>lectern</title></head>
<body><p>lectern: the browser shell arrives in a later task.</p></body></html>
```

- [ ] **Step 8: Run the tests**

Run: `python -m pytest`
Expected: all pass, 0 failed. (`test_containment_is_per_root_after_resolving_a_junction` creates a junction with `mklink /J`, which needs no admin rights.)

- [ ] **Step 9: Commit**

```bash
cd C:/Users/17146/Code/lectern
git add src/lectern/files.py src/lectern/http src/lectern/web/index.html tests/helpers.py tests/test_files.py tests/test_http.py
git commit -m "Add the HTTP server, core API routes and per-root contained file serving

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: CLI (serve, check, threads, reply, comment)

**Files:**
- Create: `src/lectern/check.py`
- Modify: `src/lectern/cli.py` (replace the whole file)
- Test: `tests/test_cli.py`

**Interfaces:**
- Consumes: `load_context`, `ThreadService.list_threads/target/create/reply`, `anchors.make_anchor`, `files.resolve_file_url`, `mdstore.parse`, `safewrite.read_file`, `http.server.serve`, `address.parse_address/parse_thread_id`.
- Produces:
  - `check.check_project(ctx) -> list[str]` — problems (empty = clean): missing roots, module `check()` problems, thread-store errors, thread files that do not round-trip, `/files/` meta links that point at nothing
  - `cli.build_parser() -> argparse.ArgumentParser`, `cli.main(argv: list[str] | None = None) -> int` (0 ok, 1 error, 2 no command)
  - Commands: `lectern [--root DIR] serve [--port N] [--open]`, `check`, `threads [--target A]... [--waiting-on P] [--state open|resolved|all] [--json]`, `reply THREAD_ID --as P [--text T] [--verdict approved|rejected] [--json]`, `comment ADDRESS --as P --text T [--pid PID [--quote Q]] [--header H] [--json]`
  - Both `reply` and `comment` read the current sha themselves immediately before writing (the same sha-checked path as the browser).
  - `cli._utf8_stdio()` reconfigures stdout/stderr to UTF-8 (the Windows console default, cp1252, cannot print `¶` or `“`).

- [ ] **Step 1: Write the failing tests**

`tests/test_cli.py`:

```python
import json
import shutil

from lectern.cli import main


def run(capsys, *argv):
    code = main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_no_command_prints_help(capsys):
    code, out, _ = run(capsys)
    assert code == 2 and "usage" in out.lower()


def test_check_ok_and_problems(capsys, notes_project):
    code, out, _ = run(capsys, "--root", str(notes_project), "check")
    assert code == 0 and out.strip() == "OK"
    shutil.rmtree(notes_project / "data")
    code, out, _ = run(capsys, "--root", str(notes_project), "check")
    assert code == 1 and "roots.data" in out


def test_check_reports_a_broken_config(capsys, notes_project):
    (notes_project / "lectern.toml").write_text("[people.AB\n", encoding="utf-8")
    code, out, _ = run(capsys, "--root", str(notes_project), "check")
    assert code == 1 and "config:" in out


def test_comment_threads_reply_cycle(capsys, notes_project):
    root = str(notes_project)
    code, out, _ = run(capsys, "--root", root, "threads")
    assert code == 0 and "no threads" in out
    code, out, _ = run(capsys, "--root", root, "comment", "notes/alpha", "--as", "AB",
                       "--text", "Is ¶ fine?")
    assert code == 0 and "notes/alpha#0" in out
    code, out, _ = run(capsys, "--root", root, "threads", "--waiting-on", "AI", "--json")
    data = json.loads(out)
    assert [t["thread_id"] for t in data["threads"]] == ["notes/alpha#0"]
    assert data["threads"][0]["entries"][0]["text"] == "Is ¶ fine?"
    code, out, _ = run(capsys, "--root", root, "reply", "notes/alpha#0", "--as", "AI",
                       "--text", "Yes.")
    assert code == 0 and "replied to notes/alpha#0" in out
    code, out, _ = run(capsys, "--root", root, "threads", "--waiting-on", "AB")
    assert "notes/alpha#0" in out and "waiting on AB" in out
    code, out, _ = run(capsys, "--root", root, "reply", "notes/alpha#0", "--as", "AB",
                       "--verdict", "approved", "--json")
    assert code == 0 and json.loads(out)["thread_id"] == "notes/alpha#0"
    code, out, _ = run(capsys, "--root", root, "threads", "--state", "open")
    assert "no threads" in out


def test_cli_errors(capsys, notes_project):
    root = str(notes_project)
    code, _, err = run(capsys, "--root", root, "reply", "notes/alpha#0", "--as", "AB")
    assert code == 1 and "--text" in err
    code, _, err = run(capsys, "--root", root, "comment", "notes/alpha", "--as", "ZZ",
                       "--text", "x")
    assert code == 1 and "ZZ" in err
    code, _, err = run(capsys, "--root", root, "comment", "notes/alpha", "--as", "AB",
                       "--text", "x", "--pid", "alpha-p1")
    assert code == 1 and "alpha-p1" in err
    code, _, err = run(capsys, "--root", root, "comment", "notes/alpha", "--as", "AB",
                       "--text", "x", "--quote", "q")
    assert code == 1 and "--pid" in err
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_cli.py`
Expected: FAIL — the Task 1 stub has no subcommands (`test_no_command_prints_help` gets exit 0, the others `SystemExit: 2`).

- [ ] **Step 3: Implement `src/lectern/check.py`**

```python
"""`lectern check`: validate what the server relies on, without starting it."""
from __future__ import annotations

from . import safewrite
from .errors import LecternError
from .files import resolve_file_url
from .threads import mdstore


def _check_thread_file(path, speakers, label: str, problems: list) -> None:
    try:
        text, _sha = safewrite.read_file(path)
    except UnicodeDecodeError as exc:
        problems.append(f"{label}: {path.name} is not valid UTF-8 ({exc})")
        return
    if mdstore.parse(text, speakers).serialize() != text:
        problems.append(f"{label}: {path.name} does not round-trip losslessly")


def check_project(ctx) -> list:
    problems = []
    for name, path in ctx.roots.items():
        if not path.exists():
            problems.append(f"roots.{name}: {path} does not exist")
    speakers = list(ctx.people)
    for module in ctx.modules.values():
        where = f"modules.{module.name}"
        try:
            problems.extend(f"{where}: {p}" for p in module.check())
            item_ids = module.item_ids()
        except LecternError as exc:
            problems.append(f"{where}: {exc}")
            continue
        store = module.thread_store()
        for item_id in item_ids:
            label = f"{module.name}/{item_id}"
            for lookup in (store.live_path, store.archive_path):
                try:
                    path = lookup(item_id)
                except LecternError as exc:
                    problems.append(f"{label}: {exc}")
                    continue
                if path is not None:
                    _check_thread_file(path, speakers, label, problems)
            try:
                item = module.item(item_id)
            except LecternError as exc:
                problems.append(f"{label}: {exc}")
                continue
            for link in (item.get("meta") or {}).get("links", []):
                href = link.get("href", "")
                if href.startswith("/files/") and resolve_file_url(ctx, href) is None:
                    problems.append(f"{label}: link {link.get('label', href)!r} points at a "
                                    f"missing file ({href})")
    return problems
```

- [ ] **Step 4: Replace `src/lectern/cli.py` entirely**

```python
"""Command-line interface. Every command calls the service layer directly; no server needed."""
from __future__ import annotations

import argparse
import io
import json
import sys
from pathlib import Path

from . import NAME, __version__
from .address import parse_address, parse_thread_id
from .context import load_context
from .errors import BadRequest, LecternError, NotFound
from .threads.anchors import make_anchor


def _utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, io.UnsupportedOperation):
            pass


def _ctx(args):
    return load_context(Path(args.root) if args.root else None)


def cmd_serve(args) -> int:
    from .http.server import serve
    return serve(_ctx(args), port=args.port, open_browser=args.open)


def cmd_check(args) -> int:
    from .check import check_project
    try:
        ctx = _ctx(args)
    except LecternError as exc:
        print(f"config: {exc}")
        return 1
    problems = check_project(ctx)
    for problem in problems:
        print(problem)
    if problems:
        print(f"{len(problems)} problem(s)")
        return 1
    print("OK")
    return 0


def _print_threads(data: dict) -> None:
    if not data["threads"]:
        print("no threads")
        return
    for t in data["threads"]:
        status = ("waiting on " + ", ".join(t["waiting_on"])) if t["waiting_on"] else t["state"]
        print(f"{t['thread_id']}  {status}  {t['header']}  ({t['file']})")
        if t["entries"]:
            last = t["entries"][-1]
            print(f"    {last['speaker']}: {' '.join(last['text'].split())[:100]}")


def cmd_threads(args) -> int:
    data = _ctx(args).threads.list_threads(targets=args.target or None,
                                           waiting_on=args.waiting_on, state=args.state)
    if args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        _print_threads(data)
    return 0


def cmd_reply(args) -> int:
    if args.text is None and args.verdict is None:
        raise BadRequest("give --text, --verdict, or both")
    ctx = _ctx(args)
    tid = parse_thread_id(args.thread_id)
    sha = ctx.threads.target(str(tid.address))["sha"]
    out = ctx.threads.reply(args.thread_id, author=args.author, sha=sha,
                            text=args.text or "", verdict=args.verdict)
    print(json.dumps(out) if args.json else f"replied to {out['thread_id']} ({out['file']})")
    return 0


def _anchor_for(ctx, address: str, pid, quote):
    if pid is None:
        if quote is not None:
            raise BadRequest("--quote needs --pid")
        return None
    addr = parse_address(address)
    item = ctx.module(addr.module).item(addr.item)
    blocks = {b["pid"]: b["text"] for b in item.get("blocks", [])}
    if pid not in blocks:
        raise NotFound(f"{address} has no text block {pid!r}")
    if not quote:
        return {"pid": pid, "quote": "", "prefix": "", "suffix": ""}
    text = blocks[pid]
    count = text.count(quote)
    if count == 0:
        raise BadRequest(f"--quote was not found in {pid}")
    if count > 1:
        raise BadRequest(f"--quote occurs {count} times in {pid}; quote a longer passage")
    start = text.index(quote)
    return make_anchor(pid, text, start, start + len(quote))


def cmd_comment(args) -> int:
    ctx = _ctx(args)
    anchor = _anchor_for(ctx, args.address, args.pid, args.quote)
    sha = ctx.threads.target(args.address)["sha"]
    out = ctx.threads.create(args.address, text=args.text, author=args.author, sha=sha,
                             anchor=anchor, header=args.header)
    print(json.dumps(out) if args.json else f"created {out['thread_id']} ({out['file']})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=NAME, description="A local web workspace for AI-assisted research projects.")
    parser.add_argument("--version", action="version", version=f"{NAME} {__version__}")
    parser.add_argument("--root", help=f"project directory (default: the nearest directory "
                                       f"upward holding {NAME}.toml)")
    sub = parser.add_subparsers(dest="command")

    p = sub.add_parser("serve", help="run the local server on 127.0.0.1")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--open", action="store_true", help="open the page in a browser")
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("check", help="validate config, readers, paths and links")
    p.set_defaults(func=cmd_check)

    p = sub.add_parser("threads", help="list threads")
    p.add_argument("--target", action="append", help="address module/item (repeatable)")
    p.add_argument("--waiting-on", dest="waiting_on", help="only threads this person owes")
    p.add_argument("--state", choices=("open", "resolved", "all"), default="all")
    p.add_argument("--json", action="store_true", help="print the API's JSON")
    p.set_defaults(func=cmd_threads)

    p = sub.add_parser("reply", help="reply to a thread, or approve/reject it")
    p.add_argument("thread_id", help="e.g. reviewer/07#3")
    p.add_argument("--as", dest="author", required=True, help="speaker key from [people]")
    p.add_argument("--text")
    p.add_argument("--verdict", choices=("approved", "rejected"))
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_reply)

    p = sub.add_parser("comment", help="start a new thread on an item")
    p.add_argument("address", help="e.g. reviewer/07")
    p.add_argument("--as", dest="author", required=True, help="speaker key from [people]")
    p.add_argument("--text", required=True)
    p.add_argument("--pid", help="anchor to this text block (whole paragraph without --quote)")
    p.add_argument("--quote", help="anchor to this exact text inside --pid")
    p.add_argument("--header", help="thread header (default: derived from the anchor)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_comment)
    return parser


def main(argv=None) -> int:
    _utf8_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)
    if not getattr(args, "func", None):
        parser.print_help()
        return 2
    try:
        return args.func(args)
    except LecternError as exc:
        print(f"{NAME}: {exc}", file=sys.stderr)
        return 1
```

- [ ] **Step 5: Run the tests**

Run: `python -m pytest`
Expected: all pass, 0 failed (including Task 1's `test_version_flag` and `test_module_entry_point`).

- [ ] **Step 6: Commit**

```bash
cd C:/Users/17146/Code/lectern
git add src/lectern/check.py src/lectern/cli.py tests/test_cli.py
git commit -m "Add the CLI: serve, check, threads, reply, comment

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: Reviewer — figure lists and figure slots

Ports `REF/tools/review_lib/figures.py` (the tolerant multi-syntax figure-list parser, brace
expansion, directory galleries) and the math/cite protection from `REF/tools/review_lib/draft_model.py`.
Resolution now searches the configured roots (`[roots]`, reviewer option `figure_roots`) and
returns `/files/<root>/<path>` URLs; containment uses `files.resolve_in_root` (per root, after
resolving junctions).

**Files:**
- Create: `src/lectern/modules/reviewer/__init__.py` (docstring only: `"""The reviewer module."""`)
- Create: `src/lectern/modules/reviewer/protect.py`, `src/lectern/modules/reviewer/figures.py`
- Test: `tests/test_reviewer_figures.py`

**Interfaces:**
- Consumes: `files.resolve_in_root`, `files.file_url`.
- Produces:
  - `protect.protect(text: str) -> tuple[str, list[str]]`, `protect.restore(rendered: str, store: list[str]) -> str` — math becomes `<span class="math" data-display="0|1">…</span>`, `\cite{k}` becomes `<span class="cite" data-key="k">[k]</span>` (`class="cite todo"` when the key starts with `TODO`)
  - `figures.Figure(fid: str, caption: str, paths: list[str] = [], raw: str = "", parsed: bool = True)`
  - `figures.parse_figure_list(block: str) -> list[Figure]`
  - `figures.expand_braces(path: str) -> list[str]`
  - `figures.resolve_kind(p: str, roots: list[tuple[str, Path]]) -> tuple` → `("file", (root_name, rel_posix))`, `("dir", [(root_name, rel_posix), ...])` or `(None, None)`
  - `figures.caption_html(text: str) -> str`
  - `figures.slot(fig: Figure, number: int, roots: list[tuple[str, Path]], after_pid: str | None = None) -> dict` → `{"fid", "number", "caption_html", "parsed", "wanted", "after_pid", "kind": "file"|"gallery"|"placeholder", "src"? , "images"?: [{"name","src"}]}`

- [ ] **Step 1: Write the failing tests**

`tests/test_reviewer_figures.py`:

```python
import subprocess
import sys

import pytest

from lectern.modules.reviewer.figures import (caption_html, expand_braces,
                                              parse_figure_list, resolve_kind, slot)
from lectern.modules.reviewer.protect import protect, restore

BLOCK = (
    "- **Figure camera_map** (`maps/sites.png`, `maps/alt.png`) — Map of the camera sites.\n"
    "- **Table tab:onset_dates** — Onset dates by lake.\n"
    "- **[FIG: Station photo]** — Photo of a shore station. Source: field notes.\n"
    "- [Fig: ice-sweep.pdf — Candidate ice-cover plots, $\\alpha$ varied] `sweep/`\n"
    "- [FIG: SNR-chi plane] — Scatter of the two scores (score_plane.png, score_plane_alt.png).\n"
    "  It continues on a second line.\n"
    "- **Free-text label.** A caption with a `plots/free.png` reference.\n"
    "<!-- NOTES\n"
    "  - this indented line is inside a comment\n"
    "-->\n"
)


def test_all_five_syntaxes_parse():
    figs = parse_figure_list(BLOCK)
    assert [f.fid for f in figs] == ["camera-map", "tab-onset-dates", "station-photo",
                                     "ice-sweep", "snr-chi-plane", "free-text-label"]
    assert all(f.parsed for f in figs)
    by = {f.fid: f for f in figs}
    assert by["camera-map"].paths == ["maps/sites.png", "maps/alt.png"]
    assert by["camera-map"].caption == "Map of the camera sites."
    assert by["station-photo"].caption == "Photo of a shore station. Source: field notes."
    assert by["ice-sweep"].caption == "Candidate ice-cover plots, $\\alpha$ varied"
    assert by["ice-sweep"].paths == ["sweep/"]
    assert by["snr-chi-plane"].paths == ["score_plane.png", "score_plane_alt.png"]
    assert by["snr-chi-plane"].caption.startswith("Scatter of the two scores")
    assert by["snr-chi-plane"].caption.endswith("It continues on a second line.")
    assert by["free-text-label"].paths == ["plots/free.png"]
    assert all(f.caption.strip() for f in figs)


def test_malformed_entry_surfaces_and_empty_block_is_empty():
    junk = parse_figure_list("- this line matches no known syntax\n")
    assert len(junk) == 1 and not junk[0].parsed
    assert parse_figure_list("") == []


def test_duplicate_slugs_are_deduplicated():
    figs = parse_figure_list("- **Figure Foo_1** — first caption.\n"
                             "- **Figure Foo-1** — second caption.\n")
    assert [f.fid for f in figs] == ["foo-1", "foo-1-2"]


def test_expand_braces():
    assert expand_braces("a/{x,y}_2026/") == ["a/x_2026/", "a/y_2026/"]
    assert expand_braces("a/b.png") == ["a/b.png"]


@pytest.fixture
def roots(tmp_path):
    project = tmp_path / "proj"
    figs = project / "figures"
    for rel in ("maps/sites.png", "sweep/a.png", "sweep/b.png", "sweep/notes.txt",
                "rates/x_2026/p.png", "rates/y_2026/q.png", "empty/readme.txt"):
        p = figs / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"png")
    return [("project", project), ("figs", figs)]


def test_resolve_kind(roots):
    assert resolve_kind("maps/sites.png", roots) == ("file", ("figs", "maps/sites.png"))
    assert resolve_kind("figures/maps/sites.png", roots) == \
        ("file", ("project", "figures/maps/sites.png"))
    assert resolve_kind("`/maps/sites.png`", roots) == ("file", ("figs", "maps/sites.png"))
    assert resolve_kind("sweep/", roots) == ("dir", [("figs", "sweep/a.png"),
                                                     ("figs", "sweep/b.png")])
    kind, images = resolve_kind("rates/{x,y}_2026/", roots)
    assert kind == "dir" and images == [("figs", "rates/x_2026/p.png"),
                                        ("figs", "rates/y_2026/q.png")]
    assert resolve_kind("empty/", roots) == (None, None)
    assert resolve_kind("maps/*.png", roots) == (None, None)
    assert resolve_kind("missing.png", roots) == (None, None)
    assert resolve_kind("../../../../../../Windows/System32", roots) == (None, None)
    assert resolve_kind("../../../../../../Windows/System32/notepad.exe", roots) == (None, None)


def test_resolve_kind_through_a_junction_root(tmp_path):
    outside = tmp_path / "sibling"
    (outside / "figs").mkdir(parents=True)
    (outside / "figs" / "plot.png").write_bytes(b"png")
    project = tmp_path / "proj"
    project.mkdir()
    link = project / "linked"
    if sys.platform == "win32":
        ok = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(outside)],
                            capture_output=True).returncode == 0
    else:
        link.symlink_to(outside, target_is_directory=True)
        ok = True
    assert ok, "could not create a junction/symlink"
    roots = [("project", project), ("linked", link)]
    assert resolve_kind("figs/plot.png", roots) == ("file", ("linked", "figs/plot.png"))
    assert resolve_kind("linked/figs/plot.png", roots) == (None, None)


def test_protect_and_restore():
    text, store = protect("a $x_1$ b $$E = mc^2$$ c \\cite{smith_2020} d \\cite{TODO-x}")
    assert "$" not in text and "\\cite" not in text
    out = restore(text, store)
    assert '<span class="math" data-display="0">x_1</span>' in out
    assert '<span class="math" data-display="1">E = mc^2</span>' in out
    assert '<span class="cite" data-key="smith_2020">[smith_2020]</span>' in out
    assert '<span class="cite todo" data-key="TODO-x">[TODO-x]</span>' in out


def test_caption_html_escapes_text_and_protects_math():
    out = caption_html("Plot <b>bold</b> at $x_0$")
    assert "&lt;b&gt;" in out and "$" not in out
    assert '<span class="math" data-display="0">x_0</span>' in out


def test_slot_shapes(roots):
    figs = {f.fid: f for f in parse_figure_list(
        "- **Figure camera_map** (`maps/sites.png`) — Map.\n"
        "- [Fig: sweep — Candidates] `sweep/`\n"
        "- **[FIG: Missing]** — Not made yet.\n")}
    one = slot(figs["camera-map"], 1, roots, after_pid="02-p1")
    assert one["kind"] == "file" and one["src"] == "/files/figs/maps/sites.png"
    assert one["number"] == 1 and one["after_pid"] == "02-p1"
    gallery = slot(figs["sweep"], 2, roots)
    assert gallery["kind"] == "gallery"
    assert [im["name"] for im in gallery["images"]] == ["a.png", "b.png"]
    assert gallery["images"][0]["src"] == "/files/figs/sweep/a.png"
    missing = slot(figs["missing"], 3, roots)
    assert missing["kind"] == "placeholder"
    assert missing["wanted"] == "no path given in the document"
    assert missing["after_pid"] is None
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_reviewer_figures.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'lectern.modules.reviewer'`.

- [ ] **Step 3: Create `src/lectern/modules/reviewer/__init__.py` and `src/lectern/modules/reviewer/protect.py`**

`__init__.py`:

```python
"""The reviewer module."""
```

`protect.py` — copy `protect()` and `restore()` verbatim from `REF/tools/review_lib/draft_model.py` (lines 151–188) together with the three regexes they use, under this header:

```python
"""Protect math and citations from Markdown: pull them out into tokens, restore them after.

Math is extracted first, then \\cite{}: Markdown would otherwise read underscores in cite keys
and in LaTeX as emphasis. Figure captions reuse the same pair so caption math renders exactly
like paragraph math."""
from __future__ import annotations

import html as html_mod
import re

RE_DISPLAY = re.compile(r"\$\$(.+?)\$\$", re.DOTALL)
RE_INLINE = re.compile(r"(?<!\$)\$([^$\n]+?)\$(?!\$)")
RE_CITE = re.compile(r"\\cite\{([^}]*)\}")
```

In the copied `protect()` docstring, replace the paragraph that mentions `page.py` with: `Public because figure captions reuse it (figures.caption_html).`

- [ ] **Step 4: Create `src/lectern/modules/reviewer/figures.py`**

```python
"""Figure slots: parse a document's figure list and resolve each entry to files.

The list is the body of one '## ' section (the reader's `figure_list_heading`). Five entry
syntaxes are recognised, tried in this order:

  - **Figure some_id** (`a.png`, `b.png`) -- caption         (also **Table id**)
  - **[FIG: Label]** -- caption                               (also **[TAB: Label]**)
  - [Fig: name.pdf -- caption] `path/`                        caption inside the brackets
  - [FIG: Label] -- caption ... (name.png, other.png)         caption after the brackets,
                                                               bare filenames in parentheses
  - **Free-text label.** caption with `path` refs              loosest, so tried last

An entry matching none of them is kept with parsed=False so the page shows it instead of
losing it. Continuation lines join the previous entry's caption. Lines inside an HTML comment
are skipped. Slugs are de-duplicated (-2, -3, ...) because a slug is used as an id.

Paths are tried against each configured root in order; a path may use one shell-style
{a,b} alternation; a path naming a directory resolves to every PNG in it (a gallery of
candidates), accumulated across all alternations.
"""
from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

from ...files import file_url, resolve_in_root
from .protect import protect, restore

DASH = r"[—–-]"
RE_NAMED = re.compile(
    r"^\s*-\s+\*\*(?:Figure|Table)\s+([A-Za-z0-9_.:-]+)\*\*\s*(\([^)]*\))?\s*"
    + DASH + r"?\s*(.*)$")
RE_BRACKET_BOLD = re.compile(
    r"^\s*-\s+\*\*\[(FIG|TAB):\s*(.+?)\]\*\*\s*" + DASH + r"?\s*(.*)$")
RE_BRACKET_PLAIN = re.compile(
    r"^\s*-\s+\[(?:Fig|Table):\s*(.+?)\]\s*(.*)$", re.IGNORECASE)
RE_BOLD_LABEL = re.compile(r"^\s*-\s+\*\*([^*]+?)\.\*\*\s*(.*)$")
# A label/caption separator dash inside [...] always has whitespace on both sides; a hyphen
# inside a filename or compound word (sweep-rates.pdf, SNR-chi) does not.
DASH_SEP = re.compile(r"\s+" + DASH + r"\s+")
LEADING_DASH_RE = re.compile(r"^\s*" + DASH + r"\s*")
RE_PATH = re.compile(r"`([^`]+)`")
# Only a parenthesised group containing a figure/table file extension counts as paths.
RE_PAREN_GROUP = re.compile(r"\(([^)]*)\)")
FIGURE_EXT_RE = re.compile(r"\.(?:png|pdf|jpg|jpeg|svg)\b", re.IGNORECASE)
RE_BRACE = re.compile(r"\{([^{}]+)\}")


@dataclass
class Figure:
    fid: str
    caption: str
    paths: list = field(default_factory=list)
    raw: str = ""
    parsed: bool = True


def _slug(label: str) -> str:
    s = re.sub(r"\.(png|pdf|jpg|svg)$", "", label.strip(), flags=re.IGNORECASE)
    s = re.sub(r"[^A-Za-z0-9]+", "-", s).strip("-").lower()
    return s or "figure"


def _extract_paths(text: str) -> list:
    paths = RE_PATH.findall(text)
    for group in RE_PAREN_GROUP.findall(text):
        if FIGURE_EXT_RE.search(group):
            paths.extend(part.strip() for part in group.split(",") if part.strip())
    return paths


def parse_figure_list(block: str) -> list:
    figs = []
    in_comment = False
    seen = {}

    def uniq(label):
        base = _slug(label)
        seen[base] = seen.get(base, 0) + 1
        return base if seen[base] == 1 else f"{base}-{seen[base]}"

    for raw in block.splitlines():
        stripped = raw.strip()
        if in_comment:
            if "-->" in raw:
                in_comment = False
            continue
        if stripped.startswith("<!--"):
            if "-->" not in raw:
                in_comment = True
            continue
        if not stripped:
            continue
        if not raw.lstrip().startswith("- "):
            if figs:  # continuation of the previous entry
                figs[-1].caption = (figs[-1].caption + " " + raw.strip()).strip()
                figs[-1].raw += "\n" + raw
            continue

        m = RE_NAMED.match(raw)
        if m:
            fid, parens, caption = m.group(1), m.group(2) or "", m.group(3)
            figs.append(Figure(uniq(fid), caption.strip(), RE_PATH.findall(parens), raw))
            continue
        m = RE_BRACKET_BOLD.match(raw)
        if m:
            figs.append(Figure(uniq(m.group(2)), m.group(3).strip(), RE_PATH.findall(raw), raw))
            continue
        m = RE_BRACKET_PLAIN.match(raw)
        if m:
            inner, tail = m.group(1), m.group(2)
            parts = DASH_SEP.split(inner, maxsplit=1)
            if len(parts) > 1:
                label, caption = parts[0], parts[1].strip()
            else:
                label = parts[0]
                caption = LEADING_DASH_RE.sub("", tail, count=1).strip()
            figs.append(Figure(uniq(label), caption, _extract_paths(tail), raw))
            continue
        m = RE_BOLD_LABEL.match(raw)
        if m:
            label, caption = m.group(1), m.group(2)
            figs.append(Figure(uniq(label), caption.strip(), RE_PATH.findall(caption), raw))
            continue
        figs.append(Figure(uniq(raw[:40]), raw.strip(), [], raw, parsed=False))
    return figs


def expand_braces(path: str) -> list:
    """Expand one shell-style {a,b,c} alternation, in written order."""
    m = RE_BRACE.search(path)
    if not m:
        return [path]
    return [path[:m.start()] + alt.strip() + path[m.end():] for alt in m.group(1).split(",")]


def _images_in_dir(d: Path) -> list:
    return sorted(d.glob("*.png"))


def resolve_kind(p: str, roots) -> tuple:
    """A file hit wins at once. A directory hit (with at least one PNG) is accumulated across
    every brace alternative, because alternatives can name different, equally wanted
    directories. Within one alternative the first root that resolves wins."""
    cleaned = p.strip().strip("`").lstrip("/")
    if "*" in cleaned:
        return None, None  # glob shorthand, not a real path
    dir_hits = []
    for candidate in expand_braces(cleaned):
        if "{" in candidate:
            continue  # nested or unbalanced braces
        for root_name, root in roots:
            found = resolve_in_root(root, candidate)
            if found is None:
                continue
            if found.is_file():
                return "file", (root_name, PurePosixPath(candidate).as_posix())
            images = _images_in_dir(found) if found.is_dir() else []
            if images:
                base = PurePosixPath(candidate.rstrip("/"))
                dir_hits.extend((root_name, (base / im.name).as_posix()) for im in images)
                break
    if dir_hits:
        return "dir", dir_hits
    return None, None


def caption_html(text: str) -> str:
    protected, store = protect(text)
    return restore(html.escape(protected), store)


def slot(fig: Figure, number: int, roots, after_pid=None) -> dict:
    kind, result = None, None
    for p in fig.paths:
        kind, result = resolve_kind(p, roots)
        if kind:
            break
    out = {
        "fid": fig.fid,
        "number": number,
        "caption_html": caption_html(fig.caption),
        "parsed": fig.parsed,
        "wanted": ", ".join(fig.paths) or "no path given in the document",
        "after_pid": after_pid,
    }
    if kind == "file":
        out.update(kind="file", src=file_url(*result))
    elif kind == "dir":
        out.update(kind="gallery", images=[{"name": PurePosixPath(rel).name,
                                            "src": file_url(name, rel)}
                                           for name, rel in result])
    else:
        out["kind"] = "placeholder"
    return out
```

- [ ] **Step 5: Run the tests**

Run: `python -m pytest`
Expected: all pass, 0 failed.

- [ ] **Step 6: Commit**

```bash
cd C:/Users/17146/Code/lectern
git add src/lectern/modules/reviewer/__init__.py src/lectern/modules/reviewer/protect.py src/lectern/modules/reviewer/figures.py tests/test_reviewer_figures.py
git commit -m "Port figure-list parsing and figure-slot resolution over configured roots

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 11: Reviewer — the `markdown-documents` reader

Ports `REF/tools/review_lib/draft_model.py` as a registered reader. Paper-specific constants
become options (`id_pattern`, `figure_list_heading`, `drop_headings`). Two deliberate changes
to the block splitter, so that server-side `Block.text` equals what the browser's
`blockText()` sees and a CLI-made anchor resolves the same way in the browser: whitespace
between top-level blocks belongs to no block (the reference prepended it to the next block),
and the contents of `span.math` are left out of `text` (the browser renders them as
aria-hidden KaTeX, which `blockText()` skips).

**Files:**
- Create: `src/lectern/modules/reviewer/documents.py`
- Modify: `src/lectern/plugins.py` (`_builtin_classes`)
- Test: `tests/test_reviewer_documents.py`

**Interfaces:**
- Consumes: `plugins.reader`, `plugins.read_options`, `plugins.REQUIRED`, `figures.parse_figure_list`, `protect.protect/restore`, `errors.ConfigError`; `ctx.root`.
- Produces:
  - `documents.Block(pid: str, html: str, text: str, tag: str, figure_refs: list[str] = [])`
  - `documents.DocEntry(id: str, source: Path, title: str)`
  - `documents.Document(id: str, title: str, source: Path, blocks: list[Block], figures: list[Figure])`
  - `documents.split_sections(body: str, figure_heading: str, drop_headings: list[str]) -> tuple[str, str]` → `(kept_markdown, figure_list_block)`
  - `documents.MarkdownDocuments(ctx, options: dict, where: str)` registered as `"markdown-documents"`, shape `"document"`, options `documents` (required glob), `exclude` (list of globs, default `[]`), `id_pattern` (regex with group `id` searched in the file name, default `^(?P<id>.+?)\.md$`), `figure_list_heading` (default `"Figures"`), `drop_headings` (default `[]`); methods `entries() -> list[DocEntry]` (sorted by path; no Markdown rendering), `load(entry: DocEntry) -> Document`, `check() -> list[str]`
  - `documents.DOC_ID_RE` = `^[A-Za-z0-9_-]+$`; pids are `f"{doc_id}-p{n}"`
  - `Registry.with_builtins()` now contains reader `markdown-documents`.

- [ ] **Step 1: Write the failing tests**

`tests/test_reviewer_documents.py`:

```python
from types import SimpleNamespace

import markdown
import pytest

from lectern.errors import ConfigError
from lectern.modules.reviewer.documents import MarkdownDocuments, _Tagger, split_sections
from lectern.plugins import Registry

DOC = """---
status: draft
section: 03
---
<!-- Key claims this document rests on: scaffolding, never rendered. -->
# Results

First paragraph with $a_b$ inline math, a citation \\cite{smith_2020} and a gap \\cite{TODO-flux}.

Second paragraph referencing (Figure: camera-map) here.

$$
E = mc^2
$$

---

| a | b |
|---|---|
| 1 | 2 |

- item one
- item two

## Figures

- **Figure camera-map** (`maps/sites.png`) — Map of the camera sites.

## Notes to self

Private scaffolding that must not render.

## Onset dates

Final paragraph after the dropped sections.
"""

OPTIONS = {"documents": "docs/*.md", "exclude": ["docs/*-internal.md"],
           "id_pattern": "^(?P<id>\\d{2})-", "drop_headings": ["Notes to self"]}


def reader(root, options=None):
    return MarkdownDocuments(SimpleNamespace(root=root),
                             dict(OPTIONS if options is None else options),
                             "modules.reviewer")


@pytest.fixture
def docs(tmp_path):
    d = tmp_path / "docs"
    d.mkdir()
    (d / "03-results.md").write_text(DOC, encoding="utf-8")
    (d / "03-results-internal.md").write_text("# Internal\n\nx\n", encoding="utf-8")
    (d / "01-overview.md").write_text("Just text, no heading.\n", encoding="utf-8")
    return tmp_path


def test_registered_as_builtin():
    assert Registry.with_builtins().reader("markdown-documents", "document") is MarkdownDocuments


def test_entries(docs):
    entries = reader(docs).entries()
    assert [(e.id, e.title) for e in entries] == [("01", "01 Overview"), ("03", "Results")]
    assert entries[1].source == docs / "docs" / "03-results.md"
    assert reader(docs).check() == []


def test_load_strips_scaffolding_and_keeps_content(docs):
    r = reader(docs)
    doc = r.load(r.entries()[1])
    assert doc.title == "Results"
    joined = " ".join(b.text for b in doc.blocks)
    for leaked in ("status: draft", "Key claims", "Private scaffolding", "Notes to self",
                   "Map of the camera sites"):
        assert leaked not in joined
    assert "Final paragraph after the dropped sections." in joined
    assert "Onset dates" in joined
    assert [f.fid for f in doc.figures] == ["camera-map"]


def test_pids_are_unique_ordered_and_prefixed(docs):
    r = reader(docs)
    blocks = r.load(r.entries()[1]).blocks
    assert [b.pid for b in blocks] == [f"03-p{i}" for i in range(1, len(blocks) + 1)]
    assert all(f'data-pid="{b.pid}"' in b.html for b in blocks)
    assert not blocks[1].text.startswith(("\n", " "))


def test_math_cites_and_text_match_the_browser(docs):
    r = reader(docs)
    blocks = r.load(r.entries()[1]).blocks
    first = blocks[0]
    assert '<span class="math" data-display="0">a_b</span>' in first.html
    assert "a_b" not in first.text            # rendered math contributes no text
    assert first.text == ("First paragraph with  inline math, a citation [smith_2020] and "
                          "a gap [TODO-flux].")
    assert 'class="cite todo"' in first.html
    assert all("\\cite{" not in b.text for b in blocks)
    assert any('data-display="1"' in b.html for b in blocks)
    assert blocks[1].figure_refs == ["camera-map"]


def test_body_hr_is_its_own_block(docs):
    r = reader(docs)
    blocks = r.load(r.entries()[1]).blocks
    hrs = [b for b in blocks if b.tag == "hr"]
    assert len(hrs) == 1
    assert all("<hr" not in b.html for b in blocks if b.tag != "hr")


def test_void_tag_isolated_between_paragraphs():
    rendered = markdown.Markdown(extensions=["tables", "sane_lists"]).convert(
        "First paragraph.\n\n---\n\nSecond paragraph.\n")
    tagger = _Tagger("fx")
    tagger.feed(rendered)
    tagger.close()
    blocks = [b for b in tagger.blocks if b.html.strip()]
    assert [(b.tag, b.text) for b in blocks] == [("p", "First paragraph."), ("hr", ""),
                                                 ("p", "Second paragraph.")]
    assert 'data-pid="fx-p2"' in blocks[1].html


def test_crlf_document_reads_like_lf(docs):
    (docs / "docs" / "04-crlf.md").write_bytes(DOC.replace("\n", "\r\n").encode("utf-8"))
    r = reader(docs)
    by_id = {e.id: e for e in r.entries()}
    lf = [b.text for b in r.load(by_id["03"]).blocks]
    crlf = [b.text for b in r.load(by_id["04"]).blocks]
    assert lf == crlf


def test_check_reports_unmatched_and_duplicate_files(docs):
    (docs / "docs" / "notes.md").write_text("# Notes\n", encoding="utf-8")
    (docs / "docs" / "03-zzz.md").write_text("# Dup\n", encoding="utf-8")
    r = reader(docs)
    assert [e.id for e in r.entries()] == ["01", "03"]
    problems = r.check()
    assert any("notes.md" in p and "id_pattern" in p for p in problems)
    assert any("03-zzz.md" in p and "already used" in p for p in problems)


def test_split_sections():
    body = "intro\n## Figures and more\n- a\n## Drop me\nsecret\n## Keep\ntext\n"
    kept, figures = split_sections(body, "Figures", ["drop me"])
    assert kept == "intro\n## Keep\ntext\n"
    assert figures == "- a\n"


@pytest.mark.parametrize("options, fragment", [
    ({}, "documents: required"),
    ({"documents": "*.md", "id_pattern": "^(\\d+)"}, "named group"),
    ({"documents": "*.md", "id_pattern": "("}, "id_pattern"),
    ({"documents": "*.md", "colour": "red"}, "unknown option"),
    ({"documents": "*.md", "exclude": [3]}, "exclude"),
])
def test_invalid_options(tmp_path, options, fragment):
    with pytest.raises(ConfigError, match=fragment):
        reader(tmp_path, options)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_reviewer_documents.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'lectern.modules.reviewer.documents'`.

- [ ] **Step 3: Implement `src/lectern/modules/reviewer/documents.py`**

```python
"""The built-in `markdown-documents` reader: markdown files -> text blocks with stable ids.

Per document: YAML front matter and HTML comments are stripped; the first '# ' heading is the
title; the '## ' section named by `figure_list_heading` is parsed as figure slots and removed;
sections named in `drop_headings` are removed; math and \\cite{} are protected from Markdown;
the rendered HTML is split into top-level blocks, each stamped with pid `<id>-p<n>` in
document order.

Block.text is exactly the text the browser's blockText() derives from the rendered block:
whitespace between blocks belongs to no block, and math contributes nothing (KaTeX renders it
aria-hidden, which blockText() skips).
"""
from __future__ import annotations

import html as html_mod
import re
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path

import markdown

from ...errors import ConfigError
from ...plugins import REQUIRED, read_options, reader
from .figures import parse_figure_list
from .protect import protect, restore

RE_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
RE_FIGREF = re.compile(r"\(Figure:\s*([A-Za-z0-9_.-]+)\s*\)")
RE_H1 = re.compile(r"^#\s+(.*)$", re.MULTILINE)
RE_FRONTMATTER = re.compile(r"\A---\n.*?\n---\n", re.DOTALL)
DOC_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")
VOID = {"br", "hr", "img", "input", "meta", "link"}


@dataclass
class Block:
    pid: str
    html: str
    text: str
    tag: str
    figure_refs: list = field(default_factory=list)


@dataclass
class DocEntry:
    id: str
    source: Path
    title: str


@dataclass
class Document:
    id: str
    title: str
    source: Path
    blocks: list
    figures: list


class _Tagger(HTMLParser):
    """Split rendered HTML into top-level elements and stamp each with a pid."""

    def __init__(self, prefix: str):
        super().__init__(convert_charrefs=False)
        self.prefix = prefix
        self.blocks = []
        self._depth = 0
        self._buf = []
        self._tag = None
        self._text = []
        self._math_at = None  # depth at which the open span.math started

    def _emit(self):
        if self._tag is None:
            return
        pid = "%s-p%d" % (self.prefix, len(self.blocks) + 1)
        inner = "".join(self._buf)
        inner = inner.replace("<%s" % self._tag, '<%s data-pid="%s"' % (self._tag, pid), 1)
        text = "".join(self._text)
        self.blocks.append(Block(pid=pid, html=inner, text=text, tag=self._tag,
                                 figure_refs=RE_FIGREF.findall(text)))
        self._buf, self._text, self._tag = [], [], None

    def _add_text(self, text: str):
        if self._math_at is None:
            self._text.append(text)

    def handle_starttag(self, tag, attrs):
        if self._depth == 0:
            self._emit()
            self._tag = tag
        self._buf.append(self.get_starttag_text())
        classes = (dict(attrs).get("class") or "").split()
        if self._math_at is None and tag == "span" and "math" in classes:
            self._math_at = self._depth
        if tag not in VOID:
            self._depth += 1

    def handle_startendtag(self, tag, attrs):
        # A self-closed tag at the top level (<hr />, <img />) is a whole block by itself:
        # emit what came before, stamp this tag, emit again. Without the two emits its markup
        # would be glued onto the start of the next block.
        if self._depth == 0:
            self._emit()
            self._tag = tag
        self._buf.append(self.get_starttag_text())
        if self._depth == 0:
            self._emit()

    def handle_endtag(self, tag):
        if tag not in VOID:
            self._depth -= 1
        self._buf.append("</%s>" % tag)
        if self._math_at is not None and self._depth == self._math_at:
            self._math_at = None
        if self._depth == 0:
            self._emit()

    def handle_data(self, data):
        if self._depth == 0 and self._tag is None and not data.strip():
            return  # whitespace between top-level blocks belongs to no block
        self._buf.append(data)
        self._add_text(data)

    def handle_entityref(self, name):
        self._buf.append("&%s;" % name)
        self._add_text(html_mod.unescape("&%s;" % name))

    def handle_charref(self, name):
        self._buf.append("&#%s;" % name)
        self._add_text(html_mod.unescape("&#%s;" % name))

    def close(self):
        super().close()
        self._emit()


def _prepare(raw: str) -> str:
    raw = raw.replace("\r\n", "\n")
    raw = RE_FRONTMATTER.sub("", raw, count=1)
    return RE_COMMENT.sub("", raw)


def _title(raw: str, fallback: str) -> tuple:
    h1 = RE_H1.search(raw)
    if not h1:
        return fallback, raw
    return h1.group(1).strip(), raw[:h1.start()] + raw[h1.end():]


def split_sections(body: str, figure_heading: str, drop_headings) -> tuple:
    """(kept markdown, figure-list block). '## ' sections whose lowercased name starts with
    `figure_heading` become the figure list; those starting with a drop heading vanish."""
    figure_key = figure_heading.strip().lower()
    drops = [d.strip().lower() for d in drop_headings if d.strip()]
    kept, figure_lines, current = [], [], None
    for line in body.splitlines(keepends=True):
        if line.startswith("## "):
            name = line[3:].strip().lower()
            if figure_key and name.startswith(figure_key):
                current = "figures"
                continue
            if any(name.startswith(d) for d in drops):
                current = "drop"
                continue
            current = None
        if current == "figures":
            figure_lines.append(line)
        elif current is None:
            kept.append(line)
    return "".join(kept), "".join(figure_lines)


@reader("markdown-documents", shape="document")
class MarkdownDocuments:
    OPTIONS = {
        "documents": (str, REQUIRED),
        "exclude": (list, []),
        "id_pattern": (str, r"^(?P<id>.+?)\.md$"),
        "figure_list_heading": (str, "Figures"),
        "drop_headings": (list, []),
    }

    def __init__(self, ctx, options: dict, where: str):
        opts = read_options(options, self.OPTIONS, where)
        self.ctx = ctx
        self.where = where
        for key in ("exclude", "drop_headings"):
            if not all(isinstance(v, str) for v in opts[key]):
                raise ConfigError(f"{where}.{key}: must be a list of strings")
        self.documents = opts["documents"]
        self.exclude = opts["exclude"]
        self.figure_heading = opts["figure_list_heading"]
        self.drop_headings = opts["drop_headings"]
        try:
            self.id_re = re.compile(opts["id_pattern"])
        except re.error as exc:
            raise ConfigError(f"{where}.id_pattern: {exc}") from None
        if "id" not in self.id_re.groupindex:
            raise ConfigError(f"{where}.id_pattern: must have a named group (?P<id>...)")

    def _scan(self) -> tuple:
        root = Path(self.ctx.root)
        excluded = set()
        for pattern in self.exclude:
            excluded.update(p.resolve() for p in root.glob(pattern))
        entries, problems, seen = [], [], {}
        for path in sorted(root.glob(self.documents)):
            if not path.is_file() or path.resolve() in excluded:
                continue
            rel = path.relative_to(root).as_posix()
            m = self.id_re.search(path.name)
            if not m:
                problems.append(f"{rel}: file name does not match id_pattern; skipped")
                continue
            doc_id = m.group("id")
            if not DOC_ID_RE.match(doc_id):
                problems.append(f"{rel}: id {doc_id!r} must match {DOC_ID_RE.pattern}; skipped")
                continue
            if doc_id in seen:
                problems.append(f"{rel}: id {doc_id!r} is already used by {seen[doc_id]}; "
                                "skipped")
                continue
            seen[doc_id] = rel
            fallback = path.stem.replace("-", " ").replace("_", " ").title()
            title, _body = _title(_prepare(path.read_text(encoding="utf-8")), fallback)
            entries.append(DocEntry(doc_id, path, title))
        return entries, problems

    def entries(self) -> list:
        return self._scan()[0]

    def check(self) -> list:
        return self._scan()[1]

    def load(self, entry: DocEntry) -> Document:
        raw = _prepare(entry.source.read_text(encoding="utf-8"))
        title, raw = _title(raw, entry.title)
        body, figure_block = split_sections(raw, self.figure_heading, self.drop_headings)
        protected, store = protect(body)
        rendered = markdown.Markdown(extensions=["tables", "sane_lists"]).convert(protected)
        tagger = _Tagger(entry.id)
        tagger.feed(restore(rendered, store))
        tagger.close()
        blocks = [b for b in tagger.blocks if b.html.strip()]
        return Document(entry.id, title, entry.source, blocks, parse_figure_list(figure_block))
```

Note the fallback title of `01-overview.md` (no `# ` heading) is `"01 Overview"` (the file stem, title-cased), which the test asserts.

- [ ] **Step 4: Register the reader as a built-in**

In `src/lectern/plugins.py`, replace

```python
def _builtin_classes() -> list:
    """Built-in readers and modules. Imported here, not at module level, to avoid cycles."""
    return []
```

with

```python
def _builtin_classes() -> list:
    """Built-in readers and modules. Imported here, not at module level, to avoid cycles."""
    from .modules.reviewer.documents import MarkdownDocuments
    return [MarkdownDocuments]
```

- [ ] **Step 5: Run the tests**

Run: `python -m pytest`
Expected: all pass, 0 failed.

- [ ] **Step 6: Commit**

```bash
cd C:/Users/17146/Code/lectern
git add src/lectern/modules/reviewer/documents.py src/lectern/plugins.py tests/test_reviewer_documents.py
git commit -m "Port the markdown-documents reader with browser-consistent block text

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 12: Reviewer module and the example project

**Files:**
- Create: `src/lectern/modules/reviewer/module.py`
- Modify: `src/lectern/plugins.py` (`_builtin_classes`), `tests/conftest.py` (add `example_project`)
- Create the example project under `tests/fixtures/example-project/`: `lectern.toml`, `status.md`, `questions.md`, `.lectern/plugins/status.py`, `docs/01-overview.md`, `docs/02-methods.md`, `docs/03-results.md`, `docs/03-results-internal.md`, `reviews/01-overview-review.md`, `reviews/03-results-review.md`, `reviews/03-results-review-archive.md`, `reviews/04-discussion-review.md`, `figures/maps/sites.png`, `figures/sweep/a-cover.png`, `figures/sweep/b-cover.png`
- Create: `src/lectern/modules/reviewer/static/.gitkeep` (empty; `view.js` arrives in Task 16)
- Test: `tests/test_reviewer_module.py`

**Interfaces:**
- Consumes: `Module`, `plugins.module`, `Registry.reader`, `MarkdownDocuments.entries/load/check`, `figures.slot`, `address.valid_item_id`, `ThreadService.open_count`.
- Produces:
  - `module.ReviewerModule` (registered built-in module `reviewer`; `static_dir = <package>/modules/reviewer/static`), options per Global Constraints decision 4
  - `ReviewerModule.items()` → `[{"address", "module": "reviewer", "id", "title", "status", "date", "stub": bool, "badges": [{"kind": "open-threads", "count": N}] (only when N > 0)}]`, in meta order then any document not in the meta
  - `ReviewerModule.item(id)` → `{"address", "module", "id", "title", "stub", "source": rel path | None, "meta": {"status", "touched", "owner", "links": [{"label", "href"}]}, "blocks": [{"pid", "tag", "html", "text"}], "figures": [slot dict]}`
  - `ReviewerModule.item_ids()`, `item_source(id) -> Path | None`, `check() -> list[str]`
  - A `document-meta` reader has `__init__(ctx, options, where)`, `entries() -> list[dict]` (each `{"id", "title"?, "status"?, "touched"?, "owner"?, "links"?: [{"label","href"}]}`) and `check() -> list[str]`
  - `tests/conftest.py` fixture `example_project(tmp_path) -> Path` (a throwaway copy; tests never write to `tests/fixtures/`)
  - Example project facts later tasks rely on: items `01`–`05` (`04` and `05` are stubs); `02` has no thread file yet; `03` is the long document; `03-p2` contains the phrase `a few days earlier than the long-term mean`; `03-p5` is a table; figures of `02` are `camera-map` (file), `ice-sweep` (gallery of 2), `station-photo` (placeholder).

- [ ] **Step 1: Create the example project files**

`tests/fixtures/example-project/lectern.toml`:

```toml
[project]
title = "Lake ice onset study"
plugins = ".lectern/plugins"

[people.AB]
name = "A. Researcher"
role = "reviewer"

[people.AI]
name = "Assistant"
role = "agent"

[roots]
project = "."
figures = "figures"

[modules.reviewer]
enabled = true
reader = "markdown-documents"
documents = "docs/*.md"
exclude = ["docs/*-internal.md"]
id_pattern = "^(?P<id>\\d{2})-"
figure_list_heading = "Figures"
drop_headings = ["Notes to self"]

[modules.reviewer.meta]
reader = "status-table"
source = "status.md"

[modules.reviewer.threads]
live = "reviews/{item}-*-review.md"
archive = "reviews/{item}-*-review-archive.md"
create = "reviews/{stem}-review.md"
```

`tests/fixtures/example-project/status.md`:

```markdown
# Status

| id | title | status | touched | owner |
|----|-------|--------|---------|-------|
| 01 | Overview | drafting | 2026-09-01 | AB, see Q-1 |
| 02 | Methods | review | 2026-09-10 | AI |
| 03 | Results | drafting | 2026-09-20 | AI, see Q-2 and Q-3 |
| 04 | Discussion | planned | — | AI |
| 05 | Appendix | planned | — | AI |
```

`tests/fixtures/example-project/questions.md`:

```markdown
# Open questions

## Q-1

Should the overview name the funding source?

## Q-2

Is the observer record long enough to compare against?

## Q-3

Do we report short freezes as a separate result?
```

`tests/fixtures/example-project/.lectern/plugins/status.py`:

```python
"""Example document-meta reader: one markdown table row per item in status.md."""
import re

from lectern.plugins import read_options, reader

ROW = re.compile(r"^\|\s*([A-Za-z0-9_-]+)\s*\|")
QREF = re.compile(r"\bQ-(\d+)\b")


@reader("status-table", shape="document-meta")
class StatusTable:
    OPTIONS = {"source": (str, "status.md")}

    def __init__(self, ctx, options, where):
        self.where = where
        self.source = ctx.root / read_options(options, self.OPTIONS, where)["source"]

    def entries(self):
        if not self.source.is_file():
            return []
        out = []
        for line in self.source.read_text(encoding="utf-8").splitlines():
            m = ROW.match(line)
            if not m or set(m.group(1)) == {"-"} or m.group(1) == "id":
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) < 5:
                continue
            item_id, title, status, touched, owner = cells[:5]
            numbers = sorted(set(QREF.findall(owner)), key=int)
            out.append({
                "id": item_id,
                "title": title,
                "status": status,
                "touched": "" if touched == "—" else touched,
                "owner": owner,
                "links": [{"label": f"Q-{n}", "href": f"/files/project/questions.md#q-{n}"}
                          for n in numbers],
            })
        return out

    def check(self):
        if self.source.is_file():
            return []
        return [f"{self.where}.source: {self.source} does not exist"]
```

`tests/fixtures/example-project/docs/01-overview.md`:

```markdown
---
status: draft
owner: AB
---
<!-- Scaffolding: the key claims this document rests on. Never rendered. -->
# Overview

This study follows the date on which small lakes freeze over each winter, using a network of fixed cameras on the shore. Each camera takes one photograph an hour, and the onset of ice cover is read from the sequence of photographs rather than from a single visit.

The network has run for six winters. Over that time the cameras were replaced twice, which changes the image quality but not the timing of the photographs. We treat the camera change as a nuisance to be checked, not as a signal.

Freeze-up matters because it sets the length of the ice season, and the season length controls how much light reaches the water below. The quantity we report is the onset date: the first day on which ice covers the whole visible surface and stays for at least three days, written $d \ge 3$ in the methods.

Earlier work used observers on foot, who visited each lake once a week. That method cannot resolve onset to better than a few days, and it misses short freezes that melt again before the next visit \cite{observer_2011}. The camera record removes both limits.

The rest of this document describes the network and the image classification, reports the onset dates, and discusses what the record can and cannot say about trends \cite{TODO-trend-methods}.

## Notes to self

Ask about the replacement dates for the cameras on the north shore.
```

`tests/fixtures/example-project/docs/02-methods.md`:

```markdown
# Methods

Each station is a weatherproof camera on a short mast, aimed across the lake so that the far shore sits near the top of the frame. The mast height and the aim were fixed at installation and were not changed when a camera was replaced (Figure: camera-map).

Photographs are taken on the hour from the first of October to the end of January. The camera stores each image locally and sends a reduced copy over a cellular link once a day, which is the copy we classify.

A classifier labels every image as open water, partial ice, full ice, or unusable. Unusable images are those with fog, snow on the lens, or darkness, and they are dropped rather than guessed. About one image in five is unusable in an average week.

The onset date is the first day on which every usable image is labelled full ice, provided the same holds for the following two days. A single day of full ice followed by open water is recorded as a short freeze, not as onset.

The classifier was trained on images from two lakes and tested on the other four. Agreement with a human reader on the test lakes was high for open water and for full ice, and lower for partial ice, which is the hardest class to see.

The score for each image is the fraction of the visible surface that the classifier marks as ice:

$$
s = \frac{A_{\mathrm{ice}}}{A_{\mathrm{visible}}}
$$

| class | score range |
|-------|-------------|
| open water | below 0.1 |
| partial ice | 0.1 to 0.9 |
| full ice | above 0.9 |

The thresholds in the table were chosen before looking at the onset dates. Moving either threshold by a small amount shifts individual onset dates by at most one day, which is below the resolution we claim.

Two stations lost power for part of one winter. For those gaps we report no onset date at all rather than filling them from nearby lakes, because nearby lakes can freeze on quite different days.

## Figures

- **Figure camera-map** (`maps/sites.png`) — Map of the camera sites, with the reference lake marked at $x_0$.
- [Fig: ice-sweep — Candidate ice-cover plots for three thresholds] `sweep/`
- **[FIG: Station photo]** — Photo of a shore station in winter.
```

`tests/fixtures/example-project/docs/03-results.md`:

```markdown
# Results

Across six winters and six lakes the record contains thirty-one onset dates. Five lake-winters have no date, three because of power gaps and two because the ice never covered the whole surface.

The median onset date falls in the second week of December, a few days earlier than the long-term mean from the observer record. The difference is small compared with the spread between lakes in any one winter.

The spread between lakes is the largest effect in the record. In a typical winter the first lake freezes about two weeks before the last one, and the order of the lakes is similar from one winter to the next.

Depth explains most of that order. The two shallowest lakes freeze first in every winter where both have a date, and the deepest lake freezes last in four winters out of six.

| lake | median onset (days since 1 October) |
|------|------|
| Alder | 64 |
| Birch | 69 |
| Cedar | 72 |

Wind matters less than we expected. Lakes that face the prevailing wind do not freeze later on average, although they show more short freezes that break up before onset.

Short freezes are common. Twenty-two short freezes appear in the record, and in four lake-winters there were two of them before the onset date. An observer visiting once a week would have missed most of these.

The dependence of onset on air temperature is weak when temperature is taken as a monthly mean. It becomes clearer with the number of degree-days below freezing since the first of November, written $D$ below.

With that measure, onset occurs after a similar accumulated cold at every lake, and the value is roughly proportional to lake depth. We do not fit a model here; the pattern is shown as a scatter plot only.

## Onset dates

The camera replacements do not produce a visible step in the onset dates. The winters before and after each replacement fall inside the range of the other winters for the same lake.

The classifier is the main source of uncertainty in individual dates. When a human reader relabels the three days around each onset, the date moves by one day in six cases and by two days in one case.

Unusable images add a smaller uncertainty. Where a run of unusable images covers the likely onset, we report the first full-ice day after the run, which can make the date late by up to the length of the run.

We checked whether onset dates cluster on particular weekdays, which would suggest a problem with the daily upload. They do not; the dates are spread evenly across the week.

Three findings stand out:

- onset order between lakes is stable from winter to winter;
- short freezes are frequent and were missed by the older method;
- depth, not wind exposure, sets most of the difference between lakes.

The record is still short. Six winters are enough to describe the pattern between lakes, but not enough to say whether onset is moving earlier or later over time.

Extending the record is cheap now that the network runs on its own. The main cost is replacing cameras when they fail, which has happened about once per station in six winters.

A longer record would also allow the onset dates to be compared with the date the ice breaks up in spring, which the cameras already photograph but which we have not yet classified.
```

`tests/fixtures/example-project/docs/03-results-internal.md`:

```markdown
# Internal notes for the results

Excluded from the reviewer by the `exclude` option.
```

`tests/fixtures/example-project/reviews/01-overview-review.md`:

```markdown
# Threads for the overview

The thread format, for reference:

~~~
## ¶N, optional location hint

**AB:** a comment
**AI:** a reply
**AB:** APPROVED
~~~

---

## ¶2 · "replaced twice"

**AB:** Say which years the cameras were replaced.

---

## ¶3, last sentence

**AB:** Is the season length defined anywhere?

**AI:** Yes, in the methods; I will add a pointer here.

---

## General comment

**AB:** The opening could be shorter.

**AI:** Agreed. I will cut the second sentence.

**AB:** [pending]
```

`tests/fixtures/example-project/reviews/03-results-review.md`:

```markdown
# Threads for the results

## ¶2 · "earlier than the long-term mean"

**AB:** By how many days?

---

## ¶5, table

**AB**: The table needs units.

**AI:** Added days since 1 October.

----------

## ¶7 · "weak"

**AB:** Is weak defined?

**AI:** Only qualitatively. I can add the fitted slope.

---

## General comment

**AI:** Should the discussion of outliers move to its own paragraph?

**AB:** [pending, will decide after the next draft]
```

`tests/fixtures/example-project/reviews/03-results-review-archive.md`:

```markdown
# Archived threads for the results

## ¶1 · "the record"

**AB:** Name the record.

**AI:** Done.

**AB:** APPROVED

## ¶3, first sentence

**AB:** Too long.

**AI:** RESOLVED 2026-09-12: split into two sentences.

## ¶9

**AB:** REJECT — the old wording was clearer.

## General comment

**AB:** Tone is fine.

**AI:** Thanks.
```

`tests/fixtures/example-project/reviews/04-discussion-review.md`:

```markdown
# Threads for the discussion

## General comment

**AB:** Start this section once the results settle.
```

- [ ] **Step 2: Generate the three PNG figures**

Run from the lectern repo root (writes valid PNGs with the stdlib only):

```bash
cd C:/Users/17146/Code/lectern
python - <<'EOF'
import struct, zlib
from pathlib import Path

def png(path, w, h, rgb):
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))
    data = (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
    p = Path("tests/fixtures/example-project/figures") / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)

png("maps/sites.png", 480, 270, (70, 120, 180))
png("sweep/a-cover.png", 320, 200, (190, 130, 60))
png("sweep/b-cover.png", 320, 200, (60, 150, 110))
EOF
ls tests/fixtures/example-project/figures/maps tests/fixtures/example-project/figures/sweep
```

Expected output lists `sites.png`, `a-cover.png`, `b-cover.png`.

- [ ] **Step 3: Add the `example_project` fixture to `tests/conftest.py`**

Add `import shutil` to the imports at the top, and append:

```python
FIXTURES = Path(__file__).resolve().parent / "fixtures"


@pytest.fixture
def example_project(tmp_path) -> Path:
    dest = tmp_path / "example-project"
    shutil.copytree(FIXTURES / "example-project", dest)
    return dest
```

- [ ] **Step 4: Write the failing tests**

`tests/test_reviewer_module.py`:

```python
import json

import pytest

from helpers import get_json, raw_request, running_server
from lectern.check import check_project
from lectern.cli import main
from lectern.context import load_context
from lectern.errors import BadRequest, ConfigError, NotFound


@pytest.fixture
def ctx(example_project):
    return load_context(example_project)


def test_items_follow_the_meta_order_with_stubs_and_badges(ctx):
    rv = ctx.module("reviewer")
    assert rv.item_ids() == ["01", "02", "03", "04", "05"]
    items = {i["id"]: i for i in rv.items()}
    assert items["02"]["title"] == "Methods" and items["02"]["status"] == "review"
    assert items["04"]["stub"] and items["05"]["stub"] and not items["03"]["stub"]
    assert items["01"]["badges"] == [{"kind": "open-threads", "count": 3}]
    assert items["03"]["badges"] == [{"kind": "open-threads", "count": 4}]
    assert items["02"]["badges"] == []
    assert items["01"]["date"] == "2026-09-01"


def test_item_body_meta_and_figures(ctx):
    rv = ctx.module("reviewer")
    two = rv.item("02")
    assert two["source"] == "docs/02-methods.md" and not two["stub"]
    assert two["blocks"][0]["pid"] == "02-p1"
    assert [f["kind"] for f in two["figures"]] == ["file", "gallery", "placeholder"]
    cam = two["figures"][0]
    assert cam["fid"] == "camera-map" and cam["src"] == "/files/figures/maps/sites.png"
    assert cam["after_pid"] == "02-p1"
    assert '<span class="math" data-display="0">x_0</span>' in cam["caption_html"]
    assert [im["name"] for im in two["figures"][1]["images"]] == ["a-cover.png",
                                                                 "b-cover.png"]
    three = rv.item("03")
    assert "a few days earlier than the long-term mean" in three["blocks"][1]["text"]
    assert three["blocks"][4]["tag"] == "table" and three["blocks"][4]["pid"] == "03-p5"
    assert [l["label"] for l in three["meta"]["links"]] == ["Q-2", "Q-3"]
    assert three["meta"]["links"][0]["href"] == "/files/project/questions.md#q-2"
    four = rv.item("04")
    assert four["stub"] and four["blocks"] == [] and four["figures"] == []
    assert four["meta"]["status"] == "planned" and four["meta"]["touched"] is None
    with pytest.raises(NotFound):
        rv.item("99")


def test_threads_live_archive_and_stubs(ctx):
    data = ctx.threads.list_threads(targets=["reviewer/03", "reviewer/04"])
    ids = [t["thread_id"] for t in data["threads"]]
    assert ids[:4] == ["reviewer/03#0", "reviewer/03#1", "reviewer/03#2", "reviewer/03#3"]
    assert ids[4:8] == ["reviewer/03#a0", "reviewer/03#a1", "reviewer/03#a2", "reviewer/03#a3"]
    assert ids[8] == "reviewer/04#0"
    by = {t["thread_id"]: t for t in data["threads"]}
    assert by["reviewer/03#0"]["waiting_on"] == ["AI"]
    assert by["reviewer/03#1"]["waiting_on"] == ["AB"]
    assert by["reviewer/03#1"]["entries"][0]["speaker"] == "AB"   # the **AB**: spelling
    assert by["reviewer/03#3"]["waiting_on"] == ["AB"]            # AB's own placeholder
    archived = [t for t in data["threads"] if t["archived"]]
    assert all(t["state"] == "resolved" for t in archived)
    one = ctx.threads.list_threads(targets=["reviewer/01"])["threads"]
    assert [t["header"] for t in one] == ['¶2 · "replaced twice"', "¶3, last sentence",
                                          "General comment"]


def test_create_uses_the_document_stem_and_refuses_sourceless_stubs(ctx, example_project):
    out = ctx.threads.create("reviewer/02", text="First comment.", author="AB", sha="")
    assert out["file"] == "reviews/02-methods-review.md"
    assert (example_project / "reviews" / "02-methods-review.md").is_file()
    assert ctx.threads.target("reviewer/02")["file"] == "reviews/02-methods-review.md"
    with pytest.raises(BadRequest, match="no source file"):
        ctx.threads.create("reviewer/05", text="x", author="AB", sha="")


def test_check_is_clean_and_reports_a_missing_link_target(ctx, example_project):
    assert check_project(ctx) == []
    (example_project / "questions.md").unlink()
    problems = check_project(ctx)
    assert any("Q-1" in p for p in problems) and any("Q-2" in p for p in problems)


def test_bad_reviewer_options(example_project):
    cfg = example_project / "lectern.toml"
    text = cfg.read_text(encoding="utf-8")
    cfg.write_text(text.replace('drop_headings = ["Notes to self"]',
                                'drop_headings = ["Notes to self"]\nfigure_roots = ["nope"]'),
                   encoding="utf-8")
    with pytest.raises(ConfigError, match="figure_roots"):
        load_context(example_project)
    cfg.write_text(text.replace('reader = "status-table"', 'reader = "markdown-documents"'),
                   encoding="utf-8")
    with pytest.raises(ConfigError, match="shape"):
        load_context(example_project)


def test_cli_comment_with_pid_and_quote(capsys, example_project):
    code = main(["--root", str(example_project), "comment", "reviewer/03", "--as", "AI",
                 "--pid", "03-p2", "--quote", "earlier than the long-term mean",
                 "--text", "Worth a number?", "--json"])
    assert code == 0
    out = json.loads(capsys.readouterr().out)
    ctx = load_context(example_project)
    thread = [t for t in ctx.threads.list_threads(targets=["reviewer/03"])["threads"]
              if t["thread_id"] == out["thread_id"]][0]
    assert thread["header"] == "¶2 · “earlier than the long-term mean”"
    assert thread["anchor"]["pid"] == "03-p2"
    assert thread["anchor"]["prefix"].endswith("a few days ")


def test_reviewer_over_http(example_project):
    ctx = load_context(example_project)
    with running_server(ctx) as port:
        status, items = get_json(port, "/api/reviewer/items")
        assert status == 200 and [i["id"] for i in items] == ["01", "02", "03", "04", "05"]
        status, item = get_json(port, "/api/reviewer/items/02")
        assert status == 200 and item["figures"][0]["kind"] == "file"
        for src in [item["figures"][0]["src"]] + [im["src"] for im in item["figures"][1]["images"]]:
            status, headers, body = raw_request(port, "GET", src)
            assert status == 200 and headers["Content-Type"] == "image/png"
            assert body.startswith(b"\x89PNG")
        assert raw_request(port, "GET", "/files/figures/../lectern.toml")[0] == 404
```

- [ ] **Step 5: Run tests to verify they fail**

Run: `python -m pytest tests/test_reviewer_module.py`
Expected: FAIL — `ConfigError: modules.reviewer: no module named 'reviewer'`.

- [ ] **Step 6: Implement `src/lectern/modules/reviewer/module.py`**

```python
"""The reviewer module: the project's documents on one page, commentable text blocks."""
from __future__ import annotations

from pathlib import Path

from ...address import valid_item_id
from ...errors import ConfigError, NotFound
from ...plugins import module
from ..base import Module
from .figures import slot

MODULE_KEYS = ("reader", "meta", "threads", "figure_roots")


@module
class ReviewerModule(Module):
    name = "reviewer"
    title = "Reviewer"
    default_enabled = True
    static_dir = Path(__file__).resolve().parent / "static"

    def __init__(self, ctx, options: dict):
        super().__init__(ctx, options)
        where = "modules.reviewer"
        reader_name = options.get("reader", "markdown-documents")
        if not isinstance(reader_name, str):
            raise ConfigError(f"{where}.reader: must be a reader name")
        reader_options = {k: v for k, v in options.items() if k not in MODULE_KEYS}
        self.reader = ctx.registry.reader(reader_name, "document")(ctx, reader_options, where)
        self.meta_reader = None
        meta = options.get("meta")
        if meta is not None:
            if not isinstance(meta, dict) or not isinstance(meta.get("reader"), str):
                raise ConfigError(f"{where}.meta: must be a table with a 'reader' name")
            meta_options = {k: v for k, v in meta.items() if k != "reader"}
            self.meta_reader = ctx.registry.reader(meta["reader"], "document-meta")(
                ctx, meta_options, f"{where}.meta")
        names = options.get("figure_roots", list(ctx.roots))
        if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
            raise ConfigError(f"{where}.figure_roots: must be a list of root names")
        unknown = [n for n in names if n not in ctx.roots]
        if unknown:
            raise ConfigError(f"{where}.figure_roots: unknown root(s) {', '.join(unknown)}")
        self.figure_roots = [(n, ctx.roots[n]) for n in names]
        self.thread_store()  # validate [modules.reviewer.threads] at startup

    # -- catalogue: meta rows in order, then documents the meta does not name -------------
    def _catalog(self) -> list:
        documents = self.reader.entries()
        by_id = {d.id: d for d in documents}
        rows, seen = [], set()
        for meta in (self.meta_reader.entries() if self.meta_reader else []):
            item_id = str(meta.get("id", ""))
            if not valid_item_id(item_id) or item_id in seen:
                continue
            seen.add(item_id)
            rows.append((item_id, by_id.get(item_id), meta))
        for doc in documents:
            if doc.id not in seen:
                seen.add(doc.id)
                rows.append((doc.id, doc, None))
        return rows

    def _find(self, item_id: str) -> tuple:
        for row in self._catalog():
            if row[0] == item_id:
                return row
        raise NotFound(f"no item reviewer/{item_id}")

    def item_ids(self) -> list:
        return [row[0] for row in self._catalog()]

    def item_source(self, item_id: str):
        for row_id, doc, _meta in self._catalog():
            if row_id == item_id:
                return doc.source if doc else None
        return None

    @staticmethod
    def _meta_json(meta) -> dict:
        meta = meta or {}

        def text(key):
            value = meta.get(key)
            return None if value in (None, "") else str(value)

        links = [{"label": str(link["label"]), "href": str(link["href"])}
                 for link in (meta.get("links") or [])
                 if isinstance(link, dict) and link.get("label") and link.get("href")]
        return {"status": text("status"), "touched": text("touched"),
                "owner": text("owner"), "links": links}

    def _rel(self, path: Path) -> str:
        try:
            return path.resolve().relative_to(self.ctx.root.resolve()).as_posix()
        except ValueError:
            return path.resolve().as_posix()

    def items(self) -> list:
        out = []
        for item_id, doc, meta in self._catalog():
            m = self._meta_json(meta)
            count = self.ctx.threads.open_count(self, item_id)
            title = (meta or {}).get("title") or (doc.title if doc else item_id)
            out.append({
                "address": f"reviewer/{item_id}", "module": "reviewer", "id": item_id,
                "title": str(title), "status": m["status"], "date": m["touched"],
                "stub": doc is None,
                "badges": [{"kind": "open-threads", "count": count}] if count else [],
            })
        return out

    def item(self, item_id: str) -> dict:
        item_id, doc, meta = self._find(item_id)
        loaded = self.reader.load(doc) if doc else None
        blocks, figures = [], []
        if loaded is not None:
            blocks = [{"pid": b.pid, "tag": b.tag, "html": b.html, "text": b.text}
                      for b in loaded.blocks]
            first_ref = {}
            for b in loaded.blocks:
                for ref in b.figure_refs:
                    first_ref.setdefault(ref, b.pid)
            figures = [slot(fig, number, self.figure_roots, first_ref.get(fig.fid))
                       for number, fig in enumerate(loaded.figures, 1)]
        title = (meta or {}).get("title") or (loaded.title if loaded else item_id)
        return {
            "address": f"reviewer/{item_id}", "module": "reviewer", "id": item_id,
            "title": str(title), "stub": loaded is None,
            "source": self._rel(doc.source) if doc else None,
            "meta": self._meta_json(meta), "blocks": blocks, "figures": figures,
        }

    def check(self) -> list:
        problems = list(self.reader.check())
        if self.meta_reader is not None:
            problems.extend(self.meta_reader.check())
            for meta in self.meta_reader.entries():
                if not valid_item_id(str(meta.get("id", ""))):
                    problems.append(f"meta row with invalid id {meta.get('id')!r} skipped")
        return problems
```

- [ ] **Step 7: Register the module as a built-in**

In `src/lectern/plugins.py`, replace the body of `_builtin_classes` with:

```python
    from .modules.reviewer.documents import MarkdownDocuments
    from .modules.reviewer.module import ReviewerModule
    return [MarkdownDocuments, ReviewerModule]
```

Create the empty file `src/lectern/modules/reviewer/static/.gitkeep`.

- [ ] **Step 8: Run the tests**

Run: `python -m pytest`
Expected: all pass, 0 failed.

- [ ] **Step 9: Commit**

```bash
cd C:/Users/17146/Code/lectern
git add src/lectern/modules/reviewer/module.py src/lectern/modules/reviewer/static/.gitkeep src/lectern/plugins.py tests/conftest.py tests/test_reviewer_module.py tests/fixtures/example-project
git commit -m "Add the reviewer module and the generic example project

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 13: `lectern init`, the agent guide (LECTERN.md v0) and the API reference

**Files:**
- Create: `src/lectern/guide.py`, `src/lectern/templates/config.toml`, `src/lectern/templates/agent-guide.md`, `docs/api.md`
- Modify: `src/lectern/cli.py` (add `init`), `README.md` (link the reference)
- Test: `tests/test_init.py`

**Interfaces:**
- Consumes: `load_context`, `config.CONFIG_FILENAME/AGENT_GUIDE_FILENAME`, `Module.thread_store()`, `ReviewerModule.options`.
- Produces:
  - `guide.render_config(title: str) -> str` — the starter `lectern.toml`
  - `guide.render_agent_guide(ctx) -> str` — `LECTERN.md`, with the file map generated from the config
  - `lectern [--root DIR] init` — in DIR (default: the current directory) writes `lectern.toml` if absent, then `LECTERN.md` if absent (generated from whatever `lectern.toml` is there); never overwrites; files are written with `\n` newlines.

- [ ] **Step 1: Write the failing tests**

`tests/test_init.py`:

```python
from lectern.check import check_project
from lectern.cli import main
from lectern.context import load_context
from lectern.guide import render_agent_guide


def test_init_in_an_empty_directory(tmp_path, capsys):
    project = tmp_path / "fresh project"
    project.mkdir()
    assert main(["--root", str(project), "init"]) == 0
    out = capsys.readouterr().out
    assert "wrote lectern.toml" in out and "wrote LECTERN.md" in out
    config = (project / "lectern.toml").read_bytes()
    assert b"\r\n" not in config
    assert b'title = "fresh project"' in config
    ctx = load_context(project)
    assert list(ctx.modules) == ["reviewer"]
    assert check_project(ctx) == []
    guide = (project / "LECTERN.md").read_text(encoding="utf-8")
    assert "python -m lectern threads --waiting-on AI" in guide
    assert "reviews/reviewer/{item}.md" in guide


def test_init_never_overwrites(tmp_path, capsys):
    (tmp_path / "lectern.toml").write_text("keep me", encoding="utf-8")
    (tmp_path / "LECTERN.md").write_text("keep me too", encoding="utf-8")
    assert main(["--root", str(tmp_path), "init"]) == 0
    out = capsys.readouterr().out
    assert "left unchanged" in out
    assert (tmp_path / "lectern.toml").read_text(encoding="utf-8") == "keep me"
    assert (tmp_path / "LECTERN.md").read_text(encoding="utf-8") == "keep me too"


def test_guide_is_generated_from_an_existing_config(example_project, capsys):
    assert main(["--root", str(example_project), "init"]) == 0
    guide = (example_project / "LECTERN.md").read_text(encoding="utf-8")
    for expected in ("Lake ice onset study", "| `AB` | A. Researcher | reviewer |",
                     "| `AI` | Assistant | agent |", "`docs/*.md`",
                     "`reviews/{item}-*-review.md`", "`reviews/{item}-*-review-archive.md`",
                     "`reviews/{stem}-review.md`", "`.lectern/plugins/*.py`",
                     "`/files/figures/`", "**AB:**", "--waiting-on AI"):
        assert expected in guide, expected
    ctx = load_context(example_project)
    assert render_agent_guide(ctx) == guide
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_init.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'lectern.guide'` / `invalid choice: 'init'`.

- [ ] **Step 3: Create `src/lectern/templates/config.toml`**

```toml
# {{name}} configuration. Every path is relative to this file's directory.

[project]
title = {{title}}
# plugins = ".{{name}}/plugins"     # *.py files here may register readers or modules

# People: the keys are the speaker labels in thread files (**ME:**, **AI:**).
# Exactly one person has role "reviewer"; comments made in the browser are written as them.
[people.ME]
name = "Your Name"
role = "reviewer"

[people.AI]
name = "Assistant"
role = "agent"

# Named file roots, served at /files/<name>/ and searched for figures in this order.
[roots]
project = "."

[modules.reviewer]
enabled = true
reader = "markdown-documents"
documents = "docs/*.md"
exclude = []

[modules.reviewer.threads]
live = "reviews/reviewer/{item}.md"
```

- [ ] **Step 4: Create `src/lectern/templates/agent-guide.md`**

```markdown
# {{title}}: working with {{name}}

This project is reviewed in **{{name}}**, a local web workspace. The human reviewer reads the
documents in a browser and comments on them; agents answer in the same threads through the
commands below. Read this file at the start of every session.

## People

| Key | Name | Role |
|---|---|---|
{{people}}

## Where things live

| What | Where |
|---|---|
{{files}}

## Threads

Every comment is a thread in a markdown file (see "Where things live"):

    ## ¶12 · "quoted text"
    <!-- anchor: {"pid": "...", "quote": "...", "prefix": "...", "suffix": "..."} -->

    **{{reviewer}}:** the comment

    **{{agent}}:** the reply

- A thread is resolved when its last entry begins `APPROVED` or `REJECTED` (optionally
  followed by a reason), or with a `RESOLVED <date>` note.
- A `[pending …]` entry is a placeholder: whoever wrote it owes the next entry, and their
  reply replaces it.
- A thread waits on the reviewer after an agent entry, and on the agents after a reviewer
  entry. `{{name}} threads --waiting-on {{agent}}` lists what you owe.
- Write threads only through the commands below. They check the file's sha and refuse to
  overwrite a version you have not seen.
- {{name}} never edits documents. When a thread asks for a change, make it in the document
  yourself, then reply in the thread saying what changed.

## Commands

| Command | Does |
|---|---|
| `python -m {{name}} serve --open` | start the local server and open the browser |
| `python -m {{name}} check` | validate the config, readers, paths and links |
| `python -m {{name}} threads --waiting-on {{agent}}` | list the threads you owe |
| `python -m {{name}} threads --target reviewer/<id> --json` | one item's threads as JSON |
| `python -m {{name}} reply <thread_id> --as {{agent}} --text "…"` | reply to a thread |
| `python -m {{name}} comment reviewer/<id> --as {{agent}} --text "…" [--pid P --quote Q]` | start a thread |

The same operations exist as HTTP calls; see the {{name}} repository's `docs/api.md`.

## Actions

### Session start

Trigger: the start of any working session.

1. `python -m {{name}} check`; fix or report anything it lists.
2. `python -m {{name}} threads --waiting-on {{agent}}` to see what you owe.

### Reply to waiting threads

Trigger: `threads --waiting-on {{agent}}` lists anything.

1. Read the thread and the text it anchors to.
2. If it asks for a change, make the change in the document first.
3. Reply with `python -m {{name}} reply <thread_id> --as {{agent}} --text "…"`, saying what
   you changed or why you did not.

### Add a figure

Trigger: you make or update a plot.

1. Save it as SVG and as PNG, side by side, with the same name, so a person can edit the SVG
   without asking for a regeneration.
2. Reference it from the document's figure list by a path under one of the file roots.
```

- [ ] **Step 5: Create `src/lectern/guide.py`**

```python
"""Render the starter config and the project's agent guide from templates."""
from __future__ import annotations

import json
from importlib import resources
from pathlib import Path

from . import NAME
from .config import CONFIG_FILENAME


def _template(name: str) -> str:
    return (resources.files(__package__) / "templates" / name).read_text(encoding="utf-8")


def render_config(title: str) -> str:
    # A JSON string literal is a valid TOML basic string for any title.
    return (_template("config.toml").replace("{{name}}", NAME)
            .replace("{{title}}", json.dumps(title, ensure_ascii=False)))


def _rel(ctx, path: Path) -> str:
    try:
        rel = Path(path).resolve().relative_to(ctx.root.resolve()).as_posix()
    except ValueError:
        return Path(path).as_posix()
    return rel or "."


def render_agent_guide(ctx) -> str:
    cfg = ctx.config
    agents = [p for p in cfg.people.values() if p.role == "agent"]
    agent = agents[0].key if agents else "AGENT"
    people = "\n".join(f"| `{p.key}` | {p.name} | {p.role} |" for p in cfg.people.values())
    rows = [f"| Config | `{CONFIG_FILENAME}` |"]
    if cfg.plugins is not None:
        rows.append(f"| Plugin readers | `{_rel(ctx, cfg.plugins)}/*.py` |")
    for name, path in ctx.roots.items():
        rows.append(f"| File root `{name}`, served at `/files/{name}/` | `{_rel(ctx, path)}` |")
    for module in ctx.modules.values():
        documents = module.options.get("documents")
        if isinstance(documents, str):
            rows.append(f"| {module.title}: documents | `{documents}` |")
        store = module.thread_store()
        rows.append(f"| {module.title}: live threads | `{store.live}` |")
        if store.archive:
            rows.append(f"| {module.title}: archived threads (read-only) | `{store.archive}` |")
        if store.create and store.create != store.live:
            rows.append(f"| {module.title}: where new thread files are created "
                        f"| `{store.create}` |")
    return (_template("agent-guide.md")
            .replace("{{name}}", NAME)
            .replace("{{title}}", cfg.title)
            .replace("{{people}}", people)
            .replace("{{files}}", "\n".join(rows))
            .replace("{{reviewer}}", cfg.reviewer.key)
            .replace("{{agent}}", agent))
```

- [ ] **Step 6: Add `init` to `src/lectern/cli.py`**

Add this function above `build_parser`:

```python
def cmd_init(args) -> int:
    from .config import AGENT_GUIDE_FILENAME, CONFIG_FILENAME
    from .guide import render_agent_guide, render_config
    root = Path(args.root) if args.root else Path.cwd()
    if not root.is_dir():
        raise BadRequest(f"{root} is not a directory")
    config = root / CONFIG_FILENAME
    if config.exists():
        print(f"{CONFIG_FILENAME} exists; left unchanged")
    else:
        config.write_text(render_config(root.resolve().name), encoding="utf-8", newline="\n")
        print(f"wrote {CONFIG_FILENAME}")
    guide = root / AGENT_GUIDE_FILENAME
    if guide.exists():
        print(f"{AGENT_GUIDE_FILENAME} exists; left unchanged")
        return 0
    guide.write_text(render_agent_guide(load_context(config)), encoding="utf-8", newline="\n")
    print(f"wrote {AGENT_GUIDE_FILENAME} (generated from {CONFIG_FILENAME})")
    return 0
```

and in `build_parser`, directly after `sub = parser.add_subparsers(dest="command")`, add:

```python
    p = sub.add_parser("init", help=f"write {NAME}.toml and the agent guide "
                                     "(never overwrites)")
    p.set_defaults(func=cmd_init)
```

- [ ] **Step 7: Write `docs/api.md`**

```markdown
# lectern HTTP API and CLI

The server binds 127.0.0.1 only and reads everything from disk on every request. Every
response carries `Cache-Control: no-store`. Errors are JSON `{"error": "message"}`.

| Status | Meaning |
|---|---|
| 400 | invalid input; the message names the field |
| 403 | wrong `Host` header, or a cross-origin write |
| 404 | unknown module, item, thread, file or route |
| 409 | the thread file changed since you read its sha; nothing was written |
| 500 | server error; details are on the server console only |

## Reads

| Request | Returns |
|---|---|
| `GET /api/project` | `{name, title, reviewer, people: [{key, name, role}], modules: [{name, title}]}` |
| `GET /api/<module>/items` | `[{address, module, id, title, status?, date?, stub?, badges: []}]` |
| `GET /api/<module>/items/<id>` | the module's item (reviewer: `{address, id, title, stub, source, meta: {status, touched, owner, links: [{label, href}]}, blocks: [{pid, tag, html, text}], figures: [...]}`) |
| `GET /api/threads?target=A&target=B&waiting_on=P&state=open\|resolved\|all` | `{threads: [Thread], targets: [{address, file, sha}]}` (no `target`: every item of every module) |
| `GET /files/<root>/<path>` | a file inside a configured root (containment checked after resolving links) |
| `GET /`, `/web/...`, `/modules/<name>/...` | the shell and module assets |

Thread: `{thread_id, address, index, header, anchor, entries: [{speaker, text, verdict?}],
state, archived, pending, waiting_on: [person], file, sha}`. `thread_id` is `module/item#N`
for live threads and `module/item#aN` for archived (read-only) ones.

## Writes

Writes need `Content-Type: application/json`; an `Origin` header, when sent, must be the
server's own. Every write carries the `sha` of the thread file as you last read it (`""` when
the file does not exist yet); a mismatch is a 409. `author` defaults to the reviewer.

| Request | Body | Returns |
|---|---|---|
| `POST /api/threads` | `{target, text, sha, anchor?, header?, author?}` | `{thread_id, sha, file}` |
| `POST /api/threads/entries` | `{thread_id, sha, text?, verdict?: "approved"\|"rejected", author?}` | `{thread_id, sha, file}` |

An anchor is `{pid, quote, prefix, suffix}`; `quote: ""` anchors the whole block.

## CLI

All commands take `--root DIR` before the command name (default: the nearest directory upward
holding `lectern.toml`; for `init`, the current directory).

| Command | Does |
|---|---|
| `lectern init` | write `lectern.toml` and `LECTERN.md` if absent; never overwrites |
| `lectern serve [--port N] [--open]` | run the server (default port 8765) |
| `lectern check` | validate config, readers, paths and links; exit 1 on problems |
| `lectern threads [--target A]... [--waiting-on P] [--state S] [--json]` | list threads; `--json` prints the API object |
| `lectern reply THREAD_ID --as P [--text T] [--verdict approved\|rejected] [--json]` | reply or give a verdict |
| `lectern comment ADDRESS --as P --text T [--pid PID [--quote Q]] [--header H] [--json]` | start a thread |

`python -m lectern` works everywhere the `lectern` script is not on PATH.
```

- [ ] **Step 8: Link the reference from `README.md`**

Append to `README.md`:

```markdown

The HTTP API and the CLI are described in [docs/api.md](docs/api.md). Agents working in a
project read the `LECTERN.md` that `lectern init` writes there.
```

- [ ] **Step 9: Run the tests**

Run: `python -m pytest`
Expected: all pass, 0 failed.

- [ ] **Step 10: Commit**

```bash
cd C:/Users/17146/Code/lectern
git add src/lectern/guide.py src/lectern/templates src/lectern/cli.py docs/api.md README.md tests/test_init.py
git commit -m "Add lectern init, the generated agent guide and the API reference

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 14: Browser shell — page, theme, API client, math, router, vendored KaTeX

The shell cannot run in a browser until the thread panel (Task 15) and the reviewer view
(Task 16) exist; this task's tests are structural checks, Node unit tests and asset serving.

**Files:**
- Modify: `src/lectern/web/index.html` (replace the placeholder entirely)
- Create: `src/lectern/web/theme.css`, `src/lectern/web/api.js`, `src/lectern/web/math.js`, `src/lectern/web/shell.js`
- Create: `src/lectern/web/katex/` (copied), `src/lectern/web/katex/LICENSE`
- Test: `tests/test_web_shell.py`

**Interfaces:**
- Consumes: `GET /api/project`; `ThreadPanel` from `./threads.js` (Task 15): `new ThreadPanel(rootEl, buttonEl)`, `await panel.show(view, route, ctx)`; a view module's default export (Task 16).
- Produces:
  - `/web/api.js`: `class ApiError(status, message)`, `getJSON(path)`, `postJSON(path, body)` (409 → message "The thread file changed on disk — reload before commenting."; network failure → "Save failed — is the server still running?"; other → "Save failed: <error>"), `toast(message)` (a `div.toast` removed after 6 s), `api = {get, post}`
  - `/web/math.js`: `renderMath(root, katexLib = globalThis.katex)` — `katex.render(el.textContent, el, {displayMode: el.dataset.display === "1", throwOnError: false, output: "html"})` for every `span.math` under `root`
  - `/web/shell.js`: `parseRoute(hash) -> {module, item}`; boots the page; the `ctx` handed to views is `{api, panel, toast, renderMath, imagesSettled(root) -> Promise, project, link(address) -> "#/"+address, storageKey(name) -> string}`; saves every `[data-scroll-key]` element's `scrollTop` on `pagehide` and restores them after the next render; focuses `[data-primary-pane]`; sets `document.body.dataset.ready = "1"` when a route has finished rendering (the end-to-end check waits for it)
  - DOM contract: `#app.app` (grid), `header.topbar` with `a.brand` and `nav.modnav a[data-module]`, `main#view.view`, `aside#thread-panel.thread-panel[data-scroll-key="panel"]`, `#comment-button`
  - CSS tokens: `--bg --panel --panel-2 --ink --ink-soft --ink-dim --line --line-soft --accent --accent-2 --good --good-bg --warn --warn-bg --stop --stop-bg --code-bg --shadow --panel-w --sans --serif --mono`; classes styled here: `.thread-group`, `.thread-group-title`, `.thread` (+ `.focus .orphan .draft .resolved .archived .collapsed .in-view .flash`), `.thread-head`, `.entry[data-role]`, `.waiting`, `.show-resolved`, `.thread-actions`, `.reply-box`, `.hl` (+ `.resolved .focus .flash`), `[data-pid].flash`, `#comment-button`, `.toast`; keyframes `lectern-flash-ring`, `lectern-flash-bg`

- [ ] **Step 1: Vendor KaTeX**

```bash
cd C:/Users/17146/Code/lectern
cp -r C:/Users/17146/Code/reflected-air-showers-workspace/site/assets/review/katex src/lectern/web/katex
ls src/lectern/web/katex src/lectern/web/katex/fonts | head -5
```

Expected: `fonts  katex.min.css  katex.min.js` then font names. Then create `src/lectern/web/katex/LICENSE`:

```
KaTeX 0.16.11 (katex.min.js, katex.min.css, fonts/), vendored unmodified.

The MIT License (MIT)

Copyright (c) 2013-2020 Khan Academy and other contributors

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

- [ ] **Step 2: Write the failing tests**

`tests/test_web_shell.py`:

```python
import re
from pathlib import Path

from helpers import raw_request, running_server
from jsharness import PKG, WEB, run_node
from lectern.context import load_context


def all_js():
    return list(WEB.glob("*.js")) + list((PKG / "modules").glob("*/static/*.js"))


def rule(css, selector):
    m = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", css)
    return m.group(1) if m else ""


def test_index_page_contract():
    html = (WEB / "index.html").read_text(encoding="utf-8")
    for needle in ('<script type="module" src="/web/shell.js">',
                   '<script defer src="/web/katex/katex.min.js">',
                   'href="/web/katex/katex.min.css"', 'href="/web/theme.css"',
                   'id="app" class="app"', 'id="view" class="view"',
                   'id="thread-panel" class="thread-panel" data-scroll-key="panel"',
                   '<div id="comment-button" hidden>'):
        assert needle in html, needle
    assert "http://" not in html and "https://" not in html  # no CDN


def test_theme_layout_contract():
    css = (WEB / "theme.css").read_text(encoding="utf-8")
    app = rule(css, ".app")
    assert "height: 100vh" in app and "overflow: hidden" in app
    assert "overflow-y: auto" in rule(css, ".thread-panel")
    assert "position: fixed" in rule(css, "#comment-button")
    assert "@media (prefers-color-scheme: dark)" in css
    assert ':root[data-theme="dark"]' in css
    assert "@media (max-width: 1100px)" in css
    assert ".thread.in-view::before" in css and "@keyframes lectern-flash" in css


def test_no_script_calls_scroll_into_view():
    for path in all_js():
        assert "scrollIntoView" not in path.read_text(encoding="utf-8"), path.name


RENDER_MATH = """
import fs from "node:fs";
import { renderMath } from "./web/math.js";
const calls = [];
const katex = { render(text, el, opts) { calls.push({ text, opts }); } };
const el = (text, display) => ({ textContent: text, dataset: { display } });
const root = { querySelectorAll(sel) { return sel === "span.math" ? [el("m_{x}", "0"), el("E = mc^2", "1")] : []; } };
renderMath(root, katex);
globalThis.katex = katex;
renderMath(root);
process.stdout.write(JSON.stringify(calls));
"""


def test_render_math_asks_katex_for_html_only(tmp_path):
    calls = run_node(tmp_path, RENDER_MATH)
    assert len(calls) == 4
    for c in calls:
        assert c["opts"]["output"] == "html"
        assert c["opts"]["throwOnError"] is False
    by = {c["text"]: c["opts"] for c in calls}
    assert by["m_{x}"]["displayMode"] is False and by["E = mc^2"]["displayMode"] is True


def test_shell_assets_are_served_with_the_right_types(example_project):
    ctx = load_context(example_project)
    with running_server(ctx) as port:
        for path, ctype in (("/web/shell.js", "text/javascript"),
                            ("/web/api.js", "text/javascript"),
                            ("/web/theme.css", "text/css"),
                            ("/web/katex/katex.min.js", "text/javascript"),
                            ("/web/katex/fonts/KaTeX_Main-Regular.woff2", "font/woff2")):
            status, headers, _ = raw_request(port, "GET", path)
            assert status == 200, path
            assert headers["Content-Type"].startswith(ctype), path
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `python -m pytest tests/test_web_shell.py`
Expected: FAIL — the placeholder `index.html` lacks the contract; `theme.css`/`math.js` do not exist.

- [ ] **Step 4: Replace `src/lectern/web/index.html`**

```html
<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>lectern</title>
<link rel="stylesheet" href="/web/theme.css">
<link rel="stylesheet" href="/web/katex/katex.min.css">
<script defer src="/web/katex/katex.min.js"></script>
<script type="module" src="/web/shell.js"></script>
</head>
<body>
<div id="app" class="app">
  <header class="topbar"><a class="brand" href="#/">lectern</a><nav class="modnav"></nav></header>
  <main id="view" class="view"></main>
  <aside id="thread-panel" class="thread-panel" data-scroll-key="panel" tabindex="-1" aria-label="Threads"></aside>
</div>
<div id="comment-button" hidden>Comment</div>
</body>
</html>
```

- [ ] **Step 5: Create `src/lectern/web/theme.css`**

Tokens are the reference palette (`REF/site/assets/site.css`) with project-neutral names
(`--direct` → `--accent`, `--reflected` → `--accent-2`); the panel rules are ported from
`REF/site/assets/review/app.css` ("gutter" section) with `.review-thread` → `.thread`,
`.gutter-group` → `.thread-group`, `.gutter-sec` → `.thread-group-title`.

```css
/* lectern theme: tokens (light and dark), the shell layout, the thread panel and shared
   widgets. A module's view adds its own stylesheet (/modules/<name>/view.css). */
:root {
  --bg:#f5f6f8; --panel:#ffffff; --panel-2:#fbfcfd;
  --ink:#161a20; --ink-soft:#525a66; --ink-dim:#78818f;
  --line:#dde1e7; --line-soft:#eaedf1;
  --accent:#2f6db0; --accent-2:#c17a2e;
  --good:#2f7d5b; --good-bg:#e9f4ee;
  --warn:#8a6413; --warn-bg:#faf3e2;
  --stop:#a8402c; --stop-bg:#fbeae6;
  --code-bg:#f0f2f5;
  --shadow:0 1px 2px rgba(16,24,40,.06), 0 1px 3px rgba(16,24,40,.05);
  --panel-w:340px;
  --sans:-apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  --serif:Charter, "Iowan Old Style", Georgia, "Times New Roman", serif;
  --mono:ui-monospace, "Cascadia Mono", Menlo, Consolas, monospace;
}
@media (prefers-color-scheme: dark) {
  :root:not([data-theme="light"]) {
    --bg:#0d1015; --panel:#161b22; --panel-2:#1b212a;
    --ink:#e7eaf0; --ink-soft:#9aa4b2; --ink-dim:#7b8796;
    --line:#262d38; --line-soft:#1f2530;
    --accent:#5c9bd8; --accent-2:#e0a45c;
    --good:#5cb87a; --good-bg:#16281e;
    --warn:#d6a742; --warn-bg:#2a2210;
    --stop:#e08a8a; --stop-bg:#2e1a1a;
    --code-bg:#11161d;
    --shadow:none;
  }
}
:root[data-theme="dark"] {
  --bg:#0d1015; --panel:#161b22; --panel-2:#1b212a;
  --ink:#e7eaf0; --ink-soft:#9aa4b2; --ink-dim:#7b8796;
  --line:#262d38; --line-soft:#1f2530;
  --accent:#5c9bd8; --accent-2:#e0a45c;
  --good:#5cb87a; --good-bg:#16281e;
  --warn:#d6a742; --warn-bg:#2a2210;
  --stop:#e08a8a; --stop-bg:#2e1a1a;
  --code-bg:#11161d;
  --shadow:none;
}

* { box-sizing: border-box; }
html, body { margin: 0; }
body {
  background: var(--bg); color: var(--ink);
  font: 15px/1.6 var(--sans); -webkit-font-smoothing: antialiased;
}
a { color: var(--accent); }
code { font-family: var(--mono); font-size: .9em; background: var(--code-bg);
  padding: 1px 4px; border-radius: 4px; }

/* ---- shell: a top bar over [view | thread panel]. The page never scrolls; every pane
   does, on its own (gutter v2). ---- */
.app {
  display: grid;
  grid-template-columns: minmax(0, 1fr) var(--panel-w);
  grid-template-rows: auto minmax(0, 1fr);
  column-gap: 32px;
  height: 100vh;
  overflow: hidden;
  max-width: 1500px;
  margin: 0 auto;
  padding: 0 24px;
}
.topbar {
  grid-column: 1 / -1;
  display: flex; align-items: baseline; gap: 20px;
  padding: 10px 0; border-bottom: 1px solid var(--line);
}
.brand { font-weight: 650; color: var(--ink); text-decoration: none; margin-right: auto; }
.modnav { display: flex; gap: 16px; }
.modnav a { color: var(--ink-soft); text-decoration: none; font-size: 13.5px;
  border-bottom: 2px solid transparent; }
.modnav a.here { color: var(--ink); border-bottom-color: var(--accent); }
.view { min-width: 0; min-height: 0; overflow: hidden; }
.thread-panel {
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 24px 6px;
}
.thread-panel:focus, [data-primary-pane]:focus { outline: none; }

/* ---- the thread panel: groups of cards in document order, in normal flow ---- */
.thread-group { margin-bottom: 18px; }
/* A group with no cards shows nothing, not an empty heading (needs :has(); an engine without
   it simply shows the heading). */
.thread-group:not(:has(.thread)) { display: none; }
.thread-group-title {
  font: 600 11.5px/1.3 var(--sans); letter-spacing: .04em; text-transform: uppercase;
  color: var(--ink-dim); margin: 4px 0 8px;
}
.thread {
  position: relative;
  background: var(--panel); border: 1px solid var(--line); border-radius: 7px;
  padding: 11px 13px; margin-bottom: 10px; box-shadow: var(--shadow);
  font: 13px/1.55 var(--sans);
}
.thread:not(.draft) { cursor: pointer; }
.thread textarea { cursor: text; }
.thread.focus { border-color: var(--accent-2); }
.thread-head { font-weight: 600; margin-bottom: 7px; color: var(--ink); }
.entry { margin-bottom: 7px; white-space: pre-wrap; color: var(--ink-soft); }
.entry b { color: var(--ink); margin-right: 4px; }
.entry[data-role="reviewer"] b { color: var(--accent); }
.entry[data-role="agent"] b { color: var(--accent-2); }
.waiting { font-size: 11.5px; color: var(--warn); margin-bottom: 4px; }
.thread.orphan { border-style: dashed; }
.thread.orphan .thread-head::after { content: " — orphaned"; color: var(--warn); font-weight: 400; }
.thread.orphan[data-was-in] .thread-head::after {
  content: " — orphaned, was in ¶" attr(data-was-in); color: var(--warn); font-weight: 400;
}
.thread.draft { border-style: dashed; border-color: var(--accent); }
.thread.resolved, .thread.archived { opacity: .72; }
.thread.collapsed .entry, .thread.collapsed .thread-actions { display: none; }
.show-resolved {
  font: 12px var(--sans); color: var(--ink-dim); cursor: pointer;
  background: none; border: 0; padding: 4px 0; margin-bottom: 8px;
}
/* Left-edge marker on cards whose highlight is visible: a pseudo-element, so no layout
   shift, and not a box-shadow (--shadow is none in dark mode). */
.thread.in-view::before {
  content: ""; position: absolute; left: -1px; top: -1px; bottom: -1px;
  width: 3px; border-radius: 7px 0 0 7px; background: var(--accent-2);
}
.thread-actions { display: flex; gap: 6px; margin-top: 8px; }
.thread-actions button {
  font: inherit; font-size: 12px; padding: 4px 9px; cursor: pointer;
  background: var(--panel-2); color: var(--ink-soft);
  border: 1px solid var(--line); border-radius: 5px;
}
.reply-box textarea {
  width: 100%; min-height: 62px; margin-top: 6px; padding: 7px;
  font: inherit; resize: vertical;
  background: var(--panel-2); color: var(--ink);
  border: 1px solid var(--line); border-radius: 5px;
}

/* ---- highlights and flashes (painted by the thread panel) ---- */
.hl { background: color-mix(in srgb, var(--accent-2) 22%, transparent); border-radius: 2px; cursor: pointer; }
.hl.resolved { background: color-mix(in srgb, var(--good) 16%, transparent); }
.hl.focus { background: color-mix(in srgb, var(--accent-2) 42%, transparent); }
@keyframes lectern-flash-ring {
  from { outline-color: var(--accent-2); }
  to { outline-color: transparent; }
}
@keyframes lectern-flash-bg {
  from { background-color: color-mix(in srgb, var(--accent-2) 55%, transparent); }
}
.thread.flash { outline: 2px solid transparent; outline-offset: 2px; animation: lectern-flash-ring 1.2s ease-out; }
.hl.flash, [data-pid].flash { animation: lectern-flash-bg 1.2s ease-out; }

/* ---- comment button and toasts ---- */
#comment-button {
  position: fixed; z-index: 30; padding: 5px 11px; cursor: pointer; user-select: none;
  font: 12px/1 var(--sans);
  background: var(--accent); color: var(--panel);
  border-radius: 5px; box-shadow: var(--shadow);
}
#comment-button[hidden] { display: none; }
.toast {
  position: fixed; bottom: 20px; left: 50%; transform: translateX(-50%);
  z-index: 40; padding: 9px 16px; border-radius: 6px;
  background: var(--stop-bg); color: var(--stop); border: 1px solid var(--stop);
  font: 13px var(--sans);
}

/* Narrow: one flowing column; the page scrolls again and the panes do not. */
@media (max-width: 1100px) {
  .app { grid-template-columns: minmax(0, 1fr); height: auto; overflow: visible; padding: 0 24px 24px; }
  .view, .thread-panel { overflow: visible; padding: 0; }
}
```

- [ ] **Step 6: Create `src/lectern/web/api.js`**

```js
/* Fetch wrapper: JSON in and out; failures become ApiError with a message fit for a toast. */
export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

export async function getJSON(path) {
  const r = await fetch(path, { headers: { Accept: "application/json" }, cache: "no-store" });
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw new ApiError(r.status, body.error || "HTTP " + r.status);
  return body;
}

export async function postJSON(path, body) {
  let r;
  try {
    r = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch (e) {
    throw new ApiError(0, "Save failed — is the server still running?");
  }
  const data = await r.json().catch(() => ({}));
  if (r.status === 409) {
    throw new ApiError(409, "The thread file changed on disk — reload before commenting.");
  }
  if (!r.ok) throw new ApiError(r.status, "Save failed: " + (data.error || r.status));
  return data;
}

export function toast(message) {
  const t = document.createElement("div");
  t.className = "toast";
  t.textContent = message;
  document.body.appendChild(t);
  setTimeout(() => t.remove(), 6000);
}

export const api = { get: getJSON, post: postJSON };
```

- [ ] **Step 7: Create `src/lectern/web/math.js`**

```js
/* KaTeX for every span.math. html-only output: the default also emits a MathML branch whose
   text nodes (per-symbol markup plus the raw LaTeX) would pollute the block text that anchors
   are computed from. The html branch is aria-hidden, which blockText() skips. */
export function renderMath(root, katexLib = globalThis.katex) {
  if (!katexLib || !root) return;
  root.querySelectorAll("span.math").forEach((el) => {
    try {
      katexLib.render(el.textContent, el, {
        displayMode: el.dataset.display === "1",
        throwOnError: false,
        output: "html",
      });
    } catch (e) { /* leave the LaTeX source visible */ }
  });
}
```

- [ ] **Step 8: Create `src/lectern/web/shell.js`**

```js
/* The browser shell: project header, module navigation, hash router (#/module/item),
   pane positions across reloads. A module's view is loaded from /modules/<name>/view.js
   and the shared thread panel is shown beside it. */
import { api, toast } from "./api.js";
import { renderMath } from "./math.js";
import { ThreadPanel } from "./threads.js";

const viewEl = document.getElementById("view");
const panel = new ThreadPanel(document.getElementById("thread-panel"),
                              document.getElementById("comment-button"));
const state = { project: null };

export function parseRoute(hash) {
  const parts = (hash || "").replace(/^#\/?/, "").split("/").filter(Boolean);
  return { module: parts[0] || null, item: parts.length > 1 ? decodeURIComponent(parts[1]) : null };
}

function storageKey(name) {
  return state.project.name + ":" + state.project.title + ":" + name;
}

/* Resolves once every <img> under root has loaded or failed, so measurements (scroll
   restore, scrolling to an item) happen on the final layout. */
function imagesSettled(root) {
  const waiting = [...root.querySelectorAll("img")].filter((img) => !img.complete);
  return Promise.all(waiting.map((img) => new Promise((resolve) => {
    img.addEventListener("load", resolve, { once: true });
    img.addEventListener("error", resolve, { once: true });
  })));
}

function makeCtx() {
  return {
    api, panel, toast, renderMath, imagesSettled,
    project: state.project,
    link: (address) => "#/" + address,
    storageKey,
  };
}

/* Chromium restores the window's scroll position on reload but never an inner scroll
   container's, and the window never scrolls in the wide layout: save every pane on pagehide
   (sessionStorage: per tab, survives a reload) and restore after the next render. */
function savePanes() {
  if (!state.project) return;
  const pos = {};
  document.querySelectorAll("[data-scroll-key]").forEach((el) => {
    pos[el.dataset.scrollKey] = el.scrollTop;
  });
  try { sessionStorage.setItem(storageKey("scroll"), JSON.stringify(pos)); }
  catch (e) { /* storage unavailable: start at the top */ }
}

function restorePanes() {
  let pos = null;
  try {
    const saved = sessionStorage.getItem(storageKey("scroll"));
    if (saved) {
      sessionStorage.removeItem(storageKey("scroll"));
      pos = JSON.parse(saved);
    }
  } catch (e) { pos = null; }
  if (!pos) return false;
  document.querySelectorAll("[data-scroll-key]").forEach((el) => {
    const top = pos[el.dataset.scrollKey];
    if (typeof top === "number") el.scrollTop = top;
  });
  return true;
}

function finish(message) {
  if (message) viewEl.textContent = message;
  document.body.dataset.ready = "1";
}

async function show(route) {
  document.body.dataset.ready = "";
  const modules = state.project.modules;
  if (!route.module) {
    if (modules.length) { location.replace("#/" + modules[0].name); return; }
    return finish("No modules are enabled in this project.");
  }
  if (!modules.some((m) => m.name === route.module)) {
    return finish("No module named “" + route.module + "” is enabled.");
  }
  document.querySelectorAll(".modnav a").forEach((a) => {
    a.classList.toggle("here", a.dataset.module === route.module);
  });
  const view = (await import("/modules/" + route.module + "/view.js")).default;
  viewEl.replaceChildren();
  const ctx = makeCtx();
  await view.render(viewEl, route, ctx);
  await panel.show(view, route, ctx);
  restorePanes();
  const primary = document.querySelector("[data-primary-pane]");
  if (primary) primary.focus({ preventScroll: true });
  finish();
}

function fail(e) {
  console.error(e);
  toast("Could not show this page: " + (e && e.message ? e.message : e));
  document.body.dataset.ready = "1";
}

async function boot() {
  try {
    state.project = await api.get("/api/project");
  } catch (e) {
    return finish("Could not load the project: " + e.message);
  }
  document.title = state.project.title;
  document.querySelector(".brand").textContent = state.project.title;
  const nav = document.querySelector(".modnav");
  state.project.modules.forEach((m) => {
    const a = document.createElement("a");
    a.href = "#/" + m.name;
    a.textContent = m.title;
    a.dataset.module = m.name;
    nav.appendChild(a);
  });
  window.addEventListener("pagehide", savePanes);
  window.addEventListener("hashchange", () => { show(parseRoute(location.hash)).catch(fail); });
  await show(parseRoute(location.hash));
}

boot().catch(fail);
```

- [ ] **Step 9: Run the tests**

Run: `python -m pytest`
Expected: all pass, 0 failed.

- [ ] **Step 10: Commit**

```bash
cd C:/Users/17146/Code/lectern
git add src/lectern/web tests/test_web_shell.py
git commit -m "Add the browser shell, theme, API client, math rendering and vendored KaTeX

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 15: The shared thread panel

Ports the gutter-v2 behaviour of `REF/site/assets/review/app.js` into a module-agnostic panel:
cards grouped by item in document order, click sync both ways (an explicit scroll of the other
pane, never `scrollIntoView`), flash, in-view markers, the per-group "show resolved" toggle,
replies and verdicts, the comment button, draft cards bound to their target when opened, at
most one draft, and a typed draft never discarded. Everything that depends on the text of the
page goes through the view: `threadTargets`, `locate`, `orderKey`, `selectionAnchor`, `reveal`.

**Files:**
- Create: `src/lectern/web/threads.js`
- Test: `tests/test_web_panel.py`

**Interfaces:**
- Consumes: `/web/api.js` (`toast`), `/web/anchors.js` (`NO_POSITION`, `compareSortKeys`, `defaultHeader`, `paragraphNumber`); `ctx.api.get/post`, `ctx.project.people`; the view's `threadTargets(route) -> [{address, title}]`, `locate(anchor, address) -> {status, res, range, target} | null`, `orderKey(thread, loc) -> [n, n]`, `selectionAnchor() -> {target: {address, anchor, key}, range} | null`, `reveal(address)`.
- Produces (`/web/threads.js` exports):
  - `centerScrollTop(containerRect, scrollTop, targetRect) -> number`
  - `scrollParent(el) -> Element | null`, `scrollToCenter(el)`, `flash(el)`
  - `class ThreadPanel(root, button)` with `show(view, route, ctx) -> Promise`, `openDraft(target)`, `hasTypedDraft() -> bool`, `hideButton()`, `cardFor(hl)`, `hlFor(card)`, `focusCard(card)`, `focusInView(card)`
- DOM it produces: `section.thread-group[data-address]` > `h3.thread-group-title`, `button.show-resolved`, `article.thread[data-thread-id][data-address][data-anchor]` (+ `data-was-in`, classes `resolved archived orphan draft collapsed in-view focus flash`, draft cards carry `data-target-pid`) > `header.thread-head`, `div.entry[data-speaker][data-role]`, `div.waiting`, `div.thread-actions` (not on archived cards) with `button.reply/.approve/.reject`; draft cards hold `textarea` + `button.save/.cancel`; highlights are `span.hl[data-thread-id]` (+ `.resolved`).
- Writes: Save posts `{target, anchor, header, text, sha}` to `/api/threads`; Reply/Approve/Reject post `{thread_id, text, verdict, sha}` to `/api/threads/entries`; success reloads the page; failure toasts (`Finish or cancel the open comment first.` is the exact refusal text for a second draft).

- [ ] **Step 1: Write the failing tests**

`tests/test_web_panel.py`:

```python
from jsharness import WEB, run_node

PANEL = """
import { centerScrollTop } from "./web/threads.js";
const cases = {
  middle: [{ top: 100, height: 800 }, 1000, { top: 600, height: 40 }],
  "top-edge": [{ top: 0, height: 800 }, 50, { top: 10, height: 40 }],
  tall: [{ top: 0, height: 800 }, 200, { top: 300, height: 1000 }],
  centred: [{ top: 0, height: 800 }, 400, { top: 380, height: 40 }],
};
const out = {};
for (const [name, args] of Object.entries(cases)) out[name] = centerScrollTop(...args);
process.stdout.write(JSON.stringify(out));
"""


def test_center_scroll_top(tmp_path):
    # middle: 1000 + (600 - 100) - (800 - 40) / 2 = 1120; top edge clamps to 0;
    # a target taller than the pane is top-aligned; an already-centred one does not move.
    assert run_node(tmp_path, PANEL) == {"middle": 1120, "top-edge": 0, "tall": 500,
                                         "centred": 400}


def test_panel_structure():
    js = (WEB / "threads.js").read_text(encoding="utf-8")
    for fn in ("scrollToCenter", "flash", "focusCard", "focusInView", "observeInView",
               "openDraft", "hasTypedDraft", "wireResolvedToggle", "paint"):
        assert fn + "(" in js, fn
    assert "scrollIntoView" not in js
    assert "Finish or cancel the open comment first." in js
    assert 'addEventListener("mousedown"' in js and "preventDefault" in js
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_web_panel.py`
Expected: FAIL — `threads.js` does not exist (`node failed … Cannot find module`).

- [ ] **Step 3: Create `src/lectern/web/threads.js`**

```js
/* The shared thread panel (gutter v2, generalised to any module).

   An independently scrolling list of thread cards, grouped by item, in document order. Click
   a highlight and the panel scrolls its card to the centre and flashes it; click a card and
   the view's pane scrolls to its highlight (or to the paragraph or item it names) and
   flashes that. Scrolling is always an explicit scroll of the other pane, never the
   browser's scroll-element-into-view call (which scrolls every ancestor, the window
   included), and nothing scrolls on its own while reading. Cards whose highlight is visible get an in-view marker. */
import { toast } from "./api.js";
import { NO_POSITION, compareSortKeys, defaultHeader, paragraphNumber } from "./anchors.js";

/* The scrollTop that centres targetRect in a scroll container; both rects viewport-relative
   {top, height}. A target taller than the container is top-aligned. Clamped at 0; the browser
   clamps the maximum. */
export function centerScrollTop(containerRect, scrollTop, targetRect) {
  const slack = Math.max(0, (containerRect.height - targetRect.height) / 2);
  return Math.max(0, scrollTop + (targetRect.top - containerRect.top) - slack);
}

/* The nearest ancestor that actually scrolls vertically, or null (then the window does:
   the narrow one-column layout). */
export function scrollParent(el) {
  for (let p = el && el.parentElement; p; p = p.parentElement) {
    const overflow = getComputedStyle(p).overflowY;
    if (/(auto|scroll)/.test(overflow) && p.scrollHeight > p.clientHeight) return p;
  }
  return null;
}

export function scrollToCenter(el) {
  if (!el) return;
  const pane = scrollParent(el);
  const r = el.getBoundingClientRect();
  if (pane) {
    pane.scrollTo({ top: centerScrollTop(pane.getBoundingClientRect(), pane.scrollTop, r),
                    behavior: "smooth" });
  } else {
    window.scrollTo({ top: centerScrollTop({ top: 0, height: window.innerHeight },
                                           window.scrollY, r),
                      behavior: "smooth" });
  }
}

const flashTimers = new WeakMap();

/* Restart the flash animation (remove, force reflow, add). The class outlives the 1.2 s
   animation by a small margin. */
export function flash(el) {
  if (!el) return;
  el.classList.remove("flash");
  void el.offsetWidth;
  el.classList.add("flash");
  clearTimeout(flashTimers.get(el));
  flashTimers.set(el, setTimeout(() => el.classList.remove("flash"), 1300));
}

function byThreadId(id) {
  return '[data-thread-id="' + CSS.escape(id) + '"]';
}

export class ThreadPanel {
  constructor(root, button) {
    this.root = root;
    this.button = button;
    this.view = null;
    this.ctx = null;
    this.keys = new WeakMap();      // card -> [ordinal, offset]
    this.targets = new Map();       // address -> {address, file, sha}
    this.pending = null;            // comment target under the Comment button
    this.pendingRange = null;
    this.observer = null;
    this.wireGlobal();
  }

  /* ------------------------------------------------------------------ rendering */

  async show(view, route, ctx) {
    this.view = view;
    this.ctx = ctx;
    this.pending = null;
    this.hideButton();
    if (this.observer) { this.observer.disconnect(); this.observer = null; }
    this.root.replaceChildren();
    const targets = view.threadTargets ? view.threadTargets(route) : [];
    this.root.hidden = targets.length === 0;
    if (!targets.length) return;
    const query = targets.map((t) => "target=" + encodeURIComponent(t.address)).join("&");
    const data = await ctx.api.get("/api/threads?" + query);
    this.targets = new Map(data.targets.map((t) => [t.address, t]));
    const groups = new Map();
    for (const t of targets) {
      const group = document.createElement("section");
      group.className = "thread-group";
      group.dataset.address = t.address;
      const title = document.createElement("h3");
      title.className = "thread-group-title";
      title.textContent = t.title;
      group.appendChild(title);
      this.root.appendChild(group);
      groups.set(t.address, group);
    }
    for (const thread of data.threads) {
      const group = groups.get(thread.address);
      if (!group) continue;
      const card = this.renderCard(thread);
      group.appendChild(card);
      this.attach(card, thread);
    }
    groups.forEach((group) => { this.sortGroup(group); this.wireResolvedToggle(group); });
    this.observeInView();
  }

  renderCard(thread) {
    const card = document.createElement("article");
    card.className = "thread";
    if (thread.state === "resolved") card.classList.add("resolved");
    if (thread.archived) card.classList.add("archived");
    card.dataset.threadId = thread.thread_id;
    card.dataset.address = thread.address;
    card.dataset.anchor = JSON.stringify(thread.anchor || {});
    const head = document.createElement("header");
    head.className = "thread-head";
    head.textContent = thread.header;
    card.appendChild(head);
    const people = (this.ctx.project && this.ctx.project.people) || [];
    for (const entry of thread.entries) {
      const div = document.createElement("div");
      const person = people.find((p) => p.key === entry.speaker);
      div.className = "entry";
      div.dataset.speaker = entry.speaker;
      div.dataset.role = person ? person.role : "";
      const who = document.createElement("b");
      who.textContent = entry.speaker;
      div.append(who, " ", entry.text);
      card.appendChild(div);
    }
    if (thread.waiting_on && thread.waiting_on.length) {
      const waiting = document.createElement("div");
      waiting.className = "waiting";
      waiting.textContent = "waiting on " + thread.waiting_on.join(", ");
      card.appendChild(waiting);
    }
    // Archived threads are read-only: no actions at all (the server refuses them too).
    if (!thread.archived) card.appendChild(this.renderActions(card, thread));
    return card;
  }

  renderActions(card, thread) {
    const actions = document.createElement("div");
    actions.className = "thread-actions";
    const button = (cls, label) => {
      const b = document.createElement("button");
      b.type = "button";
      b.className = cls;
      b.textContent = label;
      actions.appendChild(b);
      return b;
    };
    const reply = button("reply", "Reply");
    const approve = button("approve", "Approve");
    const reject = button("reject", "Reject");
    const send = (verdict) => {
      const box = card.querySelector(".reply-box textarea");
      const text = box ? box.value.trim() : "";
      if (!verdict && !text) return;
      const target = this.targets.get(thread.address);
      this.save("/api/threads/entries", {
        thread_id: thread.thread_id, text: text, verdict: verdict,
        sha: target ? target.sha : thread.sha,
      });
    };
    reply.addEventListener("click", () => {
      if (card.querySelector(".reply-box")) return send(null);
      const box = document.createElement("div");
      box.className = "reply-box";
      const area = document.createElement("textarea");
      area.placeholder = "your reply";
      box.appendChild(area);
      card.insertBefore(box, actions);
      area.focus();
    });
    approve.addEventListener("click", () => send("approved"));
    reject.addEventListener("click", () => send("rejected"));
    return actions;
  }

  async save(path, body) {
    try {
      await this.ctx.api.post(path, body);
    } catch (e) {
      toast(e.message);
      return;
    }
    // Reload so the page shows exactly what is on disk; pane positions are restored.
    window.location.reload();
  }

  /* Paint a quoted thread's highlight and record its document-order key. Paragraph-level
     and legacy threads paint nothing and sort by their pid hint. */
  attach(card, thread) {
    const anchor = thread.anchor || {};
    let loc = null;
    if (anchor.quote) {
      if (anchor.pid) card.dataset.wasIn = paragraphNumber(anchor.pid);
      loc = this.view.locate ? this.view.locate(anchor, thread.address) : null;
      if (loc && loc.status === "orphan") card.classList.add("orphan");
      if (loc && loc.range) this.paint(loc.range, card);
    }
    this.keys.set(card, this.view.orderKey ? this.view.orderKey(thread, loc)
                                           : NO_POSITION.slice());
  }

  paint(range, card) {
    const span = document.createElement("span");
    const closed = card.classList.contains("resolved") || card.classList.contains("archived");
    span.className = "hl" + (closed ? " resolved" : "");
    span.dataset.threadId = card.dataset.threadId;
    try { range.surroundContents(span); }
    catch (e) { span.appendChild(range.extractContents()); range.insertNode(span); }
    return span;
  }

  keyOf(card) {
    return this.keys.get(card) || NO_POSITION;
  }

  /* Re-append cards in document order; the title and toggle stay first. The sort is stable,
     so equal keys keep file order. */
  sortGroup(group) {
    const cards = [...group.querySelectorAll(":scope > .thread")];
    cards.sort((a, b) => compareSortKeys(this.keyOf(a), this.keyOf(b)));
    cards.forEach((c) => group.appendChild(c));
  }

  /* Resolved and archived cards start hidden behind one toggle per group. */
  wireResolvedToggle(group) {
    const hidden = [...group.querySelectorAll(":scope > .thread.resolved, :scope > .thread.archived")];
    if (!hidden.length) return;
    hidden.forEach((t) => { t.classList.add("collapsed"); t.hidden = true; });
    const toggle = document.createElement("button");
    toggle.type = "button";
    toggle.className = "show-resolved";
    let shown = false;
    const label = () => (shown ? "hide" : "show") + " resolved (" + hidden.length + ")";
    toggle.textContent = label();
    toggle.addEventListener("click", () => {
      shown = !shown;
      hidden.forEach((t) => { t.hidden = !shown; t.classList.toggle("collapsed", !shown); });
      toggle.textContent = label();
    });
    const title = group.querySelector(".thread-group-title");
    group.insertBefore(toggle, title ? title.nextSibling : group.firstChild);
  }

  /* A card whose highlight intersects the viewport gets .in-view. root null (the viewport)
     works in both layouts: IntersectionObserver clips by every scrolling ancestor. */
  observeInView() {
    if (typeof IntersectionObserver === "undefined") return;
    const visible = new Set();
    this.observer = new IntersectionObserver((entries) => {
      const touched = new Set();
      for (const e of entries) {
        if (e.isIntersecting) visible.add(e.target); else visible.delete(e.target);
        const card = this.cardFor(e.target);
        if (card) touched.add(card);
      }
      touched.forEach((card) => {
        card.classList.toggle("in-view", this.hlFor(card).some((h) => visible.has(h)));
      });
    });
    document.querySelectorAll(".hl").forEach((h) => this.observer.observe(h));
  }

  cardFor(hl) {
    return this.root.querySelector(".thread" + byThreadId(hl.dataset.threadId || ""));
  }

  hlFor(card) {
    return [...document.querySelectorAll(".hl" + byThreadId(card.dataset.threadId || ""))];
  }

  /* ------------------------------------------------------------------ click sync */

  /* Highlight -> card. A resolved or archived card is hidden behind its group's toggle. */
  focusCard(card) {
    if (!card) return;
    if (card.hidden) {
      const toggle = card.parentNode && card.parentNode.querySelector(".show-resolved");
      if (toggle) toggle.click();
    }
    scrollToCenter(card);
    flash(card);
  }

  /* Card -> view. Target, in order: the card's highlight; else what the view locates for its
     anchor (the pid's block for paragraph-level or orphaned threads, else the item head). A
     collapsed item is revealed first. Keyboard focus follows to the view's main pane. */
  focusInView(card) {
    const address = card.dataset.address;
    if (this.view && this.view.reveal) this.view.reveal(address);
    const primary = document.querySelector("[data-primary-pane]");
    const hls = this.hlFor(card);
    if (hls.length) {
      scrollToCenter(hls[0]);
      hls.forEach(flash);
      if (primary) primary.focus({ preventScroll: true });
      return;
    }
    let anchor = {};
    try { anchor = JSON.parse(card.dataset.anchor || "{}") || {}; } catch (e) { anchor = {}; }
    const loc = this.view && this.view.locate ? this.view.locate(anchor, address) : null;
    if (!loc || !loc.target) return;
    scrollToCenter(loc.target);
    flash(loc.target);
    if (primary) primary.focus({ preventScroll: true });
  }

  /* ------------------------------------------------------------------ new comments */

  hideButton() {
    this.button.hidden = true;
  }

  /* position:fixed, so placed in viewport coordinates from the selection's rect and
     re-placed whenever anything scrolls or the window resizes. */
  placeButton() {
    if (this.button.hidden || !this.pendingRange) return;
    const r = this.pendingRange.getBoundingClientRect();
    this.button.style.top = (r.bottom + 6) + "px";
    this.button.style.left = r.left + "px";
  }

  hasTypedDraft() {
    const draft = this.root.querySelector(".thread.draft");
    return !!(draft && draft.querySelector("textarea").value.trim());
  }

  /* Open a draft card for target {address, anchor, key}. The target is captured now: later
     selections must not retarget an open draft. At most one draft exists, and a draft with
     typed text is never discarded. */
  openDraft(target) {
    if (!target) return;
    const group = this.root.querySelector('.thread-group[data-address="' + CSS.escape(target.address) + '"]');
    if (!group) { toast("Comments are not available for this item."); return; }
    const existing = this.root.querySelector(".thread.draft");
    if (existing) {
      if (existing.querySelector("textarea").value.trim()) {
        toast("Finish or cancel the open comment first.");
        return;
      }
      existing.remove();
    }
    const header = defaultHeader(target.anchor);
    const card = document.createElement("article");
    card.className = "thread draft";
    card.dataset.address = target.address;
    card.dataset.targetPid = (target.anchor && target.anchor.pid) || "";
    card.innerHTML =
      '<header class="thread-head"></header>' +
      '<div class="reply-box"><textarea placeholder="your comment"></textarea>' +
      '<div class="thread-actions"><button type="button" class="save">Save</button>' +
      '<button type="button" class="cancel">Cancel</button></div></div>';
    card.querySelector(".thread-head").textContent = header;
    // Insert at the selection's document-order position among all cards, hidden ones too.
    const key = target.key || NO_POSITION;
    this.keys.set(card, key);
    let next = null;
    for (const c of group.querySelectorAll(":scope > .thread")) {
      if (compareSortKeys(this.keyOf(c), key) > 0) { next = c; break; }
    }
    group.insertBefore(card, next);
    scrollToCenter(card);
    card.querySelector("textarea").focus({ preventScroll: true });
    card.querySelector(".cancel").addEventListener("click", () => card.remove());
    card.querySelector(".save").addEventListener("click", () => {
      const text = card.querySelector("textarea").value.trim();
      if (!text) return;
      const info = this.targets.get(target.address);
      this.save("/api/threads", {
        target: target.address, anchor: target.anchor, header: header, text: text,
        sha: info ? info.sha : "",
      });
    });
  }

  /* ------------------------------------------------------------------ global events */

  wireGlobal() {
    document.addEventListener("mouseup", () => {
      const s = this.view && this.view.selectionAnchor ? this.view.selectionAnchor() : null;
      if (!s) { this.hideButton(); return; }
      this.pending = s.target;
      this.pendingRange = s.range;
      this.button.hidden = false;
      this.placeButton();
    });
    // preventDefault on the button's own mousedown keeps the text selection alive: without
    // it a real click collapses the selection before 'click' fires.
    this.button.addEventListener("mousedown", (ev) => ev.preventDefault());
    this.button.addEventListener("click", () => {
      this.hideButton();
      this.openDraft(this.pending);
    });
    document.addEventListener("scroll", () => this.placeButton(), { capture: true, passive: true });
    window.addEventListener("resize", () => this.placeButton());

    document.addEventListener("click", (ev) => {
      // Buttons, text fields and links keep their own meaning, and a click that ends a
      // drag-selection is reading, not navigating.
      if (ev.target.closest("button, textarea, input, a")) return;
      const sel = window.getSelection();
      if (sel && !sel.isCollapsed) return;
      const hl = ev.target.closest(".hl");
      if (hl) { this.focusCard(this.cardFor(hl)); return; }
      const card = ev.target.closest(".thread");
      if (!card || card.classList.contains("draft") || !this.root.contains(card)) return;
      this.focusInView(card);
    });

    document.addEventListener("mouseover", (ev) => {
      const hl = ev.target.closest(".hl");
      if (hl) { const card = this.cardFor(hl); if (card) card.classList.add("focus"); }
      const card = ev.target.closest(".thread");
      if (card) this.hlFor(card).forEach((h) => h.classList.add("focus"));
    });
    document.addEventListener("mouseout", (ev) => {
      const hl = ev.target.closest(".hl");
      if (hl) { const card = this.cardFor(hl); if (card) card.classList.remove("focus"); }
      const card = ev.target.closest(".thread");
      if (card) this.hlFor(card).forEach((h) => h.classList.remove("focus"));
    });
  }
}
```

- [ ] **Step 4: Run the tests**

Run: `python -m pytest`
Expected: all pass, 0 failed.

- [ ] **Step 5: Commit**

```bash
cd C:/Users/17146/Code/lectern
git add src/lectern/web/threads.js tests/test_web_panel.py
git commit -m "Port the gutter-v2 thread panel as a module-agnostic shared panel

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 16: Reviewer view — text layer, page, styles

Ports the page half of `REF/tools/review_lib/page.py` (items as collapsible sections, header
strip from the document meta, figure slots: image, candidate gallery, captioned placeholder)
and the text half of `REF/site/assets/review/app.js` (`blockText`, `rangeFor`,
`offsetsFromRange`, selection → anchor with the math-aware fallback, paragraph double-click)
into the reviewer module's static files. `blockText()` now also skips unrendered
`span.math` content, so its text equals the server's `Block.text` whether or not KaTeX ran.

**Files:**
- Create: `src/lectern/modules/reviewer/static/text.js`, `src/lectern/modules/reviewer/static/view.js`, `src/lectern/modules/reviewer/static/view.css`
- Delete: `src/lectern/modules/reviewer/static/.gitkeep`
- Test: `tests/test_web_reviewer.py`

**Interfaces:**
- Consumes: `/web/anchors.js` (`makeAnchor`, `resolveAnchor`, `threadSortKey`, `pidOrdinal`); `ctx` from the shell (`api`, `panel`, `renderMath`, `imagesSettled`, `link`, `storageKey`); the panel's `hasTypedDraft()`, `hideButton()`, `openDraft(target)`; `GET /api/reviewer/items`, `GET /api/reviewer/items/<id>`.
- Produces:
  - `text.js` exports: `blockText(el) -> {text, nodes: [{node, start}]}`, `rangeFor(el, start, end) -> Range | null`, `offsetsFromRange(info, range) -> {start, end} | null`, `sectionBlocks(sectionEl) -> [{pid, text, el}]`, `anchorFromSelection(sel) -> {block, range, anchor, key} | null`
  - `view.js` default export implementing the view contract: `render(el, route, ctx)`, `threadTargets(route) -> [{address, title}]`, `locate(anchor, address) -> {status, res, range, target} | null`, `orderKey(thread, loc)`, `selectionAnchor() -> {target: {address, anchor, key}, range} | null`, `reveal(address)`
  - DOM: `div.reviewer` > `nav.toc[data-scroll-key="toc"]` (`ol > li > a[data-item]` with `span.count`; `button#expand-all`, `button#collapse-all`) and `div.doc[data-scroll-key="doc"][data-primary-pane][tabindex="-1"]` > `section.doc-item[data-address][data-item]#item-<id>` (+ `.stub`, `.collapsed`) > `header.item-head` (`h2 > span.item-id + span.item-title`, `span.pill`, `span.touched`, `span.owner`, `a.meta-link`) + `div.prose` (block HTML with `[data-pid]`, `figure.figure[data-fid]` / `figure.figure.gallery` / `figure.figure.placeholder`) or `p.stub-note`
  - Collapsed items persist in `localStorage[ctx.storageKey("reviewer:collapsed")]`; stubs always start collapsed.

- [ ] **Step 1: Write the failing tests**

`tests/test_web_reviewer.py`:

```python
import json
import re
from html.parser import HTMLParser

from helpers import raw_request, running_server
from jsharness import REVIEWER_STATIC, run_node
from lectern.context import load_context

FAKE_DOM = r"""
const NodeFilter = { SHOW_ELEMENT: 1, SHOW_TEXT: 4, FILTER_ACCEPT: 1, FILTER_REJECT: 2, FILTER_SKIP: 3 };
function TextNode(value, parent) { this.nodeType = 3; this.nodeValue = value; this.parentNode = parent || null; this.childNodes = []; }
function ElementNode(tag, attrs, parent) {
  this.nodeType = 1; this.tagName = String(tag).toUpperCase(); this._attrs = attrs || {};
  this.parentNode = parent || null; this.childNodes = [];
  const self = this;
  this.classList = { contains: (c) => (self._attrs["class"] || "").split(/\s+/).indexOf(c) !== -1 };
}
ElementNode.prototype.hasAttribute = function (n) { return Object.prototype.hasOwnProperty.call(this._attrs, n); };
ElementNode.prototype.getAttribute = function (n) { return this.hasAttribute(n) ? this._attrs[n] : null; };
function matches(node, sel) {
  let m;
  if ((m = /^\[([a-zA-Z-]+)\]$/.exec(sel))) return node.hasAttribute(m[1]);
  if ((m = /^([a-zA-Z0-9]+)\.([a-zA-Z0-9_-]+)$/.exec(sel))) return node.tagName === m[1].toUpperCase() && node.classList.contains(m[2]);
  if ((m = /^\.([a-zA-Z0-9_-]+)$/.exec(sel))) return node.classList.contains(m[1]);
  return node.tagName === sel.toUpperCase();
}
ElementNode.prototype.closest = function (sel) {
  for (let n = this; n; n = n.parentNode) if (n.nodeType === 1 && matches(n, sel)) return n;
  return null;
};
Object.defineProperty(ElementNode.prototype, "dataset", { get() {
  const ds = {};
  for (const k of Object.keys(this._attrs)) {
    if (k.startsWith("data-")) ds[k.slice(5).replace(/-([a-z])/g, (_, c) => c.toUpperCase())] = this._attrs[k];
  }
  return ds;
} });
const byId = {};
function build(json, parent) {
  if (json.text !== undefined) { const t = new TextNode(json.text, parent); if (json.id) byId[json.id] = t; return t; }
  const el = new ElementNode(json.tag, json.attrs, parent);
  el.childNodes = (json.children || []).map((c) => build(c, el));
  return el;
}
/* The WHATWG TreeWalker filter algorithm, restricted to what blockText() needs. */
function createTreeWalker(root, whatToShow, filter) {
  const accept = filter && typeof filter.acceptNode === "function" ? filter.acceptNode : null;
  const verdict = (node) => {
    const mask = node.nodeType === 1 ? NodeFilter.SHOW_ELEMENT : NodeFilter.SHOW_TEXT;
    if ((whatToShow & mask) === 0) return NodeFilter.FILTER_SKIP;
    return accept ? accept(node) : NodeFilter.FILTER_ACCEPT;
  };
  const out = [];
  (function walk(node) {
    const v = verdict(node);
    if (v === NodeFilter.FILTER_ACCEPT) out.push(node);
    if (v === NodeFilter.FILTER_REJECT) return;
    node.childNodes.forEach(walk);
  })(root);
  let i = 0;
  return { nextNode: () => (i < out.length ? out[i++] : null) };
}
globalThis.NodeFilter = NodeFilter;
globalThis.document = { createTreeWalker };
"""

KATEX_RENDER = """
import fs from "node:fs";
import { createRequire } from "node:module";
const require = createRequire(import.meta.url);
const katex = require("./katex.cjs");
const input = JSON.parse(fs.readFileSync(process.argv[2], "utf-8"));
const out = {};
for (const [name, opts] of Object.entries(input.modes)) {
  out[name] = katex.renderToString(input.latex, Object.assign({ throwOnError: false }, opts));
}
process.stdout.write(JSON.stringify(out));
"""

BLOCK_TEXT = """
import fs from "node:fs";
""" + FAKE_DOM + """
const { blockText } = await import("./modules/reviewer/text.js");
const { makeAnchor } = await import("./web/anchors.js");
const input = JSON.parse(fs.readFileSync(process.argv[2], "utf-8"));
const out = {};
for (const [name, json] of Object.entries(input.paragraphs)) {
  const text = blockText(build(json, null)).text;
  out[name] = { text, anchor: makeAnchor("03-p9", text, input.probe[0], input.probe[1]) };
}
process.stdout.write(JSON.stringify(out));
"""

SELECTION = """
import fs from "node:fs";
""" + FAKE_DOM + """
const { anchorFromSelection } = await import("./modules/reviewer/text.js");
const input = JSON.parse(fs.readFileSync(process.argv[2], "utf-8"));
const out = {};
for (const [name, sc] of Object.entries(input)) {
  const section = new ElementNode("section", { class: "doc-item", "data-address": "reviewer/03" }, null);
  const p = build(sc.paragraph, section);
  section.childNodes = [p];
  const start = byId[sc.start[0]], end = byId[sc.end[0]];
  const range = { startContainer: start, startOffset: sc.start[1], endContainer: end, endOffset: sc.end[1] };
  const sel = { isCollapsed: false, anchorNode: start, getRangeAt: () => range };
  const r = anchorFromSelection(sel);
  out[name] = r ? { anchor: r.anchor, key: r.key } : null;
}
process.stdout.write(JSON.stringify(out));
"""


class _Tree(HTMLParser):
    """KaTeX's renderToString() output -> the JSON tree the fake DOM builds from."""
    VOID = {"br", "hr", "img", "input", "meta", "link", "path", "line"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.roots, self.stack = [], []

    def _add(self, node):
        (self.stack[-1]["children"] if self.stack else self.roots).append(node)

    def handle_starttag(self, tag, attrs):
        node = {"tag": tag, "attrs": dict(attrs), "children": []}
        self._add(node)
        if tag not in self.VOID:
            self.stack.append(node)

    def handle_startendtag(self, tag, attrs):
        self._add({"tag": tag, "attrs": dict(attrs), "children": []})

    def handle_endtag(self, tag):
        if self.stack and self.stack[-1]["tag"] == tag:
            self.stack.pop()

    def handle_data(self, data):
        if data:
            self._add({"text": data})


def tree(html):
    t = _Tree()
    t.feed(html)
    t.close()
    return t.roots


def paragraph(math_children):
    return {"tag": "p", "attrs": {"data-pid": "03-p9"}, "children": [
        {"text": "Some prose right before "},
        {"tag": "span", "attrs": {"class": "math", "data-display": "0"},
         "children": math_children},
        {"text": " and prose right after."}]}


def test_block_text_ignores_math_in_every_rendering(tmp_path):
    rendered = run_node(tmp_path / "k", KATEX_RENDER,
                        {"latex": "m_{x}", "modes": {"shipped": {"output": "html"}, "dual": {}}})
    removed = {"tag": "p", "attrs": {"data-pid": "03-p9"}, "children": [
        {"text": "Some prose right before "}, {"text": " and prose right after."}]}
    paragraphs = {"removed": removed,
                  "shipped": paragraph(tree(rendered["shipped"])),
                  "dual": paragraph(tree(rendered["dual"])),
                  "unrendered": paragraph([{"text": "m_{x}"}])}
    base = "Some prose right before  and prose right after."
    probe = [base.index("prose right after"), base.index("prose right after") + 17]
    out = run_node(tmp_path / "b", BLOCK_TEXT, {"paragraphs": paragraphs, "probe": probe})
    for name in ("removed", "shipped", "dual", "unrendered"):
        assert out[name]["text"] == base, name
        for pollutant in ("katex-mathml", "annotation", "x-tex", "m_{x}"):
            assert pollutant not in out[name]["text"]
        assert out[name]["anchor"] == out["removed"]["anchor"]


def test_selection_anchoring(tmp_path):
    dup = "the rate rises. Then the rate rises again."
    second = dup.rindex("the rate rises")
    math_para = {"tag": "p", "attrs": {"data-pid": "03-p9"}, "children": [
        {"text": "Some prose right before ", "id": "before"},
        {"tag": "span", "attrs": {"class": "math"}, "children": [
            {"tag": "span", "attrs": {"class": "katex-html", "aria-hidden": "true"},
             "children": [{"text": "m_{x}", "id": "math"}]}]},
        {"text": " and prose right after.", "id": "after"}]}
    scenarios = {
        "repeated-phrase": {"paragraph": {"tag": "p", "attrs": {"data-pid": "03-p9"},
                                          "children": [{"text": dup, "id": "only"}]},
                            "start": ["only", second], "end": ["only", second + 14]},
        "math-only": {"paragraph": math_para, "start": ["math", 0], "end": ["math", 5]},
        "starts-in-math": {"paragraph": math_para, "start": ["math", 0], "end": ["after", 5]},
        "spans-math": {"paragraph": math_para, "start": ["before", 5], "end": ["after", 10]},
    }
    out = run_node(tmp_path, SELECTION, scenarios)
    rep = out["repeated-phrase"]
    assert rep["anchor"]["quote"] == "the rate rises"
    assert "Then " in rep["anchor"]["prefix"]
    assert rep["key"] == [9, second]
    for name in ("math-only", "starts-in-math"):
        assert out[name]["anchor"] == {"pid": "03-p9", "quote": "", "prefix": "", "suffix": ""}
        assert out[name]["key"] == [9, -1]
    spans = out["spans-math"]["anchor"]["quote"]
    assert spans == "prose right before  and prose"
    assert "m_{x}" not in spans


def test_view_contract_and_styles():
    js = (REVIEWER_STATIC / "view.js").read_text(encoding="utf-8")
    for member in ("async render(", "threadTargets(", "locate(", "orderKey(",
                   "selectionAnchor(", "reveal("):
        assert member in js, member
    assert "export default view" in js
    css = (REVIEWER_STATIC / "view.css").read_text(encoding="utf-8")
    panes = re.search(r"\.reviewer \.toc, \.reviewer \.doc \{([^}]*)\}", css)
    assert panes and "overflow-y: auto" in panes.group(1)
    assert "@media (max-width: 1100px)" in css


def test_view_assets_are_served(example_project):
    ctx = load_context(example_project)
    with running_server(ctx) as port:
        for name, ctype in (("view.js", "text/javascript"), ("text.js", "text/javascript"),
                            ("view.css", "text/css")):
            status, headers, _ = raw_request(port, "GET", "/modules/reviewer/" + name)
            assert status == 200 and headers["Content-Type"].startswith(ctype)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `python -m pytest tests/test_web_reviewer.py`
Expected: FAIL — `text.js` / `view.js` / `view.css` do not exist.

- [ ] **Step 3: Create `src/lectern/modules/reviewer/static/text.js`**

```js
/* DOM <-> plain text for the reviewer's text blocks. Offsets are computed over exactly the
   text the server's Block.text holds: the block's text nodes, excluding math. span.math is
   skipped whole (rendered or not), and so are .katex-mathml and any aria-hidden subtree, as
   defence in depth should the KaTeX output option ever change. */
import { makeAnchor, pidOrdinal } from "../../web/anchors.js";

export function blockText(el) {
  const walker = document.createTreeWalker(
    el, NodeFilter.SHOW_ELEMENT | NodeFilter.SHOW_TEXT,
    { acceptNode(node) {
        if (node.nodeType === 1) {
          if (node.classList.contains("math")) return NodeFilter.FILTER_REJECT;
          if (node.classList.contains("katex-mathml")) return NodeFilter.FILTER_REJECT;
          if (node.hasAttribute("aria-hidden")) return NodeFilter.FILTER_REJECT;
          return NodeFilter.FILTER_SKIP;
        }
        return NodeFilter.FILTER_ACCEPT;
      } });
  const parts = [], nodes = [];
  let offset = 0, node;
  while ((node = walker.nextNode())) {
    nodes.push({ node: node, start: offset });
    parts.push(node.nodeValue);
    offset += node.nodeValue.length;
  }
  return { text: parts.join(""), nodes: nodes };
}

export function rangeFor(el, start, end) {
  const info = blockText(el);
  const range = document.createRange();
  let set = false;
  for (const n of info.nodes) {
    const len = n.node.nodeValue.length;
    if (!set && start >= n.start && start <= n.start + len) {
      range.setStart(n.node, start - n.start);
      set = true;
    }
    if (set && end >= n.start && end <= n.start + len) {
      range.setEnd(n.node, end - n.start);
      return range;
    }
  }
  return null;
}

/* [start, end) of a Range in blockText() coordinates, found by locating the range's own
   start and end containers among the walked nodes -- never by searching for the selected
   string, which would bind to the first occurrence of a repeated phrase and could never
   match across math. null when either end sits inside math (no walked node hosts it) or the
   span is empty. */
export function offsetsFromRange(info, range) {
  let start = -1, end = -1;
  for (const n of info.nodes) {
    if (start === -1 && n.node === range.startContainer) start = n.start + range.startOffset;
    if (n.node === range.endContainer) { end = n.start + range.endOffset; break; }
  }
  if (start === -1 || end === -1 || end <= start) return null;
  return { start: start, end: end };
}

export function sectionBlocks(sectionEl) {
  return [...sectionEl.querySelectorAll("[data-pid]")].map((el) => ({
    pid: el.dataset.pid, text: blockText(el).text, el: el,
  }));
}

/* The comment target for a selection: {block, range, anchor, key}, or null when the
   selection is collapsed or outside any [data-pid] block. A selection that cannot be placed
   as a span (it starts or ends inside math) becomes a whole-paragraph anchor: the user
   always gets a comment. */
export function anchorFromSelection(sel) {
  if (!sel || sel.isCollapsed) return null;
  let el = sel.anchorNode;
  while (el && el.nodeType !== 1) el = el.parentNode;
  const block = el && el.closest("[data-pid]");
  if (!block) return null;
  const range = sel.getRangeAt(0);
  const info = blockText(block);
  const offsets = offsetsFromRange(info, range);
  const pid = block.dataset.pid;
  if (!offsets) {
    return { block: block, range: range,
             anchor: { pid: pid, quote: "", prefix: "", suffix: "" },
             key: [pidOrdinal(pid), -1] };
  }
  return { block: block, range: range,
           anchor: makeAnchor(pid, info.text, offsets.start, offsets.end),
           key: [pidOrdinal(pid), offsets.start] };
}
```

- [ ] **Step 4: Create `src/lectern/modules/reviewer/static/view.js`**

```js
/* The reviewer view: every reviewer item on one page -- contents on the left, the document in
   the middle (collapsible items, typeset math, figure slots), threads in the shared panel. */
import { pidOrdinal, resolveAnchor, threadSortKey } from "../../web/anchors.js";
import { anchorFromSelection, rangeFor, sectionBlocks } from "./text.js";

function h(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

function esc(s) {
  return String(s).replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

/* caption_html comes from the server already escaped, with math and cites as spans. */
function figureHtml(f) {
  const caption = "<figcaption><b>Figure " + f.number + "</b> " + f.caption_html + "</figcaption>";
  if (f.kind === "file") {
    return '<figure class="figure" data-fid="' + esc(f.fid) + '"><img src="' + esc(f.src) +
      '" alt="' + esc(f.fid) + '">' + caption + "</figure>";
  }
  if (f.kind === "gallery") {
    const items = f.images.map((im) => '<figure class="gallery-item"><img src="' + esc(im.src) +
      '" alt="' + esc(im.name) + '"><figcaption class="filename">' + esc(im.name) +
      "</figcaption></figure>").join("");
    return '<figure class="figure gallery" data-fid="' + esc(f.fid) + '">' +
      '<div class="figure-gallery"><p class="gallery-note">Candidate plots found in this ' +
      "directory — the document has not yet named which one belongs here.</p>" + items +
      "</div>" + caption + "</figure>";
  }
  return '<figure class="figure placeholder' + (f.parsed ? "" : " unparsed") + '" data-fid="' +
    esc(f.fid) + '"><div class="figure-placeholder">Figure not yet made<span class="want">' +
    esc(f.wanted) + "</span></div>" + caption + "</figure>";
}

function ensureStylesheet(href) {
  if (document.querySelector('link[href="' + href + '"]')) return Promise.resolve();
  return new Promise((resolve) => {
    const link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = href;
    link.addEventListener("load", resolve, { once: true });
    link.addEventListener("error", resolve, { once: true });
    document.head.appendChild(link);
  });
}

function scrollsItself(el) {
  return el.scrollHeight > el.clientHeight && /(auto|scroll)/.test(getComputedStyle(el).overflowY);
}

const view = {
  ctx: null,
  el: null,
  items: [],
  blockCache: new Map(),

  async render(el, route, ctx) {
    this.ctx = ctx;
    this.el = el;
    this.blockCache = new Map();
    await ensureStylesheet("/modules/reviewer/view.css");
    const summaries = await ctx.api.get("/api/reviewer/items");
    this.items = await Promise.all(summaries.map(
      (s) => ctx.api.get("/api/reviewer/items/" + encodeURIComponent(s.id))));
    const badges = new Map(summaries.map((s) => [s.id, s.badges || []]));

    const wrap = h("div", "reviewer");
    const toc = h("nav", "toc");
    toc.dataset.scrollKey = "toc";
    const list = h("ol");
    const doc = h("div", "doc");
    doc.dataset.scrollKey = "doc";
    doc.dataset.primaryPane = "";
    doc.tabIndex = -1;
    for (const item of this.items) {
      list.appendChild(this.tocEntry(item, badges.get(item.id) || []));
      doc.appendChild(this.renderItem(item));
    }
    toc.appendChild(list);
    const actions = h("div", "toc-actions");
    const expand = h("button", null, "expand all");
    expand.type = "button";
    expand.id = "expand-all";
    const collapse = h("button", null, "collapse all");
    collapse.type = "button";
    collapse.id = "collapse-all";
    actions.append(expand, collapse);
    toc.appendChild(actions);
    wrap.append(toc, doc);
    el.appendChild(wrap);

    // Math first: KaTeX rewrites the DOM, and anchoring must see the final text.
    ctx.renderMath(doc);
    this.wireCollapse();
    this.wireDblclick(doc);
    await ctx.imagesSettled(doc);
    if (route.item) this.scrollToItem(route.item, false);
  },

  tocEntry(item, badges) {
    const li = h("li");
    const a = h("a");
    a.href = this.ctx.link(item.address);
    a.dataset.item = item.id;
    a.append(h("span", "toc-id", item.id), " ", h("span", "toc-title", item.title));
    const open = badges.find((b) => b.kind === "open-threads");
    if (open && open.count) a.appendChild(h("span", "count", String(open.count)));
    // replaceState, not a hash change: the page stays rendered, the URL still bookmarks.
    a.addEventListener("click", (ev) => {
      ev.preventDefault();
      this.scrollToItem(item.id, true);
      history.replaceState(null, "", this.ctx.link(item.address));
    });
    li.appendChild(a);
    return li;
  },

  renderItem(item) {
    const sec = h("section", "doc-item" + (item.stub ? " stub" : ""));
    sec.id = "item-" + item.id;
    sec.dataset.address = item.address;
    sec.dataset.item = item.id;
    const head = h("header", "item-head");
    const title = h("h2");
    title.append(h("span", "item-id", item.id), " ", h("span", "item-title", item.title));
    head.appendChild(title);
    const meta = item.meta || {};
    if (meta.status) {
      const pill = h("span", "pill", meta.status);
      pill.dataset.status = meta.status;
      head.appendChild(pill);
    }
    head.appendChild(h("span", "touched", meta.touched || "—"));
    if (meta.owner) {
      const owner = h("span", "owner", meta.owner);
      owner.title = meta.owner;
      head.appendChild(owner);
    }
    for (const link of meta.links || []) {
      const a = h("a", "meta-link", link.label);
      a.href = link.href;
      a.target = "_blank";
      a.rel = "noopener";
      head.appendChild(a);
    }
    sec.appendChild(head);
    if (item.stub) {
      sec.appendChild(h("p", "stub-note", "Not drafted yet."));
      return sec;
    }
    // Figures go after the block that first refers to them; the rest at the end, in order.
    const after = new Map();
    const tail = [];
    for (const f of item.figures) {
      if (f.after_pid) {
        if (!after.has(f.after_pid)) after.set(f.after_pid, []);
        after.get(f.after_pid).push(f);
      } else {
        tail.push(f);
      }
    }
    let html = "";
    for (const b of item.blocks) {
      html += b.html;
      for (const f of after.get(b.pid) || []) html += figureHtml(f);
    }
    for (const f of tail) html += figureHtml(f);
    const prose = h("div", "prose");
    prose.innerHTML = html;
    sec.appendChild(prose);
    return sec;
  },

  /* ------------------------------------------------------------ collapse */

  collapsedKey() {
    return this.ctx.storageKey("reviewer:collapsed");
  },

  collapsedSet() {
    try { return new Set(JSON.parse(localStorage.getItem(this.collapsedKey()) || "[]")); }
    catch (e) { return new Set(); }
  },

  saveCollapsed(set) {
    try { localStorage.setItem(this.collapsedKey(), JSON.stringify([...set])); }
    catch (e) { /* storage unavailable */ }
  },

  setCollapsed(sec, on) {
    sec.classList.toggle("collapsed", on);
    const set = this.collapsedSet();
    if (on) set.add(sec.dataset.item); else set.delete(sec.dataset.item);
    this.saveCollapsed(set);
  },

  wireCollapse() {
    const collapsed = this.collapsedSet();
    this.el.querySelectorAll("section.doc-item").forEach((sec) => {
      if (collapsed.has(sec.dataset.item) || sec.classList.contains("stub")) {
        sec.classList.add("collapsed");
      }
      sec.querySelector(".item-head").addEventListener("click", (ev) => {
        if (ev.target.closest("a")) return;
        this.setCollapsed(sec, !sec.classList.contains("collapsed"));
      });
    });
    this.el.querySelector("#expand-all").addEventListener("click", () => {
      this.el.querySelectorAll("section.doc-item").forEach((s) => s.classList.remove("collapsed"));
      this.saveCollapsed(new Set());
    });
    this.el.querySelector("#collapse-all").addEventListener("click", () => {
      const set = new Set();
      this.el.querySelectorAll("section.doc-item").forEach((s) => {
        s.classList.add("collapsed");
        set.add(s.dataset.item);
      });
      this.saveCollapsed(set);
    });
  },

  /* A double-click on a paragraph (nothing else) comments on the whole paragraph. A browser
     selects the double-clicked word first, so drop that selection. An open draft with typed
     text wins: the double-click was most likely to copy a word, so touch nothing. */
  wireDblclick(doc) {
    doc.addEventListener("dblclick", (ev) => {
      const panel = this.ctx.panel;
      if (panel.hasTypedDraft()) return;
      const sel = window.getSelection();
      if (sel && sel.removeAllRanges) sel.removeAllRanges();
      panel.hideButton();
      if (ev.target.closest(".hl")) return;
      const block = ev.target.closest(".prose [data-pid]");
      const sec = block && block.closest("section.doc-item");
      if (!block || !sec) return;
      const pid = block.dataset.pid;
      panel.openDraft({ address: sec.dataset.address,
                        anchor: { pid: pid, quote: "", prefix: "", suffix: "" },
                        key: [pidOrdinal(pid), -1] });
    });
  },

  section(address) {
    return this.el && this.el.querySelector(
      'section.doc-item[data-address="' + CSS.escape(address) + '"]');
  },

  scrollToItem(itemId, smooth) {
    const sec = this.el.querySelector("#item-" + CSS.escape(itemId));
    const pane = this.el.querySelector(".doc");
    if (!sec || !pane) return;
    const behavior = smooth ? "smooth" : "instant";
    if (scrollsItself(pane)) {
      const top = sec.getBoundingClientRect().top - pane.getBoundingClientRect().top +
        pane.scrollTop - 24;
      pane.scrollTo({ top: Math.max(0, top), behavior: behavior });
    } else {
      window.scrollTo({ top: Math.max(0, sec.getBoundingClientRect().top + window.scrollY - 24),
                        behavior: behavior });
    }
  },

  /* ------------------------------------------------------------ view contract */

  threadTargets(route) {
    return this.items.map((item) => ({ address: item.address, title: item.id + " " + item.title }));
  },

  blocks(address) {
    if (!this.blockCache.has(address)) {
      const sec = this.section(address);
      this.blockCache.set(address, sec ? sectionBlocks(sec) : []);
    }
    return this.blockCache.get(address);
  },

  /* Where a thread's anchor points: a Range to paint for span statuses, else the element to
     scroll to -- the pid's block for paragraph-level and orphaned anchors (the pid is a
     hint), the item head when even that is gone or there is no anchor. */
  locate(anchor, address) {
    const sec = this.section(address);
    if (!sec) return null;
    const head = sec.querySelector(".item-head");
    const blocks = this.blocks(address);
    const blockOf = (pid) => (pid && blocks.find((b) => b.pid === pid)) || null;
    anchor = anchor || {};
    if (!anchor.quote) {
      const b = blockOf(anchor.pid);
      return { status: anchor.pid ? (b ? "block" : "orphan") : null, res: null, range: null,
               target: b ? b.el : head };
    }
    const res = resolveAnchor(anchor, blocks);
    if (res.status === "orphan" || !res.pid) {
      const b = blockOf(anchor.pid);
      return { status: "orphan", res: res, range: null, target: b ? b.el : head };
    }
    const block = blockOf(res.pid);
    const range = rangeFor(block.el, res.start, res.end);
    if (!range) {
      const b = blockOf(anchor.pid);
      return { status: "orphan", res: null, range: null, target: b ? b.el : head };
    }
    return { status: res.status, res: res, range: range, target: block.el };
  },

  orderKey(thread, loc) {
    return threadSortKey(loc ? loc.res : null, thread.anchor || {});
  },

  selectionAnchor() {
    const s = anchorFromSelection(window.getSelection());
    if (!s) return null;
    const sec = s.block.closest("section.doc-item");
    if (!sec || !this.el || !this.el.contains(sec)) return null;
    // Clone: the selection's range is live and the next click can change it.
    return { target: { address: sec.dataset.address, anchor: s.anchor, key: s.key },
             range: s.range.cloneRange ? s.range.cloneRange() : s.range };
  },

  reveal(address) {
    const sec = this.section(address);
    if (sec && sec.classList.contains("collapsed")) this.setCollapsed(sec, false);
  },
};

export default view;
```

- [ ] **Step 5: Create `src/lectern/modules/reviewer/static/view.css`**

Ported from the document half of `REF/site/assets/review/app.css` (`.sec` → `.doc-item`,
`.sec-head` → `.item-head`, `.oq` → `.meta-link`, `--direct` → `--accent`, `--reflected` →
`--accent-2`); the site-card overrides the reference needed are gone because lectern has no
competing `.prose` rule.

```css
/* The reviewer view: contents | document, each scrolling on its own inside the shell's view. */
.reviewer {
  display: grid;
  grid-template-columns: 220px minmax(0, 1fr);
  column-gap: 32px;
  height: 100%;
  min-height: 0;
}
.reviewer .toc, .reviewer .doc {
  min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 24px 0;
}
.reviewer .toc { font-size: 13px; }
.toc ol { list-style: none; margin: 0; padding: 0; }
.toc a {
  display: block; padding: 5px 8px; border-radius: 5px;
  color: var(--ink-soft); text-decoration: none;
}
.toc a:hover { background: var(--panel); color: var(--ink); }
.toc .toc-id { color: var(--ink-dim); font-variant-numeric: tabular-nums; }
.toc .count { float: right; color: var(--accent-2); font-variant-numeric: tabular-nums; }
.toc-actions { margin-top: 14px; display: flex; gap: 6px; }
.toc-actions button {
  font: inherit; font-size: 12px; padding: 4px 8px; cursor: pointer;
  background: var(--panel); color: var(--ink-soft);
  border: 1px solid var(--line); border-radius: 5px;
}

.doc-item { margin-bottom: 44px; }
.doc-item.stub { opacity: .78; }
.item-head {
  display: flex; align-items: baseline; gap: 10px; flex-wrap: wrap;
  padding-bottom: 8px; margin-bottom: 18px;
  border-bottom: 1px solid var(--line);
  cursor: pointer;
}
.item-head h2 { font: 600 20px/1.3 var(--sans); margin: 0; flex: 1 1 auto; }
.item-head .item-title { font-weight: 400; color: var(--ink-soft); }
.item-head.flash { animation: lectern-flash-bg 1.2s ease-out; }
.pill {
  font-size: 11px; letter-spacing: .02em; padding: 2px 8px; border-radius: 999px;
  color: var(--accent-2); border: 1px solid var(--accent-2);
}
.touched { font-size: 12px; color: var(--ink-dim); font-variant-numeric: tabular-nums; }
.owner {
  font-size: 12px; color: var(--ink-dim); max-width: 22em;
  overflow: hidden; text-overflow: ellipsis; white-space: nowrap;
}
.meta-link {
  font-size: 11px; padding: 2px 7px; border-radius: 999px; text-decoration: none;
  color: var(--accent); border: 1px solid var(--accent);
}
.doc-item.collapsed .prose, .doc-item.collapsed .stub-note { display: none; }
.stub-note { color: var(--ink-dim); font-style: italic; }

.prose {
  font: 16.5px/1.72 var(--serif);
  max-width: 40em;
  text-align: justify;
  hyphens: auto;
}
.prose p { margin: 0 0 1.05em; }
.prose h2, .prose h3 { font: 600 16px/1.4 var(--sans); margin: 1.8em 0 .7em; letter-spacing: .01em; }
.prose ul, .prose ol { margin: 0 0 1.05em 1.2em; padding-left: 0; text-align: left; }
.prose table { border-collapse: collapse; font-size: 14px; text-align: left; margin: 0 0 1.05em; }
.prose th, .prose td { border: 1px solid var(--line); padding: 5px 9px; }
.prose hr { border: 0; border-top: 1px solid var(--line); margin: 26px 0; }
.cite { color: var(--ink-dim); font-size: .85em; vertical-align: .25em; }
.cite.todo { color: var(--warn); background: var(--warn-bg); border-radius: 3px; padding: 0 3px; }
/* Unrendered LaTeX reads as source; KaTeX keeps the span and its class when it renders. */
.math { font-family: var(--mono); font-size: .93em; }
.math[data-display="1"] { display: block; margin: 1em 0; text-align: center; }

.figure { margin: 1.8em 0; max-width: 40em; }
.figure img { max-width: 100%; height: auto; display: block; border: 1px solid var(--line); border-radius: 4px; }
.figure figcaption { font: 13px/1.5 var(--sans); color: var(--ink-soft); margin-top: 8px; text-align: left; }
.figure-placeholder {
  display: flex; flex-direction: column; align-items: center; justify-content: center;
  gap: 6px; min-height: 130px; padding: 20px;
  border: 1px dashed var(--line); border-radius: 6px;
  background: var(--panel-2); color: var(--ink-dim); font: 13px/1.5 var(--sans);
}
.figure-placeholder .want { font-family: var(--mono); font-size: 11.5px; }
.figure.unparsed { outline: 1px solid var(--warn); }
/* A directory of candidate plots: shown as candidates, never as the chosen figure. */
.figure.gallery { max-width: 56em; }
.figure-gallery {
  display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 12px;
  padding: 16px; border: 1px dashed var(--line); border-radius: 6px; background: var(--panel-2);
}
.gallery-note { grid-column: 1 / -1; margin: 0 0 2px; font: italic 12.5px/1.5 var(--sans); color: var(--ink-dim); }
.gallery-item { margin: 0; display: flex; flex-direction: column; gap: 5px; }
.gallery-item img { max-width: 100%; height: auto; display: block; opacity: .82; border: 1px solid var(--line); border-radius: 4px; }
.gallery-item .filename { font: 11px/1.4 var(--mono); color: var(--ink-dim); text-align: center; word-break: break-all; }

@media (max-width: 1100px) {
  .reviewer { grid-template-columns: minmax(0, 1fr); height: auto; }
  .reviewer .toc, .reviewer .doc { overflow: visible; padding: 0; }
}
```

- [ ] **Step 6: Delete the placeholder and run the tests**

```bash
cd C:/Users/17146/Code/lectern
git rm -q src/lectern/modules/reviewer/static/.gitkeep
python -m pytest
```

Expected: all pass, 0 failed (Task 14's `test_no_script_calls_scroll_into_view` now also covers `view.js` and `text.js`).

- [ ] **Step 7: Commit**

```bash
cd C:/Users/17146/Code/lectern
git add src/lectern/modules/reviewer/static tests/test_web_reviewer.py
git commit -m "Add the reviewer view: text layer, page rendering and styles

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 17: End-to-end browser check (the parity gate)

Ports `REF/tools/review_browser_check.py` and `REF/tools/review_browser_check.js` (18 checks)
to lectern's DOM. The harness copies a project to a temp directory, adds synthetic anchored
threads to a primary and a secondary item (three spread through the primary plus an orphan and
a paragraph-level one; three in the secondary, the last approved so it renders resolved),
serves it in-process and drives headless Edge over the DevTools protocol. P1 is not done until
this prints 18 `PASS` lines and `OK` against the example project.

Selector translation used throughout (reference → lectern): `main.doc` → `.doc`;
`aside.gutter` → `#thread-panel`; `section.sec[data-section=N]` → `section.doc-item[data-item=N]`;
`.sec-head` → `.item-head`; `.gutter-group[data-section=N]` → `.thread-group[data-address="reviewer/N"]`;
`.review-thread` → `.thread`; `hl.dataset.thread "N:i"` → `hl.dataset.threadId`;
`draft.dataset.section` → `draft.dataset.address`; posted `section` → posted `target`;
`s07-p5` → `<primary>-p5`; `#sec-02` → `#/reviewer/<secondary>`; `document.body` grid → `#app` grid.
After every navigation the check waits for `document.body.dataset.ready === "1"`.

**Files:**
- Create: `tests/browser/run_check.py`, `tests/browser/check.js` (`AGENTS.md` already names the command, from Task 1)

**Interfaces:**
- Consumes: `load_config`, `load_context(start, roots_override=...)`, `ThreadService.target/create/reply`, `ReviewerModule.item()["blocks"]`, `threads.anchors.make_anchor`, `http.server.make_server`; the DOM contracts of Tasks 14–16.
- Produces: `python tests/browser/run_check.py [--project DIR --copy PATH... --primary ID --secondary ID] [--out DIR] [--keep]` → exit 0 and `OK` when all 18 checks pass; screenshots in `--out` (default `%TEMP%/lectern-browser-check`). Environment variable `CHECK_BROWSER` overrides the browser path. Tasks 18–20 run it against the adopting project.

- [ ] **Step 1: Create `tests/browser/run_check.py`**

```python
#!/usr/bin/env python
"""End-to-end browser check of the reviewer view and the shared thread panel.

    python tests/browser/run_check.py [--out DIR] [--keep]
    python tests/browser/run_check.py --project DIR --copy PATH [PATH ...] \\
        --primary ID --secondary ID

Copies a project into a temp directory -- by default the example project, whole; with
--project, its config plus the --copy paths, with every [roots] entry still pointing at the
original project so figures resolve -- adds synthetic anchored threads to two reviewer items,
serves the copy on 127.0.0.1 and drives headless Edge/Chrome through check.js. Never writes to
the original project. Needs node 22+ and Edge or Chrome (CHECK_BROWSER overrides the path).
"""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

from lectern.config import CONFIG_FILENAME, load_config
from lectern.context import load_context
from lectern.http.server import make_server
from lectern.threads.anchors import make_anchor

HERE = Path(__file__).resolve().parent
EXAMPLE = HERE.parent / "fixtures" / "example-project"

# Plain prose only: rendered math contributes no text in the browser.
SAFE_QUOTE = re.compile(r"[A-Za-z0-9 ,.;:()'-]{40}")
ORPHAN_QUOTE = "xyzzy no such text anywhere in this document xyzzy"


def quotable(text):
    """(start, end) of a 40-char plain window occurring exactly once in text, or None."""
    m = SAFE_QUOTE.search(text)
    if not m or text.count(m.group(0)) != 1:
        return None
    return m.start(), m.end()


def add_thread(ctx, address, anchor, n, author):
    sha = ctx.threads.target(address)["sha"]
    return ctx.threads.create(address, author=author, sha=sha, anchor=anchor,
                              text=f"Fixture thread {n} (browser check; not a real comment).")


def build_threads(ctx, primary, secondary):
    author = ctx.config.reviewer.key
    module = ctx.module("reviewer")
    n = 0
    for item_id in (primary, secondary):
        address = f"reviewer/{item_id}"
        blocks = module.item(item_id)["blocks"]
        cands = [(b, q) for b in blocks if b["tag"] == "p"
                 for q in [quotable(b["text"])] if q]
        if len(cands) < 3:
            raise SystemExit(f"fixture: {address} has fewer than 3 plain paragraphs")
        if item_id == primary:
            chosen = [cands[1], cands[len(cands) // 2], cands[-1]]
        else:
            chosen = [cands[0], cands[-1], cands[len(cands) // 2]]
        last = None
        for block, (start, end) in chosen:
            n += 1
            last = add_thread(ctx, address,
                              make_anchor(block["pid"], block["text"], start, end), n, author)
        if item_id == primary:
            n += 1
            add_thread(ctx, address, {"pid": f"{primary}-p5", "quote": ORPHAN_QUOTE,
                                      "prefix": "", "suffix": ""}, n, author)
            n += 1
            mid = cands[len(cands) // 3][0]
            add_thread(ctx, address, {"pid": mid["pid"], "quote": "", "prefix": "",
                                      "suffix": ""}, n, author)
        else:
            # Close the last one so the check also sees a resolved highlight (check l).
            ctx.threads.reply(last["thread_id"], author=author, sha=last["sha"],
                              verdict="approved")


def copy_project(source: Path, dest: Path, paths):
    if paths is None:
        shutil.copytree(source, dest)
        return None
    dest.mkdir(parents=True)
    shutil.copy2(source / CONFIG_FILENAME, dest / CONFIG_FILENAME)
    for rel in paths:
        src = source / rel
        if src.is_dir():
            shutil.copytree(src, dest / rel)
        else:
            (dest / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dest / rel)
    return dict(load_config(source / CONFIG_FILENAME).roots)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--project", type=Path, help="project to check (default: the example project)")
    ap.add_argument("--copy", nargs="+", default=None,
                    help="paths under --project to copy (default: the whole project)")
    ap.add_argument("--primary", default="03")
    ap.add_argument("--secondary", default="02")
    ap.add_argument("--out", default=str(Path(tempfile.gettempdir()) / "lectern-browser-check"),
                    help="screenshot directory (default: %(default)s)")
    ap.add_argument("--keep", action="store_true", help="keep the throwaway project")
    args = ap.parse_args(argv)
    if shutil.which("node") is None:
        print("node is not on PATH")
        return 2
    source = (args.project or EXAMPLE).resolve()
    tmp = Path(tempfile.mkdtemp(prefix="lectern-check-"))
    srv = None
    try:
        project = tmp / "project"
        roots_override = copy_project(source, project, args.copy)
        ctx = load_context(project, roots_override=roots_override)
        build_threads(ctx, args.primary, args.secondary)
        srv = make_server(ctx, port=0)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{srv.server_address[1]}/#/reviewer"
        print(f"fixture server {url}  project {project}", flush=True)
        print(f"screenshots -> {args.out}", flush=True)
        return subprocess.run(["node", str(HERE / "check.js"), url, args.out,
                               args.primary, args.secondary], timeout=600).returncode
    finally:
        if srv:
            srv.shutdown()
            srv.server_close()
        if args.keep:
            print(f"throwaway project kept at {tmp}")
        else:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 2: Create `tests/browser/check.js`**

```js
'use strict';
/* Headless-browser check of the reviewer view and the shared thread panel (gutter v2 and the
   fixes since). Drives Edge/Chrome over the DevTools protocol against a server that
   run_check.py started on a throwaway project; never point it at a real project -- checks
   (f), (n) and (o) open (and cancel) draft comments.

     (h) every thread group is in document order
     (a) the panel scrolls on its own to its last thread
     (b) clicking a highlight centres its card in the panel
     (c) clicking a card scrolls the document to its highlight
     (d) clicking a card in a collapsed item expands it and scrolls
     (e) the in-view marker follows the document, the panel stays put
     (f) a new comment opens in document order, focused and visible
     (j) an orphan card click scrolls to its pid hint
     (k) a paragraph-level card click scrolls to its paragraph
     (l) clicking a resolved highlight reveals its card
     (m) a drag-selection over a highlight does not move the panel; a plain click does
     (n) an open draft keeps its target and text, refuses a second draft, posts to its target
     (o) real mouse: drag-select, then click Comment
     (p) real mouse: clicking a card scrolls the document
     (i) pane positions survive a reload
     (i2) pane positions survive a reload with an item in the URL
     (g) under 1100 px: one column, a card click scrolls the window
     (no uncaught page errors)

     node check.js <url> <screenshot-dir> <primary-item> <secondary-item>          */
const { spawn } = require('child_process');
const fs = require('fs');
const os = require('os');
const path = require('path');

if (typeof WebSocket === 'undefined') {
  console.error('needs Node 22+ (global WebSocket)');
  process.exit(2);
}

const [url, outDir, primary, secondary] = process.argv.slice(2);
if (!url || !outDir || !primary || !secondary) {
  console.error('usage: node check.js <url> <screenshot-dir> <primary-item> <secondary-item>');
  process.exit(2);
}
const P = JSON.stringify(primary);
const S = JSON.stringify(secondary);
const sleep = ms => new Promise(r => setTimeout(r, ms));

function findBrowser() {
  return [process.env.CHECK_BROWSER,
    'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe',
    'C:/Program Files/Microsoft/Edge/Application/msedge.exe',
    'C:/Program Files/Google/Chrome/Application/chrome.exe',
    '/usr/bin/google-chrome', '/usr/bin/chromium', '/usr/bin/chromium-browser',
    '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  ].find(p => p && fs.existsSync(p));
}

async function launch() {
  const exe = findBrowser();
  if (!exe) throw new Error('no Edge/Chrome found; set CHECK_BROWSER');
  const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'lectern-check-'));
  const proc = spawn(exe, ['--headless=new', '--remote-debugging-port=0',
    '--user-data-dir=' + profile, '--window-size=1600,1000', '--no-first-run',
    '--no-default-browser-check', '--disable-extensions', 'about:blank'],
    { stdio: 'ignore' });
  // On any failure before we return, nothing else knows about the process or the profile.
  try {
    const portFile = path.join(profile, 'DevToolsActivePort');
    let port = '';
    for (let i = 0; i < 150 && !port; i++) {
      if (fs.existsSync(portFile)) port = fs.readFileSync(portFile, 'utf-8').split('\n')[0].trim();
      if (!port) await sleep(100);
    }
    if (!port) throw new Error('browser did not expose a DevTools port');
    const targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json();
    const pageTarget = targets.find(t => t.type === 'page');
    if (!pageTarget) throw new Error('no page target: ' + JSON.stringify(targets));
    return { proc, profile, wsUrl: pageTarget.webSocketDebuggerUrl };
  } catch (e) {
    proc.kill();
    try { fs.rmSync(profile, { recursive: true, force: true }); } catch (e2) { /* Windows locks */ }
    throw e;
  }
}

function connect(wsUrl) {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(wsUrl);
    let nextId = 0;
    const pending = new Map(), listeners = [];
    ws.onmessage = ev => {
      const msg = JSON.parse(ev.data);
      if (msg.id && pending.has(msg.id)) {
        const { res, rej } = pending.get(msg.id);
        pending.delete(msg.id);
        if (msg.error) rej(new Error(msg.error.message)); else res(msg.result);
      } else if (msg.method) {
        listeners.filter(l => l.method === msg.method).forEach(l => l.fn(msg.params));
      }
    };
    ws.onerror = reject;
    ws.onopen = () => resolve({
      send: (method, params = {}) => new Promise((res, rej) => {
        const id = ++nextId;
        pending.set(id, { res, rej });
        ws.send(JSON.stringify({ id, method, params }));
      }),
      on: (method, fn) => listeners.push({ method, fn }),
      close: () => ws.close(),
    });
  });
}

async function evaluate(cdp, expression) {
  const r = await cdp.send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true });
  if (r.exceptionDetails) {
    const ex = r.exceptionDetails.exception;
    throw new Error((ex && ex.description) || r.exceptionDetails.text);
  }
  return r.result.value;
}

async function shot(cdp, name) {
  const { data } = await cdp.send('Page.captureScreenshot', { format: 'png' });
  fs.writeFileSync(path.join(outDir, name), Buffer.from(data, 'base64'));
}

/* The shell sets body[data-ready="1"] once a route has rendered, threads included. */
async function waitReady(cdp) {
  for (let i = 0; i < 300; i++) {
    const ready = await evaluate(cdp, `!!document.body && document.body.dataset.ready === "1"`)
      .catch(() => false);
    if (ready) return;
    await sleep(100);
  }
  throw new Error('the page never became ready');
}

async function loadAndPrepare(cdp, trigger) {
  const loaded = new Promise(res => cdp.on('Page.loadEventFired', res));
  await trigger();
  await loaded;
  await waitReady(cdp);
  await sleep(300);
  await evaluate(cdp, HELPERS);
}

/* Page-side helpers, installed after every load. */
const HELPERS = `
window.__rc = {
  doc: document.querySelector('.doc'),
  gut: document.getElementById('thread-panel'),
  sleep: ms => new Promise(r => setTimeout(r, ms)),
  ord: pid => { const m = /-p(\\d+)$/.exec(pid || ''); return m ? +m[1] : Infinity; },
  frac(pane, el) {            // el's vertical centre within pane: 0 top .. 1 bottom
    const p = pane.getBoundingClientRect(), r = el.getBoundingClientRect();
    return ((r.top + r.height / 2) - p.top) / p.height;
  },
  visibleIn(pane, el) {
    const p = pane.getBoundingClientRect(), r = el.getBoundingClientRect();
    return r.height > 0 && r.bottom > p.top && r.top < p.bottom;
  },
  cardOf(hl) { return document.querySelector('.thread[data-thread-id="' + CSS.escape(hl.dataset.threadId) + '"]'); },
  hlsOf(card) { return [...document.querySelectorAll('.hl[data-thread-id="' + CSS.escape(card.dataset.threadId) + '"]')]; },
  sec(id) { return document.querySelector('section.doc-item[data-item="' + id + '"]'); },
  group(id) { return document.querySelector('.thread-group[data-address="reviewer/' + id + '"]'); },
  anchorOf(card) { try { return JSON.parse(card.dataset.anchor || '{}') || {}; } catch (e) { return {}; } },
  reset() { getSelection().removeAllRanges(); document.getElementById('expand-all').click(); },
};
true`;

/* [name, page-side async expression -> {ok, detail}, screenshot-after] */
const CHECKS = [
  ['(h) every thread group is in document order', `(async () => {
    const { ord, hlsOf, sleep, group, anchorOf } = __rc; __rc.reset(); await sleep(200);
    const bad = [];
    document.querySelectorAll('.thread-group').forEach(g => {
      const seq = [...g.querySelectorAll('.thread')].map(c => {
        const h = hlsOf(c)[0];
        return h ? ord(h.closest('[data-pid]').dataset.pid) : ord(anchorOf(c).pid);
      });
      if (!seq.every((v, i) => i === 0 || seq[i - 1] <= v))
        bad.push({ address: g.dataset.address, seq: seq.map(String) });
    });
    const primaryCards = group(${P}).querySelectorAll('.thread').length;
    return { ok: bad.length === 0 && primaryCards >= 5, detail: { bad, primaryCards } };
  })()`, null],

  ['(a) the panel scrolls on its own to its last thread', `(async () => {
    const { doc, gut, sleep, visibleIn } = __rc; __rc.reset(); await sleep(300);
    const cards = [...gut.querySelectorAll('.thread')].filter(c => !c.hidden);
    const last = cards[cards.length - 1], docBefore = doc.scrollTop;
    gut.scrollTop = gut.scrollHeight; await sleep(300);
    const detail = { cards: cards.length, scrollH: gut.scrollHeight, clientH: gut.clientHeight,
      lastVisible: visibleIn(gut, last), docMoved: doc.scrollTop !== docBefore, winY: window.scrollY };
    return { ok: detail.scrollH > detail.clientH + 50 && detail.lastVisible && !detail.docMoved
                 && detail.winY === 0, detail };
  })()`, 'a-panel-scrolled.png'],

  ['(b) clicking a highlight centres its card in the panel', `(async () => {
    const { doc, gut, sleep, frac, cardOf, visibleIn, sec } = __rc; __rc.reset();
    const hls = sec(${P}).querySelectorAll('.hl');
    const hl = hls[hls.length - 1];
    if (!hl) return { ok: false, detail: 'no primary highlight in the fixture' };
    const card = cardOf(hl);
    gut.scrollTop = 0; hl.scrollIntoView({ block: 'center' }); await sleep(300);
    const gutBefore = gut.scrollTop, docBefore = doc.scrollTop;
    hl.click(); await sleep(450);
    const flashed = card.classList.contains('flash');
    await sleep(800);
    const f = frac(gut, card);
    // At the scroll ceiling a card cannot be centred; then it must at least be visible.
    const atMax = Math.abs(gut.scrollTop - (gut.scrollHeight - gut.clientHeight)) < 2;
    const detail = { flashed, frac: +f.toFixed(2), atMax, gutBefore, gutAfter: gut.scrollTop,
                     docMoved: Math.abs(doc.scrollTop - docBefore) >= 2 };
    return { ok: flashed && gut.scrollTop !== gutBefore
                 && ((f > 0.3 && f < 0.7) || (atMax && visibleIn(gut, card)))
                 && !detail.docMoved, detail };
  })()`, 'b-highlight-click.png'],

  ['(c) clicking a card scrolls the document to its highlight', `(async () => {
    const { doc, gut, sleep, frac, hlsOf, group } = __rc; __rc.reset();
    const card = [...group(${S}).querySelectorAll('.thread')].find(c => !c.hidden && hlsOf(c).length);
    if (!card) return { ok: false, detail: 'no anchored secondary card in the fixture' };
    const hl = hlsOf(card)[0];
    doc.scrollTop = doc.scrollHeight; await sleep(300);
    const gutBefore = gut.scrollTop;
    card.querySelector('.thread-head').click(); await sleep(450);
    const flashed = hl.classList.contains('flash');
    await sleep(900);
    const f = frac(doc, hl);
    const detail = { flashed, frac: +f.toFixed(2), gutMoved: Math.abs(gut.scrollTop - gutBefore) >= 2 };
    return { ok: flashed && f > 0.3 && f < 0.7 && !detail.gutMoved, detail };
  })()`, 'c-card-click.png'],

  ['(d) clicking a card in a collapsed item expands it and scrolls', `(async () => {
    const { doc, sleep, visibleIn, hlsOf, sec, group } = __rc; __rc.reset(); await sleep(200);
    const s = sec(${P});
    s.querySelector('.item-head').click(); await sleep(200);
    const collapsedFirst = s.classList.contains('collapsed');
    const card = [...group(${P}).querySelectorAll('.thread')].find(c => !c.hidden && hlsOf(c).length);
    card.querySelector('.thread-head').click(); await sleep(1300);
    const detail = { collapsedFirst, expanded: !s.classList.contains('collapsed'),
                     hlVisible: visibleIn(doc, hlsOf(card)[0]) };
    return { ok: detail.collapsedFirst && detail.expanded && detail.hlVisible, detail };
  })()`, null],

  ['(e) the in-view marker follows the document, the panel stays put', `(async () => {
    const { doc, gut, sleep, hlsOf, group } = __rc; __rc.reset(); await sleep(200);
    const card = [...group(${P}).querySelectorAll('.thread')].find(c => !c.hidden && hlsOf(c).length);
    const gutBefore = gut.scrollTop;
    hlsOf(card)[0].scrollIntoView({ block: 'center' }); await sleep(400);
    const onWhenVisible = card.classList.contains('in-view');
    doc.scrollTop = 0; await sleep(400);
    const offWhenAway = !card.classList.contains('in-view');
    const detail = { onWhenVisible, offWhenAway, gutMoved: gut.scrollTop !== gutBefore };
    return { ok: onWhenVisible && offWhenAway && !detail.gutMoved, detail };
  })()`, null],

  ['(f) a new comment opens in document order, focused and visible', `(async () => {
    const { gut, sleep, visibleIn, ord, hlsOf, sec, anchorOf } = __rc; __rc.reset(); await sleep(200);
    const s = sec(${P});
    const hlOrds = [...s.querySelectorAll('.hl')].map(h => ord(h.closest('[data-pid]').dataset.pid));
    const lo = Math.min(...hlOrds), hi = Math.max(...hlOrds);
    const target = [...s.querySelectorAll('.prose > p[data-pid]')].find(p => {
      const o = ord(p.dataset.pid);
      return o > lo && o < hi && !p.querySelector('.hl, .math') && p.textContent.trim().length > 40;
    });
    if (!target) return { ok: false, detail: 'no plain paragraph between the primary highlights' };
    target.scrollIntoView({ block: 'center' }); await sleep(200);
    const tn = [...target.childNodes].find(n => n.nodeType === 3 && n.nodeValue.trim().length > 20);
    if (!tn) return { ok: false, detail: 'target paragraph has no leading text node' };
    const r = document.createRange(); r.setStart(tn, 0); r.setEnd(tn, 15);
    getSelection().removeAllRanges(); getSelection().addRange(r);
    document.dispatchEvent(new MouseEvent('mouseup', { bubbles: true }));
    const btn = document.getElementById('comment-button');
    const btnShown = !btn.hidden;
    const btnNearSel = Math.abs(btn.getBoundingClientRect().top - (r.getBoundingClientRect().bottom + 6)) < 3;
    btn.click(); await sleep(900);
    const draft = gut.querySelector('.thread.draft');
    if (!draft) return { ok: false, detail: { btnShown, btnNearSel, draft: 'none' } };
    const ordOf = c => {
      if (c === draft) return ord(target.dataset.pid);
      const h = hlsOf(c)[0];
      return h ? ord(h.closest('[data-pid]').dataset.pid) : ord(anchorOf(c).pid);
    };
    const seq = [...draft.closest('.thread-group').querySelectorAll('.thread')]
      .filter(c => !c.hidden).map(ordOf);
    const inOrder = seq.every((v, i) => i === 0 || seq[i - 1] <= v);
    const focused = document.activeElement === draft.querySelector('textarea');
    const visible = visibleIn(gut, draft);
    draft.querySelector('.cancel').click(); await sleep(100);   // NEVER Save
    const cancelled = !gut.querySelector('.thread.draft');
    const detail = { btnShown, btnNearSel, seq: seq.map(String), inOrder, focused, visible, cancelled };
    return { ok: btnShown && btnNearSel && inOrder && focused && visible && cancelled, detail };
  })()`, null],

  ['(j) an orphan card click scrolls to its pid hint', `(async () => {
    const { doc, sleep, visibleIn, group } = __rc; __rc.reset(); await sleep(200);
    const card = group(${P}).querySelector('.thread.orphan');
    if (!card) return { ok: false, detail: 'no orphan card in the fixture' };
    const target = document.querySelector('[data-pid="' + ${P} + '-p5"]');
    if (!target) return { ok: false, detail: 'no element for the orphan pid hint' };
    card.querySelector('.thread-head').click(); await sleep(450);
    const flashed = target.classList.contains('flash');
    await sleep(900);
    const detail = { flashed, visible: visibleIn(doc, target) };
    return { ok: flashed && detail.visible, detail };
  })()`, null],

  ['(k) a paragraph-level card click scrolls to its paragraph', `(async () => {
    const { doc, sleep, visibleIn, group, anchorOf } = __rc; __rc.reset(); await sleep(200);
    const card = [...group(${P}).querySelectorAll('.thread')].find(c => {
      if (c.classList.contains('draft')) return false;
      const a = anchorOf(c);
      return a && a.pid && !a.quote;
    });
    if (!card) return { ok: false, detail: 'no paragraph-level card in the fixture' };
    const target = document.querySelector('[data-pid="' + anchorOf(card).pid + '"]');
    if (!target) return { ok: false, detail: 'no paragraph element for ' + anchorOf(card).pid };
    card.querySelector('.thread-head').click(); await sleep(450);
    const flashed = target.classList.contains('flash');
    await sleep(900);
    const detail = { flashed, visible: visibleIn(doc, target) };
    return { ok: flashed && detail.visible, detail };
  })()`, null],

  ['(l) clicking a resolved highlight reveals its card', `(async () => {
    const { gut, sleep, visibleIn, cardOf, sec } = __rc; __rc.reset(); await sleep(200);
    const hl = sec(${S}).querySelector('.hl.resolved');
    if (!hl) return { ok: false, detail: 'no resolved highlight in the secondary item' };
    const card = cardOf(hl);
    if (!card) return { ok: false, detail: 'no card for the resolved highlight' };
    const hiddenBefore = card.hidden;
    hl.click(); await sleep(450);
    const flashed = card.classList.contains('flash');
    await sleep(900);
    const detail = { hiddenBefore, hiddenAfter: card.hidden, flashed, visible: visibleIn(gut, card) };
    return { ok: hiddenBefore === true && card.hidden === false && flashed && detail.visible, detail };
  })()`, null],

  ['(m) a drag-selection over a highlight does not move the panel (a plain click still does)', `(async () => {
    const { gut, sleep, sec } = __rc; __rc.reset(); await sleep(200);
    const hl = sec(${P}).querySelector('.hl');
    if (!hl) return { ok: false, detail: 'no primary highlight' };
    const tn = [...hl.childNodes].find(n => n.nodeType === 3 && n.nodeValue.length > 1);
    if (!tn) return { ok: false, detail: 'no text node inside the highlight' };
    const r = document.createRange();
    r.setStart(tn, 0); r.setEnd(tn, Math.min(2, tn.nodeValue.length));
    getSelection().removeAllRanges(); getSelection().addRange(r);
    gut.scrollTop = gut.scrollHeight; await sleep(200);
    const gutBefore = gut.scrollTop;
    hl.click(); await sleep(300);
    const gutAfterDrag = gut.scrollTop;
    const dragGuardOk = gutAfterDrag === gutBefore;
    getSelection().removeAllRanges();
    hl.click(); await sleep(450);
    const gutAfterPlain = gut.scrollTop;
    const positiveControlOk = gutAfterPlain !== gutAfterDrag;
    const detail = { gutBefore, gutAfterDrag, gutAfterPlain, dragGuardOk, positiveControlOk };
    return { ok: dragGuardOk && positiveControlOk, detail };
  })()`, null],

  ['(n) an open draft keeps its target, survives a stray dblclick, refuses a second draft, and posts to the right target', `(async () => {
    const { gut, sleep, sec } = __rc; __rc.reset(); await sleep(200);
    const plain = s => [...s.querySelectorAll('.prose > p[data-pid]')]
      .filter(p => !p.querySelector('.hl, .math') && p.textContent.trim().length > 40);
    const pP = plain(sec(${P}))[0];
    if (!pP) return { ok: false, detail: 'no plain primary paragraph' };
    const tnP = [...pP.childNodes].find(n => n.nodeType === 3 && n.nodeValue.trim().length > 20);
    if (!tnP) return { ok: false, detail: 'primary paragraph has no text node' };
    let r = document.createRange(); r.setStart(tnP, 0); r.setEnd(tnP, 15);
    getSelection().removeAllRanges(); getSelection().addRange(r);
    document.dispatchEvent(new MouseEvent('mouseup', { bubbles: true }));
    const btn = document.getElementById('comment-button');
    if (btn.hidden) return { ok: false, detail: 'comment button not shown for the primary selection' };
    btn.click(); await sleep(300);
    const draft = gut.querySelector('.thread.draft');
    if (!draft) return { ok: false, detail: 'draft did not open' };
    const typed = 'a note that must survive a stray selection';
    draft.querySelector('textarea').value = typed;
    const primaryAddress = 'reviewer/' + ${P};

    const pSs = plain(sec(${S}));
    if (!pSs.length) return { ok: false, detail: 'no plain secondary paragraph' };
    const tnS = [...pSs[0].childNodes].find(n => n.nodeType === 3 && n.nodeValue.trim().length > 20);
    if (!tnS) return { ok: false, detail: 'secondary paragraph has no text node' };
    r = document.createRange(); r.setStart(tnS, 0); r.setEnd(tnS, 12);
    getSelection().removeAllRanges(); getSelection().addRange(r);
    document.dispatchEvent(new MouseEvent('mouseup', { bubbles: true }));   // replaces the pending target

    const pS2 = pSs.length > 1 ? pSs[1] : pSs[0];
    pS2.dispatchEvent(new MouseEvent('dblclick', { bubbles: true }));
    await sleep(200);
    const afterDblclick = gut.querySelectorAll('.thread.draft');
    const dc = afterDblclick.length === 1 ? afterDblclick[0] : null;
    const dblclickOk = afterDblclick.length === 1 &&
      !!(dc && dc.closest('.thread-group[data-address="' + primaryAddress + '"]')) &&
      dc.querySelector('textarea').value === typed &&
      dc.dataset.address === primaryAddress && dc.dataset.targetPid === pP.dataset.pid &&
      !document.querySelector('.toast');

    getSelection().removeAllRanges(); getSelection().addRange(r);
    document.dispatchEvent(new MouseEvent('mouseup', { bubbles: true }));
    if (btn.hidden) return { ok: false, detail: 'comment button not shown for the second secondary selection' };
    btn.click(); await sleep(200);
    const afterButton = gut.querySelectorAll('.thread.draft');
    const only = afterButton.length === 1 ? afterButton[0] : null;
    const toastEl = document.querySelector('.toast');
    const refusalOk = afterButton.length === 1 &&
      !!(only && only.closest('.thread-group[data-address="' + primaryAddress + '"]')) &&
      only.querySelector('textarea').value === typed &&
      only.dataset.address === primaryAddress && only.dataset.targetPid === pP.dataset.pid &&
      !!toastEl && toastEl.textContent === 'Finish or cancel the open comment first.';

    const detail = { dblclickOk, afterDblclickCount: afterDblclick.length, refusalOk,
      afterButtonCount: afterButton.length, toastText: toastEl ? toastEl.textContent : null,
      expectedPid: pP.dataset.pid };
    if (!only) return { ok: false, detail };

    // Save with a stubbed fetch answering 409: the post body must name the draft's own target,
    // and the page must not reload (never navigate away mid-check, never write).
    const realFetch = window.fetch;
    let posted = null;
    window.fetch = function (u, init) {
      posted = JSON.parse(init.body);
      return Promise.resolve({ status: 409, ok: false, json: function () { return Promise.resolve({}); } });
    };
    only.querySelector('.save').click();
    await sleep(200);
    window.fetch = realFetch;
    only.querySelector('.cancel').click();
    detail.posted = posted;
    const postOk = !!posted && posted.target === primaryAddress && posted.anchor.pid === pP.dataset.pid;
    return { ok: dblclickOk && refusalOk && postOk, detail };
  })()`, null],
];

/* (g) runs after the viewport is narrowed. */
const NARROW_CHECK = ['(g) under 1100 px: one column, a card click scrolls the window', `(async () => {
  const { gut, sleep, hlsOf } = __rc; __rc.reset(); await sleep(300);
  const cols = getComputedStyle(document.getElementById('app')).gridTemplateColumns.split(' ').length;
  const gutOverflow = getComputedStyle(gut).overflowY;
  window.scrollTo({ top: document.body.scrollHeight, behavior: 'instant' }); await sleep(200);
  const card = [...gut.querySelectorAll('.thread')].find(c => !c.hidden && hlsOf(c).length);
  card.querySelector('.thread-head').click(); await sleep(1300);
  const r = hlsOf(card)[0].getBoundingClientRect();
  const detail = { cols, gutOverflow, hlInViewport: r.top >= 0 && r.bottom <= innerHeight };
  return { ok: cols === 1 && gutOverflow === 'visible' && detail.hlInViewport, detail };
})()`, 'g-narrow.png'];

/* Real input via Input.dispatchMouseEvent: a script .click() skips mousedown/mouseup, and a
   real mousedown on a button collapses the text selection unless the page prevents it. */
async function checkRealMouseComment(cdp, report) {
  const name = '(o) real mouse: drag-select, then click Comment';
  try {
    await evaluate(cdp, `(async () => { __rc.reset(); await __rc.sleep(200); })()`);
    const coords = await evaluate(cdp, `(() => {
      const p = [...__rc.sec(${P}).querySelectorAll('.prose > p[data-pid]')]
        .find(el => !el.querySelector('.hl, .math') && el.textContent.trim().length > 40);
      if (!p) return null;
      p.scrollIntoView({ block: 'center' });
      const tn = [...p.childNodes].find(n => n.nodeType === 3 && n.nodeValue.trim().length > 30);
      if (!tn) return null;
      const r1 = document.createRange(); r1.setStart(tn, 0); r1.setEnd(tn, 1);
      const r2 = document.createRange(); r2.setStart(tn, 24); r2.setEnd(tn, 25);
      const b1 = r1.getBoundingClientRect(), b2 = r2.getBoundingClientRect();
      return { x1: b1.left + 1, y1: b1.top + b1.height / 2, x2: b2.right - 1, y2: b2.top + b2.height / 2 };
    })()`);
    if (!coords) { report(name, { ok: false, detail: 'no plain primary paragraph/text node' }); return; }
    await sleep(250);
    await cdp.send('Input.dispatchMouseEvent', { type: 'mousePressed', x: coords.x1, y: coords.y1, button: 'left', buttons: 1, clickCount: 1 });
    await cdp.send('Input.dispatchMouseEvent', { type: 'mouseMoved', x: coords.x2, y: coords.y2, button: 'left', buttons: 1 });
    await cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: coords.x2, y: coords.y2, button: 'left', buttons: 1, clickCount: 1 });
    await sleep(300);
    const btnRect = await evaluate(cdp, `(() => {
      const btn = document.getElementById('comment-button');
      if (btn.hidden) return null;
      const r = btn.getBoundingClientRect();
      return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
    })()`);
    if (!btnRect) { report(name, { ok: false, detail: 'comment button not shown after drag-select' }); return; }
    await cdp.send('Input.dispatchMouseEvent', { type: 'mousePressed', x: btnRect.x, y: btnRect.y, button: 'left', buttons: 1, clickCount: 1 });
    await cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: btnRect.x, y: btnRect.y, button: 'left', buttons: 0, clickCount: 1 });
    await sleep(400);
    const res = await evaluate(cdp, `(() => {
      const draft = document.querySelector('.thread.draft');
      if (!draft) return { ok: false, detail: 'no draft card opened' };
      const header = draft.querySelector('.thread-head').textContent;
      const quoteNonEmpty = header.indexOf('\\u00b7') !== -1;   // "¶N · “quote”" vs bare "¶N"
      const focused = document.activeElement === draft.querySelector('textarea');
      const detail = { header, quoteNonEmpty, focused };
      draft.querySelector('.cancel').click();
      return { ok: focused && quoteNonEmpty, detail };
    })()`);
    report(name, res);
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

async function checkRealMouseCardClick(cdp, report) {
  const name = '(p) real mouse: clicking a card scrolls the document';
  try {
    await evaluate(cdp, `(async () => { __rc.reset(); await __rc.sleep(200); })()`);
    const setup = await evaluate(cdp, `(() => {
      const { doc, gut, hlsOf, group } = __rc;
      const card = [...group(${S}).querySelectorAll('.thread')].find(c => !c.hidden && hlsOf(c).length);
      if (!card) return null;
      window.__rcCard = card;
      doc.scrollTop = doc.scrollHeight;
      card.scrollIntoView({ block: 'center' });   // real coordinates need it on screen
      const gutBefore = gut.scrollTop;
      const r = card.querySelector('.thread-head').getBoundingClientRect();
      return { x: r.left + r.width / 2, y: r.top + r.height / 2, gutBefore };
    })()`);
    if (!setup) { report(name, { ok: false, detail: 'no anchored secondary card in the fixture' }); return; }
    await sleep(300);
    await cdp.send('Input.dispatchMouseEvent', { type: 'mousePressed', x: setup.x, y: setup.y, button: 'left', buttons: 1, clickCount: 1 });
    await cdp.send('Input.dispatchMouseEvent', { type: 'mouseReleased', x: setup.x, y: setup.y, button: 'left', buttons: 0, clickCount: 1 });
    await sleep(450);
    const flashed = await evaluate(cdp, `__rc.hlsOf(window.__rcCard)[0].classList.contains('flash')`);
    await sleep(900);
    const res = await evaluate(cdp, `(() => {
      const { doc, gut, frac, hlsOf } = __rc;
      const f = frac(doc, hlsOf(window.__rcCard)[0]);
      return { detail: { frac: +f.toFixed(2), gutMoved: Math.abs(gut.scrollTop - (${setup.gutBefore})) >= 2 } };
    })()`);
    res.detail.flashed = flashed;
    res.ok = flashed && res.detail.frac > 0.3 && res.detail.frac < 0.7 && !res.detail.gutMoved;
    report(name, res);
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

/* The window never scrolls in the wide layout and Chromium restores only the window's scroll
   on reload, so the shell saves and restores every pane itself. */
async function checkReload(cdp, report, name, withItemInUrl) {
  try {
    await evaluate(cdp, `(async () => { __rc.reset(); await __rc.sleep(200); })()`);
    const before = await evaluate(cdp, `(() => {
      const { doc, gut } = __rc;
      if (${withItemInUrl}) history.replaceState(null, '', location.pathname + location.search + '#/reviewer/' + ${S});
      const toc = document.querySelector('nav.toc');
      doc.scrollTop = 3000; gut.scrollTop = 1500; if (toc) toc.scrollTop = 0;
      return { doc: doc.scrollTop, gut: gut.scrollTop, toc: toc ? toc.scrollTop : null, hash: location.hash };
    })()`);
    await loadAndPrepare(cdp, () => cdp.send('Page.reload', {}));
    const after = await evaluate(cdp, `(() => {
      const { doc, gut } = __rc;
      const toc = document.querySelector('nav.toc');
      return { doc: doc.scrollTop, gut: gut.scrollTop, toc: toc ? toc.scrollTop : null, hash: location.hash };
    })()`);
    const within = (a, b) => Math.abs(a - b) <= 2;
    const nonVacuous = before.doc > 100 && before.gut > 100;
    const ok = nonVacuous && within(after.doc, before.doc) && within(after.gut, before.gut) &&
      (before.toc === null || within(after.toc, before.toc));
    report(name, { ok, detail: { before, after } });
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

(async () => {
  fs.mkdirSync(outDir, { recursive: true });
  const { proc, profile, wsUrl } = await launch();
  let cdp, failures = 0;
  const pageErrors = [];
  const report = (name, res) => {
    console.log((res.ok ? 'PASS  ' : 'FAIL  ') + name + '  ' + JSON.stringify(res.detail));
    if (!res.ok) failures++;
  };
  const run = async ([name, expr, after]) => {
    let res;
    try { res = await evaluate(cdp, expr); } catch (e) { res = { ok: false, detail: String(e) }; }
    report(name, res);
    if (after) await shot(cdp, after);
  };
  try {
    cdp = await connect(wsUrl);
    cdp.on('Runtime.exceptionThrown', p => pageErrors.push(
      (p.exceptionDetails.exception && p.exceptionDetails.exception.description) ||
      p.exceptionDetails.text));
    await cdp.send('Page.enable');
    await cdp.send('Runtime.enable');
    await loadAndPrepare(cdp, () => cdp.send('Page.navigate', { url }));
    await shot(cdp, 'initial.png');
    for (const c of CHECKS) await run(c);
    await checkRealMouseComment(cdp, report);
    await checkRealMouseCardClick(cdp, report);
    await checkReload(cdp, report, '(i) pane positions survive a reload', false);
    await checkReload(cdp, report, '(i2) pane positions survive a reload with an item in the URL', true);

    await cdp.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: 'dark' }] });
    await sleep(300);
    await shot(cdp, 'dark.png');
    await cdp.send('Emulation.setEmulatedMedia', { features: [] });

    await cdp.send('Emulation.setDeviceMetricsOverride', { width: 1000, height: 900, deviceScaleFactor: 1, mobile: false });
    await sleep(400);
    await run(NARROW_CHECK);

    report('(no uncaught page errors)', { ok: pageErrors.length === 0, detail: pageErrors });
  } finally {
    if (cdp) cdp.close();
    proc.kill();
    await sleep(500);
    try { fs.rmSync(profile, { recursive: true, force: true }); } catch (e) { /* Windows locks */ }
  }
  console.log(failures ? failures + ' FAILURE(S)' : 'OK');
  process.exit(failures ? 1 : 0);
})().catch(e => { console.error(e); process.exit(2); });
```

Note on check (m): the reference measured the panel before clicking the highlight while the
panel was at the top, where the plain click's target could already be in view and the
positive control could fail by coincidence; scrolling the panel to its end first makes the
plain click always move it.

- [ ] **Step 3: Run the check against the example project**

```bash
cd C:/Users/17146/Code/lectern
python tests/browser/run_check.py
```

Expected: 18 lines starting `PASS` — `(h)`, `(a)`, `(b)`, `(c)`, `(d)`, `(e)`, `(f)`, `(j)`, `(k)`, `(l)`, `(m)`, `(n)`, `(o)`, `(p)`, `(i)`, `(i2)`, `(g)`, `(no uncaught page errors)` — then `OK`, exit code 0.

If a check fails, read its JSON detail and the screenshots in `%TEMP%/lectern-browser-check`, find the cause in `web/threads.js`, `web/shell.js`, `web/theme.css` or the reviewer's `static/` files (use superpowers:systematic-debugging), fix it there (never by weakening a check's assertion), re-run `python -m pytest`, and re-run this step until all 18 pass.

- [ ] **Step 4: Confirm the hermetic suite and the fixture are untouched**

```bash
cd C:/Users/17146/Code/lectern
python -m pytest
git status --short tests/fixtures
```

Expected: pytest all pass; `git status` prints nothing for `tests/fixtures` (the check only wrote to its temp copy).

- [ ] **Step 5: Commit**

```bash
cd C:/Users/17146/Code/lectern
git add tests/browser
git commit -m "Add the headless-browser end-to-end check (gutter v2 parity gate)

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Adoption (workspace repo)

Tasks 18–21 run in `C:/Users/17146/Code/reflected-air-showers-workspace` (below: `WS`) on its
branch `main`, and implement the adoption spec's "Mapping (P1)", "Adoption checks" and
"Switch-over". They are the only place paper-specific names appear. Stage only the files each
task names: `.claude/settings.local.json` and `.obsidian/workspace.json` carry unrelated
changes that must never be committed here. Do not touch `tools/build_site.py`, `state/`, or
anything under `site/` except the deletion in Task 21.

### Task 18: Workspace config, the paper plugin and LECTERN.md

**Files (in WS):**
- Create: `lectern.toml`, `.lectern/plugins/paper.py`
- Create (generated): `LECTERN.md`

**Interfaces:**
- Consumes: the installed `lectern` package (Tasks 1–17): `plugins.reader`, `plugins.read_options`, the `markdown-documents` reader options, the thread-store placeholders `{item}`/`{stem}`, `lectern init`, `lectern check`.
- Produces: reader `sections-table` (shape `document-meta`) with options `source` (default `state/sections.md`), `questions` (default `state/open-questions.md`), `question_href` (default `/files/project/site/open-questions.html#oq-{n}`); reviewer items `00`–`09` titled and ordered by `state/sections.md`, stubs `00`, `08`, `09`.

- [ ] **Step 1: Install lectern into the workspace's Python**

```bash
cd C:/Users/17146/Code/reflected-air-showers-workspace
python -m pip install -e C:/Users/17146/Code/lectern
python -c "import lectern; print(lectern.__file__)"
```

Expected: the last line is `C:\Users\17146\Code\lectern\src\lectern\__init__.py`.

- [ ] **Step 2: Write `WS/lectern.toml`**

```toml
[project]
title = "Reflected air showers paper"
plugins = ".lectern/plugins"

[people.RR]
name = "Ryan Rice-Smith"
role = "reviewer"

[people.CC]
name = "Claude"
role = "agent"

# Figure search order is the old review tool's: workspace, paper/figures/final, paper/code,
# paper. paper/ is a junction to a sibling repo outside the workspace; each root is contained
# on its own after resolving the junction.
[roots]
project = "."
final = "paper/figures/final"
code = "paper/code"
paper = "paper"

[modules.reviewer]
enabled = true
reader = "markdown-documents"
documents = "drafts/section-*.md"
exclude = ["drafts/*-review*.md", "drafts/section-claims-map.md"]
id_pattern = "^section-(?P<id>\\d{2})-"
figure_list_heading = "Figures and tables to embed"
drop_headings = ["Drafter notes"]

[modules.reviewer.meta]
reader = "sections-table"
source = "state/sections.md"
questions = "state/open-questions.md"

[modules.reviewer.threads]
live = "drafts/section-{item}-*-review.md"
archive = "drafts/section-{item}-*-review-archive.md"
create = "drafts/{stem}-review.md"
```

- [ ] **Step 3: Write `WS/.lectern/plugins/paper.py`**

Ports `section_meta()` and `_oqs_mentioning_section()` from `WS/tools/review_lib/page.py`.

```python
"""This workspace's lectern reader: reviewer section metadata from state/sections.md.

Each row `| NN | file | title | status | last touched | next-move owner |` describes section NN.
Linked OQs are the OQ-NN named in the row's status and next-move cells plus every OQ whose own
entry in state/open-questions.md names the section ("§NN" or "section NN"): the rule of the
old review tool (tools/review_lib/page.py, section_meta). Rows with no draft become stub items.
"""
from __future__ import annotations

import re

from lectern.plugins import read_options, reader

STATUS_WORDS = ("skeleton", "drafting", "draft-complete", "advisor-review", "revising", "final")
RE_ROW = re.compile(r"^\|\s*(\d{2})\s*\|(.*)$")
RE_OQ = re.compile(r"OQ-(\d+)")
RE_OQ_HEADER = re.compile(r"^### OQ-(\d+):", re.MULTILINE)
RE_SECTION_MENTION = re.compile(r"\bsection\s+0*(\d+)\b", re.IGNORECASE)


def _cells(line: str) -> list:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def _oqs_mentioning(num: str, register: str) -> set:
    headers = list(RE_OQ_HEADER.finditer(register))
    bounds = [m.start() for m in headers] + [len(register)]
    hits = set()
    for header, start, end in zip(headers, bounds, bounds[1:]):
        block = register[start:end]
        if f"§{num}" in block or any(m.group(1).zfill(2) == num
                                     for m in RE_SECTION_MENTION.finditer(block)):
            hits.add(header.group(1))
    return hits


@reader("sections-table", shape="document-meta")
class SectionsTable:
    OPTIONS = {
        "source": (str, "state/sections.md"),
        "questions": (str, "state/open-questions.md"),
        "question_href": (str, "/files/project/site/open-questions.html#oq-{n}"),
    }

    def __init__(self, ctx, options, where):
        opts = read_options(options, self.OPTIONS, where)
        self.where = where
        self.source = ctx.root / opts["source"]
        self.questions = ctx.root / opts["questions"]
        self.href = opts["question_href"]

    def entries(self) -> list:
        if not self.source.is_file():
            return []
        register = (self.questions.read_text(encoding="utf-8")
                    if self.questions.is_file() else "")
        out = []
        for line in self.source.read_text(encoding="utf-8").splitlines():
            if not RE_ROW.match(line):
                continue
            cells = _cells(line)
            if len(cells) < 6:
                continue
            num, _file, title, status, touched, nextmove = cells[:6]
            word = next((w for w in STATUS_WORDS if w in status.lower()), "skeleton")
            oqs = set(RE_OQ.findall(nextmove + " " + status)) | _oqs_mentioning(num, register)
            out.append({
                "id": num,
                "title": re.sub(r"[`*]", "", title),
                "status": word,
                "touched": touched.replace("—", "").strip(),
                "owner": nextmove.replace("**", "").strip(),
                "links": [{"label": f"OQ-{n}", "href": self.href.format(n=n)}
                          for n in sorted(oqs, key=int)],
            })
        return out

    def check(self) -> list:
        problems = []
        for key, path in (("source", self.source), ("questions", self.questions)):
            if not path.is_file():
                problems.append(f"{self.where}.{key}: {path} does not exist")
        return problems
```

- [ ] **Step 4: Validate**

```bash
cd C:/Users/17146/Code/reflected-air-showers-workspace
python -m lectern check
python -c "from lectern.context import load_context; ctx = load_context('.'); rv = ctx.module('reviewer'); print(rv.item_ids()); print([l['label'] for l in rv.item('07')['meta']['links']]); print(sorted(i['id'] for i in rv.items() if i['stub']))"
```

Expected: `OK`; then `['00', '01', '02', '03', '04', '05', '06', '07', '08', '09']`; then a list containing `'OQ-03'`, `'OQ-15'` and `'OQ-16'`; then `['00', '08', '09']`. If `check` lists problems, fix the config or the plugin (not lectern) and re-run.

- [ ] **Step 5: Generate the agent guide**

```bash
cd C:/Users/17146/Code/reflected-air-showers-workspace
python -m lectern init
python -m lectern threads --waiting-on CC
```

Expected: `lectern.toml exists; left unchanged`, `wrote LECTERN.md (generated from lectern.toml)`; the threads command exits 0 and prints either `no threads` or the threads CC owes. Read `LECTERN.md` once: its file map must name `drafts/section-*.md`, `drafts/section-{item}-*-review.md`, `drafts/section-{item}-*-review-archive.md` and `drafts/{stem}-review.md`.

- [ ] **Step 6: Commit**

```bash
cd C:/Users/17146/Code/reflected-air-showers-workspace
git add lectern.toml .lectern/plugins/paper.py LECTERN.md
git commit -m "Adopt lectern: config, sections-table reader, generated LECTERN.md

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 19: Adoption checks

Carries over the reference suite's assertions about this paper's real files
(`WS/tools/test_review_tool.py`: `test_lossless_roundtrip`, `test_fence_aware_headers`,
`test_fence_aware_entries`, `test_entries_and_resolution`, `test_figures`, `test_draft_model`,
`test_draft_frontmatter_and_void_tags`, `test_page`, `test_figures_containment`), now asserted
against lectern's parser, reader, module and server. The generic behaviour those tests also
covered lives in the lectern repo's pytest suite.

**Files (in WS):**
- Create: `tools/test_lectern_adoption.py`

**Interfaces:**
- Consumes: `lectern.threads.mdstore` (`parse`, `append_thread`, `VERDICT_RE`, `RESOLVED_NOTE_RE`), `lectern.context.load_context`, `lectern.check.check_project`, `lectern.http.server.make_server`.
- Produces: `python tools/test_lectern_adoption.py` → prints `<N> checks over <M> review files` then `OK` (exit 0), or the failures (exit 1).

- [ ] **Step 1: Write `WS/tools/test_lectern_adoption.py`**

```python
#!/usr/bin/env python
"""Adoption checks: lectern against this workspace's real drafts and review files.

    python tools/test_lectern_adoption.py

Workspace convention (like tools/test_site.py): counts checks, prints failures, exits non-zero
on any failure. Read-only; the one write check works on a temp copy.
"""
from __future__ import annotations

import http.client
import re
import shutil
import tempfile
import threading
from pathlib import Path

from lectern.check import check_project
from lectern.context import load_context
from lectern.http.server import make_server
from lectern.threads import mdstore

ROOT = Path(__file__).resolve().parent.parent
DRAFTS = ROOT / "drafts"
SPEAKERS = ["RR", "CC"]
TAG_RE = re.compile(r"<[^>]+>")

errors = []
checks = 0


def check(where, cond, msg):
    global checks
    checks += 1
    if not cond:
        errors.append(f"{where}: {msg}")


def review_files():
    return sorted(DRAFTS.glob("*-review*.md"))


def parsed(path):
    return mdstore.parse(path.read_bytes().decode("utf-8"), SPEAKERS,
                         archived=path.name.endswith("-archive.md"))


def test_lossless_roundtrip():
    """Byte-identical round trip, CRLF files included, plus an independent re-derivation of
    the '## ' headers (a separate fence scan) so wrong boundaries cannot hide behind it."""
    for path in review_files():
        data = path.read_bytes()
        tf = parsed(path)
        check(path.name, tf.serialize().encode("utf-8") == data,
              "parse -> serialize is not byte-identical")
        in_fence, headers = False, []
        for line in data.decode("utf-8").replace("\r\n", "\n").split("\n"):
            if line.strip().startswith(("```", "~~~")):
                in_fence = not in_fence
                continue
            m = re.match(r"^## (.*)$", line)
            if not in_fence and m:
                headers.append(m.group(1).strip())
        check(path.name, [t.header for t in tf.threads] == headers,
              "thread boundaries differ from an independent header scan")


def test_crlf_files_stay_crlf():
    crlf = [p for p in review_files() if b"\r\n" in p.read_bytes()]
    with tempfile.TemporaryDirectory() as td:
        for path in crlf:
            text = path.read_bytes().decode("utf-8")
            out = mdstore.append_thread(text, header="crlf check", anchor=None,
                                        body="line one\nline two", author="RR",
                                        speakers=SPEAKERS)
            copy = Path(td) / path.name
            copy.write_bytes(out.encode("utf-8"))
            data = copy.read_bytes()
            check(path.name, data.count(b"\n") == data.count(b"\r\n"),
                  "an append to a CRLF file introduced bare LF line endings")


def test_fence_aware_threads():
    for path in sorted(DRAFTS.glob("*-review.md")):
        tf = parsed(path)
        for t in tf.threads:
            check(path.name, not t.header.startswith("¶N, optional location hint"),
                  "the fenced format example parsed as a real thread")
            for e in t.entries:
                for bp in ("your comment, change request, or rewrite",
                           "my proposed rewrite + rationale"):
                    check(path.name, bp not in e.text,
                          f"an entry contains boilerplate from the fenced example: {e.text[:60]!r}")
        first = tf.threads[0].raw if tf.threads else ""
        check(path.name, "Annotation format" in tf.preamble or "Annotation format" in first,
              "the preamble was truncated at its fence")
    t0 = parsed(DRAFTS / "section-03-simulation-review.md").threads[0]
    check("section-03", t0.header == "Pre-decided constraints (standing)",
          f"fixture assumption changed: thread 0 is {t0.header!r}")
    check("section-03", t0.entries == [] and not t0.resolved,
          "the fenced example inside thread 0 produced entries or a verdict")


def test_speakers_and_spellings():
    for name in ("section-05-coincidence-search-review.md", "section-07-systematics-review.md"):
        tf = parsed(DRAFTS / name)
        check(name, tf.threads, "no threads parsed")
        check(name, all(t.entries for t in tf.threads), "a thread parsed with no entries")
        check(name, all(e.speaker in SPEAKERS for t in tf.threads for e in t.entries),
              "an entry with an unexpected speaker")
        check(name, not any(t.pending and t.resolved for t in tf.threads),
              "a thread is both pending and resolved")
    five = parsed(DRAFTS / "section-05-coincidence-search-review.md")
    check("section-05", any(e.speaker == "RR" and e.text.startswith("I want to note")
                            for t in five.threads for e in t.entries),
          "the '**RR**:' spelling was not parsed as an RR entry")


def test_archives():
    expected = {
        "section-01-introduction-review-archive.md": 5,
        "section-02-detector-and-data-review-archive.md": 8,
        "section-03-simulation-review-archive.md": 4,
        "section-04-method-review-archive.md": 0,
        "section-05-coincidence-search-review-archive.md": 0,
        "section-06-individual-station-search-review-archive.md": 0,
    }
    archives = sorted(DRAFTS.glob("*-review-archive.md"))
    check("archives", {a.name for a in archives} == set(expected),
          "the archive file set changed -- update this check")
    total = verdicts = notes = 0
    for path in archives:
        tf = parsed(path)
        check(path.name, all(t.archived for t in tf.threads), "archived flag not set")
        resolved = [t for t in tf.threads if t.resolved]
        check(path.name, len(resolved) == expected.get(path.name),
              f"expected {expected.get(path.name)} resolved threads, found {len(resolved)}")
        total += len(resolved)
        for t in resolved:
            last = t.entries[-1].text
            if mdstore.VERDICT_RE.match(last):
                verdicts += 1
            elif mdstore.RESOLVED_NOTE_RE.match(last):
                notes += 1
    check("archives", total == 17, f"expected 17 resolved archived threads, found {total}")
    check("archives", verdicts > 0, "no thread resolved by an RR verdict")
    check("archives", notes > 0, "no thread resolved by a RESOLVED note")


def test_reviewer_module(ctx):
    rv = ctx.module("reviewer")
    ids = rv.item_ids()
    check("reviewer", ids == [f"{n:02d}" for n in range(10)], f"item ids are {ids}")
    items = {i["id"]: i for i in rv.items()}
    check("reviewer", {k for k, v in items.items() if v["stub"]} == {"00", "08", "09"},
          "stub sections are not exactly 00, 08, 09")
    seven = rv.item("07")
    check("07", seven["meta"]["status"] == "drafting",
          f"status is {seven['meta']['status']!r}")
    labels = {link["label"] for link in seven["meta"]["links"]}
    check("07", {"OQ-03", "OQ-15", "OQ-16"} <= labels, f"OQ links are {sorted(labels)}")
    check("07", all(link["href"].startswith("/files/project/site/open-questions.html#oq-")
                    for link in seven["meta"]["links"]), "OQ links do not point at the OQ page")

    counts = {"01": 0, "02": 2, "03": 5, "04": 3, "05": 5, "06": 6, "07": 3}
    for item_id, expected in counts.items():
        figs = rv.item(item_id)["figures"]
        check(item_id, len(figs) == expected, f"expected {expected} figures, found {len(figs)}")
        check(item_id, all(f["parsed"] for f in figs), "an unparsed figure entry")
        check(item_id, all(TAG_RE.sub("", f["caption_html"]).strip() for f in figs),
              "a figure with an empty caption")
        check(item_id, all("$" not in f["caption_html"] for f in figs),
              "raw $ left in a caption")
    four = rv.item("04")["figures"]
    check("04", all(f["wanted"] != "no path given in the document" for f in four),
          "an entry with no recovered paths")
    check("04", any("AntennaResponse_Polar_Azi45deg.png" in f["wanted"] for f in four),
          "AntennaResponse_Polar_Azi45deg.png not recovered")
    sweep = {f["fid"]: f for f in seven["figures"]}.get("backlobe-sweep-rates")
    check("07", sweep is not None and sweep["kind"] == "gallery",
          "backlobe-sweep-rates did not resolve as a gallery")
    names = {im["name"] for im in (sweep or {}).get("images", [])}
    check("07", any(n.startswith("per_station") for n in names),
          "the first brace alternative's images are missing")
    check("07", "coincidence_systematics_bands.png" in names,
          "the second brace alternative's images are missing")

    joined = " ".join(b["text"] for b in seven["blocks"])
    for leaked in ("DRAFTER NOTES", "Key claims this draft is built on",
                   "Figures and tables to embed"):
        check("07", leaked not in joined, f"{leaked!r} leaked into the rendered body")
    check("07", "readout dead time" in joined.lower(), "dead-time prose missing")
    check("07", any('class="math"' in b["html"] for b in seven["blocks"]), "no math spans")
    check("07", any('class="cite' in b["html"] for b in seven["blocks"]), "no cite spans")
    check("07", "\\cite{" not in joined, "raw \\cite{} left in the text")
    check("07", all(b["pid"].startswith("07-p") for b in seven["blocks"]), "bad pid prefix")
    check("04", any('data-display="1"' in b["html"] for b in rv.item("04")["blocks"]),
          "display math not detected in 04")
    for item_id in ("01", "02", "03"):
        blocks = rv.item(item_id)["blocks"]
        check(item_id, all("status: draft" not in b["text"] for b in blocks),
              "YAML front matter leaked")
        check(item_id, not any(b["tag"] == "hr" for b in blocks),
              "a front-matter delimiter survived as an hr block")
    for name, marker in (("02", "Simulation content removed per the 2026-06-07 split decision"),
                         ("03", "Seven ratified folds applied")):
        text = " ".join(b["text"] for b in rv.item(name)["blocks"])
        check(name, "Drafter notes" not in text and marker not in text,
              "the '## Drafter notes' section leaked")


def test_threads(ctx):
    data = ctx.threads.list_threads()
    by = {t["address"]: t for t in data["targets"]}
    eight = by.get("reviewer/08", {}).get("file") or ""
    check("threads", eight.endswith("section-08-results-discussion-review.md"),
          f"reviewer/08 maps to {eight!r}, not its review file")
    check("threads", by.get("reviewer/00", {}).get("file", "missing") is None,
          "reviewer/00 unexpectedly has a thread file")
    archived = [t for t in data["threads"] if t["archived"]]
    check("threads", archived and all(t["state"] == "resolved" for t in archived),
          "archived threads are not all resolved")
    check("threads", all(t["thread_id"].split("#")[1].startswith("a") for t in archived),
          "archived thread ids are not namespaced")


def test_check_clean(ctx):
    problems = check_project(ctx)
    check("lectern check", problems == [], f"problems: {problems}")


def _get(port, path):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        conn.request("GET", path)
        resp = conn.getresponse()
        return resp.status, resp.getheader("Content-Type"), resp.read()
    finally:
        conn.close()


def test_server(ctx):
    srv = make_server(ctx, port=0)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    port = srv.server_address[1]
    try:
        status, _ctype, _body = _get(port, "/api/reviewer/items/07")
        check("server", status == 200, f"GET item 07 returned {status}")
        sweep = {f["fid"]: f for f in ctx.module("reviewer").item("07")["figures"]}[
            "backlobe-sweep-rates"]
        for im in sweep.get("images", []):
            status, ctype, body = _get(port, im["src"])
            check("server", status == 200 and ctype == "image/png" and body[:4] == b"\x89PNG",
                  f"gallery image {im['src']} not served through the paper junction")
        status, _ctype, body = _get(port, "/files/project/site/open-questions.html")
        check("server", status == 200 and b"OQ-15" in body, "the OQ page is not served")
        for bad in ("/files/code/../../CLAUDE.md", "/files/paper/../../../Windows/win.ini",
                    "/files/project/../outside.txt"):
            status, _ctype, _body = _get(port, bad)
            check("server", status == 404, f"{bad} returned {status}, expected 404")
    finally:
        srv.shutdown()
        srv.server_close()


def main() -> int:
    files = review_files()
    check("fixtures", len(files) >= 9, f"expected at least 9 review files, found {len(files)}")
    test_lossless_roundtrip()
    test_crlf_files_stay_crlf()
    test_fence_aware_threads()
    test_speakers_and_spellings()
    test_archives()
    ctx = load_context(ROOT)
    test_reviewer_module(ctx)
    test_threads(ctx)
    test_check_clean(ctx)
    test_server(ctx)
    print(f"{checks} checks over {len(files)} review files")
    if errors:
        print(f"\n{len(errors)} FAILURE(S):")
        for e in errors:
            print(f"  FAIL  {e}")
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
```

- [ ] **Step 2: Run it**

```bash
cd C:/Users/17146/Code/reflected-air-showers-workspace
python tools/test_lectern_adoption.py
git status --short drafts state
```

Expected: `<N> checks over 15 review files` and `OK`; `git status` prints nothing for `drafts` and `state`. A failure that is a real lectern behaviour gap is fixed in the lectern repo (branch `p1`, with a lectern test, `python -m pytest` and `python tests/browser/run_check.py` green, its own commit), never by loosening a check here. A failure caused by a draft having changed since this plan was written (e.g. a figure count) is resolved by confirming the new value in the draft and updating the expected value with a comment saying why.

- [ ] **Step 3: Commit**

```bash
cd C:/Users/17146/Code/reflected-air-showers-workspace
git add tools/test_lectern_adoption.py
git commit -m "Add lectern adoption checks against the real drafts and review files

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 20: Browser parity run and the CLAUDE.md switch-over

The gate for the switch-over: lectern's end-to-end check must pass against a throwaway copy of
this workspace's drafts (the same fixture shape as `WS/tools/review_browser_check.py`: real
drafts plus synthetic anchored threads in §07 and §02). CLAUDE.md is changed only after it
passes.

**Files (in WS):**
- Modify: `CLAUDE.md` (the `## Draft review tool` section only)

**Interfaces:**
- Consumes: `C:/Users/17146/Code/lectern/tests/browser/run_check.py` (Task 17), the workspace config (Task 18), `tools/test_lectern_adoption.py` (Task 19).

- [ ] **Step 1: Run the parity check**

```bash
cd C:/Users/17146/Code/reflected-air-showers-workspace
python C:/Users/17146/Code/lectern/tests/browser/run_check.py --project . --copy drafts state .lectern --primary 07 --secondary 02
git status --short drafts state
```

Expected: 18 `PASS` lines, then `OK` (exit 0); `git status` prints nothing for `drafts` and `state` (all writes went to the temp copy). If any check fails, stop: diagnose with superpowers:systematic-debugging, fix it in the lectern repo (branch `p1`, own commit, `python -m pytest` and `python tests/browser/run_check.py` against the example project green), then re-run this step. Do not continue to Step 2 until it passes.

- [ ] **Step 2: Rewrite the `## Draft review tool` section of `WS/CLAUDE.md`**

Replace everything from the line `## Draft review tool` up to, but not including, the line `## Update discipline` with:

```markdown
## Draft review tool (lectern)

The drafts are reviewed in **lectern**, a stand-alone local tool (repo
`C:/Users/17146/Code/lectern`, installed editable into this Python). `python -m lectern serve
--open` serves every section as one preprint page (collapsible sections, inline figures, typeset
math) with the thread panel beside it. RR selects text or double-clicks a paragraph to comment;
threads are written into `drafts/section-NN-*-review.md` in the existing `**RR:** / **CC:**`
format. Replies consume the `[pending]` placeholder; Approve/Reject append a verdict line.

- **Agent guide:** [LECTERN.md](LECTERN.md) (file map, thread format, commands, actions). Read
  it before touching a review file.
- **Find work:** `python -m lectern threads --waiting-on CC`. Reply with `python -m lectern reply
  <thread_id> --as CC --text "…"`; never hand-edit a review file while the server may be running.
- **Comment-only.** lectern never writes `drafts/section-NN-*.md`; prose edits stay CC's job, so
  the drafts have a single writer.
- **Config:** `lectern.toml`; this paper's reader is `.lectern/plugins/paper.py` (titles, status,
  owner and OQ links from `state/sections.md` + `state/open-questions.md`).
- **Validate:** `python -m lectern check` and `python tools/test_lectern_adoption.py`;
  `build_site.py` + `test_site.py` must also still pass. After a lectern front-end change, run the
  browser parity check (throwaway copy; never writes the real drafts):
  `python C:/Users/17146/Code/lectern/tests/browser/run_check.py --project . --copy drafts state .lectern --primary 07 --secondary 02`.
- Specs: `docs/superpowers/specs/2026-09-24-lectern-adoption-design.md`; the tool's own
  architecture and plans live in the lectern repo under `docs/`.
```

- [ ] **Step 3: Re-run the adoption checks and commit**

```bash
cd C:/Users/17146/Code/reflected-air-showers-workspace
python tools/test_lectern_adoption.py
git add CLAUDE.md
git commit -m "CLAUDE.md: switch the draft review tool to lectern

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

Expected: `OK` before the commit.

---

### Task 21: Remove the old review tool

Only after Task 20's parity check passed and its commit exists.

**Files (in WS):**
- Delete: `tools/review_server.py`, `tools/review_lib/`, `tools/test_review_tool.py`, `tools/review_browser_check.py`, `tools/review_browser_check.js`, `site/assets/review/`
- Modify: `tools/build_site.py` (the "Draft review tool" card on the generated home page) and the regenerated `site/index.html`

**Interfaces:**
- Consumes: Tasks 18–20 committed.

- [ ] **Step 1: Confirm the gate**

```bash
cd C:/Users/17146/Code/reflected-air-showers-workspace
git log --oneline -3
python tools/test_lectern_adoption.py
python -m lectern check
```

Expected: the last commits include "CLAUDE.md: switch the draft review tool to lectern"; `OK`; `OK`. If not, stop.

- [ ] **Step 2: Delete the old tool in one change**

```bash
cd C:/Users/17146/Code/reflected-air-showers-workspace
git rm -r -q tools/review_server.py tools/review_lib tools/test_review_tool.py tools/review_browser_check.py tools/review_browser_check.js site/assets/review
git status --short
```

Expected: only `D` lines for those paths, plus the pre-existing unstaged ` M .claude/settings.local.json` and ` M .obsidian/workspace.json` (leave them alone). An untracked `tools/__pycache__/` may remain; it is ignored by `.gitignore`.

- [ ] **Step 3: Verify nothing else depended on it**

```bash
cd C:/Users/17146/Code/reflected-air-showers-workspace
python tools/build_site.py && python tools/test_site.py
python tools/test_lectern_adoption.py
python -m lectern check
git status --short site
```

Expected: build and site tests pass; `OK`; `OK`; `git status --short site` shows the deletions under `site/assets/review/` plus timestamp-only rewrites of generated pages (restore those with `git checkout -- site/<file>`; do not commit them).

- [ ] **Step 3b: Point the site's home-page card at lectern** (adoption spec, Switch-over step 4)

In `tools/build_site.py`, in the `<h2>Draft review tool</h2>` card: replace `python tools/review_server.py --open` with `python -m lectern serve --open`; replace the sentence `Validate with <code>python tools/test_review_tool.py</code>.` with `Validate with <code>python tools/test_lectern_adoption.py</code>; the tool itself lives in the lectern repo.`; and replace `A tool, not a page: it renders from <code>drafts/</code> on every request` with `A tool, not a page: lectern renders from <code>drafts/</code> on every request`. Then:

```bash
cd C:/Users/17146/Code/reflected-air-showers-workspace
python tools/build_site.py && python tools/test_site.py
grep -c "lectern serve" site/index.html
git checkout -- site/decisions.html site/open-questions.html site/status.html
```

Expected: `OK`; `1`. Stage `tools/build_site.py` and `site/index.html` with the deletions (index.html's diff is the card plus its build timestamp).

- [ ] **Step 4: Commit**

```bash
cd C:/Users/17146/Code/reflected-air-showers-workspace
git commit -m "Remove the in-repo review tool; lectern replaces it

The reviewer now runs from the lectern repo (python -m lectern serve). Its adoption checks
(tools/test_lectern_adoption.py) and the browser parity check replace
tools/test_review_tool.py and tools/review_browser_check.{py,js}. Git history keeps the old
files.

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

## Spec coverage

| Spec requirement | Task |
|---|---|
| Arch §2–3 stack, repo layout, console script, README, AGENTS.md | 1 (README extended in 13) |
| Arch §4 config + validation, key paths in errors, `lectern check` | 3, 6, 9 |
| Arch §5.1 addresses, thread ids, archived namespacing | 2, 7 |
| Arch §5.3 anchors, six statuses, Python↔JS parity test | 5 |
| Arch §6.1 format: speakers from config, both spellings, fence-aware, lossless, verdicts, RESOLVED notes, preamble kept, injection guard | 4 |
| Arch §6.2 stores (live/archive/create, globs, default mapping, created-file preamble), safewrite (sha, 409, atomic, retrying replace) | 2, 6, 7 |
| Arch §6.3 waiting-on | 7 |
| Arch §7.1 module contract (Python), §7.3 readers and shapes, project plugins | 6, 12 |
| Arch §7.2 view contract, shared thread panel with gutter-v2 behaviour | 14, 15, 16 |
| Arch §8 reviewer: whole document, collapsible items, figure slots (image / gallery / placeholder), KaTeX, selection and paragraph comments, header strip from document-meta | 10, 11, 12, 16 |
| Arch §9 HTTP API, errors, author, Origin/Content-Type guard, no-store, contained `/files/` | 8 |
| Arch §10 CLI (init, serve, check, threads, reply, comment) | 9, 13 |
| Arch §11 LECTERN.md v0, name in one place | 1, 3, 13 |
| Arch §12 hermetic pytest suite; end-to-end browser check | every task; 17 |
| Gutter v2 spec: panes, document order, click sync both ways, flash, in-view, draft placement, pure helpers, narrow fallback, checks (a)–(g) | 14, 15, 16, 17 |
| Adoption: mapping (people, plugins, documents, sections-table + OQ rule, stubs, thread mapping, junction roots, both spellings) | 18 |
| Adoption: checks (lossless over every review file, 17 resolved archived threads, spellings, §03 fence, `lectern check`), browser parity | 19, 20 |
| Adoption: switch-over (install, checks, CLAUDE.md, old tool deleted after the gate) | 18, 20, 21 |
