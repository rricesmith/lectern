# lectern HTTP API and CLI

The server binds 127.0.0.1 only and reads everything from disk on every request. Every
response carries `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`. Errors are
JSON `{"error": "message"}`.

| Status | Meaning |
|---|---|
| 400 | invalid input; the message names the field |
| 403 | wrong `Host` header, or a cross-origin write |
| 404 | unknown module, item, thread, file or route |
| 409 | the file (thread file or checkpoint record) changed since you read its sha, or a document's lines no longer hold the text an edit was made on; nothing was written |
| 500 | server error; details are on the server console only |

## Reads

| Request | Returns |
|---|---|
| `GET /api/project` | `{name, title, root, reviewer, people: [{key, name, role}], modules: [{name, title}]}` (`root`: the project folder's absolute path) |
| `GET /api/status` | who owes what: `{people: [{key, name, role, owes: [{kind, what, address, count?, n?}]}]}` |
| `GET /api/home` | `{you, status, cards: [card], activity: [entry]}`: `you` is the reviewer's key; the status above; one card per enabled module that has one, in nav order (a card may carry `tile: {label, value, detail}`, shown in the row of tiles and linking to the module); `activity`, at most 12 dated entries from every module, newest first: `{date, kind, title, address, module, by?, detail?, summary?, badge?}` (kinds: `checkpoint`, one per record, `badge: "new"` until it is acknowledged; `edit`, the reviewer's edits from the page, one per item, day and author; `run`, a kept, key or superseded run, while scratch and failed runs fold into one entry per day and series; `error`, a module whose activity failed, listed first) |
| `GET /api/<module>/items` | `[{address, module, id, title, status?, date?, stub?, badges: []}]` (badge kinds: `open-threads`, `pending-decisions`, `notes`, `unreviewed-edits`, `stale`, `stale-run`) |
| `GET /api/<module>/items/<id>` | the module's item (reviewer: `{address, module, id, title, stub, source, meta: {status, touched, owner, links: [{label, href}]}, blocks: [{pid, tag, html, text, source, shared?, in_figure?}], figures: [...], editable, edits: [Edit]}`, see "Editing" for the last two; a block's `source` is `{path, line_start, line_end}`, the project-relative file and 1-based inclusive lines it was rendered from (lines null where the reader could not place it, which `lectern check` reports), and `shared: true` marks a block whose lines overlap another block's; see "LaTeX documents" for `in_figure` and the LaTeX slots) |
| `GET /api/threads?target=A&target=B&waiting_on=P&state=open\|resolved\|all` | `{threads: [Thread], targets: [{address, file, sha}]}` (no `target`: every item of every module) |
| `GET /files/<root>/<path>` | a file inside a configured root (containment checked after resolving links) |
| `GET /`, `/web/...`, `/modules/<name>/...` | the shell and module assets |

Thread: `{thread_id, address, index, header, anchor, entries: [{speaker, text, verdict?}],
state, archived, pending, waiting_on: [person], file, sha, source}`. `thread_id` is
`module/item#N` for live threads and `module/item#aN` for archived (read-only) ones.

`source` is where the thread points in the sources now, `{path, line_start, line_end, status}`,
or null for a module that cannot say. The reviewer resolves the anchor against the current
blocks, as the page does, and `status` says how sure that is:
- `exact`, `context`, `normalized`, `block` or `changed` (the commented words were edited) for
  the block found;
- `approximate` for a best guess;
- `orphan` when the text is found nowhere. The location is then the whole item: its file, from
  its first block's first line to its last block's last line.
- null for a thread without an anchor, which is also the whole item.

The lines are null only where the reader could not place a block in its file.

`state` is `resolved` when the last entry closes the thread: it begins with a verdict
(`APPROVED`, `REJECTED`, …) or a `RESOLVED` note, written by a person whose role is `reviewer`.
The same words from anyone else are ordinary text: the thread stays open and that entry has no
`verdict`. Archived threads are always `resolved`.

## Writes

Writes need `Content-Type: application/json`; an `Origin` header, when sent, must be the
server's own. Every write carries the `sha` of the thread file as you last read it (`""` when
the file does not exist yet); a mismatch is a 409. `author` defaults to the reviewer.

| Request | Body | Returns |
|---|---|---|
| `POST /api/threads` | `{target, text, sha, anchor?, header?, author?}` | `{thread_id, sha, file}` |
| `POST /api/threads/entries` | `{thread_id, sha, text?, verdict?: "approved"\|"rejected", author?}` | `{thread_id, sha, file}` |

An anchor is `{pid, quote, prefix, suffix, snapshot?, seen?}`; `quote: ""` anchors the whole
block.
- **`snapshot`** is the block's text when the comment was made. Send it with a new comment: it
  should be the `text` of the block as the page showed it. Without one, the server takes the
  current text of the block `pid` names, when that block still holds the quote. A non-string is
  a 400, and one over 20,000 characters is dropped.
- **`seen`** is written by the server alone, and a `seen` sent with a new comment is ignored. A
  reply refreshes it, in the same write: when the thread's anchor resolves confidently, its
  `pid` becomes the block found and `seen` that block's current text (removed when it equals
  the snapshot). Only the anchor line of the thread changes.

Resolution finds a block by its content, comparing the snapshot or last-seen text with every
block, then the quote and its context. The pid only breaks ties.

Only a reviewer closes a thread. A `verdict` from anyone else is a 400 ("only a reviewer approves
or rejects a thread"), and so is text from anyone else that begins with a closing word
(`APPROVE`, `APPROVED`, `REJECT`, `REJECTED`, `RESOLVED`): "only a reviewer closes a thread".

## Who owes what

`owes` entries, per person in `[people]` order: first `{kind: "threads", what, address, count}`
for every item with open threads waiting on them, one entry per item; `what` reads `1 thread on
<item title>` for a single open thread, `<n> threads on <item title>` otherwise. Then each
enabled module's own entries. The checkpoints module adds `{kind: "decide", n}` (a proposed
decision, owed by the reviewer), `{kind: "apply", n}` (an approved decision not yet applied,
owed by every agent) and `{kind: "declared"}` (the latest record's Owes lines). With editing on,
the reviewer module adds `{kind: "edits", what: "<n> unreviewed edits on <item title>", count}`
for every agent, one entry per item with edits not yet accepted or flagged. The runs module adds
`{kind: "check-run"}` (a stale kept or key run, owed by every agent) and `{kind:
"approve-check", n}` (a check waiting, owed by the reviewer). A module's entry reaches the status
with every key but `who`.

## Checkpoints

One markdown record per checkpoint, `<dir>/<YYYY-MM-DD-letter>.md` (`lectern checkpoint
template` prints the format). `GET /api/checkpoints/items` lists
`{address, module, id, title, date, status: new|acknowledged|history, history, badges}` newest
first; `GET /api/checkpoints/items/<id>` (or `latest`) returns the full item:

```
{address, module, id, title, date, author, history, source, sha, writable,
 acknowledged: {by, date} | null, summary,
 done: [{text, evidence: [{ref, kind: url|commit|address|path, href|null}]}],
 decisions: [{n, text, state: proposed|approved|applied|rejected, by, date, reason,
              applied_by, applied_date, note}],
 owes: [{who, what}], touched: [{address, title|null}], next: [str],
 commits: [{repo, sha, subject}],
 blocks: [{pid, tag, html, text, section, index}]}
```

`blocks` is the text layer anchored comments attach to (pids `<id>-p<n>`).

| Request | Body | Returns |
|---|---|---|
| `POST /api/checkpoints` | `{draft, author?}` | `{item}`; a bad draft is a 400 listing every problem |
| `POST /api/checkpoints/<id>/ack` | `{sha, author?}` | `{item}`; acknowledging again is a no-op |
| `POST /api/checkpoints/<id>/decisions/<n>` | `{verdict: approved\|rejected, reason?, sha, author?}` | `{item}` |
| `POST /api/checkpoints/<id>/decisions/<n>/applied` | `{note?, sha, author}` | `{item}` |

`author` defaults to the reviewer (required on `applied`). Acknowledge and decide need role
`reviewer`; applied needs role `agent`. `sha` is the record's sha as you last read it; a
mismatch is a 409. A decision that is not proposed (decide) or not approved (applied) is a
400; `<id>` may be `latest`; history items are read-only (400).

The draft: `{title, summary, done: [{text, evidence: [ref]}], decisions: [{text, state?, by?,
reason?}], owes: [{who, what}], touched: [address], next: [str], commits: [{repo, sha,
subject}]}`. Evidence refs are URLs, commits (`repo@sha`), addresses (`module/item`) or paths
relative to the project root that exist inside a configured file root.

## Figures

The `figures` module reads a manifest of the project's figures (format: the figures section of
the project's `LECTERN.md`), cited from markdown documents as
`**Figure <id>**` and from LaTeX ones by `\label{fig:<id>}` in the figure environment.
`GET /api/figures/items` lists summary items; `GET /api/figures/items/<id>` returns the full item.

**Resolved image:** `{root, path, note, note_html, name, src | null, svg_src | null,
svg_path | null, error | null}`. `src` is the `/files/<root>/<path>` URL, `svg_src` the SVG
sibling's URL when one exists (`svg_path` its path in the root), `name` the file name, and
`note_html` the note rendered by `caption_html`. An unresolved path has `src: null` and an `error`
string; it is still listed.

**Summary item:**

```
{address, module: "figures", id, title, status, key,
 used_in: [{address, title, number, order, strict}],
 thumb: {reference: image | null, current: image | null}, problems: n, badges}
```

**Full item:**

```
{address, module, id, title, status, key, source, line,
 labels: {reference, current},
 reference: [image], candidates: [image], final: image | null,
 current: {mode: "final" | "candidates" | "to-make", images: [image]},
 made_by, to_make, notes,            # rendered html strings, or null
 used_in: [{address, title, number, order, strict}], problems: [str]}
```

`used_in` is derived, never written: the reviewer module (when enabled) reports which documents
cite each id, with the figure's number there (an integer for markdown, a string such as `"3.2"`
for LaTeX) and its `order` among the document's figures. A `strict` use (markdown
`**Figure <id>**`) of an id the manifest lacks is a `check` problem; a LaTeX label that is not a
manifest id is normal.

| Request | Returns |
|---|---|
| `GET /api/figures/unclaimed` | `{groups: [{dir, images: [image]}], truncated: bool}`: every image under the module's configured `scan` directories that no manifest path names, grouped by directory (computed on request, not cached; stops after listing 5000 unclaimed images, with `truncated: true` past the cap) |

## Runs

The `runs` module keeps a record per run of a simulation, test, sweep, benchmark or data job.
The `markdown-runs` reader (option `dir`, default `"lectern/runs"`, relative to the project
root) reads `<dir>/<id>/run.md`; the format is the "Record a run" action in the project's
`LECTERN.md`. A run's threads default to `<dir>/<id>-review.md`. `lectern run` writes a record
(below); lectern changes a record afterwards only to add a check, a verdict on one, or a new
status. **The code, inputs and outputs a record points at are only read**: git is called with
`--no-optional-locks` and read commands only (`rev-parse`, `diff`, `rev-list`), so not even an
index refresh is left behind.

**Fingerprints.** In a list bullet each backticked reference owns the text after it, up to the
next reference or a `;`. There `sha256 <hex>` (8 to 64 hex digits; lectern writes 16) is the
reference's fingerprint; after a `root@commit` (Code) `(clean)` or `(dirty, diff sha256 <hex>)`
is the state of the work tree under the tracked paths; a reference preceded by `probe` is a probe
command and the text after its `:` its value. Code's `tracked:` bullet lists the paths whose
change makes the run stale (`root:path`, or a bare path in the first code root; none: the whole
root). The last-seen size, mtime and hash of every file hashed, and the latest value of every
probe, are kept in `.lectern/cache/` (which ignores itself in git; deleting it only costs a
re-hash).

**Freshness** compares a run's basis (its Code, Inputs, Config and Environment fingerprints,
with every approved check's basis laid over them) with now: `missing` (an input is gone), `stale`
(tracked code, an input, a config file or a probe changed), `unknown` (could not compare: git
missing, a commit not found, a root not configured), `current`, or `unchecked` (the record pins
nothing down). Outputs are reported apart: `same`, `changed`, `missing` or `unrecorded`.

**Checks.** A Checks bullet `[<who> <date>] <text>` is a check: why a stale run's result still
stands, with a `Basis:` of the current fingerprints of what moved. The reviewer approves
(`[approved <who> <date>]`) or rejects (`[rejected <who> <date>: <reason>]`) it; an approved
check's basis becomes the run's. A kept or key run that is stale or missing is owed by every
agent as `{kind: "check-run", what: "Check run <title> (<what moved>)", address}`; while a check
waits, the reviewer owes `{kind: "approve-check", what, address, n}` instead.

**Summary item** (`GET /api/runs/items`, newest first):

```
{address, module: "runs", id, title, date, started, series | null,
 status: scratch|kept|key|failed|superseded, author | null,
 params: [[name, value]], metrics: [[name, value]],
 fresh: {state, reasons: n, pending: bool} | null,      # kept and key runs only
 badges}                                                # adds {kind: "stale", state}
```

`params` and `metrics` are the Config and Metrics bullets written `name: value`.

**Full item** (`GET /api/runs/items/<id>`): the summary plus

```
{finished, exit, superseded_by: {id, title | null} | null, replaces: [{id, title}],
 source, sha, log: bool,
 lists: {<section>: [{text, refs: [{ref, kind, href | null, exists, image, root | null}]}]},
 blocks: [{pid, tag, html, text, section, index}],
 freshness: {state, reasons: [{kind: code|file|probe, ref, state, detail}],
             outputs: [{ref, state}], pending: {n, by, date, text} | null},
 checks: [{n, by, date, text, verdict | null, decided_by, decided_date, reason}]}
```

`refs` are a bullet's backticked parts: `root:path` (a file under a configured root; `href` is
its `/files/` URL, `image` marks an image), `repo@sha`, a URL or an address. `blocks` is the text
layer anchored comments attach to (pids `<id>-p<n>`).

| Request | Body | Returns |
|---|---|---|
| `POST /api/runs/<id>/checks` | `{note, sha, author?}` | `{item}`; a 400 while another check waits |
| `POST /api/runs/<id>/checks/<n>` | `{verdict: approved\|rejected, reason?, sha, author?}` | `{item}`; reviewer only (403) |
| `POST /api/runs/<id>/status` | `{status, superseded_by?, sha, author?}` | `{item}`; `superseded` needs `superseded_by`, an existing run |
| `GET /api/runs/<id>/log` | | the run's console output (`text/plain`, its last MiB) or 404 |

`author` defaults to the reviewer; `sha` is the record's sha as you last read it (409 on a
mismatch).

**Figures** made by a run: a figure item carries `runs: [{id, address, title, status, how:
made-by|output|same-file, file: same|changed|null, state}]` (the manifest's `Made by:` naming
`runs/<id>`; a run's output at the figure's Final or candidate path; or the same file content),
and a figure summary `runs: [{id, status, state, how}]` and a `{kind: "stale-run"}` badge when one
of its runs is stale or missing.

**Options** (`[modules.runs]`): `dir`; `series` (a table per series of defaults for `lectern run`:
`code` (root names), `track`, `inputs`, `config_files`, `outputs` (lists of `root:path`), `cwd`
(`root:path`)); `probes` (commands, split like a shell would but never run through one, whose
output is recorded in Environment: one short line as it is, else a fingerprint); `probe_files`
(`root:path` files outside git, fingerprinted in Environment); `probe_interval` (`"30m"`, `"6h"`,
`"1d"`: `lectern serve` re-runs the probes that often in the background; without it, only
`lectern run` and `lectern runs refresh` do).

The home card's tile counts kept and key runs, and its rows are the series. `lectern check`
reports a `superseded_by` that is not a run, a superseded run without one, an `author` that is
not a person, a `root:path` in Inputs, Config or Outputs with an unknown root or no file, and the
runs directory or the cache inside a root that does not hold the project.

## Map

The `map` module (option `weights`: `{connections, attention, evidence}`, each 0 to 3, default
1) draws the project as a graph. `GET /api/map/graph` returns:

```
{nodes: [{id, title, address | null, lane, module, status?, date?, key?, stale?, count?,
          support, waiting, measures: {connections, attention, evidence}}],
 edges: [{from, to, kind: cites|shows|made-by|reads|supersedes|touched|evidence}],
 lanes: [{name, title}], errors: [{module, error}], weights}
```

A node is an item (its `id` is its address), a folded group of runs (`runs/~<series>`, with
`count`: every scratch, failed and superseded run of the series), or an input a run reads (lane
`data`, `id` its `root:path`). `connections` counts the distinct nodes it links to or from;
`attention` its thread comments, its module's own count of work on it (the reviewer's edits),
and the checkpoints that touched it or cite it as evidence; `evidence` its own support (a final
figure 1, a kept run 1, a key run 2) plus that of everything it shows or was made by, followed
downstream (a data node: the support of the runs that read it). `waiting` counts its open
threads waiting on the reviewer. A module whose nodes or links fail is listed in `errors`; the
rest of the graph is still returned. `lectern graph [--json|--dot]` prints the same graph.

## Editing (reviewer)

On by default (`editing = false` makes the page read-only). The settings:

```toml
[modules.reviewer]
editing = true                        # the default

[modules.reviewer.edits]
log = "reviews/edits/{item}.json"     # the default; {item} and {stem} as for threads
```

the reviewer edits a block's source lines from the page. Each edit is written to the document at
once and logged, and the agent reviews it. While editing is off every route below is a 400,
and a reviewer item has `editable: false` and `edits: []`.

| Request | Returns |
|---|---|
| `GET /api/reviewer/source?item=ID&pid=PID` | `{path, line_start, line_end, text, shared_with: [pid]}`: the lines the block opens in the editor, `text` with `\n` line ends whatever the file uses. A block whose lines meet another block's opens the whole span, and `shared_with` names the other blocks in it. 400 for a block without lines, or a file holding a carriage return that ends no line; 404 for an unknown item or block |
| `GET /api/reviewer/edits?target=A&state=unreviewed\|flagged\|all` | `{edits: [Edit]}`, by effective state (default `all`; no `target`: every reviewer item) |

| Request | Body | Returns |
|---|---|---|
| `POST /api/reviewer/edits` | `{item, pid, path, line_start, line_end, before, after, author?}` | `{edit_id, path, line_start, line_end}`: the lines `after` now sits on (`line_end` is `line_start - 1` when `after` is empty) |
| `POST /api/reviewer/edits/revert` | `{edit_id, author?}` | `{edit_id, path, line_start, line_end}`: where the old text sits again |
| `POST /api/reviewer/edits/noted` | `{edit_id, author?}` | `{edit_id, noted: true}` |
| `POST /api/reviewer/edits/accept` | `{edit_id, note?, author}` | `{edit_id, state: "accepted", note}` |
| `POST /api/reviewer/edits/flag` | `{edit_id, text, quote?, author}` | `{edit_id, state: "flagged", thread_id, file}` |

`author` defaults to the reviewer. Saving, reverting and `noted` need role `reviewer` (agents
edit files with their own tools); accept and flag need role `agent`.

**Saving.** `before` and `after` are lines joined with `\n`, `before` as
`GET /api/reviewer/source` gave it. `path` must be a source file of the item's blocks that lies inside a file root.
- Under the document's lock, the span is lines `line_start`–`line_end` when they hold `before`
  exactly, else the one place `before` occurs as whole lines. Otherwise nothing is written: 409,
  "this block's source changed since the page loaded".
- Only the span's bytes change: a BOM, every other line's newline and a missing final newline
  are kept, and the new lines take the span's newline. An empty `after` removes the span and one
  blank line next to it.
- A file holding a carriage return that ends no line is a 400 (the readers count lines with
  `\n` and `\r\n` as line ends). A file that is not UTF-8 is a 500 naming it.
- The edit is then appended to the item's log. When that fails, the edit stays in the document
  and the answer is a 500 saying it was saved but not logged.
- Last, the open threads that pointed confidently at the edited block before the write get
  that block's pid and `seen` = its new text, so they follow it. The block is found by the
  lines the new text sits on. Other threads keep every byte.

**Reverting** works only on an `unreviewed` edit. Its `after` is found as `before` was (at its
lines, else once anywhere) and replaced by `before`; the edit becomes `reverted`. When `after`
cannot be found, or was empty (a removed block), the answer is a 409 and nothing is written.

**`noted`** marks the note an agent accepted an edit with as read by the reviewer; it is a 400
for an edit not accepted with a note.

**Accepting and flagging** are the agent's review, each once per edit: a second accept or flag,
or one on a reverted edit, is a 400. `note` says what the agent fixed in the edit, if anything
(blank is none). A flag opens a thread from the agent, waiting on the reviewer, headed `Edit <n>
· <block>` (`Edit 4 · ¶12`): on the edited block as it is now (`now`), on `quote` in it when
given (it must occur there once), and on the whole item when the edit removed the block. The
edit becomes `flagged` and records the thread's `{id, header}`; once the reviewer resolves the
thread, the edit's `effective` state is `reviewed`.

An edit, as the item and the listing give it:

```
{edit_id, n, author, date, pid, path, line_start, line_end, before, after, before_text,
 after_text, before_math, state: unreviewed|accepted|flagged|reverted, note,
 thread: {id, header} | null,
 noted, effective: unreviewed|accepted|flagged|reverted|reviewed,
 now: {pid, status, path, line_start, line_end} | null, thread_now: {thread_id, state} | null}
```

- **`edit_id`** is `reviewer/<item>~e<n>`. `n` counts up within the item.
- **`pid`** is the edited block's pid right after the edit. `line_start`/`line_end` are where
  `after` sat then.
- **`before_text` and `after_text`** are the block's text on the page before and right after the
  edit. **`before_math`** is the TeX of the block's math before it, as the page receives it
  (LaTeX macros expanded), which the text leaves out: the page outlines a math element whose
  TeX is not among it.
- **`effective`** is `reviewed` for a flagged edit whose thread is resolved.
- **`now`** is where the edit's block is now, found as a thread's anchor is (`{pid, quote: "",
  snapshot: after_text}`, `status` as for a thread's `source`). It is null when the text is
  found nowhere, or the edit removed the block.
- **`thread_now`** is a flagged edit's thread, found by its header (archiving renumbers ids).

The log is one JSON file per item, `{"edits": [entry, ...]}`, UTF-8 with `\n`, indented two
spaces. Each entry holds the fields above from `n` to `noted`. It may be edited by hand. A file
that does not parse, or whose entries miss a field or repeat a number, reads as empty, is never
written over, and is a `lectern check` problem.

## Markdown documents

With `reader = "markdown-documents"` (the default), the reviewer's item has these additions:

- **Caption blocks.** A figure-list entry with a caption gets a block `<id>-fig<N>` or
  `<id>-tab<N>` (N: the number its slot shows, counted per kind), with `in_figure: <fid>` and
  `tag: "span"`. It follows the paragraph blocks in `blocks`, so no paragraph's pid moves, and is
  drawn inside its slot: the slot carries `caption_pid`, and its `caption_html` is that block.
  The default thread header for such a pid is `Figure N` / `Table N`.
- **Reference patterns.** The reader option `references` lists plain-text cross-references to
  turn into links:

  ```toml
  [[modules.reviewer.references]]
  pattern = '§\s?(?P<item>\d+)'                       # "§03", "§ 3"

  [[modules.reviewer.references]]
  pattern = '(?:Figure|Table) (?P<figure>[a-z][a-z0-9-]*)'
  ```

  Each `pattern` is a regular expression with exactly one of the named groups `item` (an item
  id, or, when both are numbers, its value: "3" finds "03") or `figure` (a figure id, in the
  document that lists it). A match in running text, a heading or a caption, never in code,
  math, a citation or a link, becomes `<a class="ref" href="#/reviewer/<item>">` (with
  `data-target-fid` for a figure), as LaTeX references are; patterns apply in order, and an
  earlier one wins where matches overlap. A match with no target stays plain text and
  `lectern check` lists it (`03: "§12" matches no item`). Links change no block's `text`.

## LaTeX documents

With `reader = "latex-documents"`, the reviewer's item has the same shape, with these additions:

- **Blocks** carry `source` as markdown blocks do, the lines of the file that holds them (an
  `\input` file's own), and, for a figure caption, `in_figure: <fid>` (the view draws the caption
  inside its figure, not on its own). `text` is what the browser's text layer reads: rendered math
  contributes nothing.
- **References** in block HTML are `<a class="ref" href="#/reviewer/<item>"
  data-target-pid|data-target-fid="…">3.2</a>`; an unresolved one is
  `<span class="ref unresolved">??</span>`. Citations are `<span class="cite" data-key="k1,k2"
  title="Surname et al. (Year). Title.">[k1, k2]</span>` (`cite missing` for a key in no .bib).
- **Figure slots** of a LaTeX document carry `number` (a string, `"3.2 (continued)"` for a
  continued float, null for a figure without a caption), `order`, `caption_pid`, `at_start`
  (drawn before the item's first block), `source` and `parsed: true`. Besides the existing kinds
  a slot may be `panels`:

```
{fid, number, kind: "panels", kind_of: "figure", parsed: true, caption_html, caption_pid,
 after_pid, at_start, order, source,
 panels: [{letter | null, src | null, name, wanted, caption_html | null, error | null,
           href | null}]}
```

  A panel with no `src` is shown as an error tile; `href`, when set, links a file the browser
  cannot show inline (a PDF).
- **Item summaries** carry a `{kind: "notes", count}` badge for the note markers in the item.

## Project hub

`lectern hub` (default `127.0.0.1:8760`) is a second, small server listing the projects
registered on this computer. It starts a project's own `lectern serve` as a windowless child
process on the project's port when asked, and stops the children it started. It applies the
same `Host`, `Origin` and `Content-Type` rules as a project server. Its writes name a project by
its index in the registry, never by a path, so it only ever serves folders registered from the
CLI.

The registry is `~/.lectern/projects.json` (the `LECTERN_HOME` environment variable names
another directory): `{"projects": [{path, port}]}` in registration order. A project keeps the
port it was given at registration, the lowest free one from 8770 up. A child's output goes to
`~/.lectern/logs/<port>.log`, replaced on each start; the hub started by `lectern launch`
writes to `logs/8760.log` the same way.

A project counts as running when its port answers `GET /api/project` with this project's
`root`. A port answered by anything else is reported as a conflict, and Open refuses it.

| Request | Returns |
|---|---|
| `GET /` | the hub page |
| `GET /hub/api/info` | `{name, role: "hub", home}` |
| `GET /hub/api/projects` | `{name, home, projects: [{index, path, port, url, exists, title, error, state: "up"\|"down"\|"conflict", detail, started_here, owes}]}`; `title` is read from the project's config (`error` when it does not load, or `"folder not found"`); `owes` (only while it runs) is `[{key, name, count}]` from its `/api/status` |
| `POST /hub/api/projects/<i>/open` | start the project's server unless it is up and wait for it (up to 10 s): `{url, started}`. 409 for a port held by something else, or a server that exits or does not answer (the message ends with its log) |
| `POST /hub/api/projects/<i>/stop` | stop the server, if this hub started it: `{stopped}`. 409 when it runs but was started some other way: the hub never stops a process it did not start |
| `POST /hub/api/projects/<i>/restart` | stop, then open (a running child keeps the lectern code it started with) |
| `POST /hub/api/unregister/<i>` | stop its child if any, remove it from the registry: `{removed}` |
| `POST /hub/api/shutdown` | stop every child this hub started, answer `{stopping: true}`, then stop the hub |

An index out of range is a 404. Closing the hub page stops nothing.

## CLI

All commands take `--root DIR` before the command name (default: the nearest directory upward
holding `lectern.toml`; for `init`, the current directory).

| Command | Does |
|---|---|
| `lectern init [--format markdown\|latex] [--main FILE] [--no-register]` | write `lectern.toml` and `LECTERN.md` if absent, and with a new config an empty figure manifest at `figures/manifest.md`; never overwrites. Then registers the project with the hub (a registry that cannot be written is a warning, not a failure) unless `--no-register`. `--format latex` writes a LaTeX reviewer (`--main`: the main file; default: the only `*.tex` file there with `\documentclass`) |
| `lectern guide [--write]` | print the agent guide (`LECTERN.md`) the current config and lectern version generate; `--write` replaces the project's guide with it (the only command that overwrites it) |
| `lectern serve [--port N] [--open]` | run the server (default port 8765) |
| `lectern register [DIR]` | add the project to the hub's registry (DIR: default `--root`, else the project found from the current directory; it must hold `lectern.toml`); a project already registered keeps its port. Writes only the registry, never into the project |
| `lectern unregister [DIR]` | remove it from the registry (the folder need not exist any more); exit 1 when it was not registered |
| `lectern projects [--json]` | the registered projects: index, port, `up`, `down`, `conflict` or `missing`, and path |
| `lectern hub [--port 8760] [--stop]` | run the hub in this terminal (stopping its children when it exits); `--stop` asks a running hub to shut down |
| `lectern launch [--port 8760] [--no-browser]` | open the hub in a browser, first starting it windowless and detached (it outlives the terminal) when nothing answers; exit 1 when the port is held by something else |
| `lectern shortcut [--desktop] [--start-menu] [--startup] [--dry-run]` | Windows only: make a `lectern.lnk` that runs `pythonw -m lectern launch` (default `--desktop`); the `--startup` one runs `launch --no-browser`, starting the hub at login. `--dry-run` prints what it would make |
| `lectern check` | validate config, readers, paths and links; exit 1 on problems. Also reports a thread file that a module's `live` pattern matches but whose item no longer exists (its threads are not shown; skipped for `{stem}` patterns), a block the reader could not place in its file (`<file>: block <pid> has no source lines`), with editing on an edit log that is not one, that belongs to no item, or whose flagged edit's thread is gone, and each problem the document reader reports itself (LaTeX: a stale `.aux`, unresolved references, cite keys in no `.bib`, text inside a figure environment, tables shown as source, unknown commands and environments, …), and a `LECTERN.md` that differs from what `lectern guide` prints (line ends aside) |
| `lectern threads [--target A]... [--waiting-on P] [--state S] [--json]` | list threads; `--json` prints the API object; the text output adds `at <path>[:<lines>]` under each thread with a source, followed by `(best guess)` or `(text not found)` when the source's status is `approximate` or `orphan` |
| `lectern reply THREAD_ID --as P [--text T] [--verdict approved\|rejected] [--sha SHA] [--json]` | reply, or (a reviewer) give a verdict; text beginning `APPROVED`/`REJECTED` is refused (use `--verdict`), and from anyone but a reviewer so is a `RESOLVED` note |
| `lectern comment ADDRESS --as P --text T [--pid PID [--quote Q]] [--header H] [--sha SHA] [--json]` | start a thread |
| `lectern status [--json]` | who owes what (`--json`: the `/api/status` object) |
| `lectern edits [--state unreviewed\|flagged\|all] [--target A]... [--json]` | the reviewer's edits (editing on; default `all`): per edit its id, effective state, author and date, `at <path>:<lines>` where its block is now (`(best guess)` when unsure, `(text not found)`, or `removed from …`), the agent's note and the flag thread when there are any, and a unified diff of its source numbered from the line it was made at; `--json`: the `/api/reviewer/edits` object |
| `lectern edits accept ID... --as P [--note T] [--json]` | accept one or more edits (agent); `--note` says what was fixed in them |
| `lectern edits flag ID --as P --text T [--quote Q] [--json]` | open a thread on an edit that needs the reviewer (agent) |
| `lectern checkpoint template` | print a draft JSON skeleton |
| `lectern checkpoint new --as P [--input FILE\|-] [--json]` | write a record from a draft (stdin by default) |
| `lectern checkpoint show [ID\|latest] [--json]` | one checkpoint (default: the latest) |
| `lectern checkpoint list [--json]` | every checkpoint, newest first |
| `lectern checkpoint ack ID --as P [--sha S] [--json]` | acknowledge (reviewer) |
| `lectern checkpoint decide ID N --as P --verdict approved\|rejected [--reason R] [--sha S] [--json]` | approve or reject decision N (reviewer) |
| `lectern checkpoint applied ID N --as P [--note T] [--sha S] [--json]` | mark decision N carried out (agent) |
| `lectern run [--series S] [--title T] [--purpose P] [--as P] [--status S] [--code ROOT]... [--track ROOT:PATH]... [--input ROOT:PATH]... [--config-file ROOT:PATH]... [--param NAME=VALUE]... [--output ROOT:PATH]... [--cwd ROOT:PATH] [--no-log] -- PROGRAM...` | run PROGRAM and write its record (see Runs); the series' `[modules.runs.series.<name>]` table gives defaults; exits with the program's exit code; an input or config file that does not exist is refused before anything runs |
| `lectern runs list [--stale] [--json]` | every run, newest first; `--stale`: kept and key runs that are stale or missing |
| `lectern runs show ID [--json]` | one run: its freshness and checks |
| `lectern runs check ID --as P --note T [--sha S] [--json]` | propose a check on a stale run |
| `lectern runs decide ID N --verdict approved\|rejected --as P [--reason R] [--sha S] [--json]` | approve or reject check N (reviewer) |
| `lectern runs status ID STATUS --as P [--superseded-by ID] [--sha S] [--json]` | set a run's status |
| `lectern graph [--json\|--dot]` | the project as a graph (see Map): per lane each node's three measures; `--json` the `/api/map/graph` object without `weights`; `--dot` Graphviz |
| `lectern runs refresh` | run the probes now, then list the kept and key runs that are not current |

With `--json`, a command's error is printed to stdout as `{"error": "message"}` (exit code 1);
without it, errors go to stderr.

`python -m lectern` works everywhere the `lectern` script is not on PATH.

`--sha` is optional on `reply`, `comment`, the checkpoint writes (`ack`, `decide`,
`applied`; there the sha is the record's, from `checkpoint show --json`) and the run writes
(`runs check`, `decide`, `status`; the sha from `runs show --json`): without it, the CLI
does a fresh read of the
target's current sha before writing, same as always. **Pass `--sha` (the value `threads --json`
last gave you) when scripting a sequence of calls from a saved thread listing** -- otherwise a
file that changed on disk in between (for example: threads archived by hand, which renumbers
every later thread's id) is silently absorbed by the fresh read and the write can land on the
wrong thread. With `--sha` that same staleness is instead refused with the file's "changed on
disk" 409, exactly like the HTTP API. This is the recommended form for agents.
