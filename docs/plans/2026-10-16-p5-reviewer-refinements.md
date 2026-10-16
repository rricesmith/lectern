# lectern P5 — reviewer refinements: Implementation Plan

**Goal:** the approved spec's §1: a revision-round tool and a sandbox; only a reviewer closes a
thread; `lectern guide` and a stale-guide check; resizable columns; a figure viewer; comments on
markdown captions; markdown reference patterns, and browser coverage of references of every kind.

**Spec:** `docs/specs/2026-10-16-p5-reviewer-refinements-design.md` (section numbers below refer to
it). Parent: `docs/specs/2026-09-24-architecture.md`.

**Approach:** unlike P4's plan, this one does not carry the code. Each task names its files, the
behaviour to build (the spec has the detail), the tests to write first, and how to verify. Tasks are
small enough to implement and verify in one sitting each.

## Global constraints

- Work on branch `p5-reviewer-refinements`, from `main`. Commit only when the owner asks.
- Python ≥ 3.11, stdlib + `Markdown` only; browser code is plain ES modules, no build step, no
  network. Lines ≤ 100 columns; match the surrounding code's naming and comment density.
- lectern stays project-agnostic: tests and fixtures use the invented example projects and the
  people `AB` and `AI`.
- Never call `scrollIntoView` in front-end code; scroll a pane with `scrollToCenter`.
- Every `[data-pid]` element is a commentable block. The figure viewer's caption is a clone and must
  carry no `data-pid`, `data-thread-id` or `.hl`.
- `anchors.py` and `anchors.js` change together; `tests/test_anchor_parity.py` stays green.
- After every task: `python -m pytest -q`. After any change under `web/` or a module's `static/`:
  `python tests/browser/run_check.py` and `python tests/browser/run_check.py --example latex`, both
  ending `OK`.
- When a route, command or agent action changes, update `docs/api.md` and the guide templates in
  the same task.

## File map

| File | Task | Change |
|---|---|---|
| `tests/browser/revision_round.py` | 1 | new: the revision round (§2.1) |
| `tests/test_revision_round.py` | 1 | new |
| the sandbox (outside the repository) | 2 | machine-specific: described in `CLAUDE.local.md` |
| `src/lectern/threads/mdstore.py`, `threads/service.py`, `cli.py` | 3 | closing rule, refusals |
| `src/lectern/templates/agent-guide.md`, `cli.py`, `check.py` | 4 | guide text, `guide`, stale check |
| `src/lectern/modules/reviewer/documents.py`, `figures.py` | 5, 6 | caption blocks; references option |
| `src/lectern/modules/reviewer/references.py` | 6 | new: pattern linking and resolution |
| `src/lectern/modules/reviewer/module.py` | 6 | resolve reference placeholders; check |
| `src/lectern/threads/anchors.py`, `web/anchors.js` | 5 | `block_label` / `blockLabel` headers |
| `src/lectern/modules/reviewer/static/view.js`, `view.css` | 5, 7 | page-order keys; contents splitter |
| `src/lectern/web/threads.js`, `theme.css` | 5, 7, 8 | orphan label; layout; viewer styles |
| `src/lectern/web/splitter.js` | 7 | new: column handles |
| `src/lectern/web/lightbox.js` | 8 | new: figure viewer |
| `src/lectern/web/index.html`, `web/shell.js` | 7, 8 | panel handle; install both |
| `src/lectern/modules/{checkpoints,figures}/static/view.css` | 7 | narrow breakpoint 760px |
| `tests/browser/check.js`, `run_check.py` | 5–8 | new and changed checks |
| `tests/fixtures/example-project/` | 6 | cross-references and the option |
| `docs/api.md`, `AGENTS.md`, architecture §6.1, `docs/backlog.md` | 3, 4, 9 | docs |

## Task 1: The revision round (§2.1)

- [x] Write `tests/test_revision_round.py` first, on copies of both example projects (`tmp_path`):
  - refuses a directory without `.lectern-sandbox` (exit code 2 from `main`, nothing written);
  - `run_round(dir, seed=1, threads=6)` creates 6 threads (count them with
    `ctx.threads.list_threads`), every one with a reply from the agent;
  - `round.json` holds `seed`, `threads` (each: `thread_id`, `address`, `pid`, `quote`, `before`,
    `after`, `changed`), `inserted` and `deleted`;
  - a source file changed; for a `changed` thread, `after` is `before` with one word replaced;
  - two fresh copies, same seed: identical `round.json`.
- [x] Write `tests/browser/revision_round.py`:
  - `run_round(project, seed, threads)` and `main(argv)` (`DIR [--seed N] [--threads N]`).
  - Reads blocks with `load_context(project).module("reviewer").item(id)`; writes only through
    `lectern.cli.main([...])` (`comment`, `reply`), the agent's and reviewer's own commands.
  - Candidates: `p` blocks not in a figure, at least 60 characters, with a plain window
    (`[A-Za-z0-9 ,.;:()'-]{24,}`) that occurs once in the block text, and that can be found in the
    source: a LaTeX block by `source` lines that no other block shares; a markdown block by a
    30-character plain window occurring once in its file, extended to the paragraph's blank-line
    bounds.
  - Threads round-robin over the items in order; within an item, candidates by `random.Random(seed)`.
    Every third thread is paragraph-level; of the quoted ones, every other has a word changed. A
    changed word: alphabetic, at least 5 letters, once in the block text and once in its source
    lines; it becomes `revised`.
  - Agent edits, applied per file from the bottom up: a paragraph inserted before the first
    candidate of each item that has a thread (`Added in a revision round: this paragraph moves
    every later paragraph down by one.`); the word changes; one uncommented candidate deleted.
  - Replies as the agent: `Revision round: changed “<word>” to “revised” here.` or `Revision
    round: no change here; paragraphs above it moved.`
- **Verify:** the new tests and the full suite pass.

## Task 2: The sandbox (§2.2; outside the repository)

- [x] Build the sandbox §2.2 requires, outside the repository: one LaTeX and one markdown
  project, each a disposable copy holding `.lectern-sandbox`, titled "SANDBOX — …", with
  commands to serve, refresh, reset and run a revision round. Its location, sources and
  commands are machine-specific: they go in `CLAUDE.local.md`, never in the repository.
- **Verify:** a revision round and `lectern check` on both projects; the originals unchanged.

## Task 3: Who closes a thread (§3)

- [x] Tests first:
  - `test_mdstore.py`: with `closers={"AB"}`, an `AI` entry beginning `APPROVED`, `REJECTED` or
    `RESOLVED` leaves the thread open and the entry without a verdict; the same from `AB` resolves;
    without `closers`, today's parametrized cases are unchanged.
  - `test_service.py`: a thread whose last entry is `**AI:** RESOLVED …` is open, waits on `AB`,
    counts in `open_count`; `reply(verdict=…)` as `AI` is a 400; `reply`/`create` as `AI` with text
    beginning with a closing word is a 400; the same as `AB` passes.
  - `test_cli.py`: replace `test_reply_text_refuses_approve_or_reject_but_allows_a_resolved_note`:
    `AI`'s `RESOLVED 2026-01-01` is refused ("only a reviewer closes"); a sentence-case echo passes.
  - `test_http.py`: `POST /api/threads/entries` with `verdict` and `author: "AI"` is a 400.
- [x] `mdstore.parse(text, speakers, archived=False, closers=None)`; `mdstore.closes(text)` (verdict
  or `RESOLVED` note at the start). `ThreadService` passes the reviewers' keys in `_read_item` and
  `open_count`, and refuses as §3.2 in `create` and `reply`. Update the comment in `cmd_reply`.
- [x] Architecture §6.1: a closing entry counts only from a reviewer.
- **Verify:** the suite passes.

## Task 4: The agent guide (§4)

- [x] Tests first: `lectern guide` prints exactly `render_agent_guide`; `guide --write` writes
  `LECTERN.md` (and overwrites); `check` reports a stale guide (changed text, and a guide from an
  older template) and is clean right after `guide --write`; CRLF line ends are not "stale".
- [x] `templates/agent-guide.md`: the three bullets of §4.2 replace the resolution bullet.
- [x] `cli.py`: `cmd_guide`, parser entry. `check.py`: `guide_problem(ctx)` in `check_project`.
- [x] `docs/api.md`: the CLI table, the `reply` row, and a note under Writes on the 400s of §3.2.
- **Verify:** the suite passes.

## Task 5: Comments on markdown captions (§7)

- [x] Tests first:
  - `test_reviewer_documents.py`: an entry with a caption gets a block `<id>-fig<N>` / `<id>-tab<N>`
    (N counted per kind, as the slot's number), tag `span`, `in_figure` = its fid, html
    `<span class="caption-text" data-pid=…>`, text = `html_text` of the caption; no `-p<n>` pid
    changes; an entry without a caption has none.
  - `test_reviewer_module.py`: the item JSON lists the caption blocks; each slot has `caption_pid`
    and its `caption_html` holds the block; `lectern comment --pid 03-fig1 --quote …` works.
  - `test_anchor_parity.py`: headers for `03-fig2` / `03-tab1`, with and without a quote.
- [x] `documents.py`: build the caption blocks in `load()` (after the paragraph blocks), set
  `fig.caption_pid` and `fig.caption_html`. `figures.slot()` uses `fig.caption_html` when set and
  passes `caption_pid`.
- [x] `anchors.py` / `anchors.js`: `block_label(pid)` / `blockLabel(pid)` (`¶12`, `Figure 2`,
  `Table 1`; any other shape `¶<pid>` as today); `default_header` uses it. `threads.js` sets
  `wasIn` to the label and `theme.css` drops the literal `¶`.
- [x] Reviewer `view.js`: order keys by page position: a pid's index among the item's `[data-pid]`
  elements (falling back to `pidOrdinal` when the pid is not on the page) in `orderKey`, the
  selection key and the double-click key.
- [x] Browser check: (h) uses page position; (4b) becomes `(7a) a selection in a figure caption
  comments on that caption`, run on both examples.
- **Verify:** suite; both browser checks.

## Task 6: References (§8)

- [x] Tests first (`test_reviewer_references.py`):
  - config errors: not a table, an unknown key, a bad regex, no group, both groups;
  - `link_references`: whole match wrapped in a placeholder; nothing inside `code`, `pre`, `a`,
    `span.math`, `span.cite`; pattern order wins on overlap; `html_text` unchanged;
  - module resolution: `§3` and `Section 3` find item `03`; a figure id finds the document that
    shows it (`data-target-fid`); an unknown target stays plain text; captions are linked too;
  - `check`: `03: "§12" matches no item`.
  - `test_latex_refs.py`: every `a.ref` in the LaTeX example points at a block or figure that
    exists in its target item, and the kinds heading, figure, table and equation all occur.
- [x] `references.py`: `compile_patterns(value, where)`, `link_references(html, patterns)` (an
  `HTMLParser` pass emitting `<a class="ref" data-ref="item:3">…</a>` placeholders), and
  `resolve_references(html, find_item, find_figure)` (placeholders to links or plain text).
- [x] `documents.py`: the `references` option; link block HTML before tagging and caption HTML.
  `module.py`: resolve in `item()`; list unresolved matches in `check()`.
- [x] `guide.py`'s markdown starter config: the commented example. Example project: the option
  and a few cross-references inside existing sentences (no new paragraphs).
- [x] Browser check: `(8a) every kind of reference scrolls to its target`, one link per kind on
  the page (LaTeX: heading, figure, table, equation; markdown: item, figure), each clicked with its
  target item collapsed first; it must expand, show the target and flash it.
- [x] `docs/api.md`: the markdown reader's `references` option.
- **Verify:** suite; both browser checks.

## Task 7: Resizable columns (§5)

- [x] Tests first: Node-harness tests of `splitter.js`'s pure bounds (`panelBounds(appWidth)`,
  `tocBounds(viewWidth)`, `clampWidth`); `test_web_shell.py` contract: the handle in
  `index.html`, `@media (max-width: 760px)` in `theme.css`.
- [x] `splitter.js`: `makeSplitter(handle, {get, set, bounds, side, onCollapse})` with pointer
  drag, ←/→ (Shift ×4), Enter, double-click reset, `aria-valuenow/min/max`; `applyStoredLayout`.
- [x] `index.html`: `<div id="panel-splitter" class="splitter" role="separator" …>` between view
  and panel. `theme.css`: `.app` columns `minmax(0, 1fr) 32px var(--panel-w)`, no column gap,
  max-width 2000px, explicit grid placement, handle styles, hidden with the panel, one column below
  760px. `shell.js`: apply the stored panel width before the first route; wire the handle.
- [x] Reviewer: columns `var(--toc-w) 32px minmax(0, 1fr)`, a handle between contents and
  document, a collapse button in the contents, `.toc-collapsed`; collapsed by default between
  760px and 1100px with no stored choice. Media queries 1100px → 760px in the reviewer, checkpoints
  and figures stylesheets.
- [x] Browser check: `(5a) dragging a handle resizes and survives a reload`, `(5b) the contents
  collapse and reopen`, `(5c) between 760 and 1100 px: two columns, contents collapsed`; (g) moves
  to 700 px.
- **Verify:** suite; both browser checks; screenshots at 1600, 1000 and 700 px.

## Task 8: The figure viewer (§6)

- [x] Tests first: Node-harness tests of `lightbox.js`'s pure geometry (`fitScale`, `zoomAt` keeps
  the point under the pointer, `clampView` keeps the image over the box, scale bounds 1–8).
- [x] `lightbox.js`: `installLightbox(doc)`: a plain click on `.figure img, .fig-tile img` (not a
  modified or middle click) opens a `<dialog class="lightbox">` with `showModal()`; image fitted and
  transformed (`translate` + `scale`); wheel and pinch zoom at the pointer; buttons and `+ − 0`;
  drag pans; a click without a drag closes (ignored for 300 ms after opening, so a double-click
  does not close it); Esc closes; ←/→ step within the figure (`figure.figure`, else `.fig-cols`)
  with `i / n`; caption cloned from the figure's own `figcaption` and stripped of `data-pid`,
  `data-thread-id` and `.hl`; focus returns to the opener with `preventScroll`.
- [x] `theme.css`: the viewer's styles (both themes). `shell.js`: install once.
- [x] Browser check: `(6a) the figure viewer opens, zooms, steps and closes, and no pane scrolls`
  (on a reviewer figure and on a figure page).
- **Verify:** suite; both browser checks.

## Task 9: Documentation and wrap-up

- [x] `AGENTS.md`: layout (`splitter.js`, `lightbox.js`, `revision_round.py`), "Where things
  stand" (P5 shipped), the browser-check list in `check.js`'s header.
- [x] `docs/backlog.md`: a "From P5" section with anything deferred while implementing.
- [x] Final verification: suite; both browser checks; `lectern check` on both sandbox projects; the
  adopting project's parity run per `CLAUDE.local.md` (read-only copy).
