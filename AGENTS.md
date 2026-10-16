# Working on lectern

lectern is project-agnostic: no field, paper, person or harness is named in its code, tests,
fixtures or docs. Paper- or project-specific behaviour belongs in the adopting project's
`lectern.toml` and plugin readers. The example project is invented content with invented people:
reviewer `AB` ("A. Researcher"), agent `AI` ("Assistant").

## Where things stand

The design is `docs/specs/2026-09-24-architecture.md`; its §13 lists the phases. P1 (core +
`reviewer`), P2 (`checkpoints` + home page), P3 (`figures`) and P4 (LaTeX documents, spec
`docs/specs/2026-10-05-p4-latex-documents-design.md`, plan
`docs/plans/2026-10-05-p4-latex-documents.md`) and P5 (reviewer refinements, spec
`docs/specs/2026-10-16-p5-reviewer-refinements-design.md`, plan
`docs/plans/2026-10-16-p5-reviewer-refinements.md`) have shipped. Next are P6 (anchors that
survive revisions) and P7 (editing in the reviewer), both seeded in `docs/specs/`; then P8
(`artifacts`) and P9 (the `questions` add-on, off by default). Update this paragraph when a
phase lands.

Work moves spec → plan → code: a phase gets a design spec in `docs/specs/` and an implementation
plan in `docs/plans/` before code changes. Known follow-ups not yet scheduled live in
`docs/backlog.md` (newest phase first); promote an item into a plan when it is picked up.

## Layout

- `src/lectern/` — the package.
  - Core: `config.py`, `plugins.py` (reader and module registry), `context.py` (the loaded
    project), `address.py` (`module/item` addresses and thread ids), `files.py` (file roots,
    contained resolution, `/files/` URLs), `safewrite.py`, `errors.py` (exception types carry
    their HTTP status), `status.py` (who owes what, home cards), `check.py` (`lectern check`),
    `cli.py`, `http/` (server + routes).
  - `threads/` — thread format, anchors, markdown store, service.
  - `modules/` — one package per module, each with a `static/` holding its `view.js`:
    `reviewer/` (documents, math/cite protection, figure slots, `references.py`: markdown
    reference patterns), `reviewer/latex/` (the
    `latex-documents` reader: `lexer.py`, `macros.py`, `mathenv.py` (display math for KaTeX),
    `convert.py` (the engine), `handlers.py` (what each command and environment does),
    `tables.py`, `graphics.py`, `auxfile.py`, `bib.py`, `nodes.py`, `sources.py`, `reader.py`),
    `checkpoints/` (records, home card), `figures/` (manifest, image resolution).
  - `guide.py` + `templates/` — the starter `lectern.toml` and the project's agent guide
    (`agent-guide.md`, plus one `agent-guide-<module>.md` section per module with agent actions).
  - `web/` — shell, home page, API client, thread panel, shared text layer `text.js`, anchors
    mirror, figure slot and card renderer `figure.js`, column handles `splitter.js`, the figure
    viewer `lightbox.js`, KaTeX glue `math.js`, theme, vendored KaTeX.
- `tests/` — pytest, hermetic. `tests/fixtures/example-project/` is the generic example project;
  `tests/fixtures/example-latex-project/` is the LaTeX example project (the same invented study, as
  a report-class LaTeX project).
- `tests/browser/` — headless-browser end-to-end check (`python tests/browser/run_check.py`),
  and `revision_round.py`: one scripted review round (reviewer comments, agent edits and replies)
  on a sandbox copy holding a `.lectern-sandbox` marker; it refuses any other directory.
- `docs/specs/` — design specs; `docs/plans/` — implementation plans; `docs/api.md` — API + CLI;
  `docs/backlog.md` — unscheduled follow-ups.

## Tests

    python -m pip install -e ".[dev]"
    python -m pytest
    python tests/browser/run_check.py      # after any change under web/ or a module's static/
    python tests/browser/run_check.py --example latex   # the LaTeX example, same rule

The hermetic suite must be green after every change. JS tests need `node` (22+); they fail, never
skip, when it is missing.

To run the browser check against an adopting project's real content, pass `--project DIR --copy
PATH…`: it copies the config and the listed paths into a throwaway project and points every
`[roots]` entry back at the original, so figures resolve while thread writes stay in the copy.
Never point a development run at an adopting project's own files.

## Conventions

- Runtime: Python ≥ 3.11, stdlib + `Markdown` only (dev: `pytest`). Browser: plain ES modules, no
  build step, no CDN, no network access at runtime.
- Files are the database: never keep state that is not on disk.
- Writes go through `safewrite.update`: sha-checked and atomic, under an in-process lock plus a
  cross-process advisory file lock. The rename retries because `os.replace` can raise a transient
  `PermissionError` on Windows (indexer or antivirus).
- Thread files round-trip byte-for-byte: read as bytes, decoded as UTF-8 without newline
  translation; appended text uses the file's own newline. Split lines on `\n` only, never
  `str.splitlines` (it also splits on `\x0c`, `\x1c`–`\x1e`, `\x85`, ` `, ` `). Every
  other file lectern writes is UTF-8 with `\n`.
- `threads/anchors.py` and `web/anchors.js` are mirrors; change both and keep
  `tests/test_anchor_parity.py` green.
- Path containment for `/files/<root>/…` and figure resolution is checked per root after
  resolving symlinks and junctions on both sides, never against the project root alone: a root
  may be a junction to a directory outside the project.
- The server binds `127.0.0.1` only and refuses a `Host` other than `127.0.0.1:<port>` or
  `localhost:<port>`. Every response carries `Cache-Control: no-store` and
  `X-Content-Type-Options: nosniff`. MIME types come from an explicit table (the Windows registry
  can map `.js` to `text/plain`, which breaks ES modules).
- KaTeX renders with `output: "html"` only; anchor text excludes rendered math, so selection
  offsets and server-side block text agree.
- Never call `scrollIntoView` in the front end; scroll the specific pane (`scrollToCenter`).
- Every `[data-pid]` element in the reviewer is a commentable block. Markup that points at a
  block uses `data-target-pid` / `data-target-fid`.
- Never name a file after a Windows device (`aux`, `con`, `prn`, `nul`, `com1`…, `lpt1`…, with
  any extension): git on Windows cannot index it.
- When a route or command changes, update `docs/api.md`; when an agent action changes, update its
  section in `templates/`.

## Development environment

Developed on Windows. Use a POSIX shell (Git Bash). Run Python as `python` and lectern as
`python -m lectern`, which works whether or not the console script is on `PATH`. The CLI
reconfigures stdout/stderr to UTF-8, because the Windows console default (cp1252) cannot print `¶`
or curly quotes.

## Adding a reader or a module

- Reader: a class decorated `@reader("name", shape="document" | "document-meta" | …)` whose
  `__init__(self, ctx, options, where)` validates its options with `plugins.read_options`.
  Built-ins are listed in `plugins._builtin_classes()`; a project adds its own in a `*.py` file
  under the directory named by `[project] plugins`.
- A document reader may define `guide_rows()` (the agent guide's file-map rows) and
  `source_format` (`"latex"` selects the guide's LaTeX variants); the LaTeX reader's handler tables
  are its `COMMANDS` and `ENVIRONMENTS` class attributes, which a plugin subclass may extend.
- Module: subclass `modules.base.Module`, decorate with `@module`, set `name`, `title`,
  `default_enabled`, `static_dir` (holding `view.js`), implement `items()` and `item(id)`.
  Optional: `owes()` (entries for `lectern status`), `home_card()` (a card for the home page),
  `routes()`, `check()`, `source_location(item_id, anchor)` (a thread's source file and lines,
  P4 spec §6; the thread `source` field is null for a module without it) and
  `source_locators(item_ids)` (the same for many items at once, returning
  `{item_id: locate(anchor)}`; the thread service prefers it when present). The name `home` is
  reserved. A card is drawn from its generic `rows` unless the module's `view.js` exports
  `async homeCard(el, card, ctx)`, which may return thread-panel hooks (`threadTargets`,
  `locate`, `orderKey`, `selectionAnchor`, `reveal`).
- Dates written into records come from `modules/checkpoints/records.today()`; tests patch it.

## Renaming

Generated from `NAME` (`src/lectern/__init__.py`) -- no manual edit needed beyond changing
`NAME` itself: `CONFIG_FILENAME` (`lectern.toml`), `AGENT_GUIDE_FILENAME` (`LECTERN.md`), the
`/api/project` `name` field, and every server/CLI message built from those. The shell's
`<title>`/brand are *not* on this list either way -- they come from the project's own title
(served by `/api/project`), never a hardcoded tool name, and `index.html`'s static placeholder
before that loads is a neutral "Loading…", not the tool name.

Needs a manual edit:
- The package directory `src/lectern/` itself; a relative import (`from . import NAME`, used
  throughout the package) follows automatically, but any *absolute* `import lectern` /
  `from lectern import ...` from outside the package does not.
- `pyproject.toml`: `[project] name`, and the console-script entry point.
- Prose references in `README.md`, `AGENTS.md`, `docs/specs/`, `docs/plans/`, `docs/api.md`.
- Test fixtures that hardcode the current name as a literal path rather than deriving it from
  `NAME`: `tests/fixtures/example-project/lectern.toml` (the filename itself) and its
  `.lectern/plugins/` directory.
- CSS keyframe names and other browser-asset identifiers: none currently spell the name (the
  flash animation is `@keyframes flash-ring`/`flash-bg`, not `lectern-flash-*`), and
  `tests/test_web_shell.py` asserts as much for `index.html` and `theme.css` -- a rename that
  reintroduces one would fail that test. `grep -rliE lectern src/lectern/web
  src/lectern/modules/*/static` (excluding the vendored `katex/` directory) should find only
  source comments that accurately describe the package's own current path (e.g.
  `web/anchors.js`'s "a mirror of lectern/threads/anchors.py"), never a user-visible string.
