# lectern — architecture

**Date:** 2026-09-24
**Status:** approved in dialogue (project owner, 2026-09-23/24)
**Working name:** `lectern` — provisional; defined in one place so a rename is mechanical (see §11).

## 1. Purpose

A local web workspace for a research project run by one human with one or more AI agents. The human
reads and reviews the project's writing, figures and produced artifacts in a browser, leaves
comments on anything, and sees at a glance where work stands and who owes the next move. The agent
reads the same state and writes back through the same interface.

It is **project-agnostic**: no field, paper, person or harness is named in its code. A project adopts
it with one config file and, where its file formats differ from the built-in ones, small reader
plugins.

It is **harness-agnostic** on the AI side: Claude Code, Codex or any other agent works with it through
the CLI, the HTTP API and the files, guided by an `AGENTS.md`-style project guide.

### Design principles

1. **One interface for human and agent.** Everything the browser does is an HTTP API call an agent
   could also make; the CLI calls the same service layer. A future in-page agent harness is then a
   module on top, not a rewrite.
2. **Files are the database.** Project state lives in plain, human-editable files under git. The
   tool never holds state of its own that is not on disk.
3. **Fully configurable, via plugins, not a mega-config.** The tool fixes its *internal* data shapes;
   *readers* translate any file layout or format into them. Built-in readers cover common formats; a
   project can add its own without modifying the tool.
4. **Modular.** Every page (reviewer, checkpoints, figures, artifacts, add-ons) is a module with the
   same contract, turned on or off in config. Add-ons are just modules that default to off.
5. **Comment-only on documents.** The tool never edits a project's prose or figures. It writes thread
   files and checkpoint acknowledgements/decisions only. Content changes go through a thread and the
   agent makes them — one writer per file. (P7 revisits this: editing in the reviewer, seeded in
   `2026-10-16-p7-editing-seed.md`.)
6. **Shippable before general.** Single user, single machine, local server. Multi-user is designed
   *around* (safe writes, thin HTTP layer, author on every write), not built.

### Non-goals (v1)

Multiple concurrent users; authentication; remote hosting; an in-page agent harness; editing prose in
the browser (P7 revisits this); compiling LaTeX; a JS build step; any network access at runtime (no CDN).

## 2. Stack

- **Python ≥ 3.11** (`tomllib`), stdlib `http.server` (`ThreadingHTTPServer`), one runtime dependency:
  `Markdown`. Dev: `pytest`.
- **Browser:** plain ES modules, no build step, no framework. KaTeX vendored for math. Light and dark
  themes from CSS custom properties.
- **Packaging:** `pyproject.toml`, `src/` layout, console script `lectern`. Installed into a project's
  Python environment with `pip install -e <path-to-lectern>` during development.

## 3. Repository layout

```
lectern/
  pyproject.toml
  README.md                      human quick-start
  AGENTS.md                      for agents working ON lectern (conventions, tests, layout)
  docs/
    specs/                       design specs (this file)
    plans/                       implementation plans
    api.md                       HTTP + CLI reference, written for humans and agents
  src/lectern/
    __init__.py                  NAME = "lectern" (the one name constant)
    config.py                    load + validate <NAME>.toml
    context.py                   Context: project root, config, people, registry, plugins
    plugins.py                   reader/module registration; loads project-local plugins
    address.py                   Address parse/format
    safewrite.py                 sha-checked atomic writes (retrying replace)
    threads/                     core thread service
      model.py                   Thread, Entry, Anchor, ThreadFile
      mdstore.py                 the markdown thread format (read + write)
      anchors.py                 quote+context anchor resolution (mirrored in web/anchors.js)
      service.py                 list / waiting-on / create / reply / verdict
    http/
      server.py                  thin HTTP layer: routing, JSON, static + contained file serving
      routes.py                  core routes
    cli.py                       argparse subcommands
    templates/
      agent-guide.md             project agent guide installed by `lectern init` (as <NAME upper>.md)
      config.toml                starter config written by `lectern init` (as <NAME>.toml)
    modules/
      base.py                    Module base class (the Python half of the module contract)
      reviewer/                  P1
      checkpoints/               P2
      figures/                   P3
      artifacts/                 P8
      questions/                 P9 add-on (off by default)
    web/
      index.html                 the shell page
      shell.js                   router, nav, module loading, home
      api.js                     fetch wrapper (sha handling, errors → toasts)
      threads.js                 the shared thread panel
      anchors.js                 JS mirror of threads/anchors.py
      theme.css
      katex/                     vendored
  tests/
    fixtures/example-project/    a small generic project (NOT any real project's content)
    test_*.py                    pytest, hermetic
    browser/                     headless-browser end-to-end check (Node + Edge/Chrome DevTools)
```

## 4. Configuration

One TOML file, `<NAME>.toml` (i.e. `lectern.toml`), at the project root. The project root is the
directory containing it; every path in it is relative to that root.

```toml
[project]
title = "Example project"
# Project-local plugins: every *.py file here is imported at startup and may register
# readers or whole modules. Optional. (Must sit under [project]: a bare key after a
# [people.X] table would belong to that person.)
plugins = ".lectern/plugins"

# People and roles. Keys are the speaker labels used in thread files.
# Exactly one person has role "reviewer" and is the author of browser writes in v1.
[people.AB]
name = "A. Researcher"
role = "reviewer"
[people.AI]
name = "Assistant"
role = "agent"

[modules.reviewer]
enabled = true
reader = "markdown-documents"          # built-in reader name, or one a plugin registered
documents = "drafts/*.md"              # reader-specific options follow
exclude = ["drafts/*-review*.md"]
threads.live = "reviews/reviewer/{item}.md"          # thread store mapping (see §6)

[modules.questions]
enabled = false                         # add-ons default to off
```

- Exact option names (the `[roots]` table of named file roots, the reviewer's `meta`, `threads` and
  `figure_roots` options) are fixed in the P1 plan's Global Constraints.
- Unknown keys under a module are passed to that module's reader(s) as options; each reader
  validates its own options and reports errors with the offending key path.
- `lectern check` loads the config, instantiates every enabled module and reader, resolves every
  configured path, and reports problems without starting the server.
- **Config is read at server start.** Changing it requires a restart (v1).

## 5. Data model

### 5.1 Addresses

Every addressable thing is `module/item`, e.g. `reviewer/sec-07`, `checkpoints/2026-09-24-a`,
`artifacts/systematics-ledger`, `figures/rate-bands`. Item ids are URL-safe (`[A-Za-z0-9._-]+`) and
stable across restarts. A thread targets an address plus an optional **anchor** (§5.3). The browser
route for an address is `#/module/item`.

### 5.2 Core shapes (JSON as served by the API)

```text
ItemSummary  { address, module, id, title, subtitle?, date?, status?, badges[] }
Thread       { thread_id, address, index, header, anchor?, entries[Entry], state, archived,
               waiting_on[person], file, sha }
Entry        { speaker, text, verdict? }          verdict ∈ {"approved", "rejected"} or absent
Anchor       { pid, quote, prefix, suffix }       quote "" = whole block (paragraph-level)
```

Each module defines its own **Item** shape (the full object `GET /api/<module>/items/<id>` returns);
§8 lists them. A module's item may embed other addresses (e.g. a checkpoint lists items touched);
the shell turns any `address` field into a link.

- `thread_id` = `<address>#<index>`, e.g. `reviewer/07#3`, where `index` is the thread's position in
  the item's live thread file; archived threads are namespaced `a<index>` (`reviewer/07#a2`) so they
  never alias a live one. Archived threads are read-only.
- `state` ∈ `open | resolved`. `waiting_on` lists people who owe the next entry (§6.3).

### 5.3 Anchors

Quote + context anchors, as in the reviewer today: `{pid, quote, prefix, suffix}` with up to 32
characters of context. Resolution is a pure function over `(anchor, blocks)` returning
`{pid, start, end, status}` with status ∈ `block | exact | context | normalized | section | orphan`.
It is implemented twice — Python (`threads/anchors.py`) and JS (`web/anchors.js`) — and a test runs
the same fixtures through both and asserts identical results. An anchor that cannot be resolved
unambiguously is **orphaned**, never re-attached to different text.

Anchors apply to modules whose items have text blocks (the reviewer). For other items a thread targets
the whole item.

## 6. Threads (core service)

### 6.1 Format

The markdown thread format, human-editable in any editor:

```markdown
## ¶12 · "peak-normalized cross-correlation"
<!-- anchor: {"pid":"s07-p12","quote":"peak-normalized cross-correlation","prefix":"…","suffix":"…"} -->

**AB:** is this exactly true, or only at high SNR?

**AI:** Only approximately; noise is redrawn per sample.

**AB:** APPROVED
```

- A thread is a `## ` header plus `**<speaker>:**` entries; speakers are the keys of `[people]`.
- A thread is **resolved** when its last entry begins `APPROVED` or `REJECTED` (optionally
  `REJECTED — reason`). A store may declare additional resolution conventions (e.g. a closing note
  pattern) through reader options; the built-in store supports the ones found in real use (bare
  `APPROVED`/`APPROVED` + text, `RESOLVED <date>` notes). *Amended in P5 (spec
  `2026-10-16-p5-reviewer-refinements-design.md` §3):* a closing entry counts only when a reviewer
  wrote it; the same words from anyone else are ordinary text, and the service refuses them.
- Parsing is **fence-aware** (a fenced code example in a preamble never parses as a thread) and
  **lossless**: parse→serialize is byte-identical for an untouched file.
- Files may carry a free-form preamble before the first thread; the tool preserves it verbatim.
- Comment text that would itself parse as a header or entry marker is rejected with a clear error.

### 6.2 Stores and mapping

A **thread store** maps an address to its thread file(s). Config per module:

```toml
threads.live    = "drafts/section-{item}-*-review.md"      # glob allowed; exactly one match
threads.archive = "drafts/section-{item}-*-review-archive.md"   # optional, read-only
threads.create  = "drafts/section-{item}-full-review.md"   # where to create if no live file exists;
                                                             # must itself match the live glob
```

Default for any module that does not configure one: live = `reviews/<module>/{item}.md`,
create = the same path, no archive. A file created by the tool gets a one-line preamble naming the
address it belongs to.

Writes (`create thread`, `reply`, `verdict`) go through `safewrite`:

1. The client sends the sha256 of the file as it last read it.
2. The server re-reads the file; if the sha differs it returns **409** and writes nothing.
3. The new content is written to a temp file in the same directory and `os.replace`d, retrying on
   transient `PermissionError` (seen on Windows with indexers/AV).
4. The response carries the new sha.

This optimistic-concurrency rule is also the seam for multiple users later.

### 6.3 Waiting-on

A thread is **waiting on** person P when it is open and either its last entry is by someone other
than P and P's role is the counterpart of that speaker (reviewer ↔ agent), or its last entry is by P
and is a placeholder beginning `[pending` (a placeholder waits only on its own author, who alone may
replace it). `lectern threads --waiting-on AI` and
`GET /api/threads?waiting_on=AI` return exactly these — this is how an agent finds work without
parsing files.

## 7. Modules

### 7.1 Contract (Python half)

```python
class Module:
    name: str                    # "reviewer" — also the address prefix and route segment
    title: str                   # nav label
    default_enabled: bool        # False for add-ons
    def __init__(self, ctx, options): ...          # validate options, build readers
    def items(self) -> list[dict]                  # ItemSummary dicts
    def item(self, item_id) -> dict                # Item dict; raises NotFound
    def routes(self) -> list[Route]                # module-specific API routes (optional)
    def thread_store(self) -> ThreadStore          # default from config (§6.2)
    def home_card(self) -> dict | None             # optional card for the home page
    def check(self) -> list[str]                   # problems for `lectern check`
    static_dir: Path                               # holds view.js (+ view.css)
```

### 7.2 Contract (browser half)

`view.js` is an ES module whose default export is:

```js
{
  async render(el, route, ctx) {},   // draw the module's list (route.item null) or one item
  threadTargets(route) {},           // addresses the thread panel should show for this view
  locate(anchor) {},                 // optional: DOM Range for an anchor (text modules)
  orderKey(thread) {},               // optional: document-order key for the panel's sort
  selectionAnchor() {},              // optional: anchor for the current text selection
}
```

`ctx` gives the view the API client, the thread panel, and helpers (math rendering, toasts,
`address → link`). The **thread panel** is shared and implements, for every module, the behaviour
proven in the reviewer's gutter v2: an independently scrolling list grouped by item, click-sync both
ways (via `locate`), flash, in-view markers, draft cards bound to their target at open time, reading
position restored across reloads.

### 7.3 Readers

A reader is a named class registered for a data shape:

```python
@reader("markdown-documents", shape="document")
class MarkdownDocuments: ...
```

Shapes in v1: `document`, `document-meta`, `thread-store`, `checkpoint`, `figure`, `artifact`,
`question`. A module asks the registry for readers by name from its config. Project plugins register
readers the same way; a plugin may also register a whole module class. Readers that write
(`thread-store`, `checkpoint`) go through `safewrite`.

## 8. The modules

| Module | Phase | Default | Item shape (summary) | Built-in reader(s) |
|---|---|---|---|---|
| `reviewer` | P1 | on | Document: `{id, title, meta{status?, touched?, owner?, links[]}, blocks[{pid, tag, html, text}], figures[slot]}` | `markdown-documents` (block split + stable pids, math/cite protection, figure-list extraction); `latex-documents` (P4: LaTeX sources, spec `2026-10-05-p4-latex-documents-design.md`); `document-meta` is plugin-supplied when a project has one |
| `checkpoints` | P2 | on | Checkpoint: `{id, date, title, commits[], summary, done[], decisions[{text, state}], owes[{who, what}], touched[address], next[]}` + `acknowledged` | `markdown-checkpoints` (one file per checkpoint, front matter + fixed sections) |
| `figures` | P3 | on | Figure: `{id, caption, files{svg?, png?, pdf?}, used_in[address], status}` | `figure-manifest` + an image library scan over configured roots |
| `artifacts` | P8 | on | Artifact: `{id, kind, date, title, subject, summary, links[address], file}` | `sidecar-json` (one `.json` beside each `.html`) |
| `questions` | P9 | **off** | Question: `{id, title, status, body_html, links[address]}` | `markdown-register` (`### ID: title` entries with a `**Status:**` bullet) |

- **reviewer**: the whole document on one page (items = sections), collapsible sections, figure slots
  (resolved image, candidate gallery, or captioned placeholder), KaTeX math, comments on selected text
  or whole paragraphs. Section header strip shows whatever `meta` the document-meta reader supplies.
- **checkpoints** (P2): the **home page** opens on the latest checkpoint — summary, who owes what,
  links to everything touched, feedback threads, an **Acknowledge** action, and **Approve / Reject**
  on each proposed decision. Silence approves the committed state, never a decision. An agent writes
  records with `lectern checkpoint new` (from a template or JSON on stdin).
- **figures** (P3): every image under the configured roots, grouped by figure where a manifest names
  them; SVG shown when present, with PNG/SVG links; where each figure is used; status
  (candidate/final/key). Convention recorded in the agent guide: **save every plot as SVG alongside
  PNG**, so a human can edit a figure without asking an agent to regenerate it. The manifest is agent-
  maintained; the human changes it by commenting.
- **artifacts** (P8): searchable, filterable list; each artifact opens inside the tool in a sandboxed
  frame (`sandbox="allow-scripts"`, no same-origin, so it cannot call the API); threads attach to it.
  `lectern artifact add` files a new one with its sidecar.
- **questions** (P9, add-on): the numbered question register with status filters, threads per
  question, and links from documents that mention a question.

**Later add-ons** (not scheduled): **style guide** — a page stating how the project's figures and
artifacts are made and should look, set up through an interactive agent action (audit existing plots
and propose a uniform style with examples, or build one with the human from scratch); **connection
graph** of items, threads, decisions and checkpoints; **live refresh** on file change; **in-page
agent harness**.

## 9. HTTP API

JSON over HTTP on `127.0.0.1` only. Full reference in `docs/api.md`, written for humans and agents.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/project` | title, people, enabled modules (name, title, nav order) |
| GET | `/api/<module>/items` | ItemSummary list |
| GET | `/api/<module>/items/<id>` | full Item |
| GET | `/api/threads?target=<address>&waiting_on=<person>&state=open\|resolved\|all` | threads |
| POST | `/api/threads` | create `{target, anchor?, header?, text, sha}` |
| POST | `/api/threads/entries` | reply or verdict `{thread_id, text?, verdict?, sha}` |
| GET | `/files/<root>/<path>` | a file from a configured root (figures, artifacts); path-contained |
| GET | `/`, `/web/…`, `/modules/<name>/…` | shell and module static assets |

Module routes add to this (P2: `POST /api/checkpoints/<id>/ack`,
`POST /api/checkpoints/<id>/decisions/<n>`).

- **Errors:** `400` invalid input (message says which field), `404` unknown module/item/thread,
  `409` stale sha, `500` never leaks a traceback to the page (logged to the console).
- **Author:** in v1 every browser write is authored by the config's `reviewer`. CLI writes take
  `--as <person>` (required). The server rejects an author not in `[people]`.
- **Cross-site safety:** writes require `Content-Type: application/json` and an `Origin` (when sent)
  matching the server's own origin, so another website open in the same browser cannot post to the
  local server.
- **Host check:** requests whose `Host` header is not this server's own address get `403`, so a
  malicious DNS name that rebinds to 127.0.0.1 cannot reach the API.
- **No caching:** `Cache-Control: no-store` on API and shell responses, so a reload always shows disk.

## 10. CLI

```
lectern init                         write lectern.toml + LECTERN.md agent guide (never overwrites)
lectern serve [--port N] [--open]    run the server
lectern check                        validate config, readers, paths, links; non-zero on problems
lectern threads [--target A] [--waiting-on P] [--state S] [--json]
lectern reply <thread_id> --as P (--text T | --verdict approved|rejected [--text reason])
lectern comment <address> --as P --text T [--quote Q --pid PID]
lectern checkpoint new|show|list     (P2)
lectern artifact add <file.html> --title … --subject …   (P8)
```

Every command calls the service layer directly (no server needed) and uses the same safe-write rules.
`--json` output is the API's JSON, so an agent can use either interchangeably.

## 11. Agent guides and the name

- **`AGENTS.md` (repo root)** — for agents developing lectern: layout, how to run tests, conventions
  (no project specifics in code, no build step, stdlib + Markdown only, ES modules, name in one
  place), and how to add a module or reader.
- **`LECTERN.md` (installed into a project by `lectern init`)** — for any agent working *in* a project:
  where each kind of file lives (generated from the project's config), the thread format, the
  commands, and a list of **actions**, each with a trigger and steps: *session start*, *reply to
  waiting threads*, *checkpoint* (P2), *add a figure* (P3; SVG + PNG), *publish an artifact* (P8).
  The project's own `AGENTS.md` / `CLAUDE.md` points to it. Packaging these actions as
  harness-specific auto-invoked skills is deferred.
- **The name** lives in `lectern/__init__.py: NAME`, the package directory, and `pyproject.toml`
  (name + console script). The config filename and the agent-guide filename derive from `NAME`.
  `AGENTS.md` carries the rename checklist.

## 12. Testing

- **Hermetic (pytest, `tests/`):** config validation; plugin loading; address parsing; thread format
  lossless round-trip and edge cases (fences, placeholders, verdicts, archive namespacing, injection
  guard); anchor resolution; Python↔JS anchor parity (Node, loud failure if Node is missing); every
  module's readers on the example project; API routes via an in-process server (including 409, 400,
  path containment, Origin rejection); CLI commands.
- **End-to-end (`tests/browser/`):** headless Edge/Chrome over the DevTools protocol against a
  throwaway copy of the example project, asserting the thread-panel behaviours (document order, click
  sync both ways, collapsed sections, in-view marker, draft binding, reload position, real mouse
  input, narrow layout, no uncaught page errors). Never writes to anything but its temp copy.
- **Adopting-project checks** live in the adopting project, not here: e.g. lossless parse of all of
  its real thread files and `lectern check` in its CI or checkpoint routine.

## 13. Phases

| Phase | Delivers | Done when |
|---|---|---|
| **P1** | repo, config, plugins, addresses, safewrite, thread service, HTTP + CLI core, shell + thread panel, **reviewer** module, `AGENTS.md`, `LECTERN.md` v0, example project, tests | reviewer at parity with the reference implementation's gutter v2 (all its browser checks pass against the example project); an adopting project can switch to `lectern serve` |
| **P2** | **checkpoints** module + home page; `lectern checkpoint` commands; agent *checkpoint* action | an agent can write a checkpoint the human reviews and acknowledges on the home page |
| **P3** | **figures** module; SVG+PNG convention; reviewer figure slots served from it | every image under the roots is browsable with its uses and status |
| **P4** | **LaTeX documents**: `latex-documents` reader, source locations on blocks and threads, `lectern init --format latex` (spec `2026-10-05-p4-latex-documents-design.md`) | a LaTeX project reviews exactly as a markdown one, with one config line changed |
| **P5** | **reviewer refinements**: a revision-round test tool and sandbox; only a reviewer closes a thread; `lectern guide`; resizable columns; a figure viewer; comments on markdown captions; markdown reference patterns (spec `2026-10-16-p5-reviewer-refinements-design.md`) | every item of the spec's §1 holds, in the browser check on both example projects |
| **P6** | **anchors that survive revisions**: snapshots, content-first resolution, a change view on thread cards, source lines for markdown blocks (seed `2026-10-16-p6-revision-anchors-seed.md`) | after a revision round, every thread points at its own paragraph and shows what changed |
| **P7** | **editing in the reviewer**: tracked edits to a block's source, reviewed by the agent (seed `2026-10-16-p7-editing-seed.md`; amends principle 5) | the reviewer edits wording on the page and the agent's review accepts or flags each edit |
| **P8** | **artifacts** module; `lectern artifact add` | artifacts browsable, openable in-page, commentable |
| **P9** | **questions** add-on (off by default) | register browsable with threads; document links |
| later | style guide, connection graph, live refresh, skill packaging, multi-user, agent harness | — |

Each phase gets its own implementation plan in `docs/plans/`.

## 14. Risks

- **Porting a working tool loses hard-won edge-case fixes.** The reference implementation's thread
  parser, anchor resolver and front end carry many regression fixes (fence-awareness, placeholder
  handling, archive namespacing, math-aware selection offsets, drag-select guards, reload restore).
  Mitigation: port the code and its tests together, generalising seams (paths, speaker names) rather
  than rewriting; keep the browser checks as the parity gate.
- **"Fully configurable" sprawl.** Mitigation: config chooses readers and paths only; anything
  cleverer is a plugin reader with its own tests.
- **Two anchor implementations drift.** Mitigation: the parity test (§12).
- **Client-side rendering regressions** (math, figure galleries, collapsed sections). Mitigation: the
  end-to-end check covers each; P1 is not done until it passes.
