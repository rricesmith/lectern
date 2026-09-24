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
