# lectern P4 — LaTeX documents

**Date:** 2026-10-05
**Status:** approved (project owner, 2026-10-05). The decisions in §14 were agreed in dialogue the
same day.
**Parent spec:** `2026-09-24-architecture.md` (§4 configuration, §7.3 readers, §8 reviewer row, §13
phases). This spec fixes what the architecture leaves open for LaTeX sources. Where the two differ,
this one wins for P4.
**Phase order:** this phase comes before artifacts. Artifacts becomes P5 and the questions add-on
P6; architecture §13 is updated to match.

## 1. Goal

**Done when** a project whose prose is LaTeX turns the reviewer on with one line,
`reader = "latex-documents"` (written for it by `lectern init --format latex`), and everything after
that works as it does for markdown:

- every chapter or section reads on the reviewer page with typeset math, numbered headings,
  figures, tables and equations, and resolved cross-references and citations;
- the reviewer comments on any paragraph, heading, caption, table or equation, and threads, the
  panel, `status`, checkpoints and the figures module behave exactly as they do today;
- an agent that picks up a thread is told which file and lines it is about, because the text a
  comment quotes is rendered text, not source;
- `lectern check` reports everything the reader could not render or resolve.

The reference workload is a real report-class thesis: a main file that `\include`s six chapters
and an appendix (about 2,300 lines), 56 figures (23 of them subfigures), 9 tables, 16 display
equations, about 260 inline math spans, 108 `\ref`s, 84 `\cite`s and 33 `\textcolor` notes. It is a
validation target only (§12.3) and never a fixture, because this repository holds no real content
(AGENTS.md).

**Out of scope:** compiling LaTeX or running any TeX tool; a PDF view or SyncTeX; matching typeset
output (this is a renderer for review, not a typesetter); editing sources from the browser; drawing
TikZ or pgfplots; formatting citations in a bibliography style; TeX programming beyond simple macro
definitions (§4.3); line numbers for markdown blocks (deferred, §15).

## 2. Configuration

### 2.1 The switch

```toml
[modules.reviewer]
enabled = true
reader = "latex-documents"
main = "thesis.tex"
```

Setting `reader` back to `"markdown-documents"` (with its `documents` option) is the whole switch.
There is no separate format key: the reader name already chooses the format, and a second key could
disagree with it. The module keys (`reader`, `meta`, `threads`, `figure_roots`) are unchanged.

### 2.2 Reader options

| Option | Type | Default | Meaning |
|---|---|---|---|
| `main` | str | required | the main file (the one with `\documentclass`), relative to the project root |
| `split` | `"auto"` \| `"file"` \| `"chapter"` \| `"section"` | `"auto"` | what one item is (§3.2) |
| `id_pattern` | str | `^(?P<id>.+?)\.tex$` | file mode: the item id from the included file's name, as in `markdown-documents` |
| `exclude` | list of str | `[]` | globs (project-relative) of included files not to show |
| `numbering` | `"auto"` \| `"chapter"` \| `"global"` | `"auto"` | the counter scheme (§4.5) |
| `aux` | str | `<main stem>.aux` beside the main file | compiled label numbers (§4.6); `""` turns them off |
| `bibliography` | list of str | named in the source | `.bib` files; by default those named by `\bibliography` or `\addbibresource` |
| `notes` | list of str | `["todo"]` | note markers (§4.8) |
| `ignore_commands` | table of str → int | `{}` | project commands that render as nothing, each with its count of mandatory arguments |

Unknown options are errors, as for every reader.

### 2.3 `lectern init --format latex [--main FILE]`

`--format` is `markdown` (the default, today's behaviour) or `latex`. With `latex`, the starter
config's reviewer table is the one in §2.1. `main` is `--main` when given; otherwise the only
`*.tex` file directly in the project directory whose text contains `\documentclass`; otherwise
`main.tex`, with a comment saying to change it. The commented-out figures block names
`\label{fig:<id>}` where the markdown starter names `**Figure <id>**`. The agent guide is generated
as in §10. `init` still never overwrites a file.

## 3. Reading a project

### 3.1 Files

- **Main file.** The preamble is everything before `\begin{document}`; the body runs to
  `\end{document}`; anything after it is ignored. A main file without `\begin{document}` is read
  whole as body, and `check` reports it.
- **Preamble.** Read for definitions and settings only, never rendered: `\documentclass`, macro
  definitions (§4.3), `\graphicspath`, `\bibliography` and `\addbibresource`,
  `\setcounter{secnumdepth}{n}`. An `\input` or `\include` in the preamble is followed for the same.
- **Body inputs.** `\include{x}` and `\input{x}`, resolved relative to the main file's directory (as
  TeX resolves them when compiled from there), with `.tex` appended when the name has no extension.
  `\includeonly` is ignored: every included file shows.
- **Containment.** Every file read (sources, `.aux`, `.bib`) must resolve inside the project root
  after resolving links; otherwise it is not read and `check` reports it.
- **Encoding.** UTF-8 with an optional BOM; LF or CRLF. Lines split on `\n` only (AGENTS.md); line
  numbers are 1-based.
- **A missing included file** is a `check` problem. In file mode its item is also listed as a stub
  (titled from the file name; the page says "Not drafted yet.", as for a markdown stub).

### 3.2 Items

- **`file`:** one item per body-level `\include` or `\input` of the main file, in source order. A
  nested `\input` is inlined into the item of the file that inputs it. The id comes from
  `id_pattern` applied to the file name; a file that does not match, has an invalid id or repeats
  an id is skipped and reported, as in `markdown-documents`. The main body between includes is not
  rendered. It is still read for definitions and for counter effects (`\appendix`, the `appendices`
  environment, `\setcounter`), and `check` reports any paragraph there holding text outside a
  command.
- **`chapter`:** the whole body, inputs inlined, split before each `\chapter` (starred or not).
- **`section`:** the same, split before each `\chapter` and each `\section` (starred or not).
- **`auto`:** `file` when the main body includes at least one file, else `section`.
- **Front matter.** In `chapter` and `section` mode, text before the first split becomes an item
  `front` titled "Front matter" when it yields at least one block.
- **Ids in `chapter` and `section` mode.** When a `\label` directly follows the heading (only
  whitespace and comments between), the id is that label's slug: everything up to the first `:`
  dropped, lowercased, each run of characters other than `a-z0-9` replaced by `-`. Otherwise the id
  is the slug of the heading text, and `check` says so for each such item ("id from the heading
  text; add `\label{sec:…}` so renaming the heading keeps its threads"). Duplicates get `-2`, `-3`, …
  and a `check` note. An id never comes from an item's position.
- **Title.** The heading that starts the item, with its number when numbered (`3 Reflected …`,
  `A Supplementary material`). In file mode it is the file's first `\chapter`, else its first
  `\section`, else the file name in title case. The title heading is not a block, as markdown's `#`
  heading is not.
- **`item_source()`** is the file the item starts in (used by the `{stem}` thread placeholder and by
  §6).

### 3.3 Blocks

Each block is one top-level element with `data-pid`; pids are `<item>-p<n>` in source order.

| Source | Element |
|---|---|
| a paragraph: ends at a blank line, `\par`, a block-level construct or an input boundary | `p` |
| a heading below the item's own level | `h2`, `h3`, `h4` (deeper levels also `h4`) |
| `\paragraph{x}`, `\subparagraph{x}` | x in bold, run into the start of the next `p` |
| display math | `div.equation` (§4.4) |
| `itemize`, `enumerate`, `description` | `ul`, `ol`, `dl`: one block per top-level list, as in markdown |
| `quote`, `quotation`, `verse` | `blockquote` |
| `center`, `flushleft`, `flushright` | their content as ordinary blocks; alignment ignored |
| `verbatim`, `lstlisting`, `minted` | `pre` |
| a `table` float, or a `tabular` outside any float | `div.tex-table` (§5.3) |
| a figure's `\caption` | `span.caption-text`, drawn inside its slot (§5.2) |
| an unknown environment | `div.tex-env` (§4.9) |

- A block never crosses an input boundary.
- `Block.text` is computed from the emitted HTML by the same `html_text`/`_Tagger` code the markdown
  reader uses, so it equals the browser's `blockText()` by construction. To keep it so, `span.math`
  is the only markup excluded from text: the reader never emits `aria-hidden`, `.katex-mathml` or any
  other excluded markup. A label that must not count as text (an unknown environment's name) comes
  from CSS `::before`, never from a DOM text node.
- Each block carries `source: {path, line_start, line_end}` (§6).
- Inline formatting still open at a paragraph break is closed at the end of one block and reopened
  in the next: an argument such as `\textcolor{red}{…}` may span paragraphs.

## 4. Conversion

### 4.1 Lexing

- `%` starts a comment that runs to the end of the line and also swallows the line break and the
  next line's leading whitespace, as in TeX. `\%` is a percent sign.
- The lexer recognises groups `{…}`, optional arguments `[…]`, `\verb<c>…<c>` (and `\verb*`), and
  verbatim-like environments read raw.
- Command names are `[A-Za-z@]+` or a single other character. There are no catcode changes;
  `\makeatletter` and `\makeatother` are ignored.
- Unbalanced braces and unterminated environments or math are `check` problems with file:line. The
  rest of the affected paragraph, or environment, renders as raw source (§4.9).

### 4.2 Text mode

| Source | Output |
|---|---|
| `\textbf` `\textit` `\emph` `\texttt` `\textsc` `\textsf` `\textrm` `\textup` `\textsl` `\underline` `\textsuperscript` `\textsubscript` | `b`, `i`, `em`, `code`, `span.sc`, `span`, …, `u`, `sup`, `sub` |
| declarations `\bfseries` `\itshape` `\em` `\ttfamily` `\scshape`, and `{\bf …}` `{\it …}` `{\em …}` `{\tt …}` | the same, to the end of the group |
| `--` and `---`; a pair of backquotes and a pair of apostrophes; a single backquote and a single apostrophe | – and —; “ and ”; ‘ and ’ |
| `~` | U+00A0 |
| `\%` `\&` `\$` `\#` `\_` `\{` `\}` `\textbackslash` `\textasciitilde` `\textasciicircum` | the character |
| `\ldots` `\dots` `\textdegree` `\textgreater` `\textless` `\copyright` `\S` `\P` `\dag` `\ddag` `\pounds` `\texttrademark` `\textregistered` | the Unicode character |
| accents `\'` `` \` `` `\^` `\"` `\~` `\=` `\.` `\u` `\v` `\H` `\c` `\r` `\k`; `\i` `\j` `\ss` `\o` `\O` `\aa` `\AA` `\ae` `\AE` `\oe` `\OE` `\l` `\L` | precomposed Unicode (NFC) |
| `\\`, `\newline`, `\linebreak` | `br` |
| `\,` `\;` `\:` `\ ` `\quad` `\qquad` `\enspace` `\thinspace` | a space (U+2009 for the thin ones) |
| `\footnote{x}` | `sup.fn` holding the footnote number, then `span.tex-footnote` holding x; both are text, so both are commentable |
| `\url{u}`, `\href{u}{t}` | an `a` for `http:`, `https:` and `mailto:` only; any other scheme renders as text |
| `\label{x}` | nothing; records the label (§4.5) |
| `\ref` and its relatives | §4.5 |
| `\cite` and its relatives | §4.7 |
| `\textcolor`, `\color`, `\hl`, note markers | §4.8 |
| layout and no-op commands: `\centering` `\noindent` `\vspace` `\hspace` `\clearpage` `\newpage` `\phantomsection` `\addtocontents` `\protect`, size commands (`\small` …), `\maketitle` `\tableofcontents` `\listoffigures` `\listoftables` `\bibliographystyle` `\bibliography` `\printbibliography`, package setup (`\captionsetup` `\hypersetup` `\sisetup`) | nothing; the plan lists the set exhaustively |

`\appendix` renders nothing; its effect is on numbering (§4.5).

### 4.3 Macros

- **Definitions:** `\newcommand`, `\renewcommand`, `\providecommand` (and their starred forms), with
  `[n]` arguments and an optional `[default]` for the first; `\def\name#1#2{…}` with undelimited
  parameters; `\let\a\b`; `\DeclareMathOperator{\op}{text}` (expanding to `\operatorname{text}`);
  `\newenvironment` and `\renewenvironment` with arguments.
- They are read from the preamble and from anywhere in the body, effective from the point of
  definition on (group scoping is ignored).
- They are expanded at token level before conversion, in text and math alike, so KaTeX receives
  plain LaTeX and the browser needs no macro table. A user definition wins over a built-in handler of
  the same name.
- **Limits:** nesting depth 50 and 20,000 tokens per top-level expansion. Past either limit the
  invocation renders raw (§4.9) and `check` reports it.
- **Not supported** (rendered raw and reported): delimited parameters, `\if…` conditionals,
  `\expandafter`, `\csname`, counter arithmetic, `\newcounter`.

### 4.4 Math

- **Inline:** `$…$` and `\(…\)` become `span.math[data-display="0"]`.
- **Display:** `$$…$$`, `\[…\]` and the environments below become their own block, a `div.equation`
  holding one `span.math[data-display="1"]`. The math source is HTML-escaped into the span, as
  today.
- The vendored KaTeX (0.16.11) does not accept every display environment, so the reader rewrites
  each one before emitting it:

| Source | Sent to KaTeX |
|---|---|
| `equation` | the body, plus `\tag{n}` |
| `equation*`, `displaymath`, `\[…\]`, `$$…$$` | the body |
| `align`, `flalign` | `align*`, with `\tag{n}` ending each numbered row |
| `align*`, `flalign*` | `align*` |
| `gather`, `gather*` | `gather*` (with per-row tags for `gather`) |
| `alignat{k}`, `alignat*{k}` | `alignat*{k}` (with per-row tags for `alignat`) |
| `multline`, `multline*` | `gather*`, one tag on the last row for `multline` |
| `eqnarray`, `eqnarray*` | `align*`, with each row's `&op&` collapsed to `&op` (tags for `eqnarray`) |
| `split` inside `equation` | kept |

- In every case `\label{…}` is removed (and recorded against its row's number), `\nonumber` and
  `\notag` drop that row's number, an explicit `\tag{x}` is kept as the row's number, and
  `\textdegree` becomes `^{\circ}`.
- Equation numbers are inside the math, so they are not part of a block's text, and anchors do not
  shift when equations are renumbered.
- **Verified on the vendored KaTeX (2026-10-05):** `equation` with `\tag`, `align*` and `gather*`
  with a `\tag` per row, a row without one, and `split` inside `equation*` all render. `\label`,
  `multline`, `eqnarray` and `\textdegree` do not; hence the rewrites. The plan verifies the
  remaining rows.
- KaTeX can still fail on constructs it lacks. `math.js` already leaves the source visible, but
  `check` cannot see these failures because KaTeX runs only in the browser; the hermetic KaTeX test
  (§12.2) covers the example project.

### 4.5 Numbering and references

- **Counters:** chapter, section, subsection, subsubsection, figure, table, equation, footnote, and
  top-level `enumerate` items.
- **`numbering = "chapter"`:** sections are `c.s` and subsections `c.s.ss`; figures, tables,
  equations and footnotes are `c.n`, reset each chapter.
- **`numbering = "global"`:** sections `s`, subsections `s.ss`, subsubsections `s.ss.sss`; figures,
  tables and equations `n` across the whole document.
- **`numbering = "auto"`:** `chapter` when the body has any `\chapter`, else `global`.
- **Depth:** `secnumdepth` is 2 under chapter numbering and 3 under global, unless the preamble sets
  it with `\setcounter{secnumdepth}{n}`.
- **Appendix:** `\appendix` or the `appendices` environment restarts the top counter as letters (A,
  B, …).
- Starred headings take no number. A float takes its number at its `\caption`, so a float without a
  caption has none, and `\ContinuedFloat` reuses the previous number (§5.1). A body
  `\setcounter{<counter>}{n}` is honoured for the counters above.
- **What a `\label` names:** the innermost numbered thing open where it stands (an equation row, a
  figure or subfigure, a table, a list item, a footnote), else the current heading, as
  `\refstepcounter` does.

| Source | Renders as |
|---|---|
| `\ref{x}` | `3.2` |
| `\eqref{x}` | `(3.2)` |
| `\autoref{x}`, `\cref{x}`, `\Cref{x}` | `Figure 3.2`. Names: Chapter, Section (every heading level below chapter), Appendix, Figure, Table, Equation (as `Equation (3.2)`), Item, Footnote. Several labels render comma-separated, each with its name |
| `\pageref{x}` | the page from a fresh `.aux`, else `?` |
| an unresolved label | `??` in `span.ref.unresolved`, and a `check` problem with file:line |

- A resolved reference is an `a.ref` with `href="#/reviewer/<item>"` (so it works without script)
  and the `data-target-pid` or `data-target-fid` of its target (never `data-pid`: every
  `[data-pid]` element on the page is a commentable block; amended 2026-10-05, §17); the view
  scrolls to the target (§8). The number is text, so it is part of anchors.

### 4.6 Compiled numbers (`.aux`)

- When the `.aux` file exists and is at least as new as every source file read, the reader parses
  its `\newlabel{x}{{number}{page}…}` lines, following `\@input{y.aux}` relative to the main
  `.aux`'s directory (one `.aux` per `\include`d file). Both the plain two-field form and
  hyperref's five-field form are read.
- For every label it holds, the `.aux` number replaces the computed one, in references and on the
  labelled heading, figure, table or equation. Unlabelled things keep their computed numbers.
- A missing `.aux` leaves the computed numbers. A stale one does too, with one `check` note ("the
  `.aux` is older than the sources; numbers computed by lectern; recompile to refresh").
- Every label whose `.aux` number differs from the computed one is a `check` problem naming both, so
  a counter rule that disagrees with the document class shows up.
- lectern never writes the `.aux` and never runs anything to produce it.

### 4.7 Citations

- **Commands:** `\cite`, `\citep`, `\citet`, `\citealp`, `\citealt`, `\citeauthor`, `\citeyear`,
  `\parencite`, `\textcite`, `\autocite`, `\footcite` (rendered inline), and their starred forms.
  `\nocite` renders nothing.
- **Output:** one `span.cite` per command. `data-key` holds the keys comma-joined, and the text is
  `[k1, k2]` (so one key gives `[key]`, as in markdown). Optional pre- and post-notes go inside the
  brackets: `[see k1, p. 3]`.
- **Bibliography:** the `.bib` files of §2.2 are parsed for each entry's key, author, year and title
  (`@string`, `@comment` and `@preamble` skipped; nested braces and quoted values handled; no
  `crossref`). With a bibliography, a cite span's `title` attribute reads "Surname et al. (Year).
  Title." (attribute text is not block text), and a key found in no `.bib` gets `cite missing` and a
  `check` problem. Keys that begin `TODO` keep `cite todo`, as today.
- Without any `.bib`, cites show their keys and no key is checked. A `.bib` the source names but the
  reader cannot read is a `check` problem.

### 4.8 Colour and notes

- **Note markers (`notes`):** each entry is either a command name (`todo` matches `\todo[opts]{x}`)
  or `textcolor:<colour>` (matches `\textcolor{<colour>}{x}`). A match renders x inside a
  `span.tex-note`: highlighted, still text, still commentable.
- An item's summary gains the badge `{kind: "notes", count}` when it has any notes. The reviewer's
  table of contents and its home card show the badge, and `home.js` titles it "notes".
- **Any other `\textcolor{c}{x}`** renders x in a `span.tex-color` with an inline colour, but only
  for the 19 base xcolor names (black, blue, brown, cyan, darkgray, gray, green, lightgray, lime,
  magenta, olive, orange, pink, purple, red, teal, violet, white, yellow). Any other colour
  (`red!50`, a model spec) renders x without colour.
- `\color{c}` declarations are ignored. `\colorbox` and `\fcolorbox` render their text. `\hl{x}` (the
  soul package) renders as `mark`.
- The reference thesis sets `notes = ["todo", "textcolor:red"]`.

### 4.9 What the reader does not know

- **An unknown command** renders as a `span.tex-raw` showing its source, together with the brace and
  bracket groups that directly follow it (`\SI{10}{\meter}`). It is visible (monospace, dotted
  outline), its characters are block text, and it is commentable.
- **An unknown environment** has its body converted normally, inside a `div.tex-env[data-env=name]`
  that CSS labels with the environment's name.
- `check` aggregates both: "unknown command \SI (12×, first at chapter3.tex:45)".
- `ignore_commands` silences a named command, consuming its mandatory arguments and any optional
  ones.
- **Extension.** The handler tables for commands and environments are class attributes of the
  reader, so a project plugin can subclass it and register the subclass under its own name
  (architecture §7.3) to add handlers.

## 5. Figures and tables

### 5.1 Figure environments

- `figure`, `figure*`, `wrapfigure`, `SCfigure` and `sidewaysfigure` each become a slot.
- **Placement:** right after the last standalone block before the environment in the source
  (`after_pid`), or at the start of the item (`at_start: true`) when no block precedes it. Slots
  after the same block keep their source order. Placement follows the source position, never float
  placement and never the first reference.
- **Contents read:** `\includegraphics[…]{path}` (options ignored), `subfigure` environments
  (subcaption), `\subfloat[caption]{…}` (subfig), `\caption[short]{long}` (the long form is used),
  `\label`, `\ContinuedFloat`. Layout commands are ignored; any other text inside a figure
  environment is a `check` note.
- **Number:** taken at `\caption`. A figure without a caption has no number. `\ContinuedFloat` keeps
  the previous figure's number, and its panel letters continue. Subfigures are lettered a, b, …,
  restarting with each figure (but continuing across `\ContinuedFloat`), and a label inside a
  subfigure refers to `3.2a`.
- **Figure id (`fid`):** the slug of the figure's `\label` with everything up to the first `:`
  dropped (`fig:Station Layout` → `station-layout`), else the slug of its first graphic's file stem;
  de-duplicated with `-2`, `-3`, ….
- **Graphics:** the path is tried relative to the main file's directory, then under each
  `\graphicspath` directory. A path with no extension tries `.png .jpg .jpeg .svg .pdf .eps` in that
  order.
  - For `.pdf` or `.eps`, a sibling with the same stem and extension `.svg`, `.png` or `.jpg` is
    shown instead (SVG first). Without one, the slot shows an "unviewable" tile that links the PDF,
    which the browser's own viewer opens, or names the EPS.
  - The file shown must lie inside one of the reviewer's `figure_roots`, checked after resolving
    links on both sides (AGENTS.md). It is served as `/files/<root>/<path>`. A file outside every
    root shows an error tile and is a `check` problem.
  - A missing file shows an error tile ("missing: <path>") and is a `check` problem.

### 5.2 Slots

- **One image, no manifest match:** the existing `file` slot.
- **Several images** (subfigures, or several `\includegraphics`): a new kind, `panels`:

```
panels: { fid, number, kind: "panels", kind_of: "figure", caption_html, caption_pid,
          after_pid, at_start, order, source,
          panels: [{letter | null, src | null, svg_src | null, name, wanted,
                    caption_html | null, error | null}] }
```

- **Manifest match:** when the figures module is enabled and the `fid` is a manifest id, the slot is
  the existing manifest slot, unchanged: reference and current columns from the manifest. If the
  manifest's `Final` resolves to a different file than the figure's own `\includegraphics`, `check`
  reports that the document and the manifest disagree about what is typeset.
- An image that fails to resolve becomes an error tile; a slot is never dropped.
- **New slot fields**, on every kind, from the LaTeX reader:
  - `number` is a string (`"3.2"`, `"3.2 (continued)"`) or null when the figure has no caption. The
    markdown reader keeps its integers. The view prints `number` as given and omits the
    "Figure N" label when it is null.
  - `order` is the figure's position among the document's figures (an int).
  - `caption_pid`, `at_start` and `source`.
- **Captions are commentable.** A figure's `\caption` is a block: a `span.caption-text` with its own
  pid, in source order. The slot's `caption_html` is that block's HTML and `caption_pid` its pid. The
  block carries `in_figure: <fid>`, so the view draws it inside the slot and not on its own.
  Subfigure captions are not blocks (short labels; deferred, §15).
- **`figure_uses()`:** the LaTeX reader reports every captioned figure under its `fid` as
  `{address, title, number, order, strict: false}`. Markdown's `**Figure <id>**` uses are
  `strict: true`. The figures module sorts placed figures by `order` (falling back to `number`), and
  reports "cites Figure <id>, which the manifest lacks" for strict uses only, because a LaTeX label
  that is not a manifest id is normal.

### 5.3 Tables

- A `table`, `table*` or `sidewaystable` float becomes one block, a `div.tex-table`. It holds a
  caption paragraph `p.caption` ("**Table 3.1** caption"), placed before or after the table as in
  the source, then the converted tabular or tabulars.
  - The whole float is one block. Its text is the caption plus the cells, so a comment can quote a
    number in a cell.
  - A `\label` in the float makes the block the target of references to it.
  - A `tabular` outside any float is the same block without a caption.
- **Tabular conversion** produces an HTML `table`:
  - environments: `tabular`, `tabular*`, `tabularx`, `longtable` (its `\endhead` and `\endfoot`
    markers ignored, its caption used);
  - column spec: `l c r` set alignment; `p{}`, `m{}`, `b{}` and `X` are left-aligned; `|` adds a
    border class; `@{}`, `!{}`, `>{}` and `<{}` are ignored; `*{n}{spec}` is expanded;
  - rows end at `\\` (its optional `[len]` ignored) or `\tabularnewline`. Cells split at `&` at the
    row's own group level;
  - rules: `\hline`, `\toprule`, `\midrule`, `\bottomrule`, `\cline{a-b}` and `\cmidrule(…){a-b}`
    become border classes on the adjacent row or cells;
  - `\multicolumn{n}{spec}{x}` becomes `colspan` with its own alignment. `\multirow{n}{w}{x}`
    becomes `rowspan`, and the cells it covers below (which must be empty) are dropped;
  - a nested `tabular`, `\makecell` or `\shortstack` in a cell has its rows joined with `br`;
  - cell content is converted in text mode (math, references, cites, formatting);
  - `\renewcommand{\arraystretch}`, `\setlength{\tabcolsep}` and the like are ignored.
- **Fallback.** A tabular the converter cannot place (rows longer than the column count, a
  `\multirow` over non-empty cells, unbalanced groups) renders as a `pre.tex-raw` holding its
  source, and `check` reports it with file:line. The caption still renders.

## 6. Source locations

The text a thread quotes is rendered text. An agent that searches the `.tex` file for it misses
whenever the quote crosses a reference (`3.2` in the text, `\ref{fig:x}` in the source), an escape
(`90%` and `90\%`), a dash or quote ligature (`—` and `---`), or math. So every block says where it
came from, and so does every reviewer thread.

- **Block:** `source: {path, line_start, line_end}`. The path is project-relative and
  posix-separated. The lines are 1-based and inclusive: those of the block's first and last source
  characters in that file. A macro expansion counts at the line of its invocation. Slots carry the
  same for their environment.
- **Thread JSON** (`GET /api/threads`, `lectern threads --json`) gains `source`:
  `{path, line_start, line_end}` or null. It comes from an optional module hook,
  `source_location(item_id, anchor) -> dict | None`. The reviewer implements it as follows:
  - span anchor: resolved against the current blocks with the Python resolver, then that block's
    source;
  - orphaned anchor: the block named by the anchor's pid if it still exists, else the whole item;
  - paragraph anchor: the pid's block;
  - no anchor: the whole item, meaning its file with the item's first and last lines.
- The reviewer implements the hook for both readers. Markdown blocks have no line mapping yet
  (§15), so for markdown it returns `{path, line_start: null, line_end: null}`.
- `lectern threads` (text output) prints `    at chapter3.tex:45-52` under each thread with a
  source.
- Thread files do not change. No line numbers are written into them: they would go stale, while
  the lookup is always current.

## 7. Reviewer module changes

- The document-reader contract (`entries()`, `load(entry)`, `check()`) is unchanged.
- **New optional fields**, which the markdown reader leaves unset and so behaves exactly as today:
  - `Document`: `notes` (an int, default 0);
  - `Block`: `source` and `in_figure` (default None);
  - `Figure`: `number`, `order`, `after_pid`, `at_start`, `caption_pid`, `panels`, `source` and
    `strict`.
- `item()` uses a number and placement the reader supplies; otherwise it counts and places figures
  as today (`(Figure: id)` references). It builds `panels` slots, and passes `source` and
  `in_figure` through.
- `items()` and `home_card()` add the notes badge.
- `figure_uses()` follows §5.2, and `source_location()` follows §6.
- **Caching.** `LatexDocuments.load()` caches one whole-project parse, because items depend on each
  other through numbering and references. The cache key is the (path, mtime, size) of every file the
  parse read: sources, `.aux` and `.bib`. A change to any of them re-parses everything. The plan
  measures this on the reference project.
- **Reader hooks for the guide.** A reader may define `guide_rows()`, returning `(label, value)`
  pairs for the agent guide's file map (§10), and a `source_format` attribute (`"markdown"` or
  `"latex"`) that selects the guide's variants.

## 8. Front end

- **`view.js`:**
  - skips blocks with `in_figure` when drawing standalone blocks;
  - draws `at_start` slots before the first block;
  - prints a string `number` as given, and omits the label for a null one;
  - draws `panels` slots;
  - shows the notes badge in the table of contents;
  - handles a click on `a.ref` (no modifier keys): expands the target's section if it is
    collapsed, scrolls the document pane to the target block or slot with the same centring the
    panel uses (`scrollToCenter`, never `scrollIntoView`), flashes the target, and updates the URL
    with `replaceState`.
- **`figure.js`:** a `panelsSlotHtml` builder; a null `number` drops the "Figure N" label in every
  builder.
- **`view.css`** gains styles for:
  - `div.equation` (centred, scrolling horizontally when wide);
  - `div.tex-table` and its border classes;
  - `span.tex-raw`, `span.tex-note`, `span.tex-color`, and `div.tex-env::before` (the environment
    name);
  - `a.ref`, `.ref.unresolved`, `.cite.missing`;
  - `span.caption-text`, `sup.fn` with `span.tex-footnote` (small, muted, inline), and `span.sc`.

  Light and dark themes come from the existing custom properties.
- **`home.js`:** `BADGE_TITLES.notes = "notes"`.
- Unchanged: `math.js`, `text.js`, `anchors.js` and `threads.js`. There is no new script
  dependency.

## 9. Check

The LaTeX reader's `check()` reports the following, each with file:line where there is one:

- the main file missing or unreadable; no `\begin{document}`; an included file missing or outside
  the project root; text in the main body outside any included file (file mode);
- unknown commands and environments (aggregated, §4.9); a macro expansion past its limits; an
  unsupported definition;
- unbalanced braces; unterminated environments or math;
- unresolved references; duplicate labels;
- a stale `.aux` (one note); `.aux` numbers that differ from computed ones;
- a missing `.bib` file; cite keys missing from the bibliography;
- graphics that are missing, outside every figure root, or PDF/EPS without a viewable sibling;
- tables rendered as source;
- in chapter or section mode, item ids derived from heading text; duplicate ids; in file mode,
  file names that do not match `id_pattern`.

The reviewer module also reports a manifest-matched figure whose `\includegraphics` differs from
the manifest's `Final` (§5.2), with the figures it cannot show (amended 2026-10-05, §17: it owns
the figure's own graphics, and the comparison is by resolved file, so one image reached through two
file roots is not a mismatch).

**Core, for every module (new in `check.py`):** a file that matches a module's `live` thread pattern
but whose item id is no longer an item, e.g. "reviews/reviewer/old-id.md holds threads for
reviewer/old-id, which no longer exists". The pattern is turned into a regex with `{item}` as a
named group and glob characters as `store._glob_regex` translates them. Patterns that use only
`{stem}` cannot be reversed and are skipped. This also catches renamed markdown documents.

## 10. Agent guide (`LECTERN.md`)

- **File map.** The reviewer's rows come from the reader's `guide_rows()`. For LaTeX they are
  "Reviewer: main file | `thesis.tex`", then "Reviewer: documents" with "the files it `\include`s or
  `\input`s" (file mode) or "the main file, one item per chapter / section". Markdown keeps its
  `documents` row.
- **Threads section, both formats:** a new paragraph. "Each reviewer thread in `threads --json`
  carries `source`: a file and lines. Open the file there. The quote is rendered text: references
  show as numbers, math is left out and escapes are resolved, so look near those lines rather than
  searching for the quote verbatim."
- **LaTeX only:** "The numbers shown come from the last compile's `.aux` when it is up to date;
  lectern never compiles, so recompile to refresh them." And: "Note markers (such as `\todo{…}`) are
  highlighted, with a count per item."
- **Figure action, LaTeX variant** (`agent-guide-figures-latex.md`): step 1 (save SVG and PNG side
  by side) and step 2 (update the manifest entry) are unchanged. Step 3 becomes: "Place the figure
  in a `figure` environment with `\label{fig:<id>}`, where `<id>` is the manifest id, and
  `\includegraphics` of the manifest's `Final` file. The caption lives in `\caption`." Without the
  figures module, step 2 of the legacy action reads "Include it with `\includegraphics` from a path
  under a file root".
- The guide picks variants by the reviewer reader's `source_format`.

## 11. API and CLI

- `GET /api/reviewer/items/<id>`: blocks gain `source` and `in_figure`; slots gain the fields of
  §5.2 and the `panels` kind; item summaries may carry a `notes` badge.
- Figures items: `used_in` entries gain `order` and `strict`.
- Threads: `source` (§6), in the API and in `lectern threads --json`; the text output gains the `at`
  line.
- `lectern init --format markdown|latex [--main FILE]`.
- `docs/api.md` is updated for all of these.

## 12. Example project and tests

### 12.1 Example project

`tests/fixtures/example-latex-project/`, invented content with the same invented people (`AB`,
`AI`):

- **`main.tex`:** report class. The preamble `\input`s a macro file holding a text macro, a math
  macro with an argument and a `\DeclareMathOperator`; it also sets `\graphicspath` and
  `\bibliography{refs}`. The body `\include`s two chapters (one with a nested `\input`), an
  `\appendix` chapter, and one file that does not exist (a stub item).
- **Content covering every row of §3.3, §4.2–4.9 and §5:**
  - text: headings at three levels with labels; a footnote; lists;
  - math: inline and display math in each environment form, including an `align` with a
    `\nonumber` row;
  - references of every form, one of them unresolved; cites, including a multi-key cite, one with a
    note, and a key missing from `refs.bib`;
  - a `\todo` and a `\textcolor{red}`; an unknown command and an unknown environment;
  - figures: one PNG with an SVG sibling; a subfigure figure split by `\ContinuedFloat`; a PDF
    with a PNG sibling; a missing graphic; a figure whose label is a manifest id;
  - tables: a booktabs table with `\multicolumn` and `\multirow`, and one malformed tabular.
- **Other files:** `figures/manifest.md` with that one entry, `refs.bib`, one thread file, and a
  `lectern.toml` with `split = "file"` and `notes = ["todo", "textcolor:red"]`.
- Single-file cases (article class, `section` mode, front matter, title-derived ids) are built by
  the tests in `tmp_path`.

### 12.2 Hermetic tests

- **Converter:** lexing; each text construct; macros (arguments, optional default, `\def`, `\let`,
  `\newenvironment`, both limits); the math rewrites (each row of §4.4, tags, labels, `\notag`).
- **Numbering:** chapter, global and auto; appendix letters; starred headings; `secnumdepth`;
  `\ContinuedFloat`; subfigure letters; what a label names.
- **`.aux`:** parsing (`\@input`, hyperref's five-field `\newlabel`), freshness, disagreements.
- **Bibliography:** parsing; every reference and cite form.
- **Tables:** every feature of §5.3, and the fallback.
- **Figures:** `\graphicspath` and the extension order; the PDF sibling; containment through a
  junction or symlinked root; panels; `fid` derivation; manifest match and the `Final` mismatch;
  strictness in `figure_uses()`.
- **Items:** each split mode; ids from labels and from titles; stubs; `front`; `exclude`.
- **Source lines:** multi-line paragraphs, comments, CRLF, BOM, macros, nested inputs.
- **Text parity:** for every block of the example, `text == html_text(html)`, and `span.math` is the
  only text-excluded markup.
- **KaTeX under Node** (`jsharness`): every math string the example yields renders with
  `throwOnError: true`.
- **Threads and CLI:** thread `source` in each anchor case; `lectern threads` text output;
  `init --format latex` (main detection; never overwrites); the guide variants; the orphan-thread
  check (on the markdown example too).
- **Security:** every text path escaped; a `javascript:` href or an unknown colour never reaches an
  attribute; `\input{../outside}` refused; an expansion bomb stopped.
- **Markdown regression:** the existing suite unchanged and green.

### 12.3 Browser check and the reference project

- **LaTeX pass.** `run_check.py` runs a second pass on the LaTeX example and asserts:
  - every block's `blockText()` on the page equals the server's `text`;
  - a selection comment on a paragraph, and one on a figure caption, land on the right block;
  - a double-click on an equation opens a paragraph-level draft;
  - clicking a reference scrolls to its target and flashes it;
  - panels and manifest slots render, and notes badges show in the table of contents and on the
    home card;
  - there are no uncaught page errors;
  - the existing panel checks (order, click sync both ways, reload restore) pass on this project.
- **`run_check.py --config FILE`** uses a config the project itself lacks. That lets a LaTeX project
  with no `lectern.toml`, such as the reference thesis, be checked from a throwaway copy without
  writing into it. The config for the reference thesis lives outside this repository.
- **Acceptance on the reference thesis:** a throwaway copy renders all seven items with no uncaught
  errors; `lectern check` reports only genuine source problems, each verified by hand; and the
  browser check passes on it.

## 13. What does not change

- The thread format, store and service, apart from the new `source` field.
- Anchors in Python and JS, and their parity test; the thread panel.
- Checkpoints; the figure manifest's format and the figures pages.
- The markdown reader and every markdown project. Their output differs only by the thread `source`
  field and the new orphan-thread check.
- The HTTP security rules, and the runtime dependencies (stdlib plus `Markdown`).

## 14. Decisions this spec makes

1. **One switch:** the reviewer's `reader`, which `init --format latex` writes. There is no separate
   format key.
2. **lectern's own files stay markdown:** threads, checkpoint records and the figure manifest. Only
   the prose under review is LaTeX.
3. **A hand-written converter for a subset**, stdlib only: no `pylatexenc`, no pandoc.
4. **Review-grade, not typeset-grade.** What the reader does not know is shown raw and reported,
   never dropped silently.
5. **Source locations** on every block and every reviewer thread, so an agent can act on a comment
   whose quote is rendered text.
6. **Numbers:** a fresh `.aux` wins for labelled things; otherwise lectern computes them; the two
   are compared and every disagreement is reported.
7. **Item ids never come from position:** file names in file mode; labels, else heading slugs, in
   chapter and section mode. `check` warns on heading-derived ids and on thread files left without
   an item.
8. **Figures sit where they are in the source.** They link to the manifest by label id only, and a
   manifest `Final` that differs from the `\includegraphics` file is a `check` problem.
9. **LaTeX captions are commentable text**, unlike markdown figure-list captions (P3 §5.1). LaTeX
   tables are blocks, not slots.
10. **User macros are expanded on the server**, in text and math, so the browser's KaTeX glue is
    unchanged.
11. **Equation numbers live inside the math** and are not anchor text; heading and reference numbers
    are text.
12. **Phase order:** this phase comes before artifacts, which becomes P5; questions becomes P6.

## 15. Deferred

Each becomes a `docs/backlog.md` entry when this phase lands.

- Source lines for markdown blocks.
- Matching figures to manifest entries by graphics path.
- `\import`, `\subimport`, `\subfile`, and the unbraced `\input file`.
- Theorem-like environments declared by `\newtheorem`, with their numbers. Until then they render as
  unknown environments.
- Commentable subfigure captions.
- Citation text in a bibliography style (author–year) instead of keys; reading `.bbl` files.
- SyncTeX, or a PDF pane.
- Live refresh on file change (architecture §8, later add-ons).

## 16. Risks

- **The long tail of LaTeX.** Other projects use packages and macros this subset does not know.
  Mitigation: the raw fallback and `check`'s aggregate show exactly what is missing; a subclass adds
  handlers for one project; the subset grows from real reports.
- **Computed numbers that differ from the PDF**, because counters are class-specific. Mitigation: a
  fresh `.aux` wins, and disagreements are reported per label.
- **Text parity** between the server's `text` and the browser's `blockText()`. Mitigation: one
  HTML-to-text routine on the server, and the browser check compares every block.
- **Thread files orphaned by id changes** in chapter and section mode. Mitigation: label-derived
  ids, the warning on heading-derived ids, and the orphan-thread check.
- **A whole-project re-parse on any edit.** Acceptable at thesis scale; the plan measures it on the
  reference project.

## 17. Amendments while planning (2026-10-05)

The plan was written against a working prototype, run on the example projects and on the reference
thesis. These points changed or were settled there; the plan follows them.

1. **References point with `data-target-pid` / `data-target-fid`** (§4.5). A link carrying
   `data-pid` was taken for a block by the page's text layer and by the panel.
2. **The reviewer module reports figure problems** (§5.2, §9): unviewable or missing images, and
   an `\includegraphics` that differs from the manifest's `Final`, compared by resolved file.
3. **A missing `\include{x}` is reported as `x.tex not found`**, the name LaTeX tries first.
4. **A stub item's thread `source` is its file with null lines** (§6), which tells the agent
   where the file should be written.
5. **`\*` renders nothing**, as in LaTeX (a discretionary times sign).
6. **The `.aux` reader is the module `auxfile.py`**: `aux` is a reserved device name on Windows,
   and git there cannot index a file called `aux.py`.
7. **The note count in the table of contents carries a pencil mark** (`::before`), so it is not
   read as the open-thread count beside it.
8. **Browser check** (§12.3): checks (c) and (p) wait for the document pane to stop scrolling
   instead of a fixed time (a long document scrolls longer); (t) skips a project with no owner in
   its meta; (i) asks the panel for a scroll position it can hold; (4e) compares the panels with
   the item's API slot rather than requiring lettered subfigures.

## 18. Amendments while implementing (2026-10-07)

The phase was reviewed against this spec once its code was complete. These points differ from the
text above, or settle what it left open; the code follows them.

1. **A panel's `src` is the image the browser shows** (§5.2). For a PDF or EPS with an SVG, PNG or
   JPG beside it, that sibling (SVG first) is the `src`, so a panel has no `svg_src`. A panel with
   nothing viewable has `src: null` and an `error`, and `href` links the file itself when a figure
   root holds it (a PDF the browser's own viewer opens). The panel is `{letter | null, src | null,
   name, wanted, caption_html | null, error | null, href | null}`.
2. **`order` increases in document order** (§5.2). For LaTeX it counts the figures of the whole
   project, not of one document, so it also orders figures across documents.
3. **`\newcounter` is consumed silently** (§4.3), not rendered raw and reported: the declaration
   shows nothing in LaTeX either. The new counter is never stepped, and `\the<counter>` stays an
   unknown command.
4. **Footnotes are plain `n` under chapter numbering** (§4.5), reset each chapter, as in the
   report class.
5. **Unbalanced braces and unended environments are closed where their file or the body ends**
   (§4.1). `check` reports each where it was opened, and what they hold renders normally; only
   unterminated math renders raw.
6. **A `\label` inside a heading's title counts as directly following the heading** (§3.2):
   `\section{Intro\label{sec:intro}}` is the item `intro`. One inside a footnote in the title
   still names the footnote.
7. **The expansion limits also apply to `\newenvironment`** (§4.3): a user environment's begin
   and end code share the macro limits. An `\input` of a file already being read (a cycle) is
   refused and reported.
8. **Groups** (§4.2). An environment is a group, and so is every argument converted on its own (a
   heading's title, a caption, a footnote, an item's label, a link's text, a cite note, a table
   cell) and a table float: a declaration inside one ends with it.
9. **A second `\caption` in one figure is reported** (§5.2) and not shown: a figure has one
   caption block. LaTeX numbers it, so the figures after it keep their numbers.
10. **Longtable captions are numbered** (§5.3): a longtable outside a table float is a table float
    of its own, whose `\caption` takes a table number and whose `\label` names it.
11. **The thread service's batch hook `source_locators(item_ids)`** (§6, §7) returns
    `{item_id: locate(anchor)}`, so a listing locates each item once rather than once per thread.
    `source_location(item_id, anchor)` stays the per-anchor hook and the fallback. `status()`
    asks for no sources: it counts threads and shows no lines.
12. **The LaTeX element styles also reach markdown documents** (§13): `.prose > h4`, `.prose pre`,
    `.prose blockquote`, `dl` and `.figure.flash` apply to the same elements in a markdown
    document. Accepted: no markdown content uses them today. If a markdown project objects, scope
    them with an item `format` field (a backlog entry).
13. **No parse takes the reviewer down** (§4.9, §9). Arguments, cells and floats nested more than
    30 deep render as source and are reported, far below Python's recursion limit. A file that
    cannot be read (an `\input`, the `.aux`, a `.bib`) is reported like a missing one. A parse
    that still raises leaves the reader with no items and one `check` problem, so every route
    still answers.
