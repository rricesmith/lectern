# lectern P3 — figures

**Date:** 2026-09-26
**Status:** approved in dialogue (project owner, 2026-09-26)
**Parent spec:** `2026-09-24-architecture.md` (§7 module contract, §8 figures row, §13 P3 row).
This spec fixes the details that the architecture leaves open. Where the two differ, this one wins
for P3.

## 1. Goal

**Done when** a reader of the paper view sees, in every figure slot, the *reference* version of the
figure (for the adopting project: the thesis original) beside the *current* version (this work's
final pick, its candidates, or a "not made yet" tile saying what would make it). The reader can
comment on a figure itself, and a figures page lists every figure with its status, where it is used,
and what still has to be made.

The workflow this serves: a human re-reads a whole paper and judges each figure in context. They
make calls such as "this is a key plot", "use this candidate" or "remake with the correction" by
**commenting on the figure**. The agent reads the thread and edits the manifest. The tool stays
comment-only (architecture principle 5): it never writes the manifest or any image.

**Out of scope:** writing to the manifest from the browser (status buttons); a lightbox; figure
generation; converting existing PNGs to SVG. SVG+PNG is the convention for *new* plots only.

## 2. The manifest

One markdown file, named by the reader's `manifest` option, holds one entry per figure. Figure
*placement and caption* stay in the documents (§4). The manifest owns *what a figure is*: its files,
status and provenance.

```markdown
# Figure manifest

Free text before the first entry is ignored, so the file can explain itself.

## Section 05 (a level-2 heading ends the current entry and is otherwise ignored)

### coinc-delta-chi: Δχ₁₂ vs two-station SNR, coincidences
- **Status:** candidate
- **Key:** yes
- **Reference:** `thesis:delta_chi_coinc_found.png` (fig:coinc_delta_chi, ch5 L295-300)
- **Candidates:**
  - `code:sim_output/chi_diagnostics_deadtime_veto_2026-09-22/chi_vs_chi_weighted.png` — weighted, veto
  - `code:sim_output/chi_diagnostics_deadtime_veto_2026-09-22/` — the whole folder, as a gallery
- **Final:** —
- **Made by:** scripts/08_plot_chi_diagnostics.py --deadtime-veto
- **To make:** the data overlay needs the real-data export
- **Notes:** free text
```

### 2.1 Grammar

- **Entry heading:** `### <id>: <title>`. `id` matches `^[a-z0-9][a-z0-9-]*$` (a URL-safe slug, and
  exactly what the reviewer's figure-list parser produces from a draft's `**Figure <id>**`, §4.1).
  `title` is a short label for the figures page, not the caption. The entry runs until the next
  `###` or `##` heading or the end of the file.
- **Fields:** a top-level bullet `- **<Field>:** <value>`. Field names match case-insensitively.
  A value may continue on following lines that are indented and are not bullets.
- **Path fields** (`Reference`, `Candidates`, `Final`): every backticked token is a path of the
  form `<root>:<path>` (a configured file root, then a path inside it). The value may be given
  inline (`- **Reference:** \`a\`, \`b\` note text`) or as nested bullets, one path per bullet,
  each with optional note text after it (`  - \`a\` — note`). Inline, text that is not a path is
  one note for the whole field; nested, each bullet's text is that path's note. A leading dash
  separator on a note is stripped. `—`, `-` or an empty value means "none".
  - A path naming a **directory** expands to every image in it (`.png .jpg .jpeg .svg`, sorted by
    name, not recursive): a gallery.
  - A path naming an image **file** with an `.svg` sibling of the same stem shows the SVG and links
    both (architecture §8); a `.png` alone is fine.
- **Known fields and their values:**

| Field | Value | Required |
|---|---|---|
| `Status` | `to-make` \| `candidate` \| `final` | yes |
| `Key` | `yes` \| `no` (default `no`): a key ("money") plot, independent of status | no |
| `Reference` | paths: the original to compare against; several paths = panels of one figure | no |
| `Candidates` | paths: current candidates | no |
| `Final` | one path: the chosen current version | no |
| `Made by` | text: script, arguments, input archive | no |
| `To make` | text: what would produce it and what it waits on | no |
| `Notes` | text | no |

Text values (`Made by`, `To make`, `Notes`, path notes) are rendered by the reviewer's
`caption_html` (HTML-escaped; `$…$` math and `\cite{}` kept as spans for KaTeX), the same renderer
captions and checkpoint lines use.

### 2.2 Consistency rules (reported by `check`, never fatal)

- a missing or unknown `Status`; an unknown `Key` value; an unknown field name (likely a typo);
- a duplicate id, or an id that is not a valid slug (the entry is skipped);
- `final` without a `Final` path; `candidate` with no `Candidates`; `to-make` without `To make`;
- a `Final` field with more than one path;
- a path with no `root:` prefix, an unknown root, or a file or directory that does not resolve
  (a directory resolves only if it holds at least one image);
- a document citing `**Figure <id>**` that the manifest lacks (§4.1).

A rule violation never drops data the reader could still show: an unresolved path renders as an
error tile naming the path (§5), and the entry's problems are listed on its figures page.

## 3. The reader and the `figures` module

### 3.1 Reader

Shape `figure`; the built-in one is `figure-manifest`, read-only.

```python
@reader("figure-manifest", shape="figure")
class FigureManifest:
    writable = False
    def __init__(self, ctx, options, where)   # options: manifest (str, required)
    def entries(self) -> list[FigureEntry]      # in file order; bad entries -> check()
    def get(self, figure_id) -> FigureEntry      # NotFound
    def check(self) -> list[str]
```

`FigureEntry` is a dataclass: `id, title, status, key, reference, candidates, final, made_by,
to_make, notes, problems, line`. Each of `reference`, `candidates` and `final` is a list of
`FigurePath(root, path, note)`. A missing manifest file is a `check` problem and yields no entries,
not a startup error, so a project can enable the module before writing the file.

### 3.2 Config

```toml
[modules.figures]
enabled = true
reader = "figure-manifest"                 # default
manifest = "paper/figures/figure-manifest.md"
reference_label = "Thesis"                 # default "Reference"
current_label = "This work"                # default "Current"
scan = ["code:sim_output", "thesis:"]      # unclaimed-image scan (§6.3); default []

[modules.figures.threads]                  # optional; default live = reviews/figures/{item}.md
```

Module keys are `reader`, `threads`, `scan`, `reference_label` and `current_label`; every other key
goes to the reader. `scan` entries are `<root>:<dir>` (an empty dir means the whole root) and are
validated at startup like the reviewer's `figure_roots`.

### 3.3 Item shapes

**Resolved image** (used everywhere below):

```
{ root, path, note, note_html, name, src | null, svg_src | null, svg_path | null, error | null }
```

`src` is the `/files/<root>/<path>` URL, `svg_src` the SVG sibling's URL when one exists, `name` the
file name. An unresolved path has `src: null` and an `error` string; it is still listed.

**Summary item:**

```
{ address, module: "figures", id, title, status, key, used_in: [{address, title, number}],
  thumb: {reference: image | null, current: image | null}, problems: n, badges }
```

**Full item:**

```
{ address, module, id, title, status, key, source, line,
  labels: {reference, current},
  reference: [image], candidates: [image], final: image | null,
  current: {mode: "final" | "candidates" | "to-make", images: [image]},
  made_by, to_make, notes,            # rendered html strings, or null
  used_in: [{address, title, number}], problems: [str] }
```

- A candidate directory contributes one image per file it holds, each carrying the directory
  entry's note.
- `current.mode` is `final` when `final` resolves, else `candidates` when at least one candidate
  resolves, else `to-make`. Unresolved paths still appear in `images` as error tiles.
- `used_in` is derived, never written: the reviewer module (when enabled) reports which documents'
  figure lists cite each id (§4.1), with the slot number there.
- **Order of `items()`:** figures used somewhere first, in paper order (the reviewer's document
  order, then slot number); then unplaced figures in manifest order.

### 3.4 Module contract

- `thread_store()`: default live path `reviews/figures/{item}.md`; a thread targets
  `figures/<id>` with an empty anchor (whole figure). Figure threads therefore count in
  `lectern status`, `threads --waiting-on` and the figure's badges with no core change.
- `home_card()`: the generic rows shape, one row each for *final*, *candidate*, *to make*,
  *unplaced*, *key* and *problems* (a row is omitted when its count is 0), each linking to
  `#/figures`.
- `owes()`: none. Open figure threads are already owed through the thread service.
- `check()`: the reader's problems plus §2.2's cross-checks against the roots and documents.

### 3.5 Routes

Items come through the core item API (`/api/figures/items`, a list, unchanged); images through
`/files/<root>/<path>`. One module route:

| Method | Path | Returns |
|---|---|---|
| GET | `/api/figures/unclaimed` | `{groups: [{dir, images: [image]}], truncated: bool}` (§6.3), computed on request |

(Amended 2026-09-26 while planning: the core list route returns a bare list, so the unclaimed
images cannot ride on it as a top-level key.)

## 4. The reviewer integration

### 4.1 Figure lists

The existing five entry syntaxes keep working unchanged. Two changes:

- **Kind.** Every parsed entry records `kind: "figure" | "table"` (`**Table …**`, `[TAB: …]`,
  `[Table: …]` are tables). Figures and tables are numbered independently (Figure 1, 2, …;
  Table 1, 2, …), as in a paper.
- **Manifest lookup.** When the `figures` module is enabled, a figure entry whose slug id is a
  manifest id becomes a **manifest slot**, whatever paths the entry itself names. Only the
  `**Figure <id>**` syntax is guaranteed to produce the intended id; the others produce a slug of
  their label. A `**Figure <id>**` entry that names no path of its own and whose id the manifest
  lacks renders as an error slot ("Figure <id> is not in the manifest") and is a `check` problem.
  Any other entry, including a `**Figure <id>**` entry with its own paths that the manifest does
  not know, falls back to today's resolution (file, gallery or placeholder), so existing
  documents do not change when a project enables the module.

The reviewer exposes `figure_uses() -> {id: [(address, title, number)]}` for the figures module,
built from every document's parsed figure list (manifest-matched figure entries only).

### 4.2 Slot shapes

Every slot carries `parsed` (whether the document's entry matched a known syntax, §4.1) and
`kind_of: "figure" | "table"`, independent of `kind` -- a table entry that resolves its own path
comes back as a `file` or `gallery` slot too (F3, below). Existing kinds (`file`, `gallery`,
`placeholder`) otherwise keep their shapes. New kinds:

```
manifest: { fid, number, kind: "manifest", caption_html, after_pid, kind_of: "figure",
            address: "figures/<id>", figure: <full figures item minus used_in>, open_threads }
table:    { fid, number, kind: "table", caption_html, after_pid, kind_of: "table" }
missing:  { fid, number, kind: "missing", caption_html, after_pid, kind_of: "figure",
            wanted: "<id>" }
```

A table entry is never looked up in the manifest, whatever its id; it resolves its own paths
exactly like a figure would. `table` is the fallback only where that resolution finds nothing (in
place of the "Figure not yet made" placeholder): a captioned box labelled "Table N", because a
table with nothing to show is typeset, not drawn. A table entry that does resolve renders as a
`file` or `gallery` slot with `kind_of: "table"`, captioned "Table N" there too (§5).

## 5. The manifest slot in the paper view

```
┌ Figure 7 · candidate · ★ key · coinc-delta-chi · 2 threads · [Comment] ─────────┐
│  Thesis                              │  This work                                │
│  [image]  delta_chi_coinc_found.png  │  [image] chi_vs_chi_weighted.png — note   │
│  note text                           │  [image] …                                │
├──────────────────────────────────────┴───────────────────────────────────────────┤
│  caption from the document                                                        │
└───────────────────────────────────────────────────────────────────────────────────┘
```

- **Header strip:** number, status chip, key star (when `key`), the id linking to
  `#/figures/<id>`, the open-thread count, and a **Comment** button.
- **Reference column** (labelled by `reference_label`): every reference image stacked, each with its
  file name and note. With no reference paths, the column reads "None".
- **Current column** (labelled by `current_label`): by `current.mode`:
  - `final`: the final image with a "final" chip;
  - `candidates`: every candidate with file name and note; more than one becomes a grid;
  - `to-make`: a dashed tile reading "Not made yet", then the `To make` text.
- **Error tiles:** an unresolved path renders as a tile reading "missing: `root:path`", in both
  columns. The slot is never dropped.
- **Images:** `loading="lazy"`; clicking one opens its file in a new tab (the SVG when there is
  one). There is no lightbox.
- **Width:** two columns side by side, stacking to one column below 800 px of view width.
- A `missing` slot renders like today's placeholder, with its own message; a `table` slot is a
  captioned box labelled "Table N".

### 5.1 Comments on a figure

- The reviewer view's `threadTargets(route)` returns, after the documents, one target per manifest
  slot on the page: `{address: "figures/<id>", title: "Figure N: <title>"}`.
- `locate(anchor, "figures/<id>")` returns the slot element as the scroll target (no range, no
  status), so a figure thread's card sits beside its figure and scrolls to it.
- **Comment** opens a draft on `figures/<id>` with an empty anchor. Text selection inside a slot
  does not create a text anchor (captions are not commentable text in P3; comment on the figure).
- The panel shows a figure's thread group only when it has threads or an open draft, so twenty
  figures do not add twenty empty headings.

## 6. The figures views

### 6.1 List (`#/figures`)

One card per figure in `items()` order: the reference and current thumbnails side by side, the id
and title, status chip, key star, "used in" links (to the section in the paper view), the open-thread
badge, and a problems count when non-zero. Two filters, kept in localStorage (not the URL query,
so they do not stack onto a bookmarked or shared link): status (all / to-make / candidate / final)
and key-only. Unplaced figures sit under an "Unplaced" heading.

### 6.2 Item (`#/figures/<id>`)

The manifest slot layout of §5 (without the document caption; the "used in" links instead), then
`Made by`, `To make` and `Notes`, then the problems list. The thread panel targets `figures/<id>`.

### 6.3 Unclaimed images

Under the list, collapsed by default: "Unclaimed images (N)". Every image under the `scan`
directories (recursive; hidden directories skipped; `.png .jpg .jpeg .svg`; SVG and PNG siblings
count once) that no manifest path names, directly or through a directory path, grouped by directory,
with lazy thumbnails and each image's `root:path` in a copyable monospace line, so an agent or human
can paste it into the manifest. The scan stops after listing 5000 unclaimed images and says so.

## 7. Agent guide (`LECTERN.md`)

- **The "Add a figure" action** becomes: (1) save a *new* plot as SVG and PNG side by side, same
  stem (existing PNG-only plots are fine as they are); (2) add or update its manifest entry: status,
  paths, `Made by`; (3) cite it in the document's figure list as `- **Figure <id>** — caption`.
- **New action, "Act on a figure thread":** a thread on `figures/<id>` asks for a manifest change
  (status, key, final pick) or a remake. Edit the manifest (or queue the remake as `To make`), then
  reply with what changed.
- The file map gains the manifest path and the figure thread path; the grammar of §2.1 goes in as a
  short reference block.

## 8. What does not change

The thread format and store; the core API and CLI; checkpoints; a project without a `figures`
module (its figure slots render exactly as in P2, plus independent table numbering and the `table`
slot kind).

## 9. Example project

`examples/` gains a manifest with three entries (one `final`, one `candidate` with a directory
gallery and a reference with two panels, one `to-make`), small PNGs under one root (the fixture's;
one with an SVG sibling), and one document figure list citing two of them by `**Figure <id>**`
plus one `**Table**` entry. The third entry stays unplaced; one image stays unclaimed.

## 10. Testing

- **Reader:** every field; inline vs nested path lists; notes; `—` as empty; continuation lines;
  `##` ending an entry; each §2.2 rule; a missing manifest file.
- **Module:** item shapes; `current.mode` for each case; directory expansion; SVG sibling;
  `used_in` and ordering; home card rows; `check`; unclaimed scan (claimed via file and via
  directory, SVG/PNG pairing, hidden dirs, the cap).
- **Reviewer:** kind detection and independent numbering; manifest slot; `missing` slot; fallback
  when the module is off; `figure_uses()`.
- **Status:** figure threads appear in `lectern status` and `threads --waiting-on`.
- **Browser check** (example project): the slot shows both columns, the star and the chip; a to-make
  tile; an error tile; Comment on a figure creates `reviews/figures/<id>.md` with a thread that the
  panel shows beside the slot; the figures list (filters, unplaced heading, unclaimed section) and
  item page render; the home card shows the counts.
- **Adopting-project parity check:** passes against a throwaway copy of the adopting project.

## 11. Decisions this spec makes

1. **Manifest owns files, status and provenance; documents own placement and caption.** The caption
   is prose under review and becomes the typeset caption, so it lives with the prose.
2. **Generic field names, project labels.** `Reference` / `Candidates` / `Final` in the file; the
   column headings come from config (`Thesis` / `This work` in the adopting project).
3. **Comment-only.** Figure calls go through threads on `figures/<id>`; the agent edits the
   manifest. No browser writes to the manifest.
4. **Root-qualified paths in the manifest** (`root:path`), unlike documents' figure lists (tried
   against roots in order): a manifest path always means one file.
5. **Unresolved paths and unknown ids are shown, not dropped**, in the slot and in `check`.
6. **Figures and tables are numbered independently**, and a table entry renders as a table box.
7. **Existing PNG-only plots are acceptable**; SVG+PNG applies to new plots.
