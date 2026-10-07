# Backlog

Known follow-ups from the P1 reviews, not yet scheduled. Newest phase first. Each item names where the
problem is and the proposed fix. Promote an item into a phase plan when it is picked up.

## From P4 LaTeX documents (2026-10-05)

### Deferred by the spec (§15)

- **Source lines for markdown blocks.** A markdown thread's `source` gives its file only.
- **Matching figures to manifest entries by graphics path**, not only by `\label{fig:<id>}`.
- **`\import`, `\subimport`, `\subfile`, and the unbraced `\input file`.**
- **Theorem-like environments declared by `\newtheorem`**, with their numbers; they render as
  unknown environments (labelled boxes) meanwhile.
- **Commentable subfigure captions** (a figure's own caption is commentable; a subcaption is not).
- **Citation text in a bibliography style** (author–year) instead of keys; reading `.bbl` files.
- **SyncTeX, or a PDF pane.**

### Found while planning

- **Text inside a figure environment is dropped** with a check note (spec §5.1), so a "figure"
  that is a tabular or a quotation shows nothing. Render a figure body that holds no
  `\includegraphics` as a block inside the slot.
- **A user environment that wraps a float** (`\newenvironment{myfig}{\begin{figure}}{\end{figure}}`)
  is not supported: the float's body is collected up to a literal `\end{figure}`, which never
  comes, so the rest of that file is lost (and reported). Expand user environments before
  collecting a float's body.
- **The adopting project's browser parity check fails 6 content-dependent checks at HEAD**
  ((2h), (2d), (3a)–(3e)): its content currently has no proposed decision and no placed manifest
  figure. Make those checks skip, as (t) now does, when the project lacks what they need.
- **`tests/test_http.py::test_write_guards` flaked once** (status `None`: the connection was
  dropped) during the P4 prototype runs; it passed on every rerun.

## From P3 figures (2026-09-27)

### Backlog

- **Reviewer page loads every image eagerly.** `shell.js`'s `imagesSettled()` flips `loading=lazy`
  to eager because the reviewer view awaits every image before marking the page ready (lazy images
  far below the fold never load). Accepted for P3 (the adopting project's paper view is ~40 images
  / 11 MB from localhost). Proper fix: send each image's intrinsic width/height from the server and
  set them on the `<img>` so layout is final before the bytes arrive, then stop awaiting lazy
  images.
- **Figure item fields `made_by`, `to_make`, `notes` are server-escaped HTML** (`caption_html`) but
  are not named `*_html`, unlike `caption_html`/`note_html`; rename (with the web builders) when
  next touching the item shape.
- **Figure threads: the draft header is "General comment";** a figure-specific header would need
  `openDraft` to accept one.

### From the P3 final-review fix wave (2026-09-27)

- **Slug de-dup crosses kinds.** `**Table x**` then `**Figure x**` produces figure id `x-2`
  ("not in the manifest"), because `uniq()` shares one counter across both kinds. Keep a
  per-kind counter, and look a named figure up by its pre-de-dup slug.
- **"Unplaced" can disagree with the paper view for legacy-syntax entries** whose slug happens
  to match a manifest id: `figure_uses()` counts only `**Figure <id>**`-named entries, so a
  `**[FIG: …]**` entry that resolves to a manifest slot by slug coincidence is still reported
  unplaced. Return all figure entries with a `named` flag so the figures module can tell the two
  apart.
- **`MAX_SCAN` bounds listed (unclaimed) images, not files walked** -- a `scan` root with many
  claimed images alongside a few unclaimed ones (seen on the adopting project's `sim_output`:
  ~14k files across 233 directories) can still walk the whole tree before the cap ever bites.
- **A `scan` directory that does not exist is silently empty**; make it a `check` problem instead.
- **`web/figure.js`'s header comment** ("everything escaped except `*_html`") **is false** for
  `made_by`/`to_make`/`notes` (also server-rendered HTML but not named `*_html` yet) -- fix
  together with the `*_html` rename above. The browser check also does not cover the error tile
  (`imageTile` with no `src`).
- **Ledger, smaller items found during the fix wave:** the "empty groups hidden" loop test
  passed pre-fix by accident (comment on it so a future refactor cannot silently reintroduce the
  same accidental pass); `_claimed()`/`check()` repeat the same resolve-and-walk shape; the
  placed `<ol>` renders empty (rather than being omitted) when a filter leaves only unplaced
  figures; the (3a) browser-check screenshot is not framed on a manifest slot; `caption_html`
  shows literal backticks from manifest text (render as inline code, or drop the backticks in
  manifests instead).

## From the P2 final review (2026-09-26)

### Done

- **Per-module isolation in `status()`/`home()` (review I1, option C).** Owner-approved (decision
  2 of checkpoint 2026-09-26-a) and implemented on branch `apply-p2-decisions`: `status()`/`home()`
  catch each module's `owes()`/`home_card()` failure, log it to stderr, add
  `errors: [{module, error}]` to `/api/status`/`lectern status` (with a CLI warning line per
  entry), and emit an error card `{module, title, error}` in `/api/home`. `home.js`'s `renderCard`
  renders that card generically without calling the module's `homeCard`, and separately wraps a
  successful `homeCard(el, card, ctx)` call in try/catch so a client-side throw shows inline
  instead of taking down the rest of the home page. Spec `2026-09-26-p2-checkpoints-design.md` §4.4/§5/§10 amended.
- **`$` in checkpoint text renders as math (plan decision 3).** Owner-approved (decision 3 of
  checkpoint 2026-09-26-a): no rendering change; documented in
  `templates/agent-guide-checkpoints.md` and spec §8 on branch `apply-p2-decisions`.

### Backlog

- **The project-mode browser check depends on the real project's decision state.** Checks (2c)
  Approve, (2d) Reject-with-reason and (2h) 409-toast need a `[proposed]` decision in the latest
  real checkpoint; once the reviewer has decided them all, `run_check.py --project …` reports 3
  failures with no code change (seen 2026-09-26 on the first adopting project, identical on main
  39df83b and on 98515b3). Fix: in project mode, seed the throwaway copy with a synthetic latest
  record that carries one proposed decision, or skip those three checks with a stated reason
  when the latest record has none.
- **Error cards have no browser check.** Both `home.js` branches are covered only by the Node
  harness test (`test_web_shell.py::test_home_card_error_isolation`); an end-to-end check needs a
  broken-module fixture that `run_check.py` can load without changing the example project's card
  list.
- **F1's fault isolation also covers the main reader** (`module.py` `_collect()`): the
  `try/except Exception` is not gated on history readers, so a failing main reader's records
  vanish with only a stderr trace and a `check` problem. That is harmless today
  (`MarkdownCheckpoints.entries()` already skips unreadable files), but it is untested. Either
  gate it on history readers or add a test that pins the wider behaviour.
- **The record id comes from front matter, not the file stem.**
  - `records.py:231` prefers the front-matter id over the file stem.
  - `acknowledge` writes through `rec.source`, while `decide` and `applied` write through
    `_path(item_id)`.
  - So a hand-edited front-matter id that differs from the stem yields live buttons that 404.
  - Fix: in `markdown-checkpoints` the stem is the id, or every write goes through `rec.source`.
- **Parse and edit disagree on decision lines.**
  - `_bullets` accepts `-  [proposed]` (two spaces).
  - `decide` requires an exact `- [proposed] `.
  - Fix: one shared matcher for parse and both edits. This also resolves the decide/applied
    marker-check asymmetry.
- **`owes()` checks reader identity instead of `writable`** (`module.py:201`, spec §4.4 "any
  writable record").
- **`status.py:31` runs `list_threads` once per person;** a single scan grouped by `waiting_on`
  would do.
- **`status()` passes only `n` through from module owes;** pass every key except `who`, so that
  P3/P4 owes entries can carry fields without a core change.
- **`cli.py` is 427 lines;** split the checkpoint commands into their own module when P3 adds
  commands.
- **`serialize()` with an empty summary emits a double blank line** (unreachable through
  `new`).
- **`Decision.to_json` has no direct test.**
- **The reader has a dead `self.where` attribute;** `path_in_root` resolves and stats twice.
- **`home_card`/`owes` call `_collect()` twice per request.**
- **`status._title` does not guard `parse_address`;** `routes.py` has needless local imports.
- **HTTP: author is validated before the id** (a 400 masks a 404); the read-only `_writer` 400
  names no field; no HTTP test sends malformed body types.
- **CLI:** `_sha_for` builds the full item just to read its sha (`module.resolve(id)[0].sha`
  would do); `list` prints "no checkpoints" and then runs an empty loop.
- **Guide:** the session-start steps hardcode the numbers `3.`/`4.`.
- **Web:**
  - the home DOM shape is covered only by the browser check;
  - `h()` is duplicated in `home.js`, `checkpoints/static/view.js`, `checkpoints/static/record.js`,
    `reviewer/static/view.js`, and now `figures/static/view.js` (P3's copy — 5 total); move it to
    `web/dom.js` when next touched;
  - `encodeURIComponent` is used in the home import but not in the shell's import;
  - `test_view_contract` checks strings only;
  - `wireDblclick` duplicates the reviewer's version (move it to `web/text.js` when a third view
    needs it).
- **Browser check:** the (2c) header wording differs from its name.

## From the P1 final review (2026-09-25)

### Thread panel (web/threads.js)
- **Restored reply match is header-only.** Headers repeat ("General comment", two paragraph-level
  comments on the same paragraph). After archiving shifts thread ids, restored text can still land on a
  different thread that shares the header. Also store the first entry's first ~80 characters and
  compare both; optionally, on an id mismatch, restore into the unique same-item card whose header and
  first entry match instead of showing an unsent notice.
- **`navigatingAfterWrite` never resets** if the user stops the reload in the few milliseconds before it
  commits; closing the tab afterwards would not warn. Reset it on a short timer.
- **Old-format stored replies** (plain text, from before the header-matched format) fail `JSON.parse`
  and are skipped silently. Show them as unsent notices instead.

### End-to-end check (tests/browser/check.js)
- **`evaluate()` retry can hide a one-off navigation.** It retries once on CDP "navigated or closed"
  errors, which absorbs a single unexpected reload and can run a clicking expression twice. Print
  `RETRY <check>: <reason>` for every retry and count retries in the summary; better, allow retries
  only straight after a navigation the harness started. Root cause of the flake is still unknown.
- **Listeners leak between checks.** `withDialogWatch` and `loadAndPrepare` register `cdp.on(...)`
  listeners that are never removed, so every dialog after check (u) is silently accepted by stale
  watchers. Add listener removal.
- **Check (r) leaves its typed reply in sessionStorage** for the rest of the run (this is what made (x)
  fail on a real project before its assertion was narrowed). Have (r) click Cancel when done.

### Write path (safewrite.py, threads/store.py)
- `_unlink_with_retry`'s warning spells the tool name literally; use `NAME`.
- An `OSError` other than `PermissionError` raised inside the unlink `finally` can mask the original
  exception.
- Narrow race: a refused writer's new-directory cleanup can remove a directory a concurrent valid
  writer just created, before it opens its lock file → an unnamed 500. Retry the lock open after
  re-creating the directory on `FileNotFoundError`.
- Consider OS-level locks (`msvcrt.locking` / `fcntl.flock`) instead of the lock file: released
  automatically when a process dies, so no staleness guess (and no two-waiter race on a crashed
  writer's lock).

### Config and matching
- `_glob_regex` (create-vs-live check) is case-sensitive and treats `\` literally, unlike `Path.glob`
  on Windows. A config differing only in case or using backslashes could get a false "could never find"
  error.
- `documents.py`: `RE_H1` and `split_sections` are not fence-aware (a `## ` inside a fenced block in a
  draft is treated as a heading).

### CLI and docs
- `init` branch "config absent, guide present" is untested.

### Before publishing the repo
- `docs/plans/2026-09-24-p1-core-and-reviewer.md` Tasks 18–21 still describe the first adopting
  project's structure (section and file names, counts). Move those tasks into the adopting project's
  own docs (its adoption spec already lives there) rather than fictionalising them.
- Choose the final name (a `lectern` package already exists on PyPI).
