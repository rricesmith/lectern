# Backlog

Known follow-ups from the P1 reviews, not yet scheduled. Newest phase first. Each item names where the
problem is and the proposed fix. Promote an item into a phase plan when it is picked up.

## From P5 reviewer refinements (2026-10-16)

- **Threads still point at the wrong paragraph after edits**: the subject of P6 (seed
  `docs/specs/2026-10-16-p6-revision-anchors-seed.md`). `tests/browser/revision_round.py` writes
  the expectations (`round.json`) its first browser check should assert.
- **A LaTeX caption thread's header reads `¶N`**: LaTeX captions are in the paragraph sequence
  (P4), so `block_label` cannot name them `Figure 2.1` as it names markdown captions. Give the
  reader a way to label a block (e.g. a `label` field on the block) and use it in the header.
- **One pattern match, one link**: "Sections 6 and 8" links only "Sections 6" unless the project
  adds a pattern for the second number. A pattern with a repeated group (or a list form) would
  link both.
- **The revision round finds a markdown block by a plain 30-character run**: a paragraph whose
  text is mostly inline markup or math is never chosen. Use markdown source lines once P6 adds
  them.
- **The sandbox's markdown project is the small invented example** (three documents). A longer
  invented markdown document would exercise drift better in P6.
- **The checkpoint record view still orders threads by pid number**, not page position. No caption
  blocks occur there today; switch it to page order with the reviewer's `ordinal` if they ever do.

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
- **Live refresh on file change** (architecture §8, later add-ons): the page shows an edit to the
  sources on the next load only.

### Found during P4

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

From the final review (2026-10-07), by the plan task that wrote the code:

- **An unclosed verbatim environment swallows the rest of its file silently** (Task 1).
  `lexer.tokenize` takes everything after `\begin{verbatim}` (or `lstlisting`, `minted`,
  `comment`) to the file's end when no `\end{…}` follows, and §4.1 wants a `check` problem. Flag
  the token as unclosed and have `Converter.verbatim` report it with file:line.
- **`detokenize` loses `\verb*` and the delimiter** (Task 1). A `VERB` token keeps only its body,
  so the raw rendering of `\verb*+a|b+` reads `\verb|a|b|`. Keep the star and the delimiter on
  the token and write them back.
- **A raw `\url` / `\href` argument after a line end is not read raw** (Task 1). The lexer looks
  for the `{` of a `RAW_ARG_COMMANDS` argument on the same line only, so a `%` in a URL on the next
  line starts a comment. Skip one line end and the blanks after it, as TeX does.
- **`mathenv.split_rows` matches `\begin` / `\end` without a word boundary and ignores `\\*`**
  (Task 2): a macro named `\endpoint` shifts the environment count, and a `\\*` row end leaves
  its `*` at the start of the next row. Match `\begin{` / `\end{` only, and take an optional `*`
  with the `\\`.
- **`.bib` author edge cases** (Task 3). `bib.describe` takes "and others" for a surname and the
  last word of a brace-grouped corporate author (`{Lake Survey Office}`) for its name, and keeps
  the backslash of a literal `\&`; `bib.parse` misreads an entry whose `(…)` delimiters hold a
  stray parenthesis. Write "et al." for "and others", keep a fully braced author whole, decode
  `\&`, and match the entry's own closing delimiter.
- **The message for an extensionless graphic has an empty suffix** (Task 3):
  `graphics.resolve_panel` says " with no browser-viewable SVG, PNG or JPG beside it" for a file
  found without an extension. Say "a file with no extension" there.
- **References to footnotes and `\refstepcounter` targets render `span.ref`, not `a.ref`**
  (Task 4): their `Numbered.node` is None at the top level, so `ref_link` has no item to link.
  Point them at the paragraph block that holds them once it exists.
- **`\nameref` renders the number** (Task 4): `render_ref` treats it as `\ref`. Render the
  target's title (a heading's text, a caption's).
- **Unsupported macros are silent in `expand_all`** (Task 4): a `\def` with delimited parameters
  used in math, a label or a path is left unexpanded without a `check` problem, unlike in text.
  Report it as `expand()` does.
- **An unclosed `{` or environment in the preamble is silent** (Task 4): `reader._build` resets
  the converter's frames and environments after the preamble without `close_since`. Report what
  the preamble left open, as the body does.
- **An unknown environment wrapping `\chapter` in chapter or section mode** (Task 4) is a
  container, so the heading inside it renders as bold text and starts no item. Let an unknown
  environment holding a split-level heading be transparent, or report it.
- **`\end` inside an argument ends the environment silently** (Task 4):
  `\textbf{x \end{itemize}}` ends a list opened outside the argument with no `check` problem.
  Refuse an `\end` whose environment was opened outside the current argument, and report it.
- **A declaration in a list item does not reach a nested list, and a stray `<br>` precedes it**
  (Task 4): the nested container reopens no tags of the outer list, and its `par()` writes a line
  break first. Reopen the enclosing item's tags in a nested container; write no break before a
  block.
- **An empty `<b></b>` in a `<ul>`** (Task 4) for a declaration before the first `\item`. Emit no
  tag into a list sink outside an item.
- **Tags opened outside an inner environment can be lost** (Task 4, malformed input): when a
  group closes while an inner container's sink is current (`\todo{ \begin{enumerate} …` never
  closed), `pop_frame` writes the close tags only into the current sink, so the outer `<span>`
  stays open. Write each tag's close into its own sink when that sink is open. The fuzz test's
  fixed seed does not reach it; about one mutation in a thousand at other seeds does.
- **A figure inside a top-level `render_inline` context flushes late** (Task 4): a figure in a
  footnote is placed at the next top-level block, so its `after_pid` can be a later paragraph.
  Flush pending slots when the paragraph that holds the context ends.
- **A longtable that falls back to source keeps its number but shows no caption** (Task 5, §5.3):
  `tables.convert` returns only the `pre.tex-raw`. Render the caption rows before the source.
- **The stray-`&` message blames braces or `\input` when an unknown environment holds the `&`**
  (Task 5), e.g. a `tblr` inside a cell. Name the environment when one holds it.
- **Early macro expansion freezes a `\renewcommand` inside a tabular** (Task 5): `tables.convert`
  expands every user macro before splitting rows, with the definitions in force before the
  table, so a redefinition in the body never reaches the rows after it. Expand row by row, or
  only the macros whose bodies hold `&` or `\\`.
- **Rows from an `\input` file** (Task 5) fall back to source when they hold `&`, and a
  single-column table's rows from one still collapse into one cell silently. Splice the
  `\input`'s tokens into the body before splitting rows.
- **Figures with several captions** (Task 5): the second `\caption` is reported and not shown.
  Show one caption block per caption.
- **No test of a junction or symlink root for "compared by resolved file"** (Task 6, §17.2): the
  Final-mismatch test reaches the image through two roots of one tree. Add one through a junction
  root (`make_junction` in `tests/test_figures_module.py`).
- **A cold CLI listing parses markdown documents to learn they carry no lines** (Task 6):
  `source_locators` loads each markdown document to answer `{path, null, null}`. Use the reader's
  `source_format` to skip the load.
- **No test of the per-anchor fallback** (Task 6): `ThreadService._add_sources` with a module that
  has only `source_location` is untested. Add a module with only that hook to a test.
- **Light-theme `lightgray` is `gray` at 1.03:1** (Task 8): `--tc-lightgray` and `--tc-gray` in
  `view.css` are nearly the same colour. Make them distinct.
- **The error tile repeats the name** (Task 8) for the missing and outside-root reasons
  (`<code>x.png</code> missing: x.png`). Drop the name from those reasons.
- **No test reaches a panel's `wanted`** (Task 8). Assert it in `tests/test_web_latex.py`.
- **A figure thread target's title escapes its number twice** (found in the fix wave):
  `figureTargets` builds the title with `slotLabel`, which escapes for markup, and the panel sets
  it as text, so an `.aux` number holding `<` or `&` reads `&lt;`. Use the plain number there.
- **`init --main` is ignored with `--format markdown`, and not checked for existence** (Task 9).
  Refuse `--main` without `--format latex`; report a main file that does not exist.
- **Browser check (4a) queries every `[data-pid]` on the page** (Task 10). Scope it to
  `.reviewer .doc`.
- **For the owner (spec level): `split = "auto"` picks file mode for any body `\input`**, so a
  single-file article with one `\input{table}` loses its body text (`check` reports it). Proposal:
  file mode only for `\include`, or only when the body has no text outside its includes.
- **The LaTeX element styles reach markdown documents** (spec §18): `.prose > h4`, `.prose pre`,
  `.prose blockquote`, `dl` and `.figure.flash` apply to the same elements in a markdown
  document. No markdown content uses them today; if a markdown project objects, scope them with
  an item `format` field.

From the re-review of the final fix wave (2026-10-07):

- **`tables._covered` recurses outside the nesting limit**: a covered cell under a `\multirow`
  holding ~1,500 nested `\multicolumn{1}{c}{…}` raises `RecursionError`. The build-level catch
  keeps it from a 500, but the whole document goes blank. Unwrap `\multicolumn` in a loop.
- **A failed parse is noisy**: it is not cached, so a deterministic failure (e.g. a
  `RecursionError`) is re-parsed on every call; with no items, `lectern check` lists every
  reviewer thread file as an orphan, burying the one real problem; and the backstop's `OSError`
  message does not name the file. Cache a failed parse on its stat signature (retry only an
  `OSError`), skip the orphan check when the reader reports a failed parse, and name the file.
- **Test helpers shared across test modules**: `tests/test_latex_refs.py` imports `KATEX_DRIVER`
  and `katex_source` from other test modules. Move them into `tests/latexkit.py`.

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
