# Working on lectern

lectern is project-agnostic: no field, paper, person or harness is named in its code, tests,
fixtures or docs. Paper- or project-specific behaviour belongs in the adopting project's
`lectern.toml` and plugin readers. The example project is invented content with invented people:
reviewer `AB` ("A. Researcher"), agent `AI` ("Assistant").

## Layout

- `src/lectern/` — the package.
  - Core: `config.py`, `plugins.py` (reader and module registry), `context.py` (the loaded
    project), `address.py` (`module/item` addresses and thread ids), `files.py` (file roots,
    contained resolution, `/files/` URLs), `safewrite.py`, `errors.py` (exception types carry
    their HTTP status), `status.py` (who owes what, the home page's data), `graph.py` (the
    project as a graph, for the map), `check.py` (`lectern check`),
    `cli.py`, `cli_edits.py` (the `edits` commands), `cli_runs.py` (`run` and the `runs`
    commands), `http/` (server + routes; the handler's
    Host / Origin / body checks take the routes as a parameter, so the hub shares them).
  - The launcher: `registry.py` (the projects on this computer, `~/.lectern/projects.json`, or
    under `LECTERN_HOME`, with a stable port each), `hub.py` (the hub server and its routes,
    windowless detached children, `launch`, Windows shortcuts). Tests set `LECTERN_HOME` to a
    temporary directory (an autouse fixture in `tests/conftest.py`).
  - `threads/` — thread format, anchors (found by content: a snapshot of the block's text and its
    last-seen text, then the quote; the pid only breaks ties), markdown store, service (a reply
    refreshes the anchor's last-seen text).
  - `modules/` — one package per module, each with a `static/` holding its `view.js`:
    `reviewer/` (documents, `lines.py`: each markdown block's source lines, math/cite
    protection, figure slots, `references.py`: markdown reference patterns, `edits.py`: editing
    a block's source from the page, its log, revert, the agent's accept and flag, and the
    routes; its `static/` adds `edit.js`: the block editor, tracked changes and edit cards),
    `reviewer/latex/` (the
    `latex-documents` reader: `lexer.py`, `macros.py`, `mathenv.py` (display math for KaTeX),
    `convert.py` (the engine), `handlers.py` (what each command and environment does),
    `tables.py`, `graphics.py`, `auxfile.py`, `bib.py`, `nodes.py`, `sources.py`, `reader.py`),
    `checkpoints/` (records, Activity entries, the decision buttons on the home page),
    `figures/` (manifest, image resolution),
    `runs/` (run records: `records.py`, the format, the page's blocks, fingerprints and checks
    in a record, and the edits lectern makes to one; `reader.py`, the `markdown-runs` reader;
    `fingerprint.py`, file hashes with their cache in `.lectern/cache/`, read-only git and
    probes; `freshness.py`, whether a run still stands; `runner.py`, `lectern run`;
    `module.py`, items, owes, checks, status, figure links, the home tile, Activity and
    `check`),
    `map/` (the map: lanes of nodes, node sizes weighed from three measures by sliders).
  - `guide.py` + `templates/` — the starter `lectern.toml` and the project's agent guide
    (`agent-guide.md`, plus one `agent-guide-<module>.md` section per module with agent actions).
  - `web/` — shell, home page (tiles, "Your turn", Activity, module cards), the hub page (`hub.html`, `hub.js`), API client, thread panel, shared text layer `text.js` (with
    `locateAnchor`, where a thread points on the page), anchors mirror, the word diff `diff.js`
    ("Show changes"), figure slot and card renderer `figure.js`, column handles `splitter.js`,
    the figure viewer `lightbox.js`, KaTeX glue `math.js`, theme, vendored KaTeX.
- `tests/` — pytest, hermetic. `tests/fixtures/example-project/` is the generic example project;
  `tests/fixtures/example-latex-project/` is the LaTeX example project (the same invented study, as
  a report-class LaTeX project).
- `tests/browser/` — headless-browser end-to-end check (`python tests/browser/run_check.py`),
  and `revision_round.py`: scripted review rounds (reviewer comments, reviewer edits through
  the HTTP route with `--edits N`, agent edits and replies; `--rounds N`) on a sandbox copy
  holding a `.lectern-sandbox` marker; it refuses any other directory. For an example project
  the browser check also serves a copy, with editing on, after two rounds that begin with two
  reviewer edits: every thread follows its text (checks (9a)–(9f)), and editing works through
  the page (checks (10a)–(10j)). The main copy keeps editing off (check (10k)).
- `docs/api.md` — the HTTP API and the CLI.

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
- The roots a project reads (code repositories, data) are read-only: lectern never writes a
  file, a git ref or an index refresh there. Git is called with `--no-optional-locks` and read
  commands only. Lectern's own files stay in the project, under `lectern/` or `.lectern/`
  (`.lectern/cache/` is disposable and ignores itself in git).
- A document is written only by an edit the reviewer makes on the page, through
  `modules/reviewer/edits.py`: matched by the text it replaces, atomic, logged for the agent to
  review, and only while the project has `editing = true`. Every other change to a document is
  the agent's, with its own tools.
- Writes go through `safewrite.update`: sha-checked and atomic, under an in-process lock plus a
  cross-process advisory file lock. The rename retries because `os.replace` can raise a transient
  `PermissionError` on Windows (indexer or antivirus).
- Thread files round-trip byte-for-byte: read as bytes, decoded as UTF-8 without newline
  translation; appended text uses the file's own newline. A reply may rewrite its thread's anchor
  line (`mdstore.set_anchor`) and nothing else, and so may a page edit of the block an open
  thread is on (`ThreadService.follow`). Split lines on `\n` only, never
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
- A list or a table is one block, so a highlight or an edit mark may cross bullets and cells:
  paint with `wrapRange` (`web/text.js`), which splits no element, never with
  `Range.surroundContents` or `extractContents`.
- Every `[data-pid]` element in the reviewer is a commentable block. Markup that points at a
  block uses `data-target-pid` / `data-target-fid`.
- Never name a file after a Windows device (`aux`, `con`, `prn`, `nul`, `com1`…, `lpt1`…, with
  any extension): git on Windows cannot index it.
- When a route or command changes, update `docs/api.md`; when an agent action changes, update its
  section in `templates/`.
- Comments, docstrings and commit messages explain the code on their own terms: they never cite a
  design document, a development phase or a plan task. `tests/test_package.py` checks the source,
  the tests and the docs.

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
  Optional: `owes()` (entries for `lectern status`), `home_card()` (a card for the home page,
  optionally with a `tile` for its row of tiles), `activity()` (dated entries for the home
  page's Activity list), `routes()`, `check()`, `source_location(item_id, anchor)` (a thread's source file and lines;
  the thread `source` field is null for a module without it) and
  `source_locators(item_ids)` (the same for many items at once, returning
  `{item_id: locate(anchor)}`; the thread service prefers it when present). `background()` returns
  `[(seconds, job)]` that `lectern serve` runs on daemon threads, once at start and then every
  `seconds` (the runs module's probes). For the map: `links()` (`[{from, to, kind}]`),
  `graph_nodes()` (the module's nodes when they are not one per item, e.g. the runs folded by
  series) and `attention()` (`{address: n}`, work beyond threads). A `view.js` whose default
  export sets `wide: true` has no thread panel. The name `home` is
  reserved. A card is drawn from its generic `rows` unless the module's `view.js` exports
  `async homeCard(el, card, ctx)`, which may return thread-panel hooks (`threadTargets`,
  `locate`, `orderKey`, `selectionAnchor`, `reveal`); the home page shows its thread panel only
  when some card returns targets. A `view.js` that exports `async oweActions(li, owe, ctx)` adds
  controls to its module's entries on the home page's "Your turn" list (the checkpoints'
  Approve and Reject). A view may give the thread panel cards of
  its own with `panelCards(address)` → `[{el, key, closed}]` (the reviewer's edit cards): they
  sort with the item's threads by `key`, and a card with `closed` set waits behind a "show
  <closed> (N)" toggle, as a resolved thread does.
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
- Prose references in `README.md`, `AGENTS.md`, `docs/api.md`.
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
