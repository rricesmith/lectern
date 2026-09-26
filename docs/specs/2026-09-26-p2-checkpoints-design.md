# lectern P2 — checkpoints and the home page

**Date:** 2026-09-26
**Status:** approved in dialogue (project owner, 2026-09-25/26)
**Parent spec:** `2026-09-24-architecture.md` (§7 module contract, §8 checkpoints row, §13 P2 row).
This spec fixes the details that the architecture leaves open. Where the two differ, this one wins
for P2.

## 1. Goal

**Done when** an agent can write a checkpoint record that the human then reviews on the home page.
Reviewing means reading it, commenting on any line, acknowledging it, and approving or rejecting
each proposed decision. The agent can then see from the command line what it owes as a result.

The workflow this serves: at the end of a session the agent commits its work, writes one
checkpoint record, commits and pushes that too, and stops. **The agent never asks a blocking
question at checkpoint time.** The human opens the tool later and lands on the latest checkpoint. They say
something only if something needs it:

- **Silence approves the committed state, never a decision.** A proposed decision stays proposed
  until the human approves or rejects it.
- **Acknowledge means "seen".** It gates nothing.

## 2. The checkpoint record

One markdown file per checkpoint, in the directory the module's `dir` option names. The file name
is `<id>.md`, with ids of the form `YYYY-MM-DD-<letter>`: `2026-09-26-a`, then `-b` for the day's
second checkpoint. `checkpoint new` takes the first letter from `a` to `z` that is still free for
that date. When the directory is read, only files whose stem matches `^\d{4}-\d{2}-\d{2}-[a-z]$`
count as records, so thread files may live in the same directory.

```markdown
---
id: 2026-01-12-a
date: 2026-01-12
title: Onset series extended to 2025
author: AI
acknowledged: AB 2026-01-13
---

## Summary

At most three lines of plain text.

## Done

- Extended the onset series through 2025. Evidence: `data/onset.csv`, `analysis@3f2a9c1`
- Rewrote the methods paragraph on ice thickness. Evidence: `reviewer/02`

## Decisions

- [proposed] Use the 1991–2020 mean as the reference period.
- [approved AB 2026-01-13] Drop the 1978 station record.
- [approved AB 2026-01-13; applied AI 2026-01-14 — noted in the methods] Report dates as day-of-year.
- [rejected AB 2026-01-13 — keep both panels] Merge figures 2 and 3.

## Owes

- AB: send the station list to the co-author.
- AI: regenerate figure 3 with the new reference period.

## Touched

- reviewer/02
- reviewer/03

## Next

- Draft the discussion section.

## Commits

- analysis 3f2a9c1 Extend onset series to 2025
- project 9b1e004 Methods: ice-thickness paragraph
```

### 2.1 Grammar

- **Front matter:** a block delimited by `---` lines, one `key: value` per line. The keys are `id`,
  `date`, `title`, `author` and `acknowledged`. Only `acknowledged` is optional; when present it
  reads `<person> <YYYY-MM-DD>`. An unknown key is a `check` problem and is otherwise ignored.
- **Sections** are `## ` headings with fixed names, in this order: Summary, Done, Decisions, Owes,
  Touched, Next, Commits. `new` writes all seven, and an empty list section holds the single line
  `- none`. A hand-edited file may omit sections. An unknown section is a `check` problem and is
  ignored.
- **Lists:** a bullet starts with `- ` in column 0. A continuation line starts with whitespace and
  is joined to its bullet with one space.
- **Done:** each bullet is `<text> Evidence: <ref>(, <ref>)*`, and every ref is in backticks. The
  parser takes the last `Evidence:` that is followed only by backticked refs, so the claim text may
  itself contain backticks or the word "Evidence". Each ref is classified as follows:
  - **address:** `module/item`, where the module is enabled and the item exists. It renders as a
    link to `#/module/item`.
  - **commit:** `<repo>@<hex, 7–40 characters>`. It is not verified and renders as code.
  - **url:** `http://` or `https://`. It renders as an external link.
  - **path:** anything else, relative to the project root. It must exist and must resolve inside a
    configured file root; it renders as a `/files/<root>/<path>` link to the first root that
    contains it.
- **Decisions:** each bullet is `[<marker>] <text>`, where the marker is one of the following:
  - `proposed`
  - `approved <person> <date>( — <reason>)?`
  - `rejected <person> <date>( — <reason>)?`
  - an approved marker followed by `; applied <person> <date>( — <note>)?`

  The separator is an em dash surrounded by spaces. A reason or note may not contain `]` or a
  newline. Decisions are numbered 1… in file order.
- **Owes:** `<person>: <text>`, where `<person>` is a key of `[people]`.
- **Touched:** one address per bullet.
- **Next:** free text.
- **Commits:** `<repo> <sha> <subject>`, where the repo is `[A-Za-z0-9._-]+` and the sha is 7–40 hex
  characters.

### 2.2 Writes

The tool writes records in two ways only:

1. **`new` creates a record** in the canonical layout above: UTF-8, `\n` newlines, written through
   `safewrite.update` with `sha ""`. If the file appears between choosing the id and writing it,
   `new` takes the next letter and tries again.
2. **Targeted line edits** do everything else:
   - **acknowledge:** insert or replace the `acknowledged:` line.
   - **decide:** replace `[proposed]` on decision *n* with an approved or rejected marker.
   - **applied:** append `; applied …` to an approved marker.

   A targeted edit changes only its own line; every other byte of the file stays the same, and the
   file keeps its own newline style. Every targeted edit takes the sha of the file as the caller
   last read it and is refused with 409 if the file has changed since.

Hand edits remain allowed (files are the database), and `check` validates the result.

### 2.3 Rules enforced at write time

**`new` (and `POST /api/checkpoints`)** collects every problem before refusing, so an agent can fix
them all in one pass. It checks:

- The title is one line of 1–120 characters.
- The summary has 1–3 non-empty lines.
- Every Done item has at least one evidence ref, and every ref classifies and validates as in §2.1.
  **Path refs must exist when the record is written**, which is the point of the rule: a claim
  cites a file that exists. `check` validates only the grammar, because a file an old record cites
  may legitimately move later.
- Every Touched address resolves.
- Every Owes person is in `[people]`.
- Commits parse.
- No field except the summary contains a newline, and no line may begin with `## ` or be `---`.
- A decision given as `approved` names a person with role `reviewer` in `by`. This is for a decision
  the reviewer approved during the session.

**Role rules:**

| Action | Allowed author |
|---|---|
| acknowledge, decide | a person with role `reviewer` |
| applied | a person with role `agent` |
| new | anyone in `[people]` |

Acknowledging again is a no-op and returns the current sha. Deciding a decision that is not
`proposed`, or marking applied one that is not `approved`, is a 400.

**Dates** come from a single `today()` function in the records module, which tests patch.

## 3. Readers

A reader has shape `checkpoint`. The built-in one is `markdown-checkpoints`, the format in §2, and it
is the only writable reader.

```python
@reader("markdown-checkpoints", shape="checkpoint")
class MarkdownCheckpoints:
    writable = True
    def __init__(self, ctx, options, where)     # options: dir (str, default "checkpoints")
    def entries(self) -> list[Record]           # every record, parsed; bad files -> check()
    def get(self, item_id) -> Record            # NotFound
    def check(self) -> list[str]
    # writable only
    def create(self, draft, author) -> Record
    def acknowledge(self, item_id, person, sha) -> str            # new sha
    def decide(self, item_id, n, verdict, person, reason, sha) -> str
    def applied(self, item_id, n, person, note, sha) -> str
```

`Record` is a dataclass with the fields of the item shape in §4.2, minus `blocks` and `address`
(the module adds those two), plus `source` (the path) and `sha`.

- **History readers** are read-only readers (`writable = False`) that a project plugin supplies to
  show older logs as past checkpoints. Their items render like records but carry
  `history: true`, show no Acknowledge or decision buttons, and are exempt from the evidence rule.
  They must produce ids that do not match the record id pattern; when an id collides, the first
  reader wins and `check` reports the duplicate.
- **The example project** carries one: `journal-log`, which reads `journal.md` entries.

## 4. The `checkpoints` module

### 4.1 Config

```toml
[modules.checkpoints]
enabled = true
reader = "markdown-checkpoints"          # default
dir = "checkpoints"                      # passed to the reader

[[modules.checkpoints.history]]          # optional, repeatable: read-only readers
reader = "journal-log"
source = "journal.md"

[modules.checkpoints.threads]            # optional; default live = reviews/checkpoints/{item}.md
live = "checkpoints/{item}-review.md"
```

The module keys are `reader`, `history` and `threads`; every other key goes to the main reader. The
id `latest` is reserved: `item("latest")` returns the newest item from the writable reader, or the
newest item overall when the writable reader has none. Items sort newest first by `(date, id)`.

### 4.2 Item shapes

**Summary item:**

```
{ address, module: "checkpoints", id, title, date, status, history, badges }
```

- `status` is `new` or `acknowledged` for a record, and `history` for a history item.
- `badges` holds `open-threads` and `pending-decisions` counts.

**Full item:**

```
{ address, module, id, title, date, author, history, source, sha, writable,
  acknowledged: {by, date} | null,
  summary, done: [{text, evidence: [{ref, kind, href|null}]}],
  decisions: [{n, text, state, by, date, reason, applied_by, applied_date, note}],
  owes: [{who, what}], touched: [{address, title|null}], next: [str],
  commits: [{repo, sha, subject}],
  blocks: [{pid, tag, html, text, section, index}] }
```

- `state` is one of `proposed | approved | applied | rejected`.
- `blocks` gives the text layer used for anchored comments. There is one block per summary
  paragraph, Done item, decision, Owes item, Touched item, Next item and commit. Block pids are
  `<id>-p<n>`, following the P1 convention. `html` is the item's inline markdown rendered by the
  same escaping renderer the reviewer uses, and `text` equals the browser's `blockText()` of that
  html (P1 decision 8).
- A decision's marker and buttons sit outside its block, so a comment anchors to the decision's text
  alone.

### 4.3 Routes

These are module routes, in addition to the core API.

| Method | Path | Body | Does |
|---|---|---|---|
| POST | `/api/checkpoints` | `{draft, author?}` | `new` (the author defaults to the config's reviewer; agents pass their own) |
| POST | `/api/checkpoints/<id>/ack` | `{sha, author?}` | acknowledge |
| POST | `/api/checkpoints/<id>/decisions/<n>` | `{verdict, reason?, sha, author?}` | decide |
| POST | `/api/checkpoints/<id>/decisions/<n>/applied` | `{note?, sha, author}` | applied |

Every route responds with `{item}`, the full item after the write. Errors follow architecture §9:
400 with the field name, 404, or 409.

### 4.4 Module contract additions

Both hooks below are optional and default to "nothing".

- **`owes() -> list[{who, what, address, kind}]`.** The checkpoints module returns:
  - each `proposed` decision in any writable record, owed by every reviewer-role person, with
    `kind: "decide"` and `what` = "Decide: <text>";
  - each `approved` decision (not yet applied), owed by every agent-role person, with
    `kind: "apply"` and `what` = "Apply: <text>";
  - the **latest** record's declared Owes lines, with `kind: "declared"`.
- **`home_card() -> dict | None`.** This hook is already in the P1 contract and now has a meaning.
  A card is `{module, title, ...}`:
  - **Checkpoints card:** `{module, title: "Latest checkpoint", checkpoint: <full latest item>,
    recent: [<up to 5 summary items>]}`.
  - **Reviewer card:** `{module, title, rows: [{label, detail, address, badges}]}`, one row per
    document with its status and open-thread badge.
  - **Error card:** `{module, title, error}` when the module's own `home_card()` raised — see
    "Module failure isolation" under §5.

## 5. Status and the home page (core)

**`lectern status` and `GET /api/status`** return who owes what:

```
{ people: [{key, name, role, owes: [{kind, what, address, count?}]}], errors: [{module, error}] }
```

- **Thread owes** come first. They are grouped by item (`kind: "threads"`, `count`, and `what` =
  "<n> thread(s) on <item title>"), from `list_threads(waiting_on=P)` over every item.
- **Module owes** follow, taken from every enabled module's `owes()`.
- A person who owes nothing is listed with an empty list.
- **`errors`** is always present, empty when nothing failed — see "Module failure isolation" below.

**`GET /api/home`** returns `{status, cards: [card per enabled module, in nav order]}`.

**In the browser:**

- `#/` is the home page, and nav gains a first entry, "Home". The name `home` is reserved and can
  never be a module name.
- The home view is core (`web/home.js`). It renders the first card full width, then a grid of the
  status panel ("Who owes what", one column per person) and the remaining cards.
- **Card rendering:** a module whose `view.js` exports `homeCard(el, card, ctx)` renders its own
  card. Otherwise the shell renders the generic `rows` shape. A card carrying `error` (see below)
  is rendered as a generic error card instead — its own `homeCard` is never called.
- **`homeCard` may return hooks** `{threadTargets, locate, selectionAnchor, orderKey}`. The home
  view merges them, so the checkpoints card keeps anchored comments and click-sync on the home page
  itself.
- A project without the checkpoints module still gets a home page: the status panel plus the other
  cards.

**Module failure isolation (amended 2026-09-26: module failure isolation, owner-approved decision
2 of checkpoint 2026-09-26-a).** A module's `owes()` or `home_card()` can raise. Core catches each
call per module, logs the exception to the console (stderr), and keeps going with the other
modules — one broken module never takes down `status`, `/api/status`, the home page or
`lectern status`.

- An `owes()` failure is dropped from the aggregation and recorded as `{module, error}` in the
  `errors` list above (`error` is a short string: exception type + message). The other modules'
  owes, and all thread owes, are unaffected.
- A `home_card()` failure yields an error card `{module, title, error}` at that module's position
  in `/api/home`'s `cards`, in place of its normal card; the other cards render normally. `title`
  is the module's own title, the same one its cards otherwise carry.
- In the browser, `web/home.js`'s `renderCard` renders a card with `error` as a generic error card
  (module title/name and the error text) without importing or calling the module's `view.js`.
  Otherwise it calls the module's own `homeCard(el, card, ctx)` and, if that throws client-side
  (a bug in the module's own rendering code, not a server-side failure), shows the error inside
  the card the module had already started drawing. Either way the rest of the home page renders.
- `lectern status`'s human output prints one warning line per entry in `errors`; `--json` output
  carries the `errors` list as-is.

## 6. The checkpoints views

- **List** (`#/checkpoints`): newest first. Each row shows the date, title, a status chip
  (new / acknowledged / history) and badges.
- **Record** (`#/checkpoints/<id>`): the full record.
  - The header strip shows the date, author, acknowledged state and an **Acknowledge** button.
  - The sections render in order.
  - Each proposed decision has **Approve** and **Reject** buttons. Reject opens an optional reason
    field.
  - A decided decision shows a chip (approved / applied / rejected) with who and when.
  - Evidence refs and Touched addresses render as links.
  - Anchored comments work as in the reviewer: select text and use the Comment button, or
    double-click a block.
  - A **Comment on this checkpoint** button starts a thread on the whole item.
- **Home card:** the same record renderer, compact. It shows Summary, Decisions, Owes and Touched
  in full, and collapses Done, Next and Commits into `<details>` elements.
- **After a successful write**, the view re-renders through a `ctx.refresh()` the shell provides.
  Typed thread drafts survive because the panel already persists them.
- **On a 409**, the view shows the toast "This checkpoint changed on disk — showing the current
  version." and refreshes.
- **History items** render read-only, with no buttons.
- **Shared text helpers:** `modules/reviewer/static/text.js` moves to `web/text.js`, the reviewer
  imports it from there, and the checkpoints view uses it too. No behaviour changes.

## 7. CLI

```
lectern status [--json]
lectern checkpoint template                          print a draft JSON skeleton
lectern checkpoint new --as P [--input FILE|-] [--json]
lectern checkpoint show [ID|latest] [--json]
lectern checkpoint list [--json]
lectern checkpoint ack ID --as P [--sha S] [--json]
lectern checkpoint decide ID N --as P --verdict approved|rejected [--reason R] [--sha S] [--json]
lectern checkpoint applied ID N --as P [--note T] [--sha S] [--json]
```

- **The draft JSON** has the shape `{title, summary, done: [{text, evidence: [ref]}],
  decisions: [{text, state?, by?, reason?}], owes: [{who, what}], touched: [address],
  next: [str], commits: [{repo, sha, subject}]}`.
- **`--sha` is recommended** on ack, decide and applied, as with `reply`. Without it the CLI reads
  the file afresh.
- **JSON errors:** with `--json`, any command's error is printed to stdout as `{"error": msg}` and
  the exit code is 1. This clears the P1 backlog item "CLI errors are plain text even under
  `--json`".

## 8. Agent guide (`LECTERN.md`)

The guide is generated as before. When the checkpoints module is enabled it gains the following
(when the module is disabled, none of this appears).

**Session start** gains two steps:

- `python -m lectern status`: what you owe, including approved decisions to apply;
- `python -m lectern checkpoint show latest`: where the last session left off.

**A new action, "Apply approved decisions".** Trigger: `status` lists an Apply item. Do it, then
run `checkpoint applied ID N --as <agent> --note "<what you did>"`.

**A new action, "Checkpoint".** Trigger: the end of a working session, or when the reviewer asks
for one.

1. Bring the project's own state files up to date.
2. Commit the session's work in each repository you touched.
3. Write the draft (`checkpoint template` gives the skeleton), then run
   `checkpoint new --as <agent> --input draft.json`. The rules:
   - Every Done item cites evidence you read yourself this session: a file, a commit or an
     address. **A subagent's report that something passed or was verified is not evidence;** cite
     the file or output it verified. A number cites the file it was read from.
   - A decision the reviewer has not approved is `proposed`. Record one as approved (with `by`)
     only if the reviewer approved it in this session.
   - Checkpoint text renders `$…$` as math, so never write a bare `$` for money or anything else
     non-math — write "USD 40", not "$40". (Amended 2026-09-26: `$…$` renders as math, owner-approved
     decision 3 of checkpoint 2026-09-26-a.)
4. Commit the record, and push if the project keeps a remote. **Do not stop to ask.** The reviewer
   reviews the committed checkpoint afterwards, and a revert is the safety net.
5. End with one line: *"Checkpoint complete — review it on the home page (checkpoint `<id>`, dated
   `<date>`). Say now if you have feedback or decisions; otherwise this session is closed."*

**Commands table** gains `status` and the `checkpoint` subcommands.

## 9. What does not change

- **No git in the tool.** The agent supplies commits; lectern never runs git.
- **Comment-only on documents.** lectern writes only thread files and the record edits in §2.2.
- **Config is read at server start;** records are read from disk on every request.

## 10. Testing

**Hermetic (pytest):**

- **Records grammar:** a round-trip of every example record; each marker form; the evidence
  parser's edge cases (backticks in the claim, "Evidence" in the claim, multiple refs).
- **Targeted edits:** byte-identical outside the edited line, for both `\n` and `\r\n` files.
- **`new` validation:** collects every problem; letter allocation, including a race via a
  pre-created file.
- **Role rules and the state machine:** the 400s.
- **`owes()` and `/api/status`:** status aggregation.
- **Routes:** 200, 400, 404 and 409.
- **CLI:** every subcommand; JSON errors.
- **Plugins and the guide:** the `journal-log` history plugin; the guide renders the checkpoint
  actions only when the module is enabled.
- **Parity:** the reviewer unchanged after the `text.js` move (the existing suite).
- **Module failure isolation (added 2026-09-26, decision 2):** a module whose `owes()` raises
  still lets the other modules' owes through and reports one `errors` entry; a module whose
  `home_card()` raises yields an error card in its place with the other cards intact; the
  no-failure case yields an empty `errors` list; `lectern status`'s human output prints the
  warning line and `--json` carries `errors`. `web/home.js`'s `renderCard`/`runHomeCard` are
  covered under the Node harness (`tests/test_web_shell.py`).

**Example project fixture:**

- `checkpoints/2026-01-10-a.md`: acknowledged, with one decision applied and one rejected.
- `checkpoints/2026-01-12-a.md`: the latest; unacknowledged, with two proposed decisions and one
  approved decision.
- `journal.md`: three history entries, read through the fixture plugin `journal-log`.
- One checkpoint thread file with an anchored thread.

**Browser checks (added to `tests/browser/check.js`):**

- The home page renders the latest checkpoint, the status panel and the reviewer card.
- Acknowledge persists across a reload.
- Approve moves a decision out of the reviewer's owes and into the agent's.
- Reject with a reason writes the reason.
- A double-click comment on a record line lands in the thread file and the panel.
- A history item shows no buttons.
- No uncaught page errors on home, list or record.
- All P1 checks still pass.

## 11. Decisions this spec makes

1. Decision and acknowledge state live **in the record file** (targeted line edits), not in thread
   verdicts and not in a sidecar. A thread can express approved-or-rejected but not "approved, not
   yet applied", and a sidecar would split one checkpoint across two files.
2. Decisions have four states. `applied` exists so that an approved decision is visibly owed by the
   agent until it is carried out.
3. Evidence existence is checked at `new`, not by `check`; records are historical snapshots.
4. The home page is core and composed of module cards. The checkpoints module supplies the main card
   but is not required for a home page.
5. The Owes shown on home combine live data (threads, decision states) with the latest record's
   declared lines. There is no live reader of a project's to-do file in P2.
6. `status` is a top-level command because it spans every module.
