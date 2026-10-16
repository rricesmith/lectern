# lectern P5 — reviewer refinements

**Date:** 2026-10-16
**Status:** approved (project owner, 2026-10-16). The decisions in §11 were agreed in dialogue the
same day.
**Parent spec:** `2026-09-24-architecture.md` (§6 threads, §8 reviewer, §11 agent guide, §13
phases). Where the two differ, this one wins for P5.
**Phase order:** P5, P6 and P7 come before artifacts, which becomes P8; the questions add-on becomes
P9. Architecture §13 is updated to match. P6 and P7 are seeded in
`2026-10-16-p6-revision-anchors-seed.md` and `2026-10-16-p7-editing-seed.md`.

## 1. Goal

**Done when:**

- a test environment reproduces a review round on demand, on LaTeX and on markdown content,
  without touching a real project (§2);
- only a reviewer closes a thread, whatever an agent writes (§3);
- a project's agent guide is brought up to date with one command, and `lectern check` reports a
  stale one (§4);
- the reviewer's columns can be resized, the contents column can be collapsed, and the widths
  persist (§5);
- a click on any figure image opens it full-window, with zoom and pan (§6);
- figure and table captions in markdown documents take comments, as LaTeX captions already do (§7);
- a markdown project can turn its plain-text cross-references ("§3", "Section 3", "Table cuts")
  into links that behave like LaTeX references, and the browser check follows references of
  every kind (§8).

**Out of scope:** threads that point at the wrong paragraph after edits, and the change view (P6);
editing documents from the browser (P7); comments on subfigure captions (backlog).

## 2. Test environment

### 2.1 The revision round

`python tests/browser/revision_round.py DIR [--seed N] [--threads N]` plays one review round on
the project in `DIR` through the CLI, the way a reviewer and an agent would:

1. **As the reviewer** (the first person with role `reviewer`), it starts N threads (default 12)
   spread over the items: about two thirds on a quoted span, the rest on a whole paragraph
   (`lectern comment --pid --quote`).
2. **As the agent** (the first person with role `agent`), it edits the sources:
   - it inserts a new paragraph near the start of every item that has a thread;
   - it changes one word inside about half of the quoted spans;
   - it deletes one paragraph that has no thread.
3. **As the agent**, it replies to every thread, saying what changed.

It writes `DIR/round.json`. For each thread, the file records:
- the thread id;
- the block the thread was made on (pid, and its text before the round);
- the text of the block the thread should point at after the round.

P6 turns these expectations into a browser check. In P5 the round is used by eye.

- **Safety.** It edits documents, so it refuses to run unless `DIR` holds a marker file
  `.lectern-sandbox`.
- **Finding a block in its source.** A LaTeX block is found by its lines (P4 §6). A markdown block
  carries no lines yet, so the round finds it by a run of its text that occurs verbatim exactly once
  in its file. It skips blocks it cannot find.
- **Repeatability.** The same seed gives the same round.

### 2.2 The sandbox

A sandbox for looking at the reviewer by hand. It lives outside the repository. Its location and
commands are machine-specific and belong in `CLAUDE.local.md`. Requirements:

- one LaTeX project and one markdown project, each a disposable copy holding the
  `.lectern-sandbox` marker;
- each titled "SANDBOX — …" in its `lectern.toml`, so the page itself says it is a test;
- commands that:
  - serve either project;
  - refresh its sources from the original, keeping its threads;
  - reset it, putting sources back to the original and deleting its threads;
  - run a revision round on it;
- no command ever writes to an original.

A sandbox's content is sample text. Edits made there exist to exercise lectern and are never
reviewed as writing.

## 3. Who closes a thread

### 3.1 The rule

Architecture §6.1 resolved a thread on a closing entry by any speaker, so an agent that followed the
guide's "`RESOLVED <date>` note" closed threads the reviewer had never approved. From P5:

- A thread is **resolved** when its last entry is a closing entry written by a person whose role is
  `reviewer`. A closing entry begins, at its very start, with a verdict (`APPROVE`, `APPROVED`,
  `REJECT`, `REJECTED`, optionally bold) or a `RESOLVED` note. These are the same words as before.
- The same words at the start of anyone else's entry are ordinary text: the thread stays open and
  waits on the reviewer (§6.3's counterpart rule). Such an entry has no `verdict` in the API.
- Archived threads stay resolved, as before.

A live thread whose last entry is an agent's closing note reopens, waiting on the reviewer. That is
the intended effect: the reviewer never closed it.

### 3.2 Writes

The thread service, and therefore HTTP and CLI alike, refuses with 400:

- a reply carrying a `verdict` from someone who is not a reviewer: "only a reviewer approves or
  rejects a thread";
- a reply or a new thread from someone who is not a reviewer whose text begins with a closing word:
  "only a reviewer closes a thread; say what changed instead".

The CLI's own check stays: a reviewer whose `reply --text` begins with `APPROVED` or `REJECTED` is
told to use `--verdict`.

Authors are not authenticated (architecture §1, non-goals): whoever writes as the reviewer *is* the
reviewer. The guide tells agents to write only as themselves (§4.2).

### 3.3 Code

`mdstore.parse` takes the speakers whose closing entries count (`closers`). With none given, it
behaves as today, for callers that only check round-tripping (`check`). The thread service passes
the reviewers: when listing threads, in `open_count` and through it in `waiting_on`.

## 4. Keeping the agent guide current

### 4.1 `lectern guide [--write]`

`lectern guide` prints the guide that the current config and lectern version generate. `--write`
replaces `LECTERN.md` with it, and is the only command that overwrites the guide; `init` still
never does.

### 4.2 Guide text

The Threads section says:

- Only the reviewer closes a thread: Approve or Reject on the page, or a `RESOLVED` note of their
  own.
- After making a change, reply saying what changed. The thread then waits on the reviewer. Never
  begin a reply with `APPROVED`, `REJECTED` or `RESOLVED`: lectern refuses it.
- Write only as yourself (`--as <agent>`), never as the reviewer.

### 4.3 Check

`lectern check` reports this problem when `LECTERN.md` exists and differs from what `guide`
prints:

> `LECTERN.md is out of date for this config and lectern version; run 'lectern guide --write'`

A guide that was changed by hand is reported too. The guide is generated; project-specific
instructions belong in the project's own `AGENTS.md` or `CLAUDE.md`, which point to it.

## 5. Resizable columns

**Today:**
- the contents column is a fixed 220px and the thread panel 340px;
- the page is capped at 1500px;
- below 1100px everything stacks into one column, with the panel under the whole document;
- at a 1200px window the document column is about 530px wide.

**From P5:**

- **Handles.** A drag handle sits in the gap between the contents and the document (reviewer page),
  and in the gap between the view and the thread panel (every page that shows the panel). It shows
  on hover and on keyboard focus.
- **What moves.** Dragging sets the side column's width, and the document takes the rest.
  - The contents column ranges from 140 to 400px.
  - The panel ranges from 260px to half the window.
  - The document column is never narrower than 360px; the drag stops there.
- **Collapse.** Dragging the contents handle past its minimum collapses the contents to a narrow
  strip with a button that reopens it. The same button collapses it.
- **Reset.** A double-click on a handle restores the default width.
- **Keyboard.** A handle is a focusable `role="separator"` that reports its value. ←/→ move it by
  16px (with Shift, 64px); Enter collapses or reopens the contents.
- **Memory.** Widths and the collapsed state are saved per project in the browser (localStorage,
  through `ctx.storageKey`). They are applied before the first paint, so the reload after a save
  does not jump.
- **Room.** The page's maximum width rises from 1500px to 2000px. The prose keeps its 40em
  measure; the handles decide how much room the columns around it get.
- **Narrow windows.** The one-column layout starts below 760px instead of 1100px. Between 760px and
  1100px the contents start collapsed, unless the reader has opened them.

With the contents collapsed and the panel at 300px, a 1200px window leaves the document about
760px.

## 6. Figure viewer

- **Open.** A plain click on a figure image opens it in a full-window viewer. This covers every
  figure image: a document figure, a panel, a gallery candidate, a reference or current image of a
  manifest figure, and the images on the figures pages. Where an image is a link today, a
  Ctrl/Cmd/Shift-click or a middle click still opens the file in a new tab.
- **View.** On a dark backdrop, the image is scaled up or down to fill the window. Below it are the
  figure's label and caption (read-only) and the file name.
- **Zoom.**
  - The wheel or a pinch zooms around the pointer, from fit up to 8×.
  - `+` / `−` and the on-screen buttons zoom around the centre.
  - `0` and a button return to fit.
- **Pan.** Dragging pans a zoomed image.
- **Close.** A click without a drag, on the image or on the backdrop, closes the viewer, as do Esc
  and the × button: click to blow up, click to come back.
- **Step.** For a figure with several images (panels, gallery candidates, the reference and current
  columns of a manifest figure), ←/→ and on-screen arrows step through them, showing "2 / 4".
- **Behaviour.** The viewer is a modal dialog. Focus moves into it and returns to the image when it
  closes, and nothing behind it scrolls. It is one shared module, `web/lightbox.js`, used by the
  reviewer and figures views.

The viewer's caption is not commentable. The caption in the document is (§7).

## 7. Comments on markdown captions

LaTeX captions are already blocks (P4 §5.2). A markdown caption is drawn from the figure list
without a block, so nothing in a markdown figure takes a comment except the figures module's
Comment button on a manifest slot.

- **A caption block.** A markdown figure-list entry with a caption gets a caption block: a
  `<span class="caption-text" data-pid="…">` around its caption HTML, with `in_figure` naming the
  figure. It is one of the item's `blocks` like any other, so:
  - selecting its text or double-clicking it opens a comment;
  - `lectern comment --pid` reaches it;
  - anchors resolve to it on both sides (Python and JS);
  - `check` sees it.
- **Its pid.** The pid is `<item>-fig<N>` or `<item>-tab<N>`, where N is the number the page shows
  ("Figure 2", "Table 1"). It sits outside the paragraph sequence, so no existing `-p<n>` pid
  moves.
- **Its header.** The default thread header for such a pid is `Figure 2 · “quote”` (or `Table 1 ·
  …`, or `Figure 2` alone for a comment on the whole caption). `anchors.py` and `anchors.js`
  produce the same header.
- **Its order in the panel.** A caption thread sorts where its figure is drawn. The reviewer view
  orders threads by their block's position on the page instead of the number in the pid. For
  `-p<n>` pids this is the same order as today.
- **The manifest Comment button stays.** It comments on the figure itself (`figures/<id>`); the
  caption comments on the document's use of the figure.

Images themselves do not take comments (§11, decision 4). A browser check comments on a caption in
both example projects, so the LaTeX path is covered too.

## 8. References

### 8.1 LaTeX: coverage

References already link (P4 §8), but the browser check follows only one, to a block. It is extended
to follow one reference of each kind the LaTeX example has:
- a section heading;
- a figure;
- a table;
- an equation;
- a reference into an item that is collapsed, which must expand.

A hermetic test asserts that every `\ref` in the example renders a link whose target exists on the
page.

### 8.2 Markdown: reference patterns

A markdown project lists the plain-text forms its documents use for cross-references, and the
reader turns the matches into links:

```toml
[modules.reviewer]
reader = "markdown-documents"
documents = "docs/*.md"

[[modules.reviewer.references]]
pattern = '§\s?(?P<item>\d+)'

[[modules.reviewer.references]]
pattern = 'Sections? (?P<item>\d+)'

[[modules.reviewer.references]]
pattern = '(?:Figure|Table) (?P<figure>[A-Za-z0-9_-]+)'
```

- **`pattern`** is a regular expression with exactly one of the named groups `item` or `figure`.
  An invalid one is a config error that names it.
- **`item`** links to the item whose id equals the captured text, or, when both are numbers, has
  the same value ("3" finds item "03"). The link opens that item at its head.
- **`figure`** links to the figure or table with that id (a figure-list id or a manifest id), in
  the document that shows it.
- **The link.** The whole match becomes `<a class="ref" href="#/reviewer/<item>">`, with
  `data-target-fid` for a figure. LaTeX references use the same element, so a click does what it
  does there: expand, scroll, flash, update the URL.
- **Where patterns apply.** In running text, captions and headings; never inside code, math,
  citations or existing links. Patterns are tried in order, and an earlier pattern wins where two
  matches overlap.
- **Anchors.** Linking changes no block's text, so anchors are unaffected.
- **No target.** A match whose target does not exist stays plain text, and `lectern check` lists it
  (`03: "§12" matches no item`).
- **Starter config.** `lectern init` writes the option as a commented example for markdown
  projects.

The example markdown project gains cross-references and the option. The browser check follows one
item reference and one figure reference there.

## 9. API, CLI and guide changes

- **Thread JSON.** `verdict` appears only on a reviewer's entries (§3.1).
- **`POST /api/threads` and `POST /api/threads/entries`.** They return the 400s of §3.2.
- **Item JSON.** A markdown item lists its caption blocks (with `in_figure`), and a markdown figure
  slot carries `caption_pid`, as a LaTeX slot does.
- **CLI.** New command: `lectern guide [--write]` (§4.1).
- **Docs.** `docs/api.md` and `templates/agent-guide.md` are updated to match.

## 10. Tests

- **Hermetic:**
  - the resolution rule: closing words from a reviewer and from an agent, the verdict refusal, and
    both write paths;
  - `open_count` and `waiting_on` for a thread whose last entry is an agent's `RESOLVED` note;
  - `guide --write` and the stale-guide check;
  - caption blocks: their pids, their text equal to what `blockText` reads, and both header mirrors
    in the parity test;
  - reference patterns:
    - config errors;
    - an item found by value;
    - a figure;
    - overlapping matches resolved in pattern order;
    - no links inside code, math or existing links;
    - block text unchanged;
    - the `check` problem for a match with no target;
  - the revision round on a copy of each example project: the same result for the same seed, a
    refusal without the marker, and the shape of `round.json`.
- **JS (Node harness):** the viewer's zoom about a point and its clamping, and the handles' width
  clamping, as pure functions.
- **Browser check, both example projects:**
  - drag a handle and reload: the width is kept;
  - collapse the contents column;
  - in the figure viewer: open, zoom, step, close by a click and by Esc, with no pane scrolled;
  - comment on a caption;
  - follow each kind of reference (§8).

## 11. Decisions

1. Only a reviewer closes a thread. Closing words from anyone else are text, and the service
   refuses them from a non-reviewer (owner, 2026-10-16: threads "should stay pending and unresolved
   until approved is clicked").
2. A stale `LECTERN.md` is a `check` problem; regenerating it is explicit (`guide --write`).
3. Markdown cross-references come from patterns in the project's config, not a fixed syntax (owner,
   2026-10-16), so existing drafts link without being edited.
4. Captions take comments; images do not (owner: "just the figure text should be good").
5. Markdown caption pids live outside the paragraph sequence, so adopting P5 moves no existing
   anchor. P6 makes anchors robust to such moves, but P5 must not depend on it.
6. The figure viewer closes on a plain click (owner: "click to zoom back out again").
7. The revision round refuses a directory without the sandbox marker.
8. Column widths are a browser preference, not project state, so they live in localStorage, not in
   files.

## 12. Risks

- **One grid serves every view.** Resizing must not break the figures and checkpoints pages or the
  narrow layout. Mitigation: the browser check visits every page at two window widths.
- **Reopened threads.** A project whose agent closed live threads sees them reopen. Mitigation: they
  wait on the reviewer, which is the behaviour the reviewer asked for.
- **Patterns that over-match.** A reference pattern can catch ordinary words. Mitigation: a match
  with no target stays plain text, the project owns its patterns, and `check` lists the matches
  that did not resolve.
