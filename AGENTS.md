# Working on lectern

lectern is project-agnostic: no field, paper, person or harness is named in its code, tests,
fixtures or docs. Paper- or project-specific behaviour belongs in the adopting project's
`lectern.toml` and plugin readers.

## Layout

- `src/lectern/` — the package. `config.py`, `plugins.py`, `context.py`, `address.py`,
  `safewrite.py`, `threads/` (thread format, anchors, store, service), `status.py` (who owes
  what, home cards), `http/` (server + routes), `cli.py`, `check.py`, `guide.py`, `templates/`,
  `modules/` (one package per module: `reviewer/`, `checkpoints/`), `web/` (shell, home page,
  API client, thread panel, shared text layer `text.js`, anchors mirror, theme, vendored KaTeX).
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
  Optional: `owes()` (entries for `lectern status`), `home_card()` (a card for the home page),
  `routes()`, `check()`. The name `home` is reserved. A card is drawn from its generic `rows`
  unless the module's `view.js` exports `async homeCard(el, card, ctx)`, which may return
  thread-panel hooks (`threadTargets`, `locate`, `orderKey`, `selectionAnchor`, `reveal`).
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
