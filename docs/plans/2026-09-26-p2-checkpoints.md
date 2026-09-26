# lectern P2 (checkpoints and the home page) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An agent writes a checkpoint record at the end of a session; the human reviews it on a new home page — reads it, comments on any line, acknowledges it, approves or rejects each proposed decision — and the agent then sees from the command line what it owes as a result.

**Architecture:** A new `checkpoints` module (record grammar → `markdown-checkpoints` reader → module with items, `owes()`, `home_card()` and write routes) plus core additions: a status service that merges open threads with every module's `owes()`, `/api/home`, and a core home view that renders module cards (a module's `view.js` may draw its own card via `homeCard`). Records are plain markdown files; every write is either a new file in a canonical layout or a one-line targeted edit, through `safewrite` (sha-checked, 409 on staleness). The CLI and the HTTP routes call the same module methods.

**Tech Stack:** Python ≥ 3.11 (dev: 3.14 at `C:\Python314`), `Markdown` (only runtime dependency), `pytest` (dev), plain ES modules, vendored KaTeX 0.16.11, Node 24 (tests only), headless Microsoft Edge over the DevTools protocol (end-to-end check only).

**Specs (read before starting any task):**
- P2 (what this plan builds; wins over the architecture for P2): `<lectern-repo>/docs/specs/2026-09-26-p2-checkpoints-design.md`
- Architecture: `<lectern-repo>/docs/specs/2026-09-24-architecture.md` (§7 module contract, §8 checkpoints row, §9 HTTP, §13 phases)
- P1 plan, for the conventions the code already follows: `<lectern-repo>/docs/plans/2026-09-24-p1-core-and-reviewer.md` (Global Constraints and its decisions 1–24 still hold)

`<lectern-repo>` is the root of the lectern repository.

**Dry run:** the code blocks of Tasks 1–10 were applied mechanically, in order, to a scratch copy of the
repository (`main` at `47d6aad`) on this machine before the plan was committed — hidden
`<!-- apply: write|edit|append|move PATH -->` comments mark each block's target and operation — and
the full suite ran after every task: 284, 300, 311, 316, 320, 328, 329, 332, 335 and 335 passed
(final summary line `335 passed in 22.48s`). The browser check ran after Tasks 8, 9 and 10; the last
run printed 35 `PASS` lines (the 27 P1 checks plus `(2a)`–`(2h)`) and `OK`. Each task's `git add` was
checked to cover exactly the files the task changes, and each "verify it fails" step was checked
against the failure it states. A failure during execution therefore most likely means a step was
applied differently from the text; compare with the plan before changing a test.

## Global Constraints

- Python `requires-python = ">=3.11"`; one runtime dependency `Markdown>=3.4`; dev dependency `pytest>=8`. No other third-party package, no JS build step, no framework, no network access at runtime (no CDN).
- The name lives in one place: `src/lectern/__init__.py: NAME = "lectern"`. Derived: `CONFIG_FILENAME`, `AGENT_GUIDE_FILENAME`. Templates are named neutrally (`templates/agent-guide-checkpoints.md` is new). No user-visible string in `web/` or a module's `static/` spells the name.
- **No paper-, person- or harness-specific names** in lectern's code, tests, fixtures or docs. The example project is the invented lake-ice onset study with reviewer `AB` ("A. Researcher") and agent `AI` ("Assistant"); its new checkpoint records, journal and history plugin are invented too.
- Shell: Git Bash only (never multi-statement PowerShell). Run Python as `python` (= `C:\Python314\python.exe`), lectern as `python -m lectern`.
- Git: every task commits in `<lectern-repo>` on branch `p2` (created from `main` in Task 1), adding only the paths its commit step names. Every commit message ends with the line `Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>`. No pushes.
- The hermetic suite (`python -m pytest` in `<lectern-repo>`) must be green at the end of every task. Tests that execute JavaScript need `node`; when `node` is missing they **fail** with a message saying so (never skip). Tasks that touch `web/` or a module's `static/` also run the browser check, `python tests/browser/run_check.py` (Edge/Chrome; set `CHECK_BROWSER` to the executable if it is not found), which must end `OK`.
- Line endings: thread files **and checkpoint records** are read as bytes and decoded as UTF-8 without newline translation. A targeted record edit changes exactly one line and leaves every other byte alone, in the file's own newline style (`\r\n` if the file contains `\r\n`, else `\n`). Lines are split on `\n` only (`mdstore.split_lines`; never `str.splitlines`). Files lectern creates (`checkpoint new`, `init`) are UTF-8 with `\n` newlines.
- Every write goes through `safewrite.update` (sha check under a process lock and a cross-process lock file; atomic replace retried 5 times with a 20 ms delay doubling each time). A stale sha is a 409 and writes nothing. Code calls it as `safewrite.update(...)` (module attribute), never `from ..safewrite import update`, so tests can patch it.
- Dates written into records come from exactly one function, `modules/checkpoints/records.today()`, always called as `records.today()` so tests can patch it.
- Path containment is checked per configured root after resolving symlinks and junctions (`resolve()` on both sides) — for `/files/…` and for checkpoint evidence paths alike.
- Server binds `127.0.0.1` only; every response carries `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`; writes need `Content-Type: application/json` and a same-origin (or absent) `Origin`; module routes inherit all of this. Errors are JSON `{"error": msg}`: 400 names the field, 404 unknown item, 409 stale sha, 500 never leaks a traceback.
- The CLI reconfigures its standard streams to UTF-8 (the Windows console default cannot print `¶`, curly quotes or `—`).
- KaTeX renders with `output: "html"` only; block `text` excludes rendered math, so selection offsets and server-side block text agree (checkpoint blocks included).
- Front end: plain ES modules; never call `scrollIntoView` (scroll the specific pane); `threads/anchors.py` and `web/anchors.js` stay mirrors (P2 changes neither).
- Files are the database: config is read at server start; records are read from disk on every request. lectern never runs git, and never edits a project's documents — it writes only thread files, new checkpoint records, and the three targeted record edits.

### Decisions this plan makes where the spec leaves details open

1. **Module order is nav order is card order.** `/api/home` returns cards in nav order and the home view draws the first one full width (spec §5), so the checkpoints card is the main card only when `[modules.checkpoints]` comes first in the config. The example project and the `lectern init` starter config list it first.
2. `lectern init`'s starter config enables `[modules.checkpoints]` with `dir = "checkpoints"`.
3. **Block text layer.** Every block's `html` is `caption_html(text)` — the reviewer's escaping inline renderer: HTML-escaped text, `$…$`/`$$…$$` math and `\cite{}` as spans, no other inline markdown (backticks and emphasis show literally). `text` is computed from that html by the reviewer's own `_Tagger` (new helper `reviewer.documents.html_text`), so it equals the browser's `blockText()`. One block per summary paragraph (a run of non-blank lines, joined with one space; tag `p`), Done claim (evidence outside), decision text (chip and buttons outside), Owes `what` (the person outside), Touched address (the title link outside), Next item and commit subject (repo and sha outside); tag `span` for all but the summary.
4. Decisions are numbered by their bullet position in the Decisions section, counting bullets that fail to parse (those are reported by `check` and left out of `decisions`), so `n` always names the line the edit changes. A decision number that does not exist is a 404; a state error (deciding a non-proposed decision, applying a non-approved one) is a 400.
5. Acknowledging an already-acknowledged record returns its current sha without checking the caller's sha and without writing.
6. A draft may give a decision as `proposed` (default), `approved` or `rejected`; the latter two need `by` = a reviewer-role person (the spec's rule for approved, applied to rejected as the same act) and get today's date. `applied` cannot be drafted.
7. Draft validation also refuses unknown keys (top level and inside entries), a backtick or newline in an evidence ref, and a Next list that is exactly `["none"]` (it would read back as an empty list). The 400 message is `the draft has N problem(s):` followed by one `- <field>: <problem>` line per problem.
8. Evidence classification order is url → commit → address (enabled module and existing item) → path. A path ref must exist (file or directory) inside a configured root when a record is written; its `href` is set only for a file (the `/files/` route serves files only). A ref shaped like an address of an enabled module whose item does not exist gets its own message (`no item …`).
9. `Record` holds `touched` as addresses and `done[].evidence` as ref strings; the module classifies refs and looks up touched titles when it builds the item (both need the project). `Record` also carries `history` and `problems`; `module`, `writable`, `address` and `blocks` are added by the module.
10. Summary badges appear only when their count is non-zero (as P1's reviewer does).
11. `home_card().recent` holds up to five summary items after the latest, excluding the latest itself.
12. `owes()` entries of kind `decide` and `apply` also carry `n`, and `status` passes it through, so an agent can run `checkpoint applied ID N` straight from `status`. The CLI prints it as `(checkpoints/<id>, decision N)`.
13. Thread owes read `1 thread on <title>` / `<n> threads on <title>` (the spec's `thread(s)` taken as a plural rule).
14. The writes (`ack`, `decide`, `applied`, HTTP and CLI) accept the id `latest`; a history item is a 400 (`read-only`). HTTP `applied` requires `author`; the other writes default it to the reviewer.
15. History readers: the module sets `history = True` on every record they return; an id that matches the record-id pattern is reported by `check` but still shown (the first reader wins duplicates); an id that is not URL-safe, or is `latest`, is skipped and reported. The fixture plugin `journal-log` produces ids `journal-<date>`.
16. CLI: `checkpoint new --input` defaults to `-` (stdin); `checkpoint show` defaults to `latest`; `checkpoint list` prints `id  status  title  [badges]`; `--json` errors apply to every command that has `--json` (argparse usage errors still exit 2 on stderr).
17. Agent guide: the two session-start steps, seven command rows (`status`, `checkpoint show latest`, `list`, `template`, `new`, `applied`, and one row naming `ack`/`decide` as the reviewer's acts that an agent never runs), the two actions appended after the P1 actions, and a `<Module>: records` row in "Where things live" for any module with a `records_dir`. `render_agent_guide` trims trailing blank lines, so a project without the module gets exactly P1's guide.
18. The home view imports `/modules/<name>/view.js` for each card and uses its `homeCard` export if there is one; otherwise (or if the import fails) it draws the generic `rows`. Hooks are merged by address ownership (the card whose `threadTargets` listed the address answers `locate`/`orderKey`/`reveal`); a restored draft, which has no address, is ordered by the first card that orders threads.
19. `ctx.refresh()` saves pane positions and re-renders the current route (view and thread panel), like a reload without leaving the page.
20. History items show no buttons at all — also no "Comment on this checkpoint" (spec §6 "no buttons"); they can still be commented on by selecting text or double-clicking a line. The compact card's folded sections are closed `<details>`; `reveal()` opens them before click-sync scrolls into one.
21. "Comment on this checkpoint" opens an unanchored ("General comment") draft for the item.
22. A Touched line renders its address as a commentable block followed by a link to that address, labelled with the item's title (or "open" when the item is gone). The address text itself is not the link, so double-clicking it comments instead of navigating; evidence refs are links outside the Done block.
23. The example project keeps its checkpoint thread files next to the records (`[modules.checkpoints.threads] live = "checkpoints/{item}-review.md"`), which exercises the rule that only `YYYY-MM-DD-x.md` stems are records.
24. Browser checks `(2b)`–`(2h)` run only when the project enables the checkpoints module, and `(2f)` prints `SKIP` when there is no history item, so the check still runs against an adopting project that has not enabled checkpoints yet. `(2h)` (a stubbed 409 shows the toast and re-renders) is added to cover spec §6's 409 behaviour.

---

## File map

lectern repo (`<lectern-repo>`, branch `p2`):

```
src/lectern/
  modules/checkpoints/__init__.py        T1
  modules/checkpoints/records.py         T1   Record, Decision, parse, serialize, targeted edits, today()
  modules/checkpoints/reader.py          T2   markdown-checkpoints reader, validate_draft, classify_ref
  modules/checkpoints/module.py          T3 (T5 adds writes + routes)   CheckpointsModule, build_blocks
  modules/checkpoints/static/record.js   T9   RecordView (record page + home card), listRow
  modules/checkpoints/static/view.js     T9   list/record view, homeCard
  modules/checkpoints/static/view.css    T9
  modules/base.py                        T3   owes() default
  modules/reviewer/documents.py          T3   html_text()
  modules/reviewer/module.py             T4   home_card()
  modules/reviewer/static/view.js        T8   imports ../../web/text.js
  modules/reviewer/static/text.js        T8   moved to web/text.js
  plugins.py                             T2, T3 (built-ins), T4 (reserve "home")
  config.py                              T4   RESERVED_MODULE_NAMES
  status.py                              T4   status(), home()
  http/routes.py                         T4   GET /api/status, /api/home
  cli.py                                 T6   status, checkpoint …, JSON errors
  guide.py                               T7   checkpoint parts of the agent guide
  templates/agent-guide.md               T7   three placeholders
  templates/agent-guide-checkpoints.md   T7   the two new actions
  templates/config.toml                  T7   [modules.checkpoints]
  web/text.js                            T8   (moved from the reviewer)
  web/home.js                            T8   the home view
  web/shell.js                           T8   #/ home route, Home nav entry, ctx.refresh()
  web/theme.css                          T8   home and card styles
tests/
  test_checkpoint_records.py             T1
  test_checkpoint_reader.py              T2
  test_checkpoints_module.py             T3
  test_status.py                         T4
  test_checkpoint_http.py                T5
  test_checkpoint_cli.py                 T6
  test_init.py                           T7   (modified)
  jsharness.py, test_web_reviewer.py, test_web_shell.py   T8 (modified)
  test_web_checkpoints.py                T9
  browser/check.js, browser/run_check.py T10 (modified)
  fixtures/example-project/              T3   lectern.toml (modified), checkpoints/2026-01-10-a.md,
                                              checkpoints/2026-01-12-a.md, checkpoints/2026-01-12-a-review.md,
                                              journal.md, .lectern/plugins/journal.py
docs/api.md, README.md, AGENTS.md, docs/backlog.md   T7 (AGENTS.md also T8, T9)
```

### Things that are easy to get wrong

- `records.py` must contain the **escape** `"\ufeff"` (backslash-u), not a literal BOM character; some editors and tools turn the escape into the character, and `tests/test_package.py::test_no_raw_invisible_characters_in_source` then fails. The em dash `—` in `records.SEP`, the fixtures and the toast text is a literal character and must stay one.
- Every "replace … with …" step quotes whole lines of the file as it is on `main` after the earlier tasks; if a block does not match exactly once, stop and compare rather than improvising.
- Between Task 3 and Task 9 the nav shows a Checkpoints link with no view behind it yet; nothing in the suite or the browser check follows it before Task 9.
- `tests/test_web_checkpoints.py` imports `FAKE_DOM` and `tree` from `test_web_reviewer` (pytest's default import mode puts `tests/` on `sys.path`, as for `helpers` and `jsharness`).
- In about forty full-suite runs during the dry run, one run had a single failing test that did not
  reproduce in the next thirty runs (its name was not captured; the P1 suite has timing- and
  antivirus-sensitive write tests). If a lone failure vanishes on a rerun, note it in the task report
  rather than changing code.
- The browser check's `(2b)`–`(2d)` write today's real date into the throwaway copy's record; never point `run_check.py` at a real project without `--project/--copy` (it copies first).

---

### Task 1: The checkpoint record grammar

Creates the branch and the pure format layer: parse a record into a `Record`, write the
canonical layout that `checkpoint new` uses, and the three targeted line edits
(acknowledge / decide / applied). No project context is needed here; everything that needs
`[people]`, file roots or other modules lives in the reader (Task 2).

**Files:**
- Create: `src/lectern/modules/checkpoints/__init__.py`, `src/lectern/modules/checkpoints/records.py`
- Test: `tests/test_checkpoint_records.py`

**Interfaces:**
- Consumes: `threads.mdstore.split_lines(text) -> list[str]` (lines with terminators, split on `"\n"` only), `threads.mdstore.newline_of(text) -> "\r\n" | "\n"`, `errors.BadRequest`, `errors.NotFound`, `errors.check_utf8_encodable(value, field)`.
- Produces (module `lectern.modules.checkpoints.records`):
  - Constants: `RECORD_ID_RE` (`^\d{4}-\d{2}-\d{2}-[a-z]$`), `DATE_RE`, `PERSON_RE`, `SECTIONS = ("Summary", "Done", "Decisions", "Owes", "Touched", "Next", "Commits")`, `FRONT_KEYS`, `STATES = ("proposed", "approved", "applied", "rejected")`.
  - `@dataclass Decision(n: int, text: str, state: str, by=None, date=None, reason=None, applied_by=None, applied_date=None, note=None)` with `to_json() -> dict` (all nine keys).
  - `@dataclass Record(id: str, date: str, title: str, author: str, acknowledged: dict | None = None, summary: str = "", done: list = [], decisions: list = [], owes: list = [], touched: list = [], next: list = [], commits: list = [], history: bool = False, source: Path | None = None, sha: str = "", problems: list = [])` where `done` = `[{"text", "evidence": [ref str]}]`, `decisions` = `[Decision]`, `owes` = `[{"who", "what"}]`, `touched` = `[address str]`, `next` = `[str]`, `commits` = `[{"repo", "sha", "subject"}]`, `acknowledged` = `{"by", "date"}`.
  - `today() -> str` (ISO date; the one date source, patched by tests as `records.today`).
  - `parse(text: str, stem: str | None = None) -> Record` (never raises; grammar problems go to `Record.problems`).
  - `serialize(record: Record) -> str` (canonical layout, `\n` newlines).
  - `marker(decision: Decision) -> str` (the text between `[` and `]`).
  - `summary_paragraphs(summary: str) -> list[str]` (runs of non-blank lines, joined with one space).
  - `person_problems(record: Record, people) -> list[str]` (every person named in the record must be a key of `people`).
  - `clean_note(value, field: str) -> str | None` (reason/note: `None`/blank → `None`; `]` or a newline → `BadRequest`).
  - `acknowledge(text, person, date) -> str`, `decide(text, n, verdict, person, date, reason=None) -> str`, `applied(text, n, person, date, note=None) -> str` — targeted edits; every other byte unchanged; state errors → `BadRequest`; a missing decision `n` → `NotFound`.

- [ ] **Step 1: Create the branch**

```bash
cd <lectern-repo>
git checkout main
git checkout -b p2
```

- [ ] **Step 2: Write the failing tests**

<!-- apply: write tests/test_checkpoint_records.py -->
`tests/test_checkpoint_records.py`:

```python
import pytest

from lectern.errors import BadRequest, NotFound
from lectern.modules.checkpoints import records
from lectern.modules.checkpoints.records import Decision, Record

SPEC_EXAMPLE = """\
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
"""

EMPTY_LISTS = """\
---
id: 2026-02-01-b
date: 2026-02-01
title: A quiet session
author: AI
---

## Summary

Nothing but reading.

## Done

- none

## Decisions

- none

## Owes

- none

## Touched

- none

## Next

- none

## Commits

- none
"""


def test_parse_the_spec_example():
    rec = records.parse(SPEC_EXAMPLE, stem="2026-01-12-a")
    assert rec.problems == []
    assert (rec.id, rec.date, rec.title, rec.author) == \
        ("2026-01-12-a", "2026-01-12", "Onset series extended to 2025", "AI")
    assert rec.acknowledged == {"by": "AB", "date": "2026-01-13"}
    assert rec.summary == "At most three lines of plain text."
    assert rec.done == [
        {"text": "Extended the onset series through 2025.",
         "evidence": ["data/onset.csv", "analysis@3f2a9c1"]},
        {"text": "Rewrote the methods paragraph on ice thickness.", "evidence": ["reviewer/02"]}]
    assert [d.state for d in rec.decisions] == ["proposed", "approved", "applied", "rejected"]
    assert [d.n for d in rec.decisions] == [1, 2, 3, 4]
    applied = rec.decisions[2]
    assert (applied.by, applied.date, applied.applied_by, applied.applied_date, applied.note) == \
        ("AB", "2026-01-13", "AI", "2026-01-14", "noted in the methods")
    assert rec.decisions[3].reason == "keep both panels"
    assert rec.decisions[0].text == "Use the 1991–2020 mean as the reference period."
    assert rec.owes == [{"who": "AB", "what": "send the station list to the co-author."},
                        {"who": "AI", "what": "regenerate figure 3 with the new reference period."}]
    assert rec.touched == ["reviewer/02", "reviewer/03"]
    assert rec.next == ["Draft the discussion section."]
    assert rec.commits[1] == {"repo": "project", "sha": "9b1e004",
                              "subject": "Methods: ice-thickness paragraph"}


@pytest.mark.parametrize("text", [SPEC_EXAMPLE, EMPTY_LISTS])
def test_canonical_files_round_trip_byte_for_byte(text):
    rec = records.parse(text)
    assert rec.problems == []
    assert records.serialize(rec) == text


def test_serialize_then_parse_gives_the_same_record():
    rec = Record(id="2026-03-04-a", date="2026-03-04", title="T", author="AI",
                 summary="line one\n\nline two",
                 done=[{"text": "Did `x`.", "evidence": ["a/b.txt", "https://example.org/x"]}],
                 decisions=[Decision(1, "Choose A.", "proposed"),
                            Decision(2, "Choose B.", "approved", by="AB", date="2026-03-04",
                                     reason="it is simpler")],
                 owes=[{"who": "AB", "what": "read it"}], touched=["reviewer/01"],
                 next=["more"], commits=[{"repo": "r", "sha": "abcdef0", "subject": "s"}])
    again = records.parse(records.serialize(rec), stem="2026-03-04-a")
    assert again.problems == []
    for name in ("id", "date", "title", "author", "acknowledged", "summary", "done",
                 "decisions", "owes", "touched", "next", "commits"):
        assert getattr(again, name) == getattr(rec, name), name
    assert records.summary_paragraphs(again.summary) == ["line one", "line two"]


@pytest.mark.parametrize("marker, state, fields", [
    ("proposed", "proposed", {}),
    ("approved AB 2026-01-13", "approved", {"by": "AB", "date": "2026-01-13"}),
    ("approved AB 2026-01-13 — fits the data", "approved", {"reason": "fits the data"}),
    ("rejected AB 2026-01-13", "rejected", {"by": "AB", "reason": None}),
    ("rejected AB 2026-01-13 — keep both; they differ", "rejected",
     {"reason": "keep both; they differ"}),
    ("approved AB 2026-01-13; applied AI 2026-01-14", "applied",
     {"applied_by": "AI", "applied_date": "2026-01-14", "note": None}),
    ("approved AB 2026-01-13 — ok; applied AI 2026-01-14 — done in 02", "applied",
     {"reason": "ok", "note": "done in 02"}),
])
def test_every_marker_form(marker, state, fields):
    text = EMPTY_LISTS.replace("## Decisions\n\n- none", f"## Decisions\n\n- [{marker}] Pick one.")
    rec = records.parse(text)
    assert rec.problems == []
    d = rec.decisions[0]
    assert d.state == state and d.text == "Pick one."
    for key, value in fields.items():
        assert getattr(d, key) == value, key
    assert records.marker(d) == marker
    assert records.serialize(rec) == text


@pytest.mark.parametrize("marker", ["accepted AB 2026-01-13", "approved AB 13-01-2026",
                                    "rejected AB 2026-01-13; applied AI 2026-01-14",
                                    "approved 2026-01-13"])
def test_bad_markers_are_problems_and_keep_numbering(marker):
    text = EMPTY_LISTS.replace("## Decisions\n\n- none",
                               f"## Decisions\n\n- [{marker}] Bad.\n- [proposed] Good.")
    rec = records.parse(text)
    assert any("decision 1" in p for p in rec.problems)
    assert [(d.n, d.text) for d in rec.decisions] == [(2, "Good.")]


@pytest.mark.parametrize("line, text, refs", [
    ("Fixed `parse` and `serialize`. Evidence: `src/x.py`", "Fixed `parse` and `serialize`.",
     ["src/x.py"]),
    ("Checked the Evidence: section of the guide. Evidence: `docs/guide.md`",
     "Checked the Evidence: section of the guide.", ["docs/guide.md"]),
    ("Three refs. Evidence: `a.txt`, `repo@abcdef0`,`https://example.org/p`", "Three refs.",
     ["a.txt", "repo@abcdef0", "https://example.org/p"]),
    ("Quoted a label. Evidence: `Evidence: x`", "Quoted a label.", ["Evidence: x"]),
])
def test_evidence_parser_edge_cases(line, text, refs):
    rec = records.parse(EMPTY_LISTS.replace("## Done\n\n- none", f"## Done\n\n- {line}"))
    assert rec.problems == []
    assert rec.done == [{"text": text, "evidence": refs}]


def test_done_without_evidence_is_a_problem():
    rec = records.parse(EMPTY_LISTS.replace(
        "## Done\n\n- none", "## Done\n\n- No refs here. Evidence: none given"))
    assert rec.done == [{"text": "No refs here. Evidence: none given", "evidence": []}]
    assert any("Done item 1" in p and "evidence" in p for p in rec.problems)


def test_continuation_lines_join_with_one_space():
    text = EMPTY_LISTS.replace("## Next\n\n- none",
                               "## Next\n\n- First part\n  second part\n\t third part\n- Another")
    rec = records.parse(text)
    assert rec.problems == []
    assert rec.next == ["First part second part third part", "Another"]


def test_problems_are_collected_not_raised():
    text = SPEC_EXAMPLE.replace("author: AI\n", "author: AI\ncolour: blue\n")
    text = text.replace("## Next", "## Later\n\n- x\n\n## Next")
    text = text.replace("- analysis 3f2a9c1", "- analysis nothex")
    text = text.replace("- reviewer/03", "- not an address")
    text = text.replace("- AI: regenerate", "- regenerate")
    rec = records.parse(text, stem="2026-01-12-b")
    joined = "\n".join(rec.problems)
    for needle in ("unknown key 'colour'", "unknown section 'Later'", "Commits item 1",
                   "not an address", "Owes", "file name"):
        assert needle in joined, needle
    assert rec.next == ["Draft the discussion section."]


def test_structure_problems():
    assert any("front matter" in p for p in records.parse("## Summary\n\nx\n").problems)
    rec = records.parse("---\nid: 2026-01-01-a\n")
    assert any("closing" in p for p in rec.problems)
    moved = SPEC_EXAMPLE.replace("## Summary\n\nAt most three lines of plain text.\n\n", "")
    moved = moved.replace("## Commits", "## Summary\n\nLate.\n\n## Commits")
    assert any("out of order" in p for p in records.parse(moved).problems)
    stray = SPEC_EXAMPLE.replace("---\n\n## Summary", "---\n\nstray text\n\n## Summary")
    assert any("before the first section" in p for p in records.parse(stray).problems)
    bad_ack = SPEC_EXAMPLE.replace("acknowledged: AB 2026-01-13", "acknowledged: yes")
    rec = records.parse(bad_ack)
    assert rec.acknowledged is None and any("acknowledged" in p for p in rec.problems)


def test_person_problems():
    rec = records.parse(SPEC_EXAMPLE)
    assert records.person_problems(rec, {"AB": 1, "AI": 1}) == []
    problems = records.person_problems(rec, {"AI": 1})
    assert len(problems) == 5 and all("'AB'" in p for p in problems)


def test_summary_paragraphs():
    assert records.summary_paragraphs("") == []
    assert records.summary_paragraphs("one\ntwo\n\n  three  \n") == ["one two", "three"]


def test_today_is_iso_and_patchable(monkeypatch):
    assert records.DATE_RE.match(records.today())
    monkeypatch.setattr(records, "today", lambda: "2030-05-06")
    assert records.today() == "2030-05-06"


def test_clean_note():
    assert records.clean_note(None, "reason") is None
    assert records.clean_note("   ", "reason") is None
    assert records.clean_note("  fine  ", "reason") == "fine"
    for bad in ("a ] b", "two\nlines", 3):
        with pytest.raises(BadRequest, match="reason"):
            records.clean_note(bad, "reason")


def _one_line_changed(before: str, after: str) -> int:
    """Index of the single line that differs; every other line (terminator included) must be
    byte-identical."""
    b, a = before.split("\n"), after.split("\n")
    assert len(a) == len(b)
    diffs = [i for i in range(len(b)) if a[i] != b[i]]
    assert len(diffs) == 1, diffs
    return diffs[0]


@pytest.mark.parametrize("nl", ["\n", "\r\n"])
def test_acknowledge_inserts_then_replaces_in_the_files_newline_style(nl):
    base = EMPTY_LISTS.replace("\n", nl)
    once = records.acknowledge(base, "AB", "2026-02-02")
    assert once.replace("acknowledged: AB 2026-02-02" + nl, "", 1) == base
    if nl == "\r\n":
        assert once.count("\n") == once.count("\r\n")
    assert records.parse(once).acknowledged == {"by": "AB", "date": "2026-02-02"}
    twice = records.acknowledge(once, "AB", "2026-02-03")
    changed = _one_line_changed(once, twice)
    assert twice.split("\n")[changed] == "acknowledged: AB 2026-02-03" + ("\r" if nl == "\r\n" else "")


@pytest.mark.parametrize("nl", ["\n", "\r\n"])
def test_decide_and_applied_change_only_their_line(nl):
    base = SPEC_EXAMPLE.replace("\n", nl)
    decided = records.decide(base, 1, "rejected", "AB", "2026-01-15", "not yet")
    line = decided.split("\n")[_one_line_changed(base, decided)]
    assert line.rstrip("\r") == ("- [rejected AB 2026-01-15 — not yet] Use the 1991–2020 mean as "
                                 "the reference period.")
    assert line.endswith("\r") == (nl == "\r\n")
    done = records.applied(decided, 2, "AI", "2026-01-16", "removed from table 1")
    line = done.split("\n")[_one_line_changed(decided, done)]
    assert line.rstrip("\r") == ("- [approved AB 2026-01-13; applied AI 2026-01-16 — removed from "
                                 "table 1] Drop the 1978 station record.")
    rec = records.parse(done)
    assert rec.problems == []
    assert [d.state for d in rec.decisions] == ["rejected", "applied", "applied", "rejected"]


def test_decide_on_a_continued_bullet_touches_only_its_first_line():
    text = EMPTY_LISTS.replace("## Decisions\n\n- none",
                               "## Decisions\n\n- [proposed] Long\n  decision text.")
    out = records.decide(text, 1, "approved", "AB", "2026-02-02")
    _one_line_changed(text, out)
    assert records.parse(out).decisions[0].text == "Long decision text."


def test_state_machine_errors():
    with pytest.raises(BadRequest, match="not proposed"):
        records.decide(SPEC_EXAMPLE, 2, "approved", "AB", "2026-01-15")
    with pytest.raises(BadRequest, match="not approved"):
        records.applied(SPEC_EXAMPLE, 1, "AI", "2026-01-15")
    with pytest.raises(BadRequest, match="already applied"):
        records.applied(SPEC_EXAMPLE, 3, "AI", "2026-01-15")
    with pytest.raises(BadRequest, match="not approved"):
        records.applied(SPEC_EXAMPLE, 4, "AI", "2026-01-15")
    with pytest.raises(NotFound):
        records.decide(SPEC_EXAMPLE, 5, "approved", "AB", "2026-01-15")
    with pytest.raises(NotFound):
        records.decide(EMPTY_LISTS, 1, "approved", "AB", "2026-01-15")
    with pytest.raises(BadRequest, match="verdict"):
        records.decide(SPEC_EXAMPLE, 1, "maybe", "AB", "2026-01-15")
    with pytest.raises(BadRequest, match="front matter"):
        records.acknowledge("## Summary\n\nx\n", "AB", "2026-01-15")
```

- [ ] **Step 3: Run the tests to verify they fail**

Run: `python -m pytest tests/test_checkpoint_records.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'lectern.modules.checkpoints'`.

- [ ] **Step 4: Implement the package marker and the grammar**

<!-- apply: write src/lectern/modules/checkpoints/__init__.py -->
`src/lectern/modules/checkpoints/__init__.py`:

```python
"""The checkpoints module."""
```

<!-- apply: write src/lectern/modules/checkpoints/records.py -->
`src/lectern/modules/checkpoints/records.py`:

```python
"""The checkpoint record format: parse, the canonical layout, and targeted line edits.

A record is one markdown file: a front-matter block between `---` lines (`id`, `date`, `title`,
`author`, optional `acknowledged: <person> <date>`), then `## ` sections with fixed names in a
fixed order (SECTIONS). List sections hold `- ` bullets in column 0; a line starting with
whitespace continues the bullet above it (joined with one space); an empty list is `- none`.

parse() never raises: whatever does not follow the grammar is reported in Record.problems and
otherwise skipped, so one bad line never hides a record. Decisions are numbered by their bullet
position, including bullets that fail to parse, so a number always names the same line that
the edits below change.

The edits (acknowledge, decide, applied) change exactly one line and keep every other byte,
including the file's own newline style. Lines are split on "\\n" only (mdstore.split_lines).
"""
from __future__ import annotations

import datetime
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from ...address import parse_address
from ...errors import BadRequest, NotFound, check_utf8_encodable
from ...threads.mdstore import newline_of, split_lines

RECORD_ID_RE = re.compile(r"^\d{4}-\d{2}-\d{2}-[a-z]$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
PERSON = r"[A-Za-z][A-Za-z0-9_-]*"
PERSON_RE = re.compile(rf"^{PERSON}$")
SECTIONS = ("Summary", "Done", "Decisions", "Owes", "Touched", "Next", "Commits")
FRONT_KEYS = ("id", "date", "title", "author", "acknowledged")
STATES = ("proposed", "approved", "applied", "rejected")
SEP = " — "   # the separator before a reason or note: an em dash with a space on each side

FRONT_LINE_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_-]*):[ \t]*(.*?)[ \t]*$")
ACK_RE = re.compile(rf"^({PERSON}) (\d{{4}}-\d{{2}}-\d{{2}})$")
HEADING_RE = re.compile(r"^## (.*)$")
DECISION_RE = re.compile(r"^\[([^\]\n]*)\][ \t]+(\S.*)$")
MARKER_RE = re.compile(
    rf"^(?:(?P<proposed>proposed)"
    rf"|(?P<verdict>approved|rejected) (?P<by>{PERSON}) (?P<date>\d{{4}}-\d{{2}}-\d{{2}})"
    rf"(?:{SEP}(?P<reason>[^\]\n]*?))?"
    rf"(?:; applied (?P<applied_by>{PERSON}) (?P<applied_date>\d{{4}}-\d{{2}}-\d{{2}})"
    rf"(?:{SEP}(?P<note>[^\]\n]*))?)?)$")
OWES_RE = re.compile(rf"^({PERSON}):[ \t]+(\S.*)$")
COMMIT_RE = re.compile(r"^([A-Za-z0-9._-]+) ([0-9a-fA-F]{7,40}) (\S.*)$")
EVIDENCE_WORD = "Evidence:"
EVIDENCE_TAIL_RE = re.compile(r"^\s*`[^`\n]+`(?:\s*,\s*`[^`\n]+`)*\s*$")
REF_RE = re.compile(r"`([^`\n]+)`")
MARKER_START_RE = re.compile(r"^- \[([^\]\n]*)\]")


def today() -> str:
    """The one source of dates for records. Tests patch `records.today`."""
    return datetime.date.today().isoformat()


@dataclass
class Decision:
    n: int
    text: str
    state: str                        # one of STATES
    by: str | None = None
    date: str | None = None
    reason: str | None = None
    applied_by: str | None = None
    applied_date: str | None = None
    note: str | None = None

    def to_json(self) -> dict:
        return asdict(self)


@dataclass
class Record:
    id: str
    date: str
    title: str
    author: str
    acknowledged: dict | None = None                       # {"by", "date"}
    summary: str = ""
    done: list = field(default_factory=list)               # [{"text", "evidence": [ref]}]
    decisions: list = field(default_factory=list)          # [Decision]
    owes: list = field(default_factory=list)               # [{"who", "what"}]
    touched: list = field(default_factory=list)            # [address]
    next: list = field(default_factory=list)               # [str]
    commits: list = field(default_factory=list)            # [{"repo", "sha", "subject"}]
    history: bool = False
    source: Path | None = None
    sha: str = ""
    problems: list = field(default_factory=list)


def _content(line: str) -> str:
    if line.endswith("\r\n"):
        return line[:-2]
    if line.endswith("\n"):
        return line[:-1]
    return line


def _terminator(line: str) -> str:
    return line[len(_content(line)):]


@dataclass
class _Layout:
    lines: list                                      # split_lines(text)
    front: dict = field(default_factory=dict)        # key -> (line index, value)
    front_close: int | None = None                   # index of the closing '---'
    sections: dict = field(default_factory=dict)     # name -> [body line indexes]
    problems: list = field(default_factory=list)


def _scan(text: str) -> _Layout:
    lay = _Layout(split_lines(text))
    lines = lay.lines
    body_start = 0
    if lines and _content(lines[0]).lstrip("\ufeff") == "---":
        for j in range(1, len(lines)):
            c = _content(lines[j])
            if c == "---":
                lay.front_close = j
                break
            if not c.strip():
                continue
            m = FRONT_LINE_RE.match(c)
            if not m:
                lay.problems.append(f"line {j + 1}: not a 'key: value' front-matter line")
                continue
            key, value = m.group(1), m.group(2)
            if key not in FRONT_KEYS:
                lay.problems.append(f"front matter: unknown key {key!r} (ignored)")
            elif key in lay.front:
                lay.problems.append(f"front matter: duplicate key {key!r}")
            else:
                lay.front[key] = (j, value)
        if lay.front_close is None:
            lay.problems.append("front matter: no closing '---' line")
            return lay
        body_start = lay.front_close + 1
    else:
        lay.problems.append("no front matter: a record starts with a '---' line")
    current, last = None, -1
    for j in range(body_start, len(lines)):
        c = _content(lines[j])
        m = HEADING_RE.match(c)
        if m:
            name = m.group(1).strip()
            if name not in SECTIONS:
                lay.problems.append(f"line {j + 1}: unknown section {name!r} (ignored)")
                current = "-"
                continue
            if name in lay.sections:
                lay.problems.append(f"line {j + 1}: duplicate section {name!r} (ignored)")
                current = "-"
                continue
            if SECTIONS.index(name) < last:
                lay.problems.append(f"line {j + 1}: section {name!r} is out of order")
            last = max(last, SECTIONS.index(name))
            lay.sections[name] = []
            current = name
            continue
        if current is None:
            if c.strip():
                lay.problems.append(f"line {j + 1}: text before the first section")
            continue
        if current != "-":
            lay.sections[current].append(j)
    return lay


def _bullets(lay: _Layout, name: str, problems: list) -> list:
    """[(first line index, text)] for a list section; `- none` alone means an empty list."""
    items = []
    for j in lay.sections.get(name, []):
        raw = _content(lay.lines[j])
        if not raw.strip():
            continue
        if raw.startswith("- "):
            items.append([j, raw[2:].strip()])
        elif raw[0] in " \t" and items:
            items[-1][1] = (items[-1][1] + " " + raw.strip()).strip()
        else:
            problems.append(f"line {j + 1}: {name} holds '- ' list items only")
    if len(items) == 1 and items[0][1] == "none":
        return []
    return [(j, text) for j, text in items]


def _split_evidence(text: str) -> tuple:
    """(claim, refs): the last 'Evidence:' that is followed only by backticked refs."""
    starts = [m.start() for m in re.finditer(re.escape(EVIDENCE_WORD), text)]
    for pos in reversed(starts):
        tail = text[pos + len(EVIDENCE_WORD):]
        if EVIDENCE_TAIL_RE.match(tail):
            return text[:pos].rstrip(), [r.strip() for r in REF_RE.findall(tail)]
    return text, []


def _decision(n: int, text: str, problems: list):
    m = DECISION_RE.match(text)
    if not m:
        problems.append(f"decision {n}: expected '[marker] text'")
        return None
    mk = MARKER_RE.match(m.group(1))
    if not mk:
        problems.append(f"decision {n}: unknown marker [{m.group(1)}]")
        return None
    if mk.group("proposed"):
        return Decision(n, m.group(2).strip(), "proposed")
    verdict = mk.group("verdict")
    if mk.group("applied_by") and verdict != "approved":
        problems.append(f"decision {n}: only an approved decision can be applied")
        return None
    state = "applied" if mk.group("applied_by") else verdict
    return Decision(n, m.group(2).strip(), state, by=mk.group("by"), date=mk.group("date"),
                    reason=(mk.group("reason") or "").strip() or None,
                    applied_by=mk.group("applied_by"), applied_date=mk.group("applied_date"),
                    note=(mk.group("note") or "").strip() or None)


def parse(text: str, stem: str | None = None) -> Record:
    lay = _scan(text)
    problems = list(lay.problems)
    front = {key: value for key, (_j, value) in lay.front.items()}
    for key in ("id", "date", "title", "author"):
        if not front.get(key):
            problems.append(f"front matter: {key!r} is required")
    rec_id = front.get("id") or stem or ""
    if rec_id and not RECORD_ID_RE.match(rec_id):
        problems.append(f"front matter: id {rec_id!r} must look like YYYY-MM-DD-a")
    if stem is not None and rec_id != stem:
        problems.append(f"front matter: id {rec_id!r} does not match the file name {stem!r}")
    date = front.get("date") or rec_id[:10]
    if date and not DATE_RE.match(date):
        problems.append(f"front matter: date {date!r} must be YYYY-MM-DD")
    author = front.get("author", "")
    if author and not PERSON_RE.match(author):
        problems.append(f"front matter: author {author!r} is not a person key")
    acknowledged = None
    if "acknowledged" in front:
        m = ACK_RE.match(front["acknowledged"])
        if m:
            acknowledged = {"by": m.group(1), "date": m.group(2)}
        else:
            problems.append("front matter: acknowledged must read '<person> <YYYY-MM-DD>'")
    rec = Record(id=rec_id, date=date, title=front.get("title") or rec_id, author=author,
                 acknowledged=acknowledged)

    summary = [_content(lay.lines[j]).rstrip() for j in lay.sections.get("Summary", [])]
    while summary and not summary[0].strip():
        summary.pop(0)
    while summary and not summary[-1].strip():
        summary.pop()
    rec.summary = "\n".join(summary)

    for i, (_j, text_) in enumerate(_bullets(lay, "Done", problems), 1):
        claim, refs = _split_evidence(text_)
        if not refs:
            problems.append(f"Done item {i}: no evidence (end it with Evidence: `ref`, ...)")
        if not claim:
            problems.append(f"Done item {i}: no text before Evidence:")
        rec.done.append({"text": claim, "evidence": refs})
    for n, (_j, text_) in enumerate(_bullets(lay, "Decisions", problems), 1):
        d = _decision(n, text_, problems)
        if d is not None:
            rec.decisions.append(d)
    for i, (_j, text_) in enumerate(_bullets(lay, "Owes", problems), 1):
        m = OWES_RE.match(text_)
        if m:
            rec.owes.append({"who": m.group(1), "what": m.group(2).strip()})
        else:
            problems.append(f"Owes item {i}: expected '<person>: <text>'")
    for i, (_j, text_) in enumerate(_bullets(lay, "Touched", problems), 1):
        try:
            rec.touched.append(str(parse_address(text_)))
        except BadRequest:
            problems.append(f"Touched item {i}: {text_!r} is not an address (module/item)")
    rec.next = [text_ for _j, text_ in _bullets(lay, "Next", problems)]
    for i, (_j, text_) in enumerate(_bullets(lay, "Commits", problems), 1):
        m = COMMIT_RE.match(text_)
        if m:
            rec.commits.append({"repo": m.group(1), "sha": m.group(2),
                                "subject": m.group(3).strip()})
        else:
            problems.append(f"Commits item {i}: expected '<repo> <sha> <subject>' "
                            "(sha: 7-40 hex characters)")
    rec.problems = problems
    return rec


def marker(d: Decision) -> str:
    if d.state == "proposed":
        return "proposed"
    verdict = "rejected" if d.state == "rejected" else "approved"
    out = f"{verdict} {d.by} {d.date}" + (f"{SEP}{d.reason}" if d.reason else "")
    if d.state == "applied":
        out += f"; applied {d.applied_by} {d.applied_date}" + (f"{SEP}{d.note}" if d.note else "")
    return out


def serialize(rec: Record) -> str:
    out = ["---", f"id: {rec.id}", f"date: {rec.date}", f"title: {rec.title}",
           f"author: {rec.author}"]
    if rec.acknowledged:
        out.append(f"acknowledged: {rec.acknowledged['by']} {rec.acknowledged['date']}")
    out.append("---")

    def section(name: str, body: list, empty: list) -> None:
        out.extend(["", f"## {name}", ""])
        out.extend(body or empty)

    section("Summary", rec.summary.split("\n") if rec.summary else [], [])
    section("Done", [f"- {d['text']} {EVIDENCE_WORD} "
                     + ", ".join(f"`{ref}`" for ref in d["evidence"]) for d in rec.done],
            ["- none"])
    section("Decisions", [f"- [{marker(d)}] {d.text}" for d in rec.decisions], ["- none"])
    section("Owes", [f"- {o['who']}: {o['what']}" for o in rec.owes], ["- none"])
    section("Touched", [f"- {a}" for a in rec.touched], ["- none"])
    section("Next", [f"- {t}" for t in rec.next], ["- none"])
    section("Commits", [f"- {c['repo']} {c['sha']} {c['subject']}" for c in rec.commits],
            ["- none"])
    return "\n".join(out) + "\n"


def summary_paragraphs(summary: str) -> list:
    paragraphs, current = [], []
    for line in summary.split("\n"):
        if line.strip():
            current.append(line.strip())
        elif current:
            paragraphs.append(" ".join(current))
            current = []
    if current:
        paragraphs.append(" ".join(current))
    return paragraphs


def person_problems(rec: Record, people) -> list:
    named = [("author", rec.author)]
    if rec.acknowledged:
        named.append(("acknowledged", rec.acknowledged["by"]))
    for d in rec.decisions:
        if d.by:
            named.append((f"decision {d.n}", d.by))
        if d.applied_by:
            named.append((f"decision {d.n}", d.applied_by))
    named.extend(("Owes", o["who"]) for o in rec.owes)
    return [f"{where}: {who!r} is not in [people]" for where, who in named
            if who and who not in people]


def clean_note(value, field: str):
    """A decision's reason or an applied note: optional, one line, no ']'."""
    if value is None:
        return None
    if not isinstance(value, str):
        raise BadRequest(f"{field}: must be a string")
    check_utf8_encodable(value, field)
    value = value.strip()
    if "]" in value or "\n" in value or "\r" in value:
        raise BadRequest(f"{field}: may not contain ']' or a newline")
    return value or None


# --- targeted edits: one line changes, every other byte stays -----------------------------


def acknowledge(text: str, person: str, date: str) -> str:
    lay = _scan(text)
    if lay.front_close is None:
        raise BadRequest("the record has no front matter to acknowledge in")
    lines = list(lay.lines)
    line = f"acknowledged: {person} {date}"
    if "acknowledged" in lay.front:
        j = lay.front["acknowledged"][0]
        lines[j] = line + _terminator(lines[j])
    else:
        lines.insert(lay.front_close, line + newline_of(text))
    return "".join(lines)


def _decision_line(lay: _Layout, n: int) -> int:
    bullets = [j for j in lay.sections.get("Decisions", [])
               if _content(lay.lines[j]).startswith("- ")]
    if len(bullets) == 1 and _content(lay.lines[bullets[0]]).strip() == "- none":
        bullets = []
    if not isinstance(n, int) or isinstance(n, bool) or not 1 <= n <= len(bullets):
        raise NotFound(f"no decision {n} (this record has {len(bullets)})")
    return bullets[n - 1]


def _replace_line(lay: _Layout, j: int, content: str) -> str:
    lines = list(lay.lines)
    lines[j] = content + _terminator(lines[j])
    return "".join(lines)


def decide(text: str, n: int, verdict: str, person: str, date: str, reason=None) -> str:
    if verdict not in ("approved", "rejected"):
        raise BadRequest("verdict: must be 'approved' or 'rejected'")
    lay = _scan(text)
    j = _decision_line(lay, n)
    content = _content(lay.lines[j])
    head = "- [proposed]"
    if not content.startswith(head + " ") and not content.startswith(head + "\t"):
        raise BadRequest(f"decision {n} is not proposed")
    new_marker = f"{verdict} {person} {date}" + (f"{SEP}{reason}" if reason else "")
    return _replace_line(lay, j, f"- [{new_marker}]" + content[len(head):])


def applied(text: str, n: int, person: str, date: str, note=None) -> str:
    lay = _scan(text)
    j = _decision_line(lay, n)
    content = _content(lay.lines[j])
    m = MARKER_START_RE.match(content)
    mk = MARKER_RE.match(m.group(1)) if m else None
    if mk is None or mk.group("verdict") != "approved":
        raise BadRequest(f"decision {n} is not approved")
    if mk.group("applied_by"):
        raise BadRequest(f"decision {n} is already applied")
    new_marker = (m.group(1) + f"; applied {person} {date}" + (f"{SEP}{note}" if note else ""))
    return _replace_line(lay, j, f"- [{new_marker}]" + content[m.end():])
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `python -m pytest tests/test_checkpoint_records.py`
Expected: PASS (all tests).

- [ ] **Step 6: Run the whole suite**

Run: `python -m pytest`
Expected: PASS (no failures).

- [ ] **Step 7: Commit**

```bash
cd <lectern-repo>
git add src/lectern/modules/checkpoints tests/test_checkpoint_records.py
git commit -m "Checkpoints: the record grammar, canonical layout and targeted edits

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 2: The `markdown-checkpoints` reader and draft validation

The writable reader over a directory of record files: listing and reading records, validating
a draft (every problem collected before refusing), allocating the day's next free letter, and
the three sha-checked edits with the role rules. Evidence refs are classified here, because
classification needs the project (enabled modules, file roots).

**Files:**
- Create: `src/lectern/modules/checkpoints/reader.py`
- Modify: `src/lectern/plugins.py` (`_builtin_classes`)
- Test: `tests/test_checkpoint_reader.py`

**Interfaces:**
- Consumes: everything `records` produces (Task 1); `safewrite.read_file(path) -> (text, sha)`, `safewrite.update(path, expect_sha, transform) -> new sha`, `safewrite.StaleError`; `files.resolve_in_root(root, rel)`, `files.file_url(root_name, rel_posix)`, `files.relative_to_root(path, root)`; `plugins.reader`, `plugins.read_options`; `address.parse_address`; `ctx.people` (`{key: Person(key, name, role)}`), `ctx.roots` (`{name: Path}`, in declared order), `ctx.modules` (`{name: Module}` with `has_item(id)`), `ctx.root`.
- Produces (module `lectern.modules.checkpoints.reader`):
  - `classify_ref(ctx, ref: str) -> {"ref", "kind": "url" | "commit" | "address" | "path", "href": str | None}` — tried in that order; `address` needs an enabled module and an existing item (`href` `"#/module/item"`); `path` gets `href` `/files/<root>/<rel>` for a file inside the first configured root containing it, else `None`.
  - `ref_problem(ctx, ref) -> str | None` (why a ref cannot be cited right now; path refs must exist inside a configured root).
  - `address_exists(ctx, text) -> bool`; `DRAFT_KEYS = ("title", "summary", "done", "decisions", "owes", "touched", "next", "commits")`.
  - `validate_draft(ctx, draft, author) -> Record` (id `""`, dates from `records.today()`), or `BadRequest` whose message is `the draft has N problem(s):` followed by one `- <field>: <problem>` line per problem.
  - `@reader("markdown-checkpoints", shape="checkpoint") class MarkdownCheckpoints` with `writable = True`, option `dir` (default `"checkpoints"`), attributes `dir: Path`, `dir_rel: str`, and methods `entries() -> list[Record]`, `get(item_id) -> Record` (`NotFound`), `check() -> list[str]`, `create(draft, author) -> Record`, `acknowledge(item_id, person, sha) -> str`, `decide(item_id, n, verdict, person, reason, sha) -> str`, `applied(item_id, n, person, note, sha) -> str` (each edit returns the new sha).
  - Role rules: acknowledge and decide need role `reviewer`, applied needs role `agent`, create needs anyone in `[people]`; otherwise `BadRequest` naming `author`.

- [ ] **Step 1: Write the failing tests**

<!-- apply: write tests/test_checkpoint_reader.py -->
`tests/test_checkpoint_reader.py`:

```python
import pytest

from lectern import safewrite
from lectern.context import load_context
from lectern.errors import BadRequest, ConfigError, Conflict, NotFound
from lectern.modules.checkpoints import records
from lectern.modules.checkpoints.reader import (MarkdownCheckpoints, classify_ref,
                                                validate_draft)

DRAFT = {
    "title": "Onset series extended",
    "summary": "Extended the series.\nTwo choices need a decision.",
    "done": [{"text": "Extended the onset series.",
              "evidence": ["docs/03-results.md", "analysis@3f2a9c1"]},
             {"text": "Rewrote the trend paragraph.",
              "evidence": ["reviewer/03", "https://example.org/lake-ice"]}],
    "decisions": [{"text": "Use the 1991–2020 mean as the reference period."},
                  {"text": "Show the trend line.", "state": "approved", "by": "AB"}],
    "owes": [{"who": "AB", "what": "send the station list to the co-author."}],
    "touched": ["reviewer/03"],
    "next": ["Draft the discussion section."],
    "commits": [{"repo": "analysis", "sha": "3f2a9c1", "subject": "Extend onset series"}],
}


@pytest.fixture(autouse=True)
def fixed_day(monkeypatch):
    monkeypatch.setattr(records, "today", lambda: "2026-01-12")


@pytest.fixture
def ctx(example_project):
    return load_context(example_project)


@pytest.fixture
def log(ctx):
    return MarkdownCheckpoints(ctx, {"dir": "log"}, "modules.checkpoints")


def test_the_reader_is_a_registered_builtin(ctx):
    assert ctx.registry.reader("markdown-checkpoints", "checkpoint") is MarkdownCheckpoints


def test_create_writes_the_canonical_record(log, example_project):
    rec = log.create(DRAFT, "AI")
    assert rec.id == "2026-01-12-a" and rec.problems == []
    path = example_project / "log" / "2026-01-12-a.md"
    data = path.read_bytes()
    assert b"\r\n" not in data
    assert data.decode("utf-8") == records.serialize(rec)
    assert rec.author == "AI" and rec.date == "2026-01-12"
    assert rec.summary == "Extended the series.\nTwo choices need a decision."
    assert [(d.state, d.by, d.date) for d in rec.decisions] == \
        [("proposed", None, None), ("approved", "AB", "2026-01-12")]
    assert rec.sha == safewrite.read_file(path)[1]
    assert [r.id for r in log.entries()] == ["2026-01-12-a"]
    assert log.get("2026-01-12-a").title == "Onset series extended"
    assert log.check() == []


def test_letter_allocation_skips_existing_files(log, example_project):
    (example_project / "log").mkdir()
    (example_project / "log" / "2026-01-12-a.md").write_text("hand-made\n", encoding="utf-8")
    assert log.create(DRAFT, "AI").id == "2026-01-12-b"
    assert log.create(DRAFT, "AB").id == "2026-01-12-c"
    assert (example_project / "log" / "2026-01-12-a.md").read_text(encoding="utf-8") == \
        "hand-made\n"


def test_letter_allocation_survives_a_race(log, example_project, monkeypatch):
    """The file appears after `new` chose its id but before it writes: it must take the next
    letter and leave the other writer's file alone."""
    real_update = safewrite.update
    raced = []

    def racing_update(path, expect_sha, transform):
        if not raced:
            raced.append(path.name)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("the other writer\n", encoding="utf-8")
        return real_update(path, expect_sha, transform)

    monkeypatch.setattr(safewrite, "update", racing_update)
    rec = log.create(DRAFT, "AI")
    assert raced == ["2026-01-12-a.md"] and rec.id == "2026-01-12-b"
    assert (example_project / "log" / "2026-01-12-a.md").read_text(encoding="utf-8") == \
        "the other writer\n"


def test_no_free_letter_is_a_400(log, example_project):
    (example_project / "log").mkdir()
    for letter in "abcdefghijklmnopqrstuvwxyz":
        (example_project / "log" / f"2026-01-12-{letter}.md").write_text("x\n", encoding="utf-8")
    with pytest.raises(BadRequest, match="no free checkpoint id"):
        log.create(DRAFT, "AI")


def test_validation_collects_every_problem(ctx):
    bad = {
        "title": "x" * 121,
        "summary": "one\ntwo\nthree\nfour",
        "done": [{"text": "No refs.", "evidence": []},
                 {"text": "Bad refs.", "evidence": ["missing.txt", "../outside.txt",
                                                    "reviewer/99", "has`tick"]},
                 "not an object"],
        "decisions": [{"text": "Self-approved.", "state": "approved", "by": "AI"},
                      {"text": "Odd state.", "state": "applied"},
                      {"text": "Proposed with a reason.", "reason": "why"},
                      {"text": "Bad reason.", "state": "rejected", "by": "AB",
                       "reason": "has ] bracket"}],
        "owes": [{"who": "ZZ", "what": "nothing"}],
        "touched": ["reviewer/99", "not-an-address"],
        "next": ["two\nlines"],
        "commits": [{"repo": "bad repo", "sha": "xyz", "subject": "s"}],
        "colour": "blue",
    }
    with pytest.raises(BadRequest) as exc:
        validate_draft(ctx, bad, "AI")
    message = str(exc.value)
    expected = ["title: at most 120", "summary: at most 3", "done[0].evidence: required",
                "done[1].evidence[0]", "done[1].evidence[1]",
                "done[1].evidence[2]: no item 'reviewer/99'", "done[1].evidence[3]: may not",
                "done[2]: must be an object", "decisions[0].by", "decisions[1].state",
                "decisions[2]: a proposed decision takes no", "decisions[3].reason",
                "owes[0].who", "touched[0]: no item", "touched[1]: no item",
                "next[0]: must be one line", "commits[0].repo", "commits[0].sha",
                "colour: unknown key"]
    for needle in expected:
        assert needle in message, needle
    assert message.startswith(f"the draft has {len(expected)} problem(s):")


def test_summary_rules(ctx):
    for summary, needle in ((None, "summary: required"), ("   ", "summary: required"),
                            ("fine\n## Heading", "section heading"),
                            ("fine\n---", "front-matter fence")):
        with pytest.raises(BadRequest, match=needle):
            validate_draft(ctx, dict(DRAFT, summary=summary), "AI")
    rec = validate_draft(ctx, dict(DRAFT, summary="\n  one  \n\ntwo\n\n"), "AI")
    assert rec.summary == "  one\n\ntwo"


def test_draft_shape_errors(ctx):
    with pytest.raises(BadRequest, match="draft: must be a JSON object"):
        validate_draft(ctx, ["not", "a", "dict"], "AI")
    with pytest.raises(BadRequest, match="author"):
        validate_draft(ctx, DRAFT, "ZZ")
    with pytest.raises(BadRequest, match="how an empty list is written"):
        validate_draft(ctx, dict(DRAFT, next=["none"]), "AI")


def test_evidence_kinds(ctx):
    assert classify_ref(ctx, "https://example.org/x") == \
        {"ref": "https://example.org/x", "kind": "url", "href": "https://example.org/x"}
    assert classify_ref(ctx, "analysis@3f2a9c1") == \
        {"ref": "analysis@3f2a9c1", "kind": "commit", "href": None}
    assert classify_ref(ctx, "reviewer/02") == \
        {"ref": "reviewer/02", "kind": "address", "href": "#/reviewer/02"}
    assert classify_ref(ctx, "docs/02-methods.md")["href"] == \
        "/files/project/docs/02-methods.md"
    assert classify_ref(ctx, "figures/maps/sites.png")["href"] == \
        "/files/project/figures/maps/sites.png"
    assert classify_ref(ctx, "reviewer/99") == \
        {"ref": "reviewer/99", "kind": "path", "href": None}
    assert classify_ref(ctx, "docs") == {"ref": "docs", "kind": "path", "href": None}
    assert classify_ref(ctx, "../outside.txt")["href"] is None


def test_a_path_under_a_second_root_links_through_the_first_root_containing_it(tmp_path):
    project = tmp_path / "p"
    (project / "data").mkdir(parents=True)
    (project / "data" / "t.csv").write_text("a\n", encoding="utf-8")
    (project / "lectern.toml").write_text(
        '[people.AB]\nname = "A"\nrole = "reviewer"\n\n'
        '[roots]\ndata = "data"\nproject = "."\n', encoding="utf-8")
    ctx = load_context(project)
    assert classify_ref(ctx, "data/t.csv")["href"] == "/files/data/t.csv"


def test_role_rules(log):
    rec = log.create(DRAFT, "AI")
    with pytest.raises(BadRequest, match="role reviewer"):
        log.acknowledge(rec.id, "AI", rec.sha)
    with pytest.raises(BadRequest, match="role reviewer"):
        log.decide(rec.id, 1, "approved", "AI", None, rec.sha)
    with pytest.raises(BadRequest, match="role agent"):
        log.applied(rec.id, 2, "AB", None, rec.sha)
    with pytest.raises(BadRequest, match="not in"):
        log.acknowledge(rec.id, "ZZ", rec.sha)


def test_acknowledge_and_its_no_op(log, example_project):
    rec = log.create(DRAFT, "AI")
    sha = log.acknowledge(rec.id, "AB", rec.sha)
    assert log.get(rec.id).acknowledged == {"by": "AB", "date": "2026-01-12"}
    before = (example_project / "log" / f"{rec.id}.md").read_bytes()
    assert log.acknowledge(rec.id, "AB", "stale") == sha
    assert (example_project / "log" / f"{rec.id}.md").read_bytes() == before


def test_decide_applied_and_the_state_machine(log):
    rec = log.create(DRAFT, "AI")
    with pytest.raises(Conflict):
        log.decide(rec.id, 1, "approved", "AB", None, "stale")
    with pytest.raises(BadRequest, match="sha"):
        log.decide(rec.id, 1, "approved", "AB", None, None)
    sha = log.decide(rec.id, 1, "rejected", "AB", "keep the old period", rec.sha)
    got = log.get(rec.id)
    assert got.decisions[0].state == "rejected" and got.decisions[0].reason == \
        "keep the old period"
    with pytest.raises(BadRequest, match="not proposed"):
        log.decide(rec.id, 1, "approved", "AB", None, sha)
    with pytest.raises(BadRequest, match="not approved"):
        log.applied(rec.id, 1, "AI", None, sha)
    with pytest.raises(BadRequest, match="verdict"):
        log.decide(rec.id, 1, "maybe", "AB", None, sha)
    with pytest.raises(BadRequest, match="reason"):
        log.decide(rec.id, 1, "rejected", "AB", "a ] b", sha)
    with pytest.raises(NotFound):
        log.decide(rec.id, 9, "approved", "AB", None, sha)
    sha = log.applied(rec.id, 2, "AI", "added to the results figure", sha)
    got = log.get(rec.id)
    assert got.decisions[1].state == "applied" and got.decisions[1].note == \
        "added to the results figure"
    assert got.sha == sha
    with pytest.raises(BadRequest, match="already applied"):
        log.applied(rec.id, 2, "AI", None, sha)


def test_get_and_entries(log, example_project):
    with pytest.raises(NotFound):
        log.get("2026-01-12-a")
    for bad in ("latest", "../lectern", "2026-01-12-a-review", None):
        with pytest.raises(NotFound):
            log.get(bad)
    assert log.entries() == [] and log.check() == []
    log.create(DRAFT, "AI")
    (example_project / "log" / "2026-01-12-a-review.md").write_text("## t\n\n**AB:** q\n",
                                                                    encoding="utf-8")
    (example_project / "log" / "notes.md").write_text("# notes\n", encoding="utf-8")
    assert [r.id for r in log.entries()] == ["2026-01-12-a"]


def test_check_reports_grammar_people_and_encoding(log, example_project):
    folder = example_project / "log"
    folder.mkdir()
    (folder / "2026-01-01-a.md").write_text(
        "---\nid: 2026-01-01-a\ndate: 2026-01-01\ntitle: T\nauthor: ZZ\n---\n\n"
        "## Owes\n\n- QQ: something\n", encoding="utf-8")
    (folder / "2026-01-02-a.md").write_bytes(b"---\nid: bad \xff byte\n")
    problems = log.check()
    assert any(p.startswith("log/2026-01-01-a.md: author: 'ZZ'") for p in problems)
    assert any(p.startswith("log/2026-01-01-a.md: Owes: 'QQ'") for p in problems)
    assert any(p.startswith("log/2026-01-02-a.md:") and "UTF-8" in p for p in problems)
    assert [r.id for r in log.entries()] == ["2026-01-01-a"]


def test_dir_option_validation(ctx):
    for options, needle in (({"dir": "/abs"}, "relative"), ({"dir": "../up"}, "relative"),
                            ({"dir": "C:/x"}, "relative"), ({"dir": 3}, "must be str"),
                            ({"colour": 1}, "unknown option")):
        with pytest.raises(ConfigError, match=needle):
            MarkdownCheckpoints(ctx, options, "modules.checkpoints")
    default = MarkdownCheckpoints(ctx, {}, "modules.checkpoints")
    assert default.dir_rel == "checkpoints" and default.writable is True
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_checkpoint_reader.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'lectern.modules.checkpoints.reader'`.

- [ ] **Step 3: Implement the reader**

<!-- apply: write src/lectern/modules/checkpoints/reader.py -->
`src/lectern/modules/checkpoints/reader.py`:

```python
"""The built-in `markdown-checkpoints` reader: one record file per checkpoint, in one directory.

Only files whose stem matches RECORD_ID_RE are records, so thread files may share the
directory. It is the only writable checkpoint reader: `create` writes a new record in the
canonical layout, and acknowledge/decide/applied are targeted one-line edits. Every write goes
through safewrite.update, so a stale sha is a 409 and nothing is written.

`create` validates the whole draft first and refuses with every problem at once, so an agent
can fix them all in one pass. Evidence paths must exist when a record is written (a claim cites
a file that exists); `check` validates only the grammar, because a file an old record cites may
legitimately move later.
"""
from __future__ import annotations

import re
from pathlib import Path, PureWindowsPath

from ... import safewrite
from ...address import parse_address
from ...errors import BadRequest, ConfigError, LecternError, NotFound, check_utf8_encodable
from ...files import file_url, relative_to_root, resolve_in_root
from ...plugins import read_options, reader
from . import records
from .records import Decision, Record

LETTERS = "abcdefghijklmnopqrstuvwxyz"
URL_RE = re.compile(r"^https?://\S+$", re.IGNORECASE)
COMMIT_REF_RE = re.compile(r"^[A-Za-z0-9._-]+@[0-9a-fA-F]{7,40}$")
REPO_RE = re.compile(r"^[A-Za-z0-9._-]+$")
SHA_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")
DRAFT_KEYS = ("title", "summary", "done", "decisions", "owes", "touched", "next", "commits")
TITLE_MAX = 120


def _module_item(ctx, text):
    try:
        addr = parse_address(text)
    except BadRequest:
        return None
    module = ctx.modules.get(addr.module)
    return (module, addr.item) if module is not None else None


def address_exists(ctx, text) -> bool:
    found = _module_item(ctx, text)
    return found is not None and found[0].has_item(found[1])


def path_in_root(ctx, ref: str):
    """(root name, path relative to that root, resolved Path) for the first configured root
    that contains `ref` (relative to the project root) and where it exists; else None."""
    pure = PureWindowsPath(ref)
    if not ref or "\x00" in ref or pure.drive or pure.root or ref.startswith(("/", "\\")):
        return None
    try:
        target = (Path(ctx.root) / ref).resolve()
    except (OSError, RuntimeError, ValueError):
        return None
    for name, root in ctx.roots.items():
        try:
            rel = target.relative_to(Path(root).resolve()).as_posix()
        except (OSError, RuntimeError, ValueError):
            continue
        found = resolve_in_root(root, rel)
        if found is not None:
            return name, rel, found
    return None


def classify_ref(ctx, ref: str) -> dict:
    if URL_RE.match(ref):
        return {"ref": ref, "kind": "url", "href": ref}
    if COMMIT_REF_RE.match(ref):
        return {"ref": ref, "kind": "commit", "href": None}
    if address_exists(ctx, ref):
        return {"ref": ref, "kind": "address", "href": "#/" + ref}
    found = path_in_root(ctx, ref)
    href = file_url(found[0], found[1]) if found is not None and found[2].is_file() else None
    return {"ref": ref, "kind": "path", "href": href}


def ref_problem(ctx, ref: str):
    if URL_RE.match(ref) or COMMIT_REF_RE.match(ref) or address_exists(ctx, ref):
        return None
    if path_in_root(ctx, ref) is not None:
        return None
    if _module_item(ctx, ref) is not None:
        return f"no item {ref!r} (and no file of that name)"
    return (f"{ref!r} is not a URL, a commit (repo@sha), an address (module/item) or a file "
            "that exists inside a configured root")


def _summary(value, problems: list) -> str:
    if not isinstance(value, str) or not value.strip():
        problems.append("summary: required, a string of 1-3 lines")
        return ""
    try:
        check_utf8_encodable(value, "summary")
    except BadRequest as exc:
        problems.append(str(exc))
        return ""
    lines = [line.rstrip() for line in
             value.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    count = sum(1 for line in lines if line.strip())
    if count > 3:
        problems.append(f"summary: at most 3 non-empty lines (found {count})")
    for line in lines:
        if line.startswith("## ") or line.strip() == "---":
            problems.append(f"summary: the line {line!r} would read as a section heading or "
                            "a front-matter fence")
    return "\n".join(lines)


def validate_draft(ctx, draft, author) -> Record:
    """The record a draft describes (its id still empty), or BadRequest listing every problem."""
    if not isinstance(draft, dict):
        raise BadRequest("draft: must be a JSON object")
    problems = []
    for key in draft:
        if key not in DRAFT_KEYS:
            problems.append(f"{key}: unknown key; allowed: {', '.join(DRAFT_KEYS)}")
    if not isinstance(author, str) or author not in ctx.people:
        problems.append(f"author: {author!r} is not in [people]")

    def line(value, where):
        if value is None or (isinstance(value, str) and not value.strip()):
            problems.append(f"{where}: required")
            return None
        if not isinstance(value, str):
            problems.append(f"{where}: must be a string")
            return None
        try:
            check_utf8_encodable(value, where)
        except BadRequest as exc:
            problems.append(str(exc))
            return None
        if "\n" in value or "\r" in value:
            problems.append(f"{where}: must be one line (no newline)")
            return None
        return value.strip()

    def entries(key):
        value = draft.get(key, [])
        if not isinstance(value, list):
            problems.append(f"{key}: must be a list")
            return []
        return list(enumerate(value))

    def obj(value, where, fields):
        if not isinstance(value, dict):
            problems.append(f"{where}: must be an object with {', '.join(fields)}")
            return None
        for key in value:
            if key not in fields:
                problems.append(f"{where}.{key}: unknown key; allowed: {', '.join(fields)}")
        return value

    date = records.today()
    title = line(draft.get("title"), "title")
    if title is not None and len(title) > TITLE_MAX:
        problems.append(f"title: at most {TITLE_MAX} characters (found {len(title)})")
    summary = _summary(draft.get("summary"), problems)

    done = []
    for i, entry in entries("done"):
        where = f"done[{i}]"
        entry = obj(entry, where, ("text", "evidence"))
        if entry is None:
            continue
        text = line(entry.get("text"), f"{where}.text")
        refs = entry.get("evidence")
        if not isinstance(refs, list) or not refs:
            problems.append(f"{where}.evidence: required, a list of at least one ref")
            refs = []
        good = []
        for k, value in enumerate(refs):
            ref = line(value, f"{where}.evidence[{k}]")
            if ref is None:
                continue
            if "`" in ref:
                problems.append(f"{where}.evidence[{k}]: may not contain a backtick")
                continue
            why = ref_problem(ctx, ref)
            if why:
                problems.append(f"{where}.evidence[{k}]: {why}")
                continue
            good.append(ref)
        if text is not None:
            done.append({"text": text, "evidence": good})

    decisions = []
    for i, entry in entries("decisions"):
        where = f"decisions[{i}]"
        entry = obj(entry, where, ("text", "state", "by", "reason"))
        if entry is None:
            continue
        text = line(entry.get("text"), f"{where}.text")
        state = entry.get("state", "proposed")
        if state not in ("proposed", "approved", "rejected"):
            problems.append(f"{where}.state: must be proposed, approved or rejected")
            continue
        n = len(decisions) + 1
        if state == "proposed":
            if entry.get("by") is not None or entry.get("reason") is not None:
                problems.append(f"{where}: a proposed decision takes no 'by' or 'reason'")
            if text is not None:
                decisions.append(Decision(n, text, "proposed"))
            continue
        by = entry.get("by")
        person = ctx.people.get(by) if isinstance(by, str) else None
        if person is None or person.role != "reviewer":
            problems.append(f"{where}.by: a decision given as {state} must name the reviewer "
                            f"who {state} it in this session")
        try:
            reason = records.clean_note(entry.get("reason"), f"{where}.reason")
        except BadRequest as exc:
            problems.append(str(exc))
            reason = None
        if text is not None:
            decisions.append(Decision(n, text, state, by=by, date=date, reason=reason))

    owes = []
    for i, entry in entries("owes"):
        where = f"owes[{i}]"
        entry = obj(entry, where, ("who", "what"))
        if entry is None:
            continue
        who = entry.get("who")
        if not isinstance(who, str) or who not in ctx.people:
            problems.append(f"{where}.who: {who!r} is not in [people]")
            who = None
        what = line(entry.get("what"), f"{where}.what")
        if who and what:
            owes.append({"who": who, "what": what})

    touched = []
    for i, value in entries("touched"):
        address = line(value, f"touched[{i}]")
        if address is None:
            continue
        if not address_exists(ctx, address):
            problems.append(f"touched[{i}]: no item {address!r}")
            continue
        touched.append(address)

    next_items = []
    for i, value in entries("next"):
        text = line(value, f"next[{i}]")
        if text is not None:
            next_items.append(text)
    if next_items == ["none"]:
        problems.append("next[0]: a lone 'none' is how an empty list is written; leave the "
                        "list empty instead")

    commits = []
    for i, entry in entries("commits"):
        where = f"commits[{i}]"
        entry = obj(entry, where, ("repo", "sha", "subject"))
        if entry is None:
            continue
        repo = line(entry.get("repo"), f"{where}.repo")
        sha = line(entry.get("sha"), f"{where}.sha")
        subject = line(entry.get("subject"), f"{where}.subject")
        if repo is not None and not REPO_RE.match(repo):
            problems.append(f"{where}.repo: must match [A-Za-z0-9._-]+")
            repo = None
        if sha is not None and not SHA_RE.match(sha):
            problems.append(f"{where}.sha: must be 7-40 hex characters")
            sha = None
        if repo and sha and subject:
            commits.append({"repo": repo, "sha": sha, "subject": subject})

    if problems:
        raise BadRequest(f"the draft has {len(problems)} problem(s):\n"
                         + "\n".join(f"- {p}" for p in problems))
    return Record(id="", date=date, title=title, author=author, summary=summary, done=done,
                  decisions=decisions, owes=owes, touched=touched, next=next_items,
                  commits=commits)


@reader("markdown-checkpoints", shape="checkpoint")
class MarkdownCheckpoints:
    writable = True
    OPTIONS = {"dir": (str, "checkpoints")}

    def __init__(self, ctx, options: dict, where: str):
        opts = read_options(options, self.OPTIONS, where)
        rel = opts["dir"].strip()
        if (not rel or Path(rel).is_absolute() or rel.startswith(("/", "\\"))
                or PureWindowsPath(rel).drive or ".." in Path(rel).parts):
            raise ConfigError(f"{where}.dir: must be a relative path inside the project")
        self.ctx = ctx
        self.where = where
        self.dir_rel = Path(rel).as_posix()
        self.dir = Path(ctx.root) / rel

    # -- reading ---------------------------------------------------------------------------
    def _files(self) -> list:
        if not self.dir.is_dir():
            return []
        return [p for p in sorted(self.dir.glob("*.md"))
                if p.is_file() and records.RECORD_ID_RE.match(p.stem)]

    def _load(self, path: Path) -> Record:
        text, sha = safewrite.read_file(path)
        rec = records.parse(text, stem=path.stem)
        rec.source, rec.sha = path, sha
        return rec

    def entries(self) -> list:
        out = []
        for path in self._files():
            try:
                out.append(self._load(path))
            except LecternError:
                continue  # an unreadable file is reported by check()
        return out

    def _path(self, item_id) -> Path:
        if not isinstance(item_id, str) or not records.RECORD_ID_RE.match(item_id):
            raise NotFound(f"no checkpoint {item_id!r}")
        path = self.dir / f"{item_id}.md"
        if not path.is_file():
            raise NotFound(f"no checkpoint {item_id!r}")
        return path

    def get(self, item_id) -> Record:
        return self._load(self._path(item_id))

    def check(self) -> list:
        problems = []
        for path in self._files():
            label = relative_to_root(path, self.ctx.root)
            try:
                rec = self._load(path)
            except LecternError as exc:
                problems.append(f"{label}: {exc}")
                continue
            problems.extend(f"{label}: {p}" for p in
                            rec.problems + records.person_problems(rec, self.ctx.people))
        return problems

    # -- writing ---------------------------------------------------------------------------
    def create(self, draft, author) -> Record:
        rec = validate_draft(self.ctx, draft, author)
        for letter in LETTERS:
            rec.id = f"{rec.date}-{letter}"
            path = self.dir / f"{rec.id}.md"
            if path.exists():
                continue
            text = records.serialize(rec)
            try:
                safewrite.update(path, "", lambda _current, text=text: text)
            except safewrite.StaleError:
                continue  # the file appeared after the check above: take the next letter
            return self.get(rec.id)
        raise BadRequest(f"no free checkpoint id on {rec.date}: {rec.date}-a to "
                         f"{rec.date}-z all exist")

    def _role(self, person, role: str, action: str) -> None:
        found = self.ctx.people.get(person) if isinstance(person, str) else None
        if found is None:
            raise BadRequest(f"author: {person!r} is not in [people]")
        if found.role != role:
            raise BadRequest(f"author: only a person with role {role} may {action}; "
                             f"{person} has role {found.role}")

    @staticmethod
    def _sha(sha) -> str:
        if not isinstance(sha, str):
            raise BadRequest("sha: required (the record's sha as you last read it)")
        return sha

    def acknowledge(self, item_id, person, sha) -> str:
        self._role(person, "reviewer", "acknowledge a checkpoint")
        rec = self.get(item_id)
        if rec.acknowledged:
            return rec.sha  # acknowledging again is a no-op
        return safewrite.update(
            rec.source, self._sha(sha),
            lambda current: records.acknowledge(current, person, records.today()))

    def decide(self, item_id, n, verdict, person, reason, sha) -> str:
        self._role(person, "reviewer", "decide")
        if verdict not in ("approved", "rejected"):
            raise BadRequest("verdict: must be 'approved' or 'rejected'")
        reason = records.clean_note(reason, "reason")
        path = self._path(item_id)
        return safewrite.update(
            path, self._sha(sha),
            lambda current: records.decide(current, n, verdict, person, records.today(),
                                           reason))

    def applied(self, item_id, n, person, note, sha) -> str:
        self._role(person, "agent", "mark a decision applied")
        note = records.clean_note(note, "note")
        path = self._path(item_id)
        return safewrite.update(
            path, self._sha(sha),
            lambda current: records.applied(current, n, person, records.today(), note))
```

- [ ] **Step 4: Register the reader as a built-in**

<!-- apply: edit src/lectern/plugins.py -->
In `src/lectern/plugins.py`, replace the body of `_builtin_classes`:

```python
    from .modules.reviewer.documents import MarkdownDocuments
    from .modules.reviewer.module import ReviewerModule
    return [MarkdownDocuments, ReviewerModule]
```

with:

```python
    from .modules.checkpoints.reader import MarkdownCheckpoints
    from .modules.reviewer.documents import MarkdownDocuments
    from .modules.reviewer.module import ReviewerModule
    return [MarkdownCheckpoints, MarkdownDocuments, ReviewerModule]
```

- [ ] **Step 5: Run the tests to verify they pass**

Run: `python -m pytest tests/test_checkpoint_reader.py`
Expected: PASS (all tests).

- [ ] **Step 6: Run the whole suite**

Run: `python -m pytest`
Expected: PASS (no failures).

- [ ] **Step 7: Commit**

```bash
cd <lectern-repo>
git add src/lectern/modules/checkpoints/reader.py src/lectern/plugins.py tests/test_checkpoint_reader.py
git commit -m "Checkpoints: the markdown-checkpoints reader, draft validation and role rules

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 3: The `checkpoints` module and the example-project fixture

The module turns records (and history entries) into items: summary and full item shapes, the
`latest` alias, the text blocks that anchored comments attach to, `owes()`, `home_card()` and
`check()`. The example project gains two records, a journal read by a fixture history plugin,
and one checkpoint thread file. The module is listed **first** in the fixture config, so it is
first in the navigation and its card is the home page's main card (Task 4 serves cards in nav
order).

Until Task 9 ships `static/view.js`, the nav link to the Checkpoints page has no view to load;
nothing in the suite or the browser check follows it before then.

**Files:**
- Create: `src/lectern/modules/checkpoints/module.py`
- Modify: `src/lectern/modules/base.py` (`owes()` default), `src/lectern/modules/reviewer/documents.py` (`html_text`), `src/lectern/plugins.py` (`_builtin_classes`)
- Create in `tests/fixtures/example-project/`: `checkpoints/2026-01-10-a.md`, `checkpoints/2026-01-12-a.md`, `checkpoints/2026-01-12-a-review.md`, `journal.md`, `.lectern/plugins/journal.py`
- Modify: `tests/fixtures/example-project/lectern.toml`
- Test: `tests/test_checkpoints_module.py`

**Interfaces:**
- Consumes: `records` (Task 1); `reader.classify_ref`, `MarkdownCheckpoints` (Task 2); `reviewer.figures.caption_html(text) -> str` (the reviewer's escaping inline renderer: HTML-escaped text, `$…$` math and `\cite{}` protected into spans); `reviewer.documents._Tagger`; `Module`, `plugins.module`; `ThreadService.open_count(module, item_id)`; `address.parse_address`, `address.valid_item_id`.
- Produces:
  - `reviewer.documents.html_text(fragment: str) -> str` — the text the browser's `blockText()` reads from an inline HTML fragment (entities decoded, `span.math` excluded).
  - `Module.owes(self) -> list` (default `[]`): entries `{"who", "what", "address", "kind"}` plus `"n"` for kinds `decide` and `apply`.
  - `module.build_blocks(record) -> [{"pid", "tag", "html", "text", "section", "index"}]` — pids `<id>-p1…` in section order (summary paragraphs, done, decisions, owes, touched, next, commits); `tag` `"p"` for summary paragraphs, `"span"` otherwise; `html = caption_html(text)`; `section` is one of `summary|done|decisions|owes|touched|next|commits`; `index` is the 0-based position within its section's list.
  - `module.CheckpointsModule` (built-in module `checkpoints`, title `Checkpoints`, `static_dir = <package>/modules/checkpoints/static`), with `reader` (the main reader), `history` (list of readers), `records_dir` (the main reader's `dir_rel`, or `None`), and:
    - `items() -> [{"address", "module", "id", "title", "date", "status": "new"|"acknowledged"|"history", "history": bool, "badges": [...]}]` newest first by `(date, id)`; badges `{"kind": "open-threads"|"pending-decisions", "count"}` only when the count is non-zero.
    - `item(item_id) -> dict` (full item, spec §4.2 keys: `address, module, id, title, date, author, history, source, sha, writable, acknowledged, summary, done, decisions, owes, touched, next, commits, blocks`); `item("latest")` resolves the alias; `NotFound` otherwise.
    - `item_ids()`, `resolve(item_id) -> (Record, reader)`, `owes()`, `home_card() -> {"module": "checkpoints", "title": "Latest checkpoint", "checkpoint": full item | None, "recent": [≤5 summary items, the latest excluded]}`, `check() -> list[str]`.
  - Example project facts: items in order `2026-01-12-a` (latest; unacknowledged; decisions 1 and 2 proposed, 3 approved; one open anchored thread on `2026-01-12-a-p4`, waiting on `AI`), `2026-01-10-a` (acknowledged by `AB`; decision 1 applied, 2 rejected), `journal-2026-01-05`, `journal-2025-12-20`, `journal-2025-12-15` (history). Checkpoint threads live at `checkpoints/{item}-review.md`.

- [ ] **Step 1: Add the example-project fixture**

<!-- apply: write tests/fixtures/example-project/checkpoints/2026-01-10-a.md -->
`tests/fixtures/example-project/checkpoints/2026-01-10-a.md`:

```markdown
---
id: 2026-01-10-a
date: 2026-01-10
title: Camera sites mapped
author: AI
acknowledged: AB 2026-01-11
---

## Summary

Mapped the three camera sites and wrote the methods paragraph about them.

## Done

- Drew the camera-site map. Evidence: `figures/maps/sites.png`, `https://example.org/camera-sites`
- Wrote the camera-site paragraph of the methods. Evidence: `reviewer/02`, `docs/02-methods.md`

## Decisions

- [approved AB 2026-01-11; applied AI 2026-01-12 — noted in the methods] Report onset dates as day-of-year.
- [rejected AB 2026-01-11 — keep both panels] Merge the two cover figures.

## Owes

- none

## Touched

- reviewer/02

## Next

- Extend the onset series.

## Commits

- analysis 1a2b3c4 Draw the camera-site map
- project 5d6e7f8 Methods: camera sites
```

<!-- apply: write tests/fixtures/example-project/checkpoints/2026-01-12-a.md -->
`tests/fixtures/example-project/checkpoints/2026-01-12-a.md`:

```markdown
---
id: 2026-01-12-a
date: 2026-01-12
title: Onset series extended
author: AI
---

## Summary

Extended the onset series and rewrote the results paragraph on the trend.
Two choices about the reference period need a decision.

## Done

- Extended the onset series through 2025. Evidence: `docs/03-results.md`, `analysis@3f2a9c1`
- Rewrote the results paragraph on the trend. Evidence: `reviewer/03`

## Decisions

- [proposed] Use the 1991–2020 mean as the reference period.
- [proposed] Drop the 1978 station record.
- [approved AB 2026-01-12] Show the trend line on the results figure.

## Owes

- AB: send the station list to the co-author.
- AI: regenerate the cover figure with the new reference period.

## Touched

- reviewer/03
- reviewer/02

## Next

- Draft the discussion section.

## Commits

- analysis 3f2a9c1 Extend onset series to 2025
- project 9b1e004 Results: trend paragraph
```

<!-- apply: write tests/fixtures/example-project/checkpoints/2026-01-12-a-review.md -->
`tests/fixtures/example-project/checkpoints/2026-01-12-a-review.md` (block `2026-01-12-a-p4` is
the first decision's text):

```markdown
# Threads for checkpoint 2026-01-12-a

## ¶4 · “reference period”
<!-- anchor: {"pid": "2026-01-12-a-p4", "quote": "reference period", "prefix": "Use the 1991–2020 mean as the ", "suffix": "."} -->

**AB:** Which stations does the 1991–2020 mean cover?
```

<!-- apply: write tests/fixtures/example-project/journal.md -->
`tests/fixtures/example-project/journal.md`:

```markdown
# Journal

Session notes from before checkpoints were kept. The fixture plugin reads each entry as a
read-only past checkpoint.

## 2025-12-15 — Cameras installed

Installed the three shore cameras and set the capture interval.

- Mounted the north and south cameras.
- Set the capture interval to one hour.

## 2025-12-20 — First images reviewed

Reviewed the first week of images; the east camera needs re-aiming.

## 2026-01-05 — Station records collected

Collected the station records back to 1978.
```

<!-- apply: write tests/fixtures/example-project/.lectern/plugins/journal.py -->
`tests/fixtures/example-project/.lectern/plugins/journal.py`:

```python
"""Example history reader: session notes in journal.md, shown as read-only past checkpoints.

Each `## YYYY-MM-DD — title` heading starts an entry; its plain lines are the summary and its
`- ` bullets are what was done (history items need no evidence). Ids are `journal-<date>`,
which can never collide with a record id (YYYY-MM-DD-a)."""
import re

from lectern import safewrite
from lectern.errors import NotFound
from lectern.modules.checkpoints.records import Record
from lectern.plugins import read_options, reader

ENTRY = re.compile(r"^## (\d{4}-\d{2}-\d{2}) — (.+)$")


@reader("journal-log", shape="checkpoint")
class JournalLog:
    writable = False
    OPTIONS = {"source": (str, "journal.md")}

    def __init__(self, ctx, options, where):
        self.where = where
        self.source = ctx.root / read_options(options, self.OPTIONS, where)["source"]

    def entries(self):
        if not self.source.is_file():
            return []
        text, sha = safewrite.read_file(self.source)
        out = []
        for line in text.replace("\r\n", "\n").split("\n"):
            m = ENTRY.match(line)
            if m:
                out.append(Record(id=f"journal-{m.group(1)}", date=m.group(1),
                                  title=m.group(2).strip(), author="", history=True,
                                  source=self.source, sha=sha))
            elif out and line.startswith("- "):
                out[-1].done.append({"text": line[2:].strip(), "evidence": []})
            elif out and line.strip():
                out[-1].summary = (out[-1].summary + "\n" + line.strip()).strip()
        return out

    def get(self, item_id):
        for rec in self.entries():
            if rec.id == item_id:
                return rec
        raise NotFound(f"no journal entry {item_id!r}")

    def check(self):
        if self.source.is_file():
            return []
        return [f"{self.where}.source: {self.source} does not exist"]
```

<!-- apply: edit tests/fixtures/example-project/lectern.toml -->
In `tests/fixtures/example-project/lectern.toml`, insert the checkpoints module **before**
`[modules.reviewer]` (module order is nav order). Replace:

```toml
[modules.reviewer]
enabled = true
```

with:

```toml
[modules.checkpoints]
enabled = true
dir = "checkpoints"

[[modules.checkpoints.history]]
reader = "journal-log"
source = "journal.md"

[modules.checkpoints.threads]
live = "checkpoints/{item}-review.md"

[modules.reviewer]
enabled = true
```

- [ ] **Step 2: Write the failing tests**

<!-- apply: write tests/test_checkpoints_module.py -->
`tests/test_checkpoints_module.py`:

```python
import pytest

from helpers import get_json, running_server
from lectern.check import check_project
from lectern.context import load_context
from lectern.errors import ConfigError, NotFound
from lectern.modules.checkpoints.module import build_blocks
from lectern.modules.checkpoints.records import Decision, Record
from lectern.modules.reviewer.documents import html_text

LATEST = "2026-01-12-a"
ITEM_KEYS = {"address", "module", "id", "title", "date", "author", "history", "source", "sha",
             "writable", "acknowledged", "summary", "done", "decisions", "owes", "touched",
             "next", "commits", "blocks"}


@pytest.fixture
def ctx(example_project):
    return load_context(example_project)


def test_module_order_and_items(ctx):
    assert list(ctx.modules) == ["checkpoints", "reviewer"]
    items = ctx.module("checkpoints").items()
    assert [i["id"] for i in items] == [LATEST, "2026-01-10-a", "journal-2026-01-05",
                                        "journal-2025-12-20", "journal-2025-12-15"]
    latest = items[0]
    assert latest == {"address": f"checkpoints/{LATEST}", "module": "checkpoints", "id": LATEST,
                      "title": "Onset series extended", "date": "2026-01-12", "status": "new",
                      "history": False,
                      "badges": [{"kind": "open-threads", "count": 1},
                                 {"kind": "pending-decisions", "count": 2}]}
    assert items[1]["status"] == "acknowledged" and items[1]["badges"] == []
    assert items[2]["status"] == "history" and items[2]["history"] is True


def test_full_item(ctx):
    item = ctx.module("checkpoints").item(LATEST)
    assert set(item) == ITEM_KEYS
    assert item["source"] == f"checkpoints/{LATEST}.md" and item["writable"] is True
    assert item["acknowledged"] is None and item["author"] == "AI"
    assert item["done"][0]["evidence"] == [
        {"ref": "docs/03-results.md", "kind": "path",
         "href": "/files/project/docs/03-results.md"},
        {"ref": "analysis@3f2a9c1", "kind": "commit", "href": None}]
    assert item["done"][1]["evidence"][0]["kind"] == "address"
    assert item["decisions"][2] == {"n": 3, "text": "Show the trend line on the results figure.",
                                    "state": "approved", "by": "AB", "date": "2026-01-12",
                                    "reason": None, "applied_by": None, "applied_date": None,
                                    "note": None}
    assert item["touched"] == [{"address": "reviewer/03", "title": "Results"},
                               {"address": "reviewer/02", "title": "Methods"}]
    blocks = item["blocks"]
    assert [b["pid"] for b in blocks] == [f"{LATEST}-p{n}" for n in range(1, 14)]
    assert [b["section"] for b in blocks] == ["summary", "done", "done", "decisions",
                                              "decisions", "decisions", "owes", "owes",
                                              "touched", "touched", "next", "commits",
                                              "commits"]
    assert blocks[0]["tag"] == "p" and blocks[0]["text"] == (
        "Extended the onset series and rewrote the results paragraph on the trend. "
        "Two choices about the reference period need a decision.")
    assert blocks[3] == {"pid": f"{LATEST}-p4", "tag": "span", "section": "decisions",
                         "index": 0,
                         "html": "Use the 1991–2020 mean as the reference period.",
                         "text": "Use the 1991–2020 mean as the reference period."}
    assert blocks[8]["text"] == "reviewer/03"
    assert blocks[12]["text"] == "Results: trend paragraph"


def test_older_record_and_history_items(ctx):
    cp = ctx.module("checkpoints")
    old = cp.item("2026-01-10-a")
    assert old["acknowledged"] == {"by": "AB", "date": "2026-01-11"}
    assert [d["state"] for d in old["decisions"]] == ["applied", "rejected"]
    assert old["decisions"][0]["note"] == "noted in the methods"
    assert old["done"][0]["evidence"][0]["href"] == "/files/project/figures/maps/sites.png"
    assert old["done"][0]["evidence"][1]["kind"] == "url"
    journal = cp.item("journal-2025-12-15")
    assert journal["history"] is True and journal["writable"] is False
    assert journal["summary"] == "Installed the three shore cameras and set the capture interval."
    assert [d["text"] for d in journal["done"]] == ["Mounted the north and south cameras.",
                                                    "Set the capture interval to one hour."]
    assert journal["done"][0]["evidence"] == [] and journal["source"] == "journal.md"
    assert [b["section"] for b in journal["blocks"]] == ["summary", "done", "done"]


def test_latest_alias(ctx, example_project):
    cp = ctx.module("checkpoints")
    assert cp.item("latest")["id"] == LATEST
    assert "latest" not in cp.item_ids() and not cp.has_item("latest")
    for name in ("2026-01-10-a.md", "2026-01-12-a.md"):
        (example_project / "checkpoints" / name).unlink()
    assert cp.item("latest")["id"] == "journal-2026-01-05"
    (example_project / "journal.md").unlink()
    with pytest.raises(NotFound):
        cp.item("latest")
    assert cp.home_card() == {"module": "checkpoints", "title": "Latest checkpoint",
                              "checkpoint": None, "recent": []}


def test_owes(ctx):
    address = f"checkpoints/{LATEST}"
    assert ctx.module("checkpoints").owes() == [
        {"who": "AB", "what": "Decide: Use the 1991–2020 mean as the reference period.",
         "address": address, "kind": "decide", "n": 1},
        {"who": "AB", "what": "Decide: Drop the 1978 station record.", "address": address,
         "kind": "decide", "n": 2},
        {"who": "AI", "what": "Apply: Show the trend line on the results figure.",
         "address": address, "kind": "apply", "n": 3},
        {"who": "AB", "what": "send the station list to the co-author.", "address": address,
         "kind": "declared"},
        {"who": "AI", "what": "regenerate the cover figure with the new reference period.",
         "address": address, "kind": "declared"},
    ]
    assert ctx.module("reviewer").owes() == []


def test_home_card(ctx):
    card = ctx.module("checkpoints").home_card()
    assert card["module"] == "checkpoints" and card["title"] == "Latest checkpoint"
    assert card["checkpoint"]["id"] == LATEST and set(card["checkpoint"]) == ITEM_KEYS
    assert [s["id"] for s in card["recent"]] == ["2026-01-10-a", "journal-2026-01-05",
                                                 "journal-2025-12-20", "journal-2025-12-15"]


def test_the_anchored_checkpoint_thread(ctx):
    threads = ctx.threads.list_threads(targets=[f"checkpoints/{LATEST}"])["threads"]
    assert len(threads) == 1
    t = threads[0]
    assert t["waiting_on"] == ["AI"] and t["file"] == f"checkpoints/{LATEST}-review.md"
    blocks = {b["pid"]: b["text"] for b in ctx.module("checkpoints").item(LATEST)["blocks"]}
    assert t["anchor"]["quote"] in blocks[t["anchor"]["pid"]]
    out = ctx.threads.create("checkpoints/journal-2025-12-20", text="Which camera?",
                             author="AB", sha="")
    assert out["file"] == "checkpoints/journal-2025-12-20-review.md"


def test_check_is_clean_then_reports_collisions(ctx, example_project):
    assert check_project(ctx) == []
    cfg = example_project / "lectern.toml"
    cfg.write_text(cfg.read_text(encoding="utf-8").replace(
        '[modules.checkpoints.threads]',
        '[[modules.checkpoints.history]]\nreader = "journal-log"\nsource = "journal.md"\n\n'
        '[modules.checkpoints.threads]'), encoding="utf-8")
    problems = check_project(load_context(example_project))
    assert sum("duplicate checkpoint id" in p for p in problems) == 3
    bad = example_project / "checkpoints" / "2026-01-11-a.md"
    bad.write_text("---\nid: 2026-01-11-a\n---\n\n## Owes\n\n- ZZ: x\n", encoding="utf-8")
    problems = check_project(load_context(example_project))
    assert any("2026-01-11-a.md" in p and "'ZZ'" in p for p in problems)


def test_module_config_errors(example_project):
    cfg = example_project / "lectern.toml"
    text = cfg.read_text(encoding="utf-8")
    for old, new, needle in (
            ('reader = "journal-log"', 'reader = "status-table"', "shape"),
            ('[[modules.checkpoints.history]]\nreader = "journal-log"\n',
             '[[modules.checkpoints.history]]\n', "history"),
            ('[[modules.checkpoints.history]]\nreader = "journal-log"\nsource = "journal.md"\n',
             'history = "journal.md"\n', "array of tables"),
            ('dir = "checkpoints"', 'dir = "../elsewhere"', "dir"),
            ('dir = "checkpoints"', 'dir = "checkpoints"\nreader = "markdown-documents"',
             "shape")):
        cfg.write_text(text.replace(old, new, 1), encoding="utf-8")
        with pytest.raises(ConfigError, match=needle):
            load_context(example_project)


def test_blocks_escape_and_protect_math():
    rec = Record(id="2026-02-02-a", date="2026-02-02", title="T", author="AI",
                 summary="Use <b>bold</b> & $x_0$ here.",
                 decisions=[Decision(1, "Cite \\cite{smith2020} for $a < b$.", "proposed")])
    blocks = build_blocks(rec)
    assert blocks[0]["html"] == ('Use &lt;b&gt;bold&lt;/b&gt; &amp; '
                                 '<span class="math" data-display="0">x_0</span> here.')
    assert blocks[0]["text"] == "Use <b>bold</b> &  here."
    assert blocks[1]["text"] == "Cite [smith2020] for ."
    assert html_text("") == "" and html_text("a &amp; b") == "a & b"


def test_checkpoints_over_http(ctx):
    with running_server(ctx) as port:
        status, items = get_json(port, "/api/checkpoints/items")
        assert status == 200 and items[0]["id"] == LATEST
        status, item = get_json(port, "/api/checkpoints/items/latest")
        assert status == 200 and item["id"] == LATEST and item["blocks"]
        assert get_json(port, "/api/checkpoints/items/2026-01-01-z")[0] == 404
        status, project = get_json(port, "/api/project")
        assert [m["name"] for m in project["modules"]] == ["checkpoints", "reviewer"]
```

- [ ] **Step 3: Run the tests to verify they fail**

Run: `python -m pytest tests/test_checkpoints_module.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'lectern.modules.checkpoints.module'`.

- [ ] **Step 4: Add `owes()` to the module contract**

<!-- apply: edit src/lectern/modules/base.py -->
In `src/lectern/modules/base.py`, replace:

```python
    def home_card(self):
        return None
```

with:

```python
    def home_card(self):
        """A card for the home page ({module, title, ...}), or None for no card."""
        return None

    def owes(self) -> list:
        """What people owe on this module's items, beyond open threads:
        [{"who", "what", "address", "kind"}] (kinds "decide" and "apply" also carry "n")."""
        return []
```

- [ ] **Step 5: Add `html_text` to the reviewer's document reader**

<!-- apply: edit src/lectern/modules/reviewer/documents.py -->
In `src/lectern/modules/reviewer/documents.py`, replace:

```python
def _prepare(raw: str) -> str:
```

with:

```python
def html_text(fragment: str) -> str:
    """The text the browser's blockText() reads from an inline HTML fragment placed inside one
    block element: its text nodes in order, entities decoded, span.math excluded. The same
    _Tagger that computes Block.text for documents, so the two can never disagree."""
    tagger = _Tagger("x")
    tagger.feed("<span>" + fragment + "</span>")
    tagger.close()
    return tagger.blocks[0].text if tagger.blocks else ""


def _prepare(raw: str) -> str:
```

- [ ] **Step 6: Implement the module**

<!-- apply: write src/lectern/modules/checkpoints/module.py -->
`src/lectern/modules/checkpoints/module.py`:

```python
"""The checkpoints module: one record per working session, the latest on the home page.

Items come from the main reader (`reader`, default markdown-checkpoints, the writable one) and
from optional read-only history readers ([[modules.checkpoints.history]]) that show older logs
as past checkpoints. Items sort newest first by (date, id); when two readers produce the same
id the first reader wins and check() reports it. The id `latest` resolves to the newest record
of the main reader, or the newest item overall when it has none.

Every block of a record (summary paragraph, done item, decision, owe, touched address, next
item, commit) is a commentable text block, rendered by the reviewer's escaping inline renderer
(caption_html) so its `text` equals the browser's blockText() of its `html`.
"""
from __future__ import annotations

from pathlib import Path

from ...address import parse_address, valid_item_id
from ...errors import BadRequest, ConfigError, LecternError, NotFound
from ...files import relative_to_root
from ...plugins import module
from ..base import Module
from ..reviewer.documents import html_text
from ..reviewer.figures import caption_html
from . import records
from .reader import classify_ref

MODULE_KEYS = ("reader", "history", "threads")
LATEST = "latest"


def build_blocks(rec) -> list:
    out = []

    def add(section: str, index: int, text: str, tag: str = "span") -> None:
        html = caption_html(text)
        out.append({"pid": f"{rec.id}-p{len(out) + 1}", "tag": tag, "html": html,
                    "text": html_text(html), "section": section, "index": index})

    for i, paragraph in enumerate(records.summary_paragraphs(rec.summary)):
        add("summary", i, paragraph, "p")
    for i, done in enumerate(rec.done):
        add("done", i, done["text"])
    for i, decision in enumerate(rec.decisions):
        add("decisions", i, decision.text)
    for i, owe in enumerate(rec.owes):
        add("owes", i, owe["what"])
    for i, address in enumerate(rec.touched):
        add("touched", i, address)
    for i, text in enumerate(rec.next):
        add("next", i, text)
    for i, commit in enumerate(rec.commits):
        add("commits", i, commit["subject"])
    return out


@module
class CheckpointsModule(Module):
    name = "checkpoints"
    title = "Checkpoints"
    default_enabled = True
    static_dir = Path(__file__).resolve().parent / "static"

    def __init__(self, ctx, options: dict):
        super().__init__(ctx, options)
        where = "modules.checkpoints"
        reader_name = options.get("reader", "markdown-checkpoints")
        if not isinstance(reader_name, str):
            raise ConfigError(f"{where}.reader: must be a reader name")
        reader_options = {k: v for k, v in options.items() if k not in MODULE_KEYS}
        self.reader = ctx.registry.reader(reader_name, "checkpoint")(ctx, reader_options, where)
        history = options.get("history", [])
        if not isinstance(history, list):
            raise ConfigError(f"{where}.history: must be an array of tables "
                              f"([[{where}.history]])")
        self.history = []
        for i, entry in enumerate(history):
            here = f"{where}.history[{i}]"
            if not isinstance(entry, dict) or not isinstance(entry.get("reader"), str):
                raise ConfigError(f"{here}: must be a table with a 'reader' name")
            klass = ctx.registry.reader(entry["reader"], "checkpoint")
            self.history.append(klass(ctx, {k: v for k, v in entry.items() if k != "reader"},
                                      here))
        self.records_dir = getattr(self.reader, "dir_rel", None)
        self.thread_store()  # validate [modules.checkpoints.threads] at startup

    # -- the catalogue --------------------------------------------------------------------
    def _collect(self) -> tuple:
        """([(Record, reader)] newest first, problems)."""
        pairs, problems, seen = [], [], {}
        for rdr in [self.reader] + self.history:
            label = getattr(rdr, "reader_name", type(rdr).__name__)
            is_history = rdr is not self.reader
            for rec in rdr.entries():
                if is_history:
                    rec.history = True
                    if records.RECORD_ID_RE.match(rec.id):
                        problems.append(f"history reader {label}: id {rec.id!r} looks like a "
                                        "record id; history ids must not")
                if not valid_item_id(rec.id) or rec.id == LATEST:
                    problems.append(f"{label}: invalid item id {rec.id!r} (skipped)")
                    continue
                if rec.id in seen:
                    problems.append(f"duplicate checkpoint id {rec.id!r} from {label}; the "
                                    f"item from {seen[rec.id]} is shown")
                    continue
                seen[rec.id] = label
                pairs.append((rec, rdr))
        pairs.sort(key=lambda pair: (pair[0].date, pair[0].id), reverse=True)
        return pairs, problems

    def resolve(self, item_id: str) -> tuple:
        """(Record, reader) for an id or the `latest` alias."""
        pairs = self._collect()[0]
        if item_id == LATEST:
            main = [p for p in pairs if p[1] is self.reader and not p[0].history]
            pool = main or pairs
            if not pool:
                raise NotFound("no checkpoints yet")
            return pool[0]
        for pair in pairs:
            if pair[0].id == item_id:
                return pair
        raise NotFound(f"no item checkpoints/{item_id}")

    def item_ids(self) -> list:
        return [rec.id for rec, _rdr in self._collect()[0]]

    def item_source(self, item_id: str):
        try:
            return self.resolve(item_id)[0].source
        except NotFound:
            return None

    # -- item shapes ----------------------------------------------------------------------
    def _summary(self, rec) -> dict:
        badges = []
        count = self.ctx.threads.open_count(self, rec.id)
        if count:
            badges.append({"kind": "open-threads", "count": count})
        pending = 0 if rec.history else sum(1 for d in rec.decisions if d.state == "proposed")
        if pending:
            badges.append({"kind": "pending-decisions", "count": pending})
        status = "history" if rec.history else ("acknowledged" if rec.acknowledged else "new")
        return {"address": f"checkpoints/{rec.id}", "module": "checkpoints", "id": rec.id,
                "title": rec.title, "date": rec.date, "status": status,
                "history": rec.history, "badges": badges}

    def items(self) -> list:
        return [self._summary(rec) for rec, _rdr in self._collect()[0]]

    def _title_of(self, address: str, cache: dict):
        try:
            addr = parse_address(address)
        except BadRequest:
            return None
        target = self.ctx.modules.get(addr.module)
        if target is None:
            return None
        if addr.module not in cache:
            try:
                cache[addr.module] = {s["id"]: s.get("title") for s in target.items()}
            except LecternError:
                cache[addr.module] = {}
        return cache[addr.module].get(addr.item)

    def _full(self, rec, rdr) -> dict:
        cache = {}
        return {
            "address": f"checkpoints/{rec.id}", "module": "checkpoints", "id": rec.id,
            "title": rec.title, "date": rec.date, "author": rec.author,
            "history": rec.history,
            "source": relative_to_root(rec.source, self.ctx.root) if rec.source else None,
            "sha": rec.sha,
            "writable": bool(getattr(rdr, "writable", False)) and not rec.history,
            "acknowledged": dict(rec.acknowledged) if rec.acknowledged else None,
            "summary": rec.summary,
            "done": [{"text": d["text"],
                      "evidence": [classify_ref(self.ctx, ref) for ref in d["evidence"]]}
                     for d in rec.done],
            "decisions": [d.to_json() for d in rec.decisions],
            "owes": [dict(o) for o in rec.owes],
            "touched": [{"address": a, "title": self._title_of(a, cache)} for a in rec.touched],
            "next": list(rec.next),
            "commits": [dict(c) for c in rec.commits],
            "blocks": build_blocks(rec),
        }

    def item(self, item_id: str) -> dict:
        return self._full(*self.resolve(item_id))

    # -- who owes what, the home card, check ----------------------------------------------
    def owes(self) -> list:
        pairs = self._collect()[0]
        people = list(self.ctx.people.values())
        reviewers = [p.key for p in people if p.role == "reviewer"]
        agents = [p.key for p in people if p.role == "agent"]
        out = []
        for rec, rdr in pairs:
            if rec.history or rdr is not self.reader:
                continue
            address = f"checkpoints/{rec.id}"
            for d in rec.decisions:
                if d.state == "proposed":
                    out.extend({"who": key, "what": f"Decide: {d.text}", "address": address,
                                "kind": "decide", "n": d.n} for key in reviewers)
                elif d.state == "approved":
                    out.extend({"who": key, "what": f"Apply: {d.text}", "address": address,
                                "kind": "apply", "n": d.n} for key in agents)
        try:
            latest, _rdr = self.resolve(LATEST)
        except NotFound:
            return out
        out.extend({"who": o["who"], "what": o["what"], "address": f"checkpoints/{latest.id}",
                    "kind": "declared"} for o in latest.owes)
        return out

    def home_card(self) -> dict:
        pairs = self._collect()[0]
        try:
            latest = self.item(LATEST)
        except NotFound:
            latest = None
        recent = [self._summary(rec) for rec, _rdr in pairs
                  if latest is None or rec.id != latest["id"]][:5]
        return {"module": "checkpoints", "title": "Latest checkpoint", "checkpoint": latest,
                "recent": recent}

    def check(self) -> list:
        problems = list(self.reader.check())
        for rdr in self.history:
            problems.extend(rdr.check())
        problems.extend(self._collect()[1])
        return problems
```

- [ ] **Step 7: Register the module as a built-in**

<!-- apply: edit src/lectern/plugins.py -->
In `src/lectern/plugins.py`, replace:

```python
    from .modules.checkpoints.reader import MarkdownCheckpoints
    from .modules.reviewer.documents import MarkdownDocuments
    from .modules.reviewer.module import ReviewerModule
    return [MarkdownCheckpoints, MarkdownDocuments, ReviewerModule]
```

with:

```python
    from .modules.checkpoints.module import CheckpointsModule
    from .modules.checkpoints.reader import MarkdownCheckpoints
    from .modules.reviewer.documents import MarkdownDocuments
    from .modules.reviewer.module import ReviewerModule
    return [CheckpointsModule, MarkdownCheckpoints, MarkdownDocuments, ReviewerModule]
```

- [ ] **Step 8: Run the tests to verify they pass**

Run: `python -m pytest tests/test_checkpoints_module.py`
Expected: PASS (all tests).

- [ ] **Step 9: Run the whole suite**

Run: `python -m pytest`
Expected: PASS. The P1 reviewer tests still pass unchanged: `check_project` on the example
project stays clean with the new module, and the reviewer's items and threads are untouched.

- [ ] **Step 10: Commit**

```bash
cd <lectern-repo>
git add src/lectern/modules/checkpoints/module.py src/lectern/modules/base.py src/lectern/modules/reviewer/documents.py src/lectern/plugins.py tests/fixtures/example-project tests/test_checkpoints_module.py
git commit -m "Checkpoints: the module, history readers, owes and home card; example fixture

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 4: Core — who owes what, the home data, and the reserved name `home`

`status` spans every module, so it is core: open threads waiting on each person (grouped by
item) come first, then every enabled module's `owes()`. `/api/home` adds one card per enabled
module that offers one, in nav order. The reviewer gets its card here (one row per document).

**Files:**
- Create: `src/lectern/status.py`
- Modify: `src/lectern/http/routes.py` (two GET routes), `src/lectern/config.py` (reserve `home`), `src/lectern/plugins.py` (`Registry.add` refuses a module named `home`), `src/lectern/modules/reviewer/module.py` (`home_card`)
- Test: `tests/test_status.py`

**Interfaces:**
- Consumes: `ThreadService.list_threads(waiting_on=P) -> {"threads": [...]}`; `Module.items()`, `Module.owes()` (Task 3), `Module.home_card()`; `address.parse_address`.
- Produces:
  - `status.status(ctx) -> {"people": [{"key", "name", "role", "owes": [{"kind", "what", "address", "count"?, "n"?}]}]}` — per person, in `[people]` order: thread owes (`kind: "threads"`, `count`, `what` = `"<n> thread on <title>"` / `"<n> threads on <title>"`), grouped by item in `list_threads` order, then module owes for that person (`n` kept for `decide`/`apply`). A person who owes nothing has `owes: []`.
  - `status.home(ctx) -> {"status": status(ctx), "cards": [card, ...]}` (cards from `home_card()` of each enabled module, in nav order, `None` skipped).
  - `GET /api/status` → `status(ctx)`; `GET /api/home` → `home(ctx)`.
  - `config.RESERVED_MODULE_NAMES = ("home",)`; a `[modules.home]` table or a plugin module named `home` is a `ConfigError`.
  - `ReviewerModule.home_card() -> {"module": "reviewer", "title": "Reviewer", "rows": [{"label": "<id> <title>", "detail": status or "", "address", "badges"}]}`.

- [ ] **Step 1: Write the failing tests**

<!-- apply: write tests/test_status.py -->
`tests/test_status.py`:

```python
import pytest

from helpers import get_json, running_server
from lectern.context import load_context
from lectern.errors import ConfigError
from lectern.plugins import Registry, module
from lectern.status import home, status

CP = "checkpoints/2026-01-12-a"


def test_status_for_the_example_project(example_project):
    data = status(load_context(example_project))
    ab, ai = data["people"]
    assert (ab["key"], ab["name"], ab["role"]) == ("AB", "A. Researcher", "reviewer")
    assert ab["owes"] == [
        {"kind": "threads", "what": "2 threads on Overview", "address": "reviewer/01",
         "count": 2},
        {"kind": "threads", "what": "3 threads on Results", "address": "reviewer/03",
         "count": 3},
        {"kind": "decide", "what": "Decide: Use the 1991–2020 mean as the reference period.",
         "address": CP, "n": 1},
        {"kind": "decide", "what": "Decide: Drop the 1978 station record.", "address": CP,
         "n": 2},
        {"kind": "declared", "what": "send the station list to the co-author.",
         "address": CP},
    ]
    assert ai["owes"] == [
        {"kind": "threads", "what": "1 thread on Onset series extended", "address": CP,
         "count": 1},
        {"kind": "threads", "what": "1 thread on Overview", "address": "reviewer/01",
         "count": 1},
        {"kind": "threads", "what": "1 thread on Results", "address": "reviewer/03",
         "count": 1},
        {"kind": "threads", "what": "1 thread on Discussion", "address": "reviewer/04",
         "count": 1},
        {"kind": "apply", "what": "Apply: Show the trend line on the results figure.",
         "address": CP, "n": 3},
        {"kind": "declared", "what": "regenerate the cover figure with the new reference period.",
         "address": CP},
    ]


def test_a_project_without_checkpoints_still_has_status_and_home(notes_project):
    ctx = load_context(notes_project)
    assert status(ctx) == {"people": [
        {"key": "AB", "name": "A. Researcher", "role": "reviewer", "owes": []},
        {"key": "AI", "name": "Assistant", "role": "agent", "owes": []}]}
    ctx.threads.create("notes/alpha", text="Question?", author="AB", sha="")
    data = home(ctx)
    assert data["cards"] == []
    assert data["status"]["people"][1]["owes"] == [
        {"kind": "threads", "what": "1 thread on Alpha", "address": "notes/alpha", "count": 1}]


def test_home_cards_in_nav_order(example_project):
    data = home(load_context(example_project))
    assert [c["module"] for c in data["cards"]] == ["checkpoints", "reviewer"]
    review = data["cards"][1]
    assert review["title"] == "Reviewer"
    assert review["rows"][0] == {"label": "01 Overview", "detail": "drafting",
                                 "address": "reviewer/01",
                                 "badges": [{"kind": "open-threads", "count": 3}]}
    assert [r["label"] for r in review["rows"]] == ["01 Overview", "02 Methods", "03 Results",
                                                    "04 Discussion", "05 Appendix"]
    assert data["cards"][0]["checkpoint"]["id"] == "2026-01-12-a"


def test_status_and_home_over_http(example_project):
    ctx = load_context(example_project)
    with running_server(ctx) as port:
        code, body = get_json(port, "/api/status")
        assert code == 200 and [p["key"] for p in body["people"]] == ["AB", "AI"]
        code, body = get_json(port, "/api/home")
        assert code == 200 and set(body) == {"status", "cards"}


def test_home_is_a_reserved_module_name(notes_project):
    cfg = notes_project / "lectern.toml"
    cfg.write_text(cfg.read_text(encoding="utf-8") + "\n[modules.home]\n", encoding="utf-8")
    with pytest.raises(ConfigError, match="reserved"):
        load_context(notes_project)

    @module
    class Home:
        name = "home"

    with pytest.raises(ConfigError, match="reserved"):
        Registry().add(Home, "plugin x.py")
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_status.py`
Expected: FAIL — `ModuleNotFoundError: No module named 'lectern.status'`.

- [ ] **Step 3: Implement the status service**

<!-- apply: write src/lectern/status.py -->
`src/lectern/status.py`:

```python
"""Who owes what, across every module, and the data behind the home page.

Per person, in [people] order: open threads waiting on them (grouped by item, in the order
list_threads returns items), then whatever each enabled module's owes() says they owe (e.g.
checkpoint decisions to make or to apply). Read from disk on every call.
"""
from __future__ import annotations

from .address import parse_address
from .errors import LecternError


def _title(ctx, address: str, cache: dict) -> str:
    addr = parse_address(address)
    if addr.module not in cache:
        try:
            cache[addr.module] = {s["id"]: s.get("title") for s in
                                  ctx.module(addr.module).items()}
        except LecternError:
            cache[addr.module] = {}
    return cache[addr.module].get(addr.item) or address


def status(ctx) -> dict:
    module_owes = []
    for module in ctx.modules.values():
        module_owes.extend(module.owes())
    titles, people = {}, []
    for person in ctx.people.values():
        counts = {}
        for thread in ctx.threads.list_threads(waiting_on=person.key)["threads"]:
            counts[thread["address"]] = counts.get(thread["address"], 0) + 1
        owes = []
        for address, count in counts.items():
            noun = "thread" if count == 1 else "threads"
            owes.append({"kind": "threads",
                         "what": f"{count} {noun} on {_title(ctx, address, titles)}",
                         "address": address, "count": count})
        for owe in module_owes:
            if owe.get("who") != person.key:
                continue
            entry = {"kind": owe["kind"], "what": owe["what"], "address": owe["address"]}
            if "n" in owe:
                entry["n"] = owe["n"]
            owes.append(entry)
        people.append({"key": person.key, "name": person.name, "role": person.role,
                       "owes": owes})
    return {"people": people}


def home(ctx) -> dict:
    cards = []
    for module in ctx.modules.values():
        card = module.home_card()
        if card is not None:
            cards.append(card)
    return {"status": status(ctx), "cards": cards}
```

- [ ] **Step 4: Serve `/api/status` and `/api/home`**

<!-- apply: edit src/lectern/http/routes.py -->
In `src/lectern/http/routes.py`, replace:

```python
    if p == "/api/project":
        return _project(ctx)
```

with:

```python
    if p == "/api/project":
        return _project(ctx)
    if p == "/api/status":
        from ..status import status
        return json_response(status(ctx))
    if p == "/api/home":
        from ..status import home
        return json_response(home(ctx))
```

- [ ] **Step 5: Reserve the name `home`**

<!-- apply: edit src/lectern/config.py -->
In `src/lectern/config.py`, replace:

```python
PERSON_KEYS = ("name", "role")
```

with:

```python
PERSON_KEYS = ("name", "role")
RESERVED_MODULE_NAMES = ("home",)   # "#/" is the home page, never a module
```

<!-- apply: edit src/lectern/config.py -->
and replace:

```python
        if not MODULE_NAME_RE.match(name):
            raise ConfigError(f"{where}: module names must match {MODULE_NAME_RE.pattern}")
```

with:

```python
        if not MODULE_NAME_RE.match(name):
            raise ConfigError(f"{where}: module names must match {MODULE_NAME_RE.pattern}")
        if name in RESERVED_MODULE_NAMES:
            raise ConfigError(f"{where}: the name {name!r} is reserved for the home page")
```

<!-- apply: edit src/lectern/plugins.py -->
In `src/lectern/plugins.py`, replace:

```python
            name = getattr(klass, "name", "")
            if not name:
                raise ConfigError(f"{origin}: module class {klass.__name__} has no name")
```

with:

```python
            name = getattr(klass, "name", "")
            if not name:
                raise ConfigError(f"{origin}: module class {klass.__name__} has no name")
            if name == "home":
                raise ConfigError(f"{origin}: module name 'home' is reserved for the home page")
```

- [ ] **Step 6: The reviewer's home card**

<!-- apply: edit src/lectern/modules/reviewer/module.py -->
In `src/lectern/modules/reviewer/module.py`, replace:

```python
    def check(self) -> list:
        problems = list(self.reader.check())
```

with:

```python
    def home_card(self) -> dict:
        """One row per document: its status and open-thread badge."""
        rows = [{"label": f"{s['id']} {s['title']}", "detail": s["status"] or "",
                 "address": s["address"], "badges": s["badges"]} for s in self.items()]
        return {"module": "reviewer", "title": self.title, "rows": rows}

    def check(self) -> list:
        problems = list(self.reader.check())
```

- [ ] **Step 7: Run the tests to verify they pass**

Run: `python -m pytest tests/test_status.py`
Expected: PASS (all tests).

- [ ] **Step 8: Run the whole suite**

Run: `python -m pytest`
Expected: PASS (no failures).

- [ ] **Step 9: Commit**

```bash
cd <lectern-repo>
git add src/lectern/status.py src/lectern/http/routes.py src/lectern/config.py src/lectern/plugins.py src/lectern/modules/reviewer/module.py tests/test_status.py
git commit -m "Core: who owes what (status), home cards, the reserved name home

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 5: Checkpoint writes on the module and their HTTP routes

The four writes live on the module (so the CLI in Task 6 calls exactly what the routes call)
and every one returns the full item after the write. The routes are module routes, tried after
the core routes.

**Files:**
- Modify: `src/lectern/modules/checkpoints/module.py`
- Test: `tests/test_checkpoint_http.py`

**Interfaces:**
- Consumes: `MarkdownCheckpoints.create/acknowledge/decide/applied` (Task 2); `CheckpointsModule.resolve/item` (Task 3); `modules.base.Route(method, pattern, handler)`; `http.server.json_response(obj, status=200)`; the request object's `body` (a dict; the server has already required `Content-Type: application/json` and a same-origin `Origin`).
- Produces (on `CheckpointsModule`):
  - `create(draft, author) -> dict` (full item)
  - `acknowledge(item_id, author, sha) -> dict`
  - `decide(item_id, n: int, verdict, author, sha, reason=None) -> dict`
  - `mark_applied(item_id, n: int, author, sha, note=None) -> dict`
  - All four accept the id `latest`; a history item is a 400 (`read-only`); an unknown id is a 404.
  - Routes (each answers `{"item": <full item>}`): `POST /api/checkpoints` `{draft, author?}`; `POST /api/checkpoints/<id>/ack` `{sha, author?}`; `POST /api/checkpoints/<id>/decisions/<n>` `{verdict, reason?, sha, author?}`; `POST /api/checkpoints/<id>/decisions/<n>/applied` `{note?, sha, author}`. `author` defaults to the config's reviewer except on `applied`, where it is required.

- [ ] **Step 1: Write the failing tests**

<!-- apply: write tests/test_checkpoint_http.py -->
`tests/test_checkpoint_http.py`:

```python
import json

import pytest

from helpers import get_json, post_json, raw_request, running_server
from lectern.context import load_context
from lectern.modules.checkpoints import records

LATEST = "2026-01-12-a"
DRAFT = {
    "title": "Discussion started",
    "summary": "Started the discussion section.",
    "done": [{"text": "Outlined the discussion.", "evidence": ["reviewer/04"]}],
    "next": ["Write the first paragraph."],
}


@pytest.fixture(autouse=True)
def fixed_day(monkeypatch):
    monkeypatch.setattr(records, "today", lambda: "2026-01-13")


@pytest.fixture
def served(example_project):
    ctx = load_context(example_project)
    with running_server(ctx) as port:
        yield ctx, port, example_project


def url(*parts):
    return "/api/checkpoints/" + "/".join(str(p) for p in parts)


def test_new_over_http(served):
    _ctx, port, root = served
    status, body = post_json(port, "/api/checkpoints", {"draft": DRAFT, "author": "AI"})
    assert status == 200
    item = body["item"]
    assert item["id"] == "2026-01-13-a" and item["author"] == "AI"
    assert item["done"][0]["evidence"][0]["kind"] == "address"
    assert (root / "checkpoints" / "2026-01-13-a.md").is_file()
    status, body = post_json(port, "/api/checkpoints", {"draft": DRAFT})
    assert status == 200 and body["item"]["id"] == "2026-01-13-b"
    assert body["item"]["author"] == "AB"
    status, body = post_json(port, "/api/checkpoints", {"draft": {"title": ""}})
    assert status == 400
    assert "title: required" in body["error"] and "summary: required" in body["error"]
    assert post_json(port, "/api/checkpoints", {"draft": DRAFT, "author": "ZZ"})[0] == 400
    assert post_json(port, "/api/checkpoints", {})[0] == 400


def test_ack_decide_and_applied_over_http(served, example_project):
    _ctx, port, root = served
    sha = get_json(port, url("items", LATEST))[1]["sha"]
    assert post_json(port, url(LATEST, "ack"), {"sha": sha, "author": "AI"})[0] == 400
    status, body = post_json(port, url(LATEST, "ack"), {"sha": sha})
    assert status == 200
    assert body["item"]["acknowledged"] == {"by": "AB", "date": "2026-01-13"}
    assert post_json(port, url(LATEST, "decisions", 1), {"verdict": "approved",
                                                         "sha": sha})[0] == 409
    sha = body["item"]["sha"]
    status, body = post_json(port, url(LATEST, "decisions", 1),
                             {"verdict": "approved", "sha": sha})
    assert status == 200 and body["item"]["decisions"][0]["state"] == "approved"
    sha = body["item"]["sha"]
    status, body = post_json(port, url(LATEST, "decisions", 1),
                             {"verdict": "rejected", "sha": sha})
    assert status == 400 and "not proposed" in body["error"]
    assert post_json(port, url(LATEST, "decisions", 9),
                     {"verdict": "approved", "sha": sha})[0] == 404
    status, body = post_json(port, url(LATEST, "decisions", 2),
                             {"verdict": "rejected", "reason": "keep it", "sha": sha})
    assert status == 200 and body["item"]["decisions"][1]["reason"] == "keep it"
    sha = body["item"]["sha"]
    assert post_json(port, url(LATEST, "decisions", 1, "applied"), {"sha": sha})[0] == 400
    assert post_json(port, url(LATEST, "decisions", 1, "applied"),
                     {"sha": sha, "author": "AB"})[0] == 400
    status, body = post_json(port, url(LATEST, "decisions", 1, "applied"),
                             {"sha": sha, "author": "AI", "note": "used in figure 2"})
    assert status == 200 and body["item"]["decisions"][0]["state"] == "applied"
    text = (root / "checkpoints" / f"{LATEST}.md").read_text(encoding="utf-8")
    assert ("- [approved AB 2026-01-13; applied AI 2026-01-13 — used in figure 2] Use the "
            "1991–2020 mean as the reference period.") in text
    assert "- [rejected AB 2026-01-13 — keep it] Drop the 1978 station record." in text
    owes = {p["key"]: p["owes"] for p in get_json(port, "/api/status")[1]["people"]}
    assert not [o for o in owes["AB"] if o["kind"] == "decide"]
    assert [o["n"] for o in owes["AI"] if o["kind"] == "apply"] == [3]


def test_latest_unknown_and_history_ids(served):
    _ctx, port, _root = served
    sha = get_json(port, url("items", LATEST))[1]["sha"]
    status, body = post_json(port, url("latest", "ack"), {"sha": sha})
    assert status == 200 and body["item"]["id"] == LATEST
    assert post_json(port, url("2026-01-01-z", "ack"), {"sha": ""})[0] == 404
    status, body = post_json(port, url("journal-2025-12-15", "ack"), {"sha": ""})
    assert status == 400 and "read-only" in body["error"]


def test_checkpoint_writes_keep_the_cross_site_guards(served):
    _ctx, port, root = served
    before = (root / "checkpoints" / f"{LATEST}.md").read_bytes()
    body = json.dumps({"sha": ""}).encode("utf-8")
    assert raw_request(port, "POST", url(LATEST, "ack"), {"Content-Type": "text/plain"},
                       body)[0] == 400
    assert raw_request(port, "POST", url(LATEST, "ack"),
                       {"Content-Type": "application/json", "Origin": "http://evil.example"},
                       body)[0] == 403
    assert (root / "checkpoints" / f"{LATEST}.md").read_bytes() == before
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_checkpoint_http.py`
Expected: 3 FAIL — the POSTs answer 404 (`no route for POST /api/checkpoints`).
`test_checkpoint_writes_keep_the_cross_site_guards` already passes: those guards are the
core server's and run before any route.

- [ ] **Step 3: Add the writes and the routes to the module**

<!-- apply: edit src/lectern/modules/checkpoints/module.py -->
In `src/lectern/modules/checkpoints/module.py`, replace the imports:

```python
from pathlib import Path

from ...address import parse_address, valid_item_id
from ...errors import BadRequest, ConfigError, LecternError, NotFound
from ...files import relative_to_root
from ...plugins import module
from ..base import Module
```

with:

```python
import urllib.parse
from pathlib import Path

from ...address import parse_address, valid_item_id
from ...errors import BadRequest, ConfigError, LecternError, NotFound
from ...files import relative_to_root
from ...http.server import json_response
from ...plugins import module
from ..base import Module, Route
```

<!-- apply: edit src/lectern/modules/checkpoints/module.py -->
and replace:

```python
    def check(self) -> list:
        problems = list(self.reader.check())
        for rdr in self.history:
            problems.extend(rdr.check())
        problems.extend(self._collect()[1])
        return problems
```

with:

```python
    def check(self) -> list:
        problems = list(self.reader.check())
        for rdr in self.history:
            problems.extend(rdr.check())
        problems.extend(self._collect()[1])
        return problems

    # -- writes: shared by the HTTP routes and the CLI; each returns the item after it ----
    def _writer(self):
        if not getattr(self.reader, "writable", False):
            raise BadRequest("this project's checkpoint reader is read-only")
        return self.reader

    def _record_id(self, item_id) -> str:
        if not isinstance(item_id, str):
            raise NotFound(f"no item checkpoints/{item_id}")
        rec, rdr = self.resolve(item_id)
        if rec.history or rdr is not self.reader:
            raise BadRequest(f"checkpoints/{rec.id} is a history item and read-only")
        return rec.id

    def create(self, draft, author) -> dict:
        return self.item(self._writer().create(draft, author).id)

    def acknowledge(self, item_id, author, sha) -> dict:
        item_id = self._record_id(item_id)
        self._writer().acknowledge(item_id, author, sha)
        return self.item(item_id)

    def decide(self, item_id, n: int, verdict, author, sha, reason=None) -> dict:
        item_id = self._record_id(item_id)
        self._writer().decide(item_id, n, verdict, author, reason, sha)
        return self.item(item_id)

    def mark_applied(self, item_id, n: int, author, sha, note=None) -> dict:
        item_id = self._record_id(item_id)
        self._writer().applied(item_id, n, author, note, sha)
        return self.item(item_id)

    # -- HTTP -----------------------------------------------------------------------------
    def routes(self) -> list:
        base = "/api/checkpoints"
        return [Route("POST", base, self._post_new),
                Route("POST", base + r"/([^/]+)/ack", self._post_ack),
                Route("POST", base + r"/([^/]+)/decisions/([0-9]+)", self._post_decide),
                Route("POST", base + r"/([^/]+)/decisions/([0-9]+)/applied",
                      self._post_applied)]

    def _author(self, body: dict, required: bool = False) -> str:
        author = body.get("author")
        if author is None:
            if required:
                raise BadRequest("author: required (the agent who applied the decision)")
            return self.ctx.config.reviewer.key
        if not isinstance(author, str) or author not in self.ctx.people:
            raise BadRequest(f"author: {author!r} is not in [people]")
        return author

    def _post_new(self, req, _m):
        return json_response({"item": self.create(req.body.get("draft"),
                                                  self._author(req.body))})

    def _post_ack(self, req, m):
        return json_response({"item": self.acknowledge(
            urllib.parse.unquote(m.group(1)), self._author(req.body), req.body.get("sha"))})

    def _post_decide(self, req, m):
        body = req.body
        return json_response({"item": self.decide(
            urllib.parse.unquote(m.group(1)), int(m.group(2)), body.get("verdict"),
            self._author(body), body.get("sha"), body.get("reason"))})

    def _post_applied(self, req, m):
        body = req.body
        return json_response({"item": self.mark_applied(
            urllib.parse.unquote(m.group(1)), int(m.group(2)),
            self._author(body, required=True), body.get("sha"), body.get("note"))})
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m pytest tests/test_checkpoint_http.py`
Expected: PASS (all tests).

- [ ] **Step 5: Run the whole suite**

Run: `python -m pytest`
Expected: PASS (no failures).

- [ ] **Step 6: Commit**

```bash
cd <lectern-repo>
git add src/lectern/modules/checkpoints/module.py tests/test_checkpoint_http.py
git commit -m "Checkpoints: new/ack/decide/applied on the module and as HTTP routes

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 6: CLI — `status`, `checkpoint …`, and JSON errors

Every new command calls the same module methods as the routes. With `--json`, any command's
error (not only the new ones) is printed to stdout as `{"error": msg}` with exit code 1; this
clears the P1 backlog item about plain-text errors under `--json`.

**Files:**
- Modify: `src/lectern/cli.py`
- Test: `tests/test_checkpoint_cli.py`

**Interfaces:**
- Consumes: `status.status(ctx)` (Task 4); `CheckpointsModule.items/item/create/acknowledge/decide/mark_applied` (Tasks 3, 5); `records.marker`, `records.Decision` (Task 1); `reader.DRAFT_KEYS` (Task 2).
- Produces:
  - `lectern status [--json]`
  - `lectern checkpoint template` (prints `cli.DRAFT_TEMPLATE` as JSON)
  - `lectern checkpoint new --as P [--input FILE|-] [--json]` (`--input` defaults to `-`, stdin)
  - `lectern checkpoint show [ID|latest] [--json]` (default `latest`)
  - `lectern checkpoint list [--json]`
  - `lectern checkpoint ack ID --as P [--sha S] [--json]`
  - `lectern checkpoint decide ID N --as P --verdict approved|rejected [--reason R] [--sha S] [--json]`
  - `lectern checkpoint applied ID N --as P [--note T] [--sha S] [--json]`
  - `--json` output: `status` → the `/api/status` object; `show` → the item; `list` → the item summaries; `new`/`ack`/`decide`/`applied` → `{"item": item}` (as the routes). Without `--sha`, the CLI reads the record's current sha afresh.
  - `cli.format_checkpoint(item) -> str` (the plain-text `show`).
  - `main()`: `LecternError` under `--json` → stdout `{"error": "<message>"}`, exit 1; otherwise stderr `lectern: <message>`, exit 1 (unchanged).

- [ ] **Step 1: Write the failing tests**

<!-- apply: write tests/test_checkpoint_cli.py -->
`tests/test_checkpoint_cli.py`:

```python
import io
import json
import sys

import pytest

from lectern.cli import main
from lectern.modules.checkpoints import records
from lectern.modules.checkpoints.reader import DRAFT_KEYS

LATEST = "2026-01-12-a"
DRAFT = {"title": "Discussion started", "summary": "Started the discussion section.",
         "done": [{"text": "Outlined the discussion.", "evidence": ["reviewer/04"]}]}


@pytest.fixture(autouse=True)
def fixed_day(monkeypatch):
    monkeypatch.setattr(records, "today", lambda: "2026-01-13")


def run(capsys, *argv):
    code = main(list(argv))
    out = capsys.readouterr()
    return code, out.out, out.err


def test_status(capsys, example_project):
    code, out, _ = run(capsys, "--root", str(example_project), "status")
    assert code == 0
    assert "AB  A. Researcher (reviewer)" in out
    assert "2 threads on Overview  (reviewer/01)" in out
    assert "Decide: Drop the 1978 station record.  (checkpoints/2026-01-12-a, decision 2)" in out
    code, out, _ = run(capsys, "--root", str(example_project), "status", "--json")
    data = json.loads(out)
    assert [p["key"] for p in data["people"]] == ["AB", "AI"]


def test_status_for_someone_who_owes_nothing(capsys, notes_project):
    code, out, _ = run(capsys, "--root", str(notes_project), "status")
    assert code == 0 and out.count("nothing") == 2


def test_template(capsys):
    code, out, _ = run(capsys, "checkpoint", "template")
    assert code == 0 and set(json.loads(out)) == set(DRAFT_KEYS)


def test_new_from_a_file_and_from_stdin(capsys, example_project, tmp_path, monkeypatch):
    root = str(example_project)
    draft = tmp_path / "draft.json"
    draft.write_text(json.dumps(DRAFT), encoding="utf-8")
    code, out, _ = run(capsys, "--root", root, "checkpoint", "new", "--as", "AI",
                       "--input", str(draft))
    assert code == 0
    assert out.strip() == "created checkpoints/2026-01-13-a (checkpoints/2026-01-13-a.md)"
    monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(DRAFT)))
    code, out, _ = run(capsys, "--root", root, "checkpoint", "new", "--as", "AI", "--json")
    assert code == 0 and json.loads(out)["item"]["id"] == "2026-01-13-b"
    monkeypatch.setattr(sys, "stdin", io.StringIO("{not json"))
    code, out, _ = run(capsys, "--root", root, "checkpoint", "new", "--as", "AI", "--json")
    assert code == 1 and "not valid JSON" in json.loads(out)["error"]
    code, _, err = run(capsys, "--root", root, "checkpoint", "new", "--as", "AI",
                       "--input", str(tmp_path / "missing.json"))
    assert code == 1 and "--input" in err


def test_show_and_list(capsys, example_project):
    root = str(example_project)
    code, out, _ = run(capsys, "--root", root, "checkpoint", "show")
    assert code == 0
    assert out.startswith(f"{LATEST}  Onset series extended\n")
    for needle in ("not acknowledged", "1. [proposed] Use the 1991–2020 mean",
                   "3. [approved AB 2026-01-12] Show the trend line",
                   "reviewer/03 (Results)", "evidence: docs/03-results.md, analysis@3f2a9c1",
                   "AB: send the station list"):
        assert needle in out, needle
    code, out, _ = run(capsys, "--root", root, "checkpoint", "show", "2026-01-10-a")
    assert "acknowledged by AB on 2026-01-11" in out
    assert "[approved AB 2026-01-11; applied AI 2026-01-12 — noted in the methods]" in out
    code, out, _ = run(capsys, "--root", root, "checkpoint", "show", "journal-2025-12-15",
                       "--json")
    assert json.loads(out)["history"] is True
    code, out, _ = run(capsys, "--root", root, "checkpoint", "list")
    lines = out.strip().split("\n")
    assert len(lines) == 5 and lines[0].startswith(LATEST)
    assert "[1 open thread, 2 pending decisions]" in lines[0]
    code, out, _ = run(capsys, "--root", root, "checkpoint", "list", "--json")
    assert [i["id"] for i in json.loads(out)][:2] == [LATEST, "2026-01-10-a"]


def test_ack_decide_and_applied(capsys, example_project):
    root = str(example_project)
    code, out, _ = run(capsys, "--root", root, "checkpoint", "show", "--json")
    stale = json.loads(out)["sha"]
    code, out, _ = run(capsys, "--root", root, "checkpoint", "ack", LATEST, "--as", "AB")
    assert code == 0 and out.strip() == f"acknowledged checkpoints/{LATEST}"
    code, _, err = run(capsys, "--root", root, "checkpoint", "decide", LATEST, "1", "--as", "AB",
                       "--verdict", "approved", "--sha", stale)
    assert code == 1 and "changed on disk" in err
    code, out, _ = run(capsys, "--root", root, "checkpoint", "decide", LATEST, "1", "--as", "AB",
                       "--verdict", "rejected", "--reason", "not yet", "--json")
    assert code == 0
    assert json.loads(out)["item"]["decisions"][0]["reason"] == "not yet"
    code, out, _ = run(capsys, "--root", root, "checkpoint", "applied", LATEST, "3", "--as",
                       "AI", "--note", "added the line")
    assert code == 0 and "decision 3" in out
    code, out, _ = run(capsys, "--root", root, "checkpoint", "applied", LATEST, "3", "--as",
                       "AI", "--json")
    assert code == 1 and "already applied" in json.loads(out)["error"]
    code, _, err = run(capsys, "--root", root, "checkpoint", "decide", LATEST, "2", "--as",
                       "AI", "--verdict", "approved")
    assert code == 1 and "role reviewer" in err


def test_json_errors_for_every_command(capsys, example_project, notes_project):
    root = str(example_project)
    for argv in (("checkpoint", "show", "2026-01-01-z", "--json"),
                 ("threads", "--waiting-on", "ZZ", "--json"),
                 ("reply", "reviewer/01#0", "--as", "ZZ", "--text", "x", "--json"),
                 ("comment", "reviewer/99", "--as", "AB", "--text", "x", "--json")):
        code, out, err = run(capsys, "--root", root, *argv)
        assert code == 1 and err == "", argv
        assert set(json.loads(out)) == {"error"}, argv
    code, out, _ = run(capsys, "--root", str(notes_project), "checkpoint", "list", "--json")
    assert code == 1 and "checkpoints" in json.loads(out)["error"]
    (notes_project / "lectern.toml").write_text("[people.AB\n", encoding="utf-8")
    code, out, _ = run(capsys, "--root", str(notes_project), "status", "--json")
    assert code == 1 and "error" in json.loads(out)


def test_checkpoint_without_a_subcommand_prints_help(capsys):
    code, out, _ = run(capsys, "checkpoint")
    assert code == 2 and "template" in out and "applied" in out
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_checkpoint_cli.py`
Expected: FAIL — argparse rejects the command (`invalid choice: 'status'` /
`'checkpoint'`, SystemExit 2).

- [ ] **Step 3: Implement the commands**

<!-- apply: edit src/lectern/cli.py -->
In `src/lectern/cli.py`, replace:

```python
def _utf8_stdio() -> None:
    for stream in (sys.stdout, sys.stderr):
```

with:

```python
def _utf8_stdio() -> None:
    for stream in (sys.stdin, sys.stdout, sys.stderr):
```

<!-- apply: edit src/lectern/cli.py -->
Replace:

```python
def cmd_init(args) -> int:
```

with:

```python
# -- status and checkpoints ---------------------------------------------------------------

DRAFT_TEMPLATE = {
    "title": "One line, at most 120 characters",
    "summary": "One to three lines of plain text.",
    "done": [{"text": "What was done.",
              "evidence": ["path/relative/to/the/project", "repo@0123abc", "module/item",
                           "https://example.org/page"]}],
    "decisions": [{"text": "A choice for the reviewer to approve or reject."}],
    "owes": [{"who": "<person key>", "what": "What they owe next."}],
    "touched": ["module/item"],
    "next": ["What the next session should start with."],
    "commits": [{"repo": "<repo name>", "sha": "0123abc", "subject": "The commit subject"}],
}
BADGE_WORDS = {"open-threads": ("open thread", "open threads"),
               "pending-decisions": ("pending decision", "pending decisions")}


def _dump(data) -> None:
    print(json.dumps(data, ensure_ascii=False, indent=2))


def cmd_status(args) -> int:
    from .status import status
    data = status(_ctx(args))
    if args.json:
        _dump(data)
        return 0
    for person in data["people"]:
        print(f"{person['key']}  {person['name']} ({person['role']})")
        if not person["owes"]:
            print("    nothing")
        for owe in person["owes"]:
            where = owe["address"] + (f", decision {owe['n']}" if "n" in owe else "")
            print(f"    {owe['what']}  ({where})")
    return 0


def _checkpoints(args):
    ctx = _ctx(args)
    return ctx.module("checkpoints")


def _read_draft(source: str):
    try:
        raw = (sys.stdin.read() if source == "-"
               else Path(source).read_text(encoding="utf-8-sig"))
    except OSError as exc:
        raise BadRequest(f"--input: cannot read {source} ({exc.strerror or exc})") from None
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise BadRequest(f"--input: not valid JSON ({exc})") from None


def _written(args, item: dict, message: str) -> int:
    if args.json:
        _dump({"item": item})
    else:
        print(message)
    return 0


def _sha_for(module, args) -> str:
    return args.sha if args.sha is not None else module.item(args.id)["sha"]


def format_checkpoint(item: dict) -> str:
    from .modules.checkpoints.records import Decision, marker
    if item["history"]:
        state = "history"
    elif item["acknowledged"]:
        state = (f"acknowledged by {item['acknowledged']['by']} on "
                 f"{item['acknowledged']['date']}")
    else:
        state = "not acknowledged"
    out = [f"{item['id']}  {item['title']}",
           f"date {item['date']}" + (f" · author {item['author']}" if item["author"] else "")
           + f" · {state}",
           f"source {item['source']} · sha {item['sha'][:12]}"]

    def section(name: str, lines: list) -> None:
        out.extend(["", name])
        out.extend(f"  {line}" for line in lines or ["none"])

    section("Summary", item["summary"].split("\n") if item["summary"] else [])
    section("Done", [d["text"] + (f"  [evidence: {', '.join(e['ref'] for e in d['evidence'])}]"
                                  if d["evidence"] else "") for d in item["done"]])
    section("Decisions", [f"{d['n']}. [{marker(Decision(**d))}] {d['text']}"
                          for d in item["decisions"]])
    section("Owes", [f"{o['who']}: {o['what']}" for o in item["owes"]])
    section("Touched", [t["address"] + (f" ({t['title']})" if t["title"] else "")
                        for t in item["touched"]])
    section("Next", item["next"])
    section("Commits", [f"{c['repo']} {c['sha']} {c['subject']}" for c in item["commits"]])
    return "\n".join(out)


def cmd_checkpoint_template(args) -> int:
    _dump(DRAFT_TEMPLATE)
    return 0


def cmd_checkpoint_new(args) -> int:
    module = _checkpoints(args)
    item = module.create(_read_draft(args.input), args.author)
    return _written(args, item, f"created {item['address']} ({item['source']})")


def cmd_checkpoint_show(args) -> int:
    item = _checkpoints(args).item(args.id)
    if args.json:
        _dump(item)
    else:
        print(format_checkpoint(item))
    return 0


def cmd_checkpoint_list(args) -> int:
    items = _checkpoints(args).items()
    if args.json:
        _dump(items)
        return 0
    if not items:
        print("no checkpoints")
    for s in items:
        badges = ", ".join(f"{b['count']} {BADGE_WORDS[b['kind']][b['count'] != 1]}"
                           for b in s["badges"] if b["kind"] in BADGE_WORDS)
        print(f"{s['id']}  {s['status']:<12}  {s['title']}" + (f"  [{badges}]" if badges else ""))
    return 0


def cmd_checkpoint_ack(args) -> int:
    module = _checkpoints(args)
    item = module.acknowledge(args.id, args.author, _sha_for(module, args))
    return _written(args, item, f"acknowledged {item['address']}")


def cmd_checkpoint_decide(args) -> int:
    module = _checkpoints(args)
    item = module.decide(args.id, args.n, args.verdict, args.author, _sha_for(module, args),
                         args.reason)
    return _written(args, item, f"{args.verdict} decision {args.n} of {item['address']}")


def cmd_checkpoint_applied(args) -> int:
    module = _checkpoints(args)
    item = module.mark_applied(args.id, args.n, args.author, _sha_for(module, args), args.note)
    return _written(args, item, f"marked decision {args.n} of {item['address']} applied")


def _add_checkpoint_parser(sub) -> None:
    sha_help = ("the sha from `checkpoint show --json` (recommended for agents): used instead of "
                "a fresh read, so a record that changed since is refused with 409")
    cp = sub.add_parser("checkpoint", help="write, read and review checkpoint records")
    csub = cp.add_subparsers(dest="checkpoint_command")

    def help_and_fail(_args) -> int:
        cp.print_help()
        return 2
    cp.set_defaults(func=help_and_fail)

    p = csub.add_parser("template", help="print a draft JSON skeleton")
    p.set_defaults(func=cmd_checkpoint_template)

    p = csub.add_parser("new", help="write a new checkpoint record from a draft")
    p.add_argument("--as", dest="author", required=True, help="speaker key from [people]")
    p.add_argument("--input", default="-", help="the draft JSON file, or - for stdin (default)")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_checkpoint_new)

    p = csub.add_parser("show", help="one checkpoint (default: the latest)")
    p.add_argument("id", nargs="?", default="latest", help="a checkpoint id, or latest")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_checkpoint_show)

    p = csub.add_parser("list", help="every checkpoint, newest first")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_checkpoint_list)

    p = csub.add_parser("ack", help="acknowledge a checkpoint (the reviewer's act)")
    p.add_argument("id")
    p.add_argument("--as", dest="author", required=True)
    p.add_argument("--sha", help=sha_help)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_checkpoint_ack)

    p = csub.add_parser("decide", help="approve or reject a proposed decision (the reviewer's act)")
    p.add_argument("id")
    p.add_argument("n", type=int, help="the decision's number (1 = first)")
    p.add_argument("--as", dest="author", required=True)
    p.add_argument("--verdict", choices=("approved", "rejected"), required=True)
    p.add_argument("--reason")
    p.add_argument("--sha", help=sha_help)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_checkpoint_decide)

    p = csub.add_parser("applied", help="mark an approved decision as carried out (an agent's act)")
    p.add_argument("id")
    p.add_argument("n", type=int, help="the decision's number (1 = first)")
    p.add_argument("--as", dest="author", required=True)
    p.add_argument("--note", help="what you did")
    p.add_argument("--sha", help=sha_help)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_checkpoint_applied)


def cmd_init(args) -> int:
```

<!-- apply: edit src/lectern/cli.py -->
Register the new commands: replace

```python
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_comment)
    return parser
```

with:

```python
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_comment)

    p = sub.add_parser("status", help="who owes what: threads, decisions, declared owes")
    p.add_argument("--json", action="store_true", help="print the API's JSON")
    p.set_defaults(func=cmd_status)

    _add_checkpoint_parser(sub)
    return parser
```

<!-- apply: edit src/lectern/cli.py -->
Print errors as JSON under `--json`: replace

```python
    except LecternError as exc:
        print(f"{NAME}: {exc}", file=sys.stderr)
        return 1
```

with:

```python
    except LecternError as exc:
        if getattr(args, "json", False):
            print(json.dumps({"error": str(exc)}, ensure_ascii=False))
        else:
            print(f"{NAME}: {exc}", file=sys.stderr)
        return 1
```

- [ ] **Step 4: Run the tests to verify they pass**

Run: `python -m pytest tests/test_checkpoint_cli.py tests/test_cli.py`
Expected: PASS (all tests; `tests/test_cli.py` is unchanged and still passes — its error
checks run without `--json`).

- [ ] **Step 5: Run the whole suite**

Run: `python -m pytest`
Expected: PASS (no failures).

- [ ] **Step 6: Commit**

```bash
cd <lectern-repo>
git add src/lectern/cli.py tests/test_checkpoint_cli.py
git commit -m "CLI: status, the checkpoint commands, and JSON errors under --json

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 7: The agent guide, the starter config and the reference docs

`LECTERN.md` gains the checkpoint parts only when the module is enabled: two session-start
steps, the new commands, and two actions ("Apply approved decisions", "Checkpoint"). A new
project gets the checkpoints module from `lectern init`. `docs/api.md`, `README.md`,
`AGENTS.md` and the backlog catch up with Tasks 1–6.

**Files:**
- Create: `src/lectern/templates/agent-guide-checkpoints.md`
- Modify: `src/lectern/templates/agent-guide.md`, `src/lectern/templates/config.toml`, `src/lectern/guide.py`, `docs/api.md`, `README.md`, `AGENTS.md`, `docs/backlog.md`
- Test: `tests/test_init.py`

**Interfaces:**
- Consumes: `CheckpointsModule.records_dir` (Task 3); the commands of Task 6.
- Produces:
  - `guide.render_agent_guide(ctx)` fills three new placeholders in `templates/agent-guide.md`: `{{session_checkpoints}}`, `{{checkpoint_commands}}`, `{{checkpoint_actions}}` — all empty strings when `checkpoints` is not an enabled module, so the guide of a project without it is byte-identical to P1's.
  - "Where things live" gains a `<Module title>: records` row for any module with a string `records_dir` attribute.
  - The starter config (`lectern init`) enables `[modules.checkpoints]` (`dir = "checkpoints"`) before `[modules.reviewer]`.

- [ ] **Step 1: Write the failing tests**

<!-- apply: edit tests/test_init.py -->
In `tests/test_init.py`, replace:

```python
    ctx = load_context(project)
    assert list(ctx.modules) == ["reviewer"]
    assert check_project(ctx) == []
    guide = (project / "LECTERN.md").read_text(encoding="utf-8")
    assert "python -m lectern threads --waiting-on AI" in guide
    assert "reviews/reviewer/{item}.md" in guide
```

with:

```python
    ctx = load_context(project)
    assert list(ctx.modules) == ["checkpoints", "reviewer"]
    assert check_project(ctx) == []
    guide = (project / "LECTERN.md").read_text(encoding="utf-8")
    assert "python -m lectern threads --waiting-on AI" in guide
    assert "reviews/reviewer/{item}.md" in guide
    assert "python -m lectern checkpoint show latest" in guide and "### Checkpoint\n" in guide
```

<!-- apply: edit tests/test_init.py -->
Replace:

```python
                     "lectern threads --json", "protects", "overwriting a hand edit",
                     "stale editor buffer", "gitignore"):
        assert expected in guide, expected
```

with:

```python
                     "lectern threads --json", "protects", "overwriting a hand edit",
                     "stale editor buffer", "gitignore",
                     "| Checkpoints: records | `checkpoints/` |",
                     "`checkpoints/{item}-review.md`",
                     "3. `python -m lectern status`: what you owe",
                     "4. `python -m lectern checkpoint show latest`",
                     "| `python -m lectern checkpoint new --as AI --input draft.json` |",
                     "### Apply approved decisions", "### Checkpoint\n",
                     "checkpoint applied <id> <n> --as AI",
                     "| `python -m lectern checkpoint ack …, checkpoint decide …` | the reviewer's acts",
                     "is not evidence", "Do not stop to ask", "\"by\": \"AB\"",
                     "Checkpoint complete — review it on the home page"):
        assert expected in guide, expected
```

<!-- apply: append tests/test_init.py -->
and append this test at the end of the file (after two blank lines):

```python
def test_agent_guide_has_no_checkpoint_parts_without_the_module(notes_project):
    guide = render_agent_guide(load_context(notes_project))
    for absent in ("checkpoint", "Checkpoint", "lectern status", "records |"):
        assert absent not in guide, absent
    assert "to see what you owe.\n\n### Reply to waiting threads" in guide
    assert "| start a thread |\n\n**Pass `--sha`**" in guide
    assert guide.endswith("under one of the file roots.\n")
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_init.py`
Expected: FAIL — `test_init_in_an_empty_directory` (`['reviewer'] != ['checkpoints', 'reviewer']`) and `test_guide_is_generated_from_an_existing_config` (`| Checkpoints: records | ...` missing).

- [ ] **Step 3: Add the checkpoint placeholders to the guide template**

<!-- apply: edit src/lectern/templates/agent-guide.md -->
In `src/lectern/templates/agent-guide.md`, replace:

```markdown
| `python -m {{name}} comment reviewer/<id> --as {{agent}} --text "…" --sha <sha> [--pid P --quote Q]` | start a thread |

**Pass `--sha`** (the value `threads --json` just gave you for that target) on `reply` and
```

with:

```markdown
| `python -m {{name}} comment reviewer/<id> --as {{agent}} --text "…" --sha <sha> [--pid P --quote Q]` | start a thread |
{{checkpoint_commands}}
**Pass `--sha`** (the value `threads --json` just gave you for that target) on `reply` and
```

<!-- apply: edit src/lectern/templates/agent-guide.md -->
Replace:

```markdown
2. `python -m {{name}} threads --waiting-on {{agent}}` to see what you owe.

### Reply to waiting threads
```

with:

```markdown
2. `python -m {{name}} threads --waiting-on {{agent}}` to see what you owe.
{{session_checkpoints}}
### Reply to waiting threads
```

<!-- apply: edit src/lectern/templates/agent-guide.md -->
Replace the last line of the file:

```markdown
2. Reference it from the document's figure list by a path under one of the file roots.
```

with:

```markdown
2. Reference it from the document's figure list by a path under one of the file roots.
{{checkpoint_actions}}
```

(With an empty replacement this leaves one blank line at the end; `render_agent_guide`
trims trailing blank lines, so a guide without the module ends `…file roots.\n` exactly as
before.)

- [ ] **Step 4: Create the checkpoint actions template**

<!-- apply: write src/lectern/templates/agent-guide-checkpoints.md -->
`src/lectern/templates/agent-guide-checkpoints.md` (starts with a blank line; it is appended
after the last action):

````markdown

### Apply approved decisions

Trigger: `python -m {{name}} status` lists an `Apply:` item for you.

1. Carry out the decision. The status line names the checkpoint and the decision number;
   `python -m {{name}} checkpoint show <id>` has the full record.
2. `python -m {{name}} checkpoint applied <id> <n> --as {{agent}} --note "<what you did>" --sha <sha>`
   (the sha from `checkpoint show <id> --json`).

### Checkpoint

Trigger: the end of a working session, or when the reviewer asks for one.

1. Bring the project's own state files up to date.
2. Commit the session's work in each repository you touched.
3. Write the draft (`python -m {{name}} checkpoint template` prints the skeleton), then run
   `python -m {{name}} checkpoint new --as {{agent}} --input draft.json`. The record is written
   to `{{records}}/`; a draft with problems is refused with every problem listed.
   - Every Done item cites evidence you read yourself this session: a file, a commit
     (`repo@sha`) or an address (`module/item`). **A subagent's report that something passed
     or was verified is not evidence;** cite the file or output it verified. A number cites
     the file it was read from.
   - A decision the reviewer has not approved is `proposed`. Record one as approved
     (`"state": "approved", "by": "{{reviewer}}"`) only if the reviewer approved it in this
     session.
4. Commit the record, and push if the project keeps a remote. **Do not stop to ask.** The
   reviewer reviews the committed checkpoint afterwards, and a revert is the safety net.
5. End with one line: *"Checkpoint complete — review it on the home page (checkpoint `<id>`,
   dated `<date>`). Say now if you have feedback or decisions; otherwise this session is
   closed."*
````

- [ ] **Step 5: Render the parts in `guide.py`**

<!-- apply: edit src/lectern/guide.py -->
In `src/lectern/guide.py`, replace:

```python
def render_agent_guide(ctx) -> str:
    cfg = ctx.config
    agents = [p for p in cfg.people.values() if p.role == "agent"]
    agent = agents[0].key if agents else "AGENT"
```

with:

```python
CHECKPOINT_COMMANDS = (
    ("status", "who owes what: threads, decisions to make or apply, declared owes"),
    ("checkpoint show latest", "the latest checkpoint (`--json` for the item and its sha)"),
    ("checkpoint list", "every checkpoint, newest first"),
    ("checkpoint template", "print a draft skeleton (JSON)"),
    ("checkpoint new --as {agent} --input draft.json", "write a checkpoint record from a draft"),
    ('checkpoint applied <id> <n> --as {agent} --note "…" --sha <sha>',
     "mark approved decision `n` of a checkpoint as carried out"),
    ("checkpoint ack …, checkpoint decide …", "the reviewer's acts (acknowledge; approve or "
                                              "reject); an agent never runs them"),
)


def _checkpoint_parts(ctx, agent: str) -> dict:
    """The guide's checkpoint text; empty strings when the module is not enabled."""
    module = ctx.modules.get("checkpoints")
    if module is None:
        return {"session": "", "commands": "", "actions": ""}
    session = (f"3. `python -m {NAME} status`: what you owe, including approved decisions to "
               "apply.\n"
               f"4. `python -m {NAME} checkpoint show latest`: where the last session left "
               "off.\n")
    commands = "".join(f"| `python -m {NAME} {cmd.format(agent=agent)}` | {does} |\n"
                       for cmd, does in CHECKPOINT_COMMANDS)
    actions = (_template("agent-guide-checkpoints.md")
               .replace("{{name}}", NAME)
               .replace("{{agent}}", agent)
               .replace("{{reviewer}}", ctx.config.reviewer.key)
               .replace("{{records}}", getattr(module, "records_dir", None) or "checkpoints"))
    return {"session": session, "commands": commands, "actions": actions}


def render_agent_guide(ctx) -> str:
    cfg = ctx.config
    agents = [p for p in cfg.people.values() if p.role == "agent"]
    agent = agents[0].key if agents else "AGENT"
    parts = _checkpoint_parts(ctx, agent)
```

<!-- apply: edit src/lectern/guide.py -->
Replace:

```python
        documents = module.options.get("documents")
        if isinstance(documents, str):
            rows.append(f"| {module.title}: documents | `{documents}` |")
```

with:

```python
        documents = module.options.get("documents")
        if isinstance(documents, str):
            rows.append(f"| {module.title}: documents | `{documents}` |")
        records = getattr(module, "records_dir", None)
        if isinstance(records, str):
            rows.append(f"| {module.title}: records | `{records}/` |")
```

<!-- apply: edit src/lectern/guide.py -->
Replace the final `return` of `render_agent_guide`:

```python
    return (_template("agent-guide.md")
            .replace("{{name}}", NAME)
            .replace("{{title}}", cfg.title)
            .replace("{{people}}", people)
            .replace("{{files}}", "\n".join(rows))
            .replace("{{reviewer}}", cfg.reviewer.key)
            .replace("{{agent}}", agent))
```

with:

```python
    text = (_template("agent-guide.md")
            .replace("{{session_checkpoints}}", parts["session"])
            .replace("{{checkpoint_commands}}", parts["commands"])
            .replace("{{checkpoint_actions}}", parts["actions"])
            .replace("{{name}}", NAME)
            .replace("{{title}}", cfg.title)
            .replace("{{people}}", people)
            .replace("{{files}}", "\n".join(rows))
            .replace("{{reviewer}}", cfg.reviewer.key)
            .replace("{{agent}}", agent))
    # An empty {{checkpoint_actions}} on the template's last line leaves a blank line behind.
    return text.rstrip("\n") + "\n"
```

- [ ] **Step 6: Enable the module in the starter config**

<!-- apply: edit src/lectern/templates/config.toml -->
In `src/lectern/templates/config.toml`, replace:

```toml
[modules.reviewer]
enabled = true
reader = "markdown-documents"
```

with:

```toml
# Checkpoints: one record per working session; the latest one opens the home page.
# (Modules appear in the navigation, and on the home page, in the order listed here.)
[modules.checkpoints]
enabled = true
dir = "checkpoints"

[modules.reviewer]
enabled = true
reader = "markdown-documents"
```

- [ ] **Step 7: Run the tests to verify they pass**

Run: `python -m pytest tests/test_init.py`
Expected: PASS (all tests).

- [ ] **Step 8: Update the reference docs**

<!-- apply: edit docs/api.md -->
In `docs/api.md`, replace:

```markdown
| 409 | the thread file changed since you read its sha; nothing was written |
```

with:

```markdown
| 409 | the file (thread file or checkpoint record) changed since you read its sha; nothing was written |
```

<!-- apply: edit docs/api.md -->
Replace:

```markdown
| `GET /api/project` | `{name, title, reviewer, people: [{key, name, role}], modules: [{name, title}]}` |
```

with:

```markdown
| `GET /api/project` | `{name, title, reviewer, people: [{key, name, role}], modules: [{name, title}]}` |
| `GET /api/status` | who owes what: `{people: [{key, name, role, owes: [{kind, what, address, count?, n?}]}]}` |
| `GET /api/home` | `{status, cards: [card]}`: the status above plus one card per enabled module that has one, in nav order |
```

<!-- apply: edit docs/api.md -->
Replace:

```markdown
An anchor is `{pid, quote, prefix, suffix}`; `quote: ""` anchors the whole block.
```

with:

````markdown
An anchor is `{pid, quote, prefix, suffix}`; `quote: ""` anchors the whole block.

## Who owes what

`owes` entries, per person in `[people]` order: first `{kind: "threads", what: "<n> threads on
<item title>", address, count}` for every item with open threads waiting on them; then each
enabled module's own entries. The checkpoints module adds `{kind: "decide", n}` (a proposed
decision, owed by the reviewer), `{kind: "apply", n}` (an approved decision not yet applied,
owed by every agent) and `{kind: "declared"}` (the latest record's Owes lines).

## Checkpoints

One markdown record per checkpoint, `<dir>/<YYYY-MM-DD-letter>.md` (format:
`docs/specs/2026-09-26-p2-checkpoints-design.md` §2). `GET /api/checkpoints/items` lists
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
````

<!-- apply: edit docs/api.md -->
Replace:

```markdown
| `lectern comment ADDRESS --as P --text T [--pid PID [--quote Q]] [--header H] [--sha SHA] [--json]` | start a thread |
```

with:

```markdown
| `lectern comment ADDRESS --as P --text T [--pid PID [--quote Q]] [--header H] [--sha SHA] [--json]` | start a thread |
| `lectern status [--json]` | who owes what (`--json`: the `/api/status` object) |
| `lectern checkpoint template` | print a draft JSON skeleton |
| `lectern checkpoint new --as P [--input FILE\|-] [--json]` | write a record from a draft (stdin by default) |
| `lectern checkpoint show [ID\|latest] [--json]` | one checkpoint (default: the latest) |
| `lectern checkpoint list [--json]` | every checkpoint, newest first |
| `lectern checkpoint ack ID --as P [--sha S] [--json]` | acknowledge (reviewer) |
| `lectern checkpoint decide ID N --as P --verdict approved\|rejected [--reason R] [--sha S] [--json]` | approve or reject decision N (reviewer) |
| `lectern checkpoint applied ID N --as P [--note T] [--sha S] [--json]` | mark decision N carried out (agent) |

With `--json`, a command's error is printed to stdout as `{"error": "message"}` (exit code 1);
without it, errors go to stderr.
```

<!-- apply: edit docs/api.md -->
Replace:

```markdown
`--sha` is optional on both `reply` and `comment`: without it, the CLI does a fresh read of the
```

with:

```markdown
`--sha` is optional on `reply`, `comment` and the checkpoint writes (`ack`, `decide`,
`applied`; there the sha is the record's, from `checkpoint show --json`): without it, the CLI
does a fresh read of the
```

<!-- apply: edit README.md -->
In `README.md`, replace:

```markdown
A local web workspace for a research project run by one human with one or more AI agents. The
human reads the project's documents in a browser and comments on them; agents read and answer the
same threads through the CLI, the HTTP API or the files.
```

with:

```markdown
A local web workspace for a research project run by one human with one or more AI agents. The
human reads the project's documents in a browser and comments on them; agents read and answer the
same threads through the CLI, the HTTP API or the files.

At the end of a session an agent writes a checkpoint record (`lectern checkpoint new`); the home
page opens on the latest one, with who owes what. The human reads it, comments on any line,
acknowledges it and approves or rejects each proposed decision; `lectern status` tells an agent
what it owes as a result.
```

<!-- apply: edit AGENTS.md -->
In `AGENTS.md`, replace:

```markdown
- `src/lectern/` — the package. `config.py`, `plugins.py`, `context.py`, `address.py`,
  `safewrite.py`, `threads/` (thread format, anchors, store, service), `http/` (server + routes),
  `cli.py`, `check.py`, `guide.py`, `templates/`, `modules/` (one package per module), `web/`
  (shell, API client, thread panel, anchors mirror, theme, vendored KaTeX).
```

with:

```markdown
- `src/lectern/` — the package. `config.py`, `plugins.py`, `context.py`, `address.py`,
  `safewrite.py`, `threads/` (thread format, anchors, store, service), `status.py` (who owes
  what, home cards), `http/` (server + routes), `cli.py`, `check.py`, `guide.py`, `templates/`,
  `modules/` (one package per module: `reviewer/`, `checkpoints/`), `web/` (shell, API client,
  thread panel, anchors mirror, theme, vendored KaTeX).
```

<!-- apply: edit AGENTS.md -->
Replace:

```markdown
- Module: subclass `modules.base.Module`, decorate with `@module`, set `name`, `title`,
  `default_enabled`, `static_dir` (holding `view.js`), implement `items()` and `item(id)`.
```

with:

```markdown
- Module: subclass `modules.base.Module`, decorate with `@module`, set `name`, `title`,
  `default_enabled`, `static_dir` (holding `view.js`), implement `items()` and `item(id)`.
  Optional: `owes()` (entries for `lectern status`), `home_card()` (a card for the home page),
  `routes()`, `check()`. The name `home` is reserved.
- Dates written into records come from `modules/checkpoints/records.today()`; tests patch it.
```

<!-- apply: edit docs/backlog.md -->
In `docs/backlog.md`, replace:

```markdown
- CLI errors are plain text even under `--json`; agents may want JSON errors (revisit in P2).
- `init` branch "config absent, guide present" is untested.
```

with:

```markdown
- `init` branch "config absent, guide present" is untested.
```

- [ ] **Step 9: Run the whole suite**

Run: `python -m pytest`
Expected: PASS (no failures).

- [ ] **Step 10: Commit**

```bash
cd <lectern-repo>
git add src/lectern/templates src/lectern/guide.py docs/api.md README.md AGENTS.md docs/backlog.md tests/test_init.py
git commit -m "Agent guide: status and the checkpoint actions; init enables checkpoints; docs

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 8: Web core — shared text layer, the home route and `ctx.refresh()`

Moves the reviewer's `text.js` into `web/` (both views use it; no behaviour change), makes
`#/` the home page with a first nav entry "Home", gives views a `ctx.refresh()` that re-renders
the current route in place, and adds the core home view. A card whose module has no
`homeCard` export (the reviewer; until Task 9, also the checkpoints module) is drawn from its
generic `rows`.

**Files:**
- Move: `src/lectern/modules/reviewer/static/text.js` → `src/lectern/web/text.js`
- Modify: `src/lectern/web/text.js` (import path, header comment), `src/lectern/modules/reviewer/static/view.js` (import path), `src/lectern/web/shell.js`, `src/lectern/web/theme.css`, `AGENTS.md`
- Create: `src/lectern/web/home.js`
- Modify tests: `tests/jsharness.py` (stage every module's static JS), `tests/test_web_reviewer.py` (import `./web/text.js`), `tests/test_web_shell.py`

**Interfaces:**
- Consumes: `GET /api/home` (Task 4); `web/anchors.js` (`NO_POSITION`); the shell's `ctx` (`api`, `link`, `panel`, `renderMath`, `toast`, `storageKey`, `imagesSettled`).
- Produces:
  - `web/text.js` (was `modules/reviewer/static/text.js`), unchanged exports: `blockText(el)`, `rangeFor(el, start, end)`, `offsetsFromRange(info, range)`, `sectionBlocks(sectionEl)`, `anchorFromSelection(sel)`. Imported as `../../web/text.js` from a module's `static/`.
  - Shell: route `#/` (and `#/home`) renders `/web/home.js`; nav gets a first link `a[data-module="home"][href="#/"]` "Home"; `ctx.refresh() -> Promise` saves pane positions and re-renders the current route (view + thread panel).
  - `web/home.js`: default export `home` (the view contract: `render(el, route, ctx)`, `threadTargets(route)`, `locate(anchor, address)`, `orderKey(thread, loc)`, `selectionAnchor()`, `reveal(address)`, plus `hooks: []` — the objects `homeCard` returned — and `hookFor(address)`); named exports `renderStatus(el, status, ctx)` and `renderRows(el, card, ctx)`.
  - `homeCard` contract for module views: a module's `view.js` may export `async homeCard(el, card, ctx)` that fills `el` (a `section.card[data-module]`) and returns hooks `{threadTargets, locate, orderKey, selectionAnchor, reveal}` or `null`.
  - Home DOM: `div.home[data-scroll-key="home"][data-primary-pane]` > `section.card.home-main[data-module]` (the first card) + `div.home-grid` > `section.card.status-card` (`h2.card-title` "Who owes what", `div.owes-cols` > `div.owes-col[data-person]` > `h3` + `ul.owes-list` > `li[data-kind][data-n?] > a[href]`, or `p.owes-none`) + one `section.card[data-module]` per remaining card (generic: `h2.card-title` + `ul.card-rows` > `li` > `a.row-label` + `span.row-detail` + `span.count[data-kind]`).

- [ ] **Step 1: Write the failing tests**

<!-- apply: edit tests/test_web_reviewer.py -->
In `tests/test_web_reviewer.py`, replace:

```python
const { blockText } = await import("./modules/reviewer/text.js");
```

with:

```python
const { blockText } = await import("./web/text.js");
```

<!-- apply: edit tests/test_web_reviewer.py -->
Replace:

```python
const { anchorFromSelection } = await import("./modules/reviewer/text.js");
```

with:

```python
const { anchorFromSelection } = await import("./web/text.js");
```

<!-- apply: edit tests/test_web_reviewer.py -->
Replace:

```python
        for name, ctype in (("view.js", "text/javascript"), ("text.js", "text/javascript"),
                            ("view.css", "text/css")):
            status, headers, _ = raw_request(port, "GET", "/modules/reviewer/" + name)
            assert status == 200 and headers["Content-Type"].startswith(ctype)
```

with:

```python
        for name, ctype in (("view.js", "text/javascript"), ("view.css", "text/css")):
            status, headers, _ = raw_request(port, "GET", "/modules/reviewer/" + name)
            assert status == 200 and headers["Content-Type"].startswith(ctype)
        assert raw_request(port, "GET", "/modules/reviewer/text.js")[0] == 404
        status, headers, _ = raw_request(port, "GET", "/web/text.js")
        assert status == 200 and headers["Content-Type"].startswith("text/javascript")
```

<!-- apply: append tests/test_web_shell.py -->
Append to `tests/test_web_shell.py` (after two blank lines):

```python
HOME_HOOKS = """
const home = (await import("./web/home.js")).default;
const calls = [];
const a = {
  threadTargets: () => [{ address: "checkpoints/x", title: "X" }],
  locate: (anchor, address) => ({ status: "exact", target: "a:" + address }),
  orderKey: () => [1, 2],
  selectionAnchor: () => null,
  reveal: (address) => calls.push("a:" + address),
};
const b = {
  threadTargets: () => [{ address: "other/y", title: "Y" }],
  selectionAnchor: () => ({ target: { address: "other/y" } }),
};
home.hooks = [a, b];
const out = {
  targets: home.threadTargets({}),
  locateA: home.locate({}, "checkpoints/x"),
  locateB: home.locate({}, "other/y"),
  locateNone: home.locate({}, "nope/z"),
  orderA: home.orderKey({ address: "checkpoints/x" }, null),
  orderB: home.orderKey({ address: "other/y" }, null),
  orderRestored: home.orderKey({ anchor: {} }, null),
  selection: home.selectionAnchor(),
};
home.reveal("checkpoints/x");
home.reveal("other/y");
out.calls = calls;
process.stdout.write(JSON.stringify(out));
"""


def test_home_merges_the_card_hooks(tmp_path):
    out = run_node(tmp_path, HOME_HOOKS)
    assert out["targets"] == [{"address": "checkpoints/x", "title": "X"},
                              {"address": "other/y", "title": "Y"}]
    assert out["locateA"] == {"status": "exact", "target": "a:checkpoints/x"}
    assert out["locateB"] is None and out["locateNone"] is None
    assert out["orderA"] == [1, 2]
    assert out["orderB"] == [None, 0]            # NO_POSITION: [Infinity, 0]
    assert out["orderRestored"] == [1, 2]        # a restored draft has no address
    assert out["selection"] == {"target": {"address": "other/y"}}
    assert out["calls"] == ["a:checkpoints/x"]


def test_shell_routes_home_and_offers_refresh():
    js = (WEB / "shell.js").read_text(encoding="utf-8")
    assert '"/web/home.js"' in js and "refresh" in js
    assert '{ name: "home", title: "Home" }' in js
    home = (WEB / "home.js").read_text(encoding="utf-8")
    for member in ("async render(", "threadTargets(", "locate(", "orderKey(",
                   "selectionAnchor(", "reveal(", "homeCard", "Who owes what",
                   "export default home"):
        assert member in home, member
    css = (WEB / "theme.css").read_text(encoding="utf-8")
    assert "overflow-y: auto" in rule(css, ".home") and ".home-grid" in css


def test_home_and_text_are_served(example_project):
    ctx = load_context(example_project)
    with running_server(ctx) as port:
        for path in ("/web/home.js", "/web/text.js"):
            status, headers, _ = raw_request(port, "GET", path)
            assert status == 200 and headers["Content-Type"].startswith("text/javascript")
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_web_shell.py tests/test_web_reviewer.py`
Expected: FAIL — node cannot import `./web/text.js` or `./web/home.js` (ERR_MODULE_NOT_FOUND), and `/web/text.js` answers 404.

- [ ] **Step 3: Stage every module's static JS for Node**

<!-- apply: edit tests/jsharness.py -->
In `tests/jsharness.py`, replace:

```python
The JS is copied into a temp tree that mirrors the server's URL layout (web/...,
modules/reviewer/...) with a package.json marking .js files as ES modules, so the modules'
```

with:

```python
The JS is copied into a temp tree that mirrors the server's URL layout (web/...,
modules/<name>/...) with a package.json marking .js files as ES modules, so the modules'
```

<!-- apply: edit tests/jsharness.py -->
Replace:

```python
    if REVIEWER_STATIC.is_dir():
        dest = tmp / "modules" / "reviewer"
        dest.mkdir(parents=True, exist_ok=True)
        for f in REVIEWER_STATIC.glob("*.js"):
            shutil.copy(f, dest / f.name)
```

with:

```python
    for static in sorted((PKG / "modules").glob("*/static")):
        dest = tmp / "modules" / static.parent.name
        dest.mkdir(parents=True, exist_ok=True)
        for f in static.glob("*.js"):
            shutil.copy(f, dest / f.name)
```

- [ ] **Step 4: Move `text.js` into `web/`**

<!-- apply: move src/lectern/modules/reviewer/static/text.js src/lectern/web/text.js -->
```bash
cd <lectern-repo>
git mv src/lectern/modules/reviewer/static/text.js src/lectern/web/text.js
```

<!-- apply: edit src/lectern/web/text.js -->
In `src/lectern/web/text.js`, replace:

```js
/* DOM <-> plain text for the reviewer's text blocks. Offsets are computed over exactly the
   text the server's Block.text holds: the block's text nodes, excluding math. span.math is
   skipped whole (rendered or not), and so are .katex-mathml and any aria-hidden subtree, as
   defence in depth should the KaTeX output option ever change. */
import { makeAnchor, pidOrdinal } from "../../web/anchors.js";
```

with:

```js
/* DOM <-> plain text for commentable text blocks (the reviewer's documents, checkpoint
   records). Offsets are computed over exactly the text the server's block `text` holds: the
   block's text nodes, excluding math. span.math is skipped whole (rendered or not), and so
   are .katex-mathml and any aria-hidden subtree, as defence in depth should the KaTeX output
   option ever change. */
import { makeAnchor, pidOrdinal } from "./anchors.js";
```

<!-- apply: edit src/lectern/modules/reviewer/static/view.js -->
In `src/lectern/modules/reviewer/static/view.js`, replace:

```js
import { anchorFromSelection, rangeFor, sectionBlocks } from "./text.js";
```

with:

```js
import { anchorFromSelection, rangeFor, sectionBlocks } from "../../web/text.js";
```

- [ ] **Step 5: The shell — home route, Home nav entry, `ctx.refresh()`**

<!-- apply: edit src/lectern/web/shell.js -->
In `src/lectern/web/shell.js`, replace:

```js
/* The browser shell: project header, module navigation, hash router (#/module/item),
   pane positions across reloads. A module's view is loaded from /modules/<name>/view.js
   and the shared thread panel is shown beside it. */
```

with:

```js
/* The browser shell: project header, module navigation, hash router (#/module/item; #/ is
   the home page), pane positions across reloads. A module's view is loaded from
   /modules/<name>/view.js, the home view from /web/home.js, and the shared thread panel is
   shown beside it. */
```

<!-- apply: edit src/lectern/web/shell.js -->
Replace:

```js
function makeCtx() {
  return {
    api, panel, toast, renderMath, imagesSettled,
    project: state.project,
    link: (address) => "#/" + address,
    storageKey,
  };
}
```

with:

```js
function makeCtx() {
  return {
    api, panel, toast, renderMath, imagesSettled,
    project: state.project,
    link: (address) => "#/" + address,
    storageKey,
    refresh,
  };
}

/* Re-render the current route in place, e.g. after a write: pane positions are kept, and
   typed thread drafts survive because the panel persists them. */
function refresh() {
  savePanes();
  return show(parseRoute(location.hash)).catch(fail);
}
```

<!-- apply: edit src/lectern/web/shell.js -->
Replace:

```js
  const modules = state.project.modules;
  if (!route.module) {
    if (modules.length) { location.replace("#/" + modules[0].name); return; }
    return finish("No modules are enabled in this project.");
  }
  if (!modules.some((m) => m.name === route.module)) {
    return finish("No module named “" + route.module + "” is enabled.");
  }
  document.querySelectorAll(".modnav a").forEach((a) => {
    a.classList.toggle("here", a.dataset.module === route.module);
  });
  const view = (await import("/modules/" + route.module + "/view.js")).default;
```

with:

```js
  const modules = state.project.modules;
  const name = route.module || "home";
  if (name !== "home" && !modules.some((m) => m.name === name)) {
    return finish("No module named “" + name + "” is enabled.");
  }
  document.querySelectorAll(".modnav a").forEach((a) => {
    a.classList.toggle("here", a.dataset.module === name);
  });
  const url = name === "home" ? "/web/home.js" : "/modules/" + name + "/view.js";
  const view = (await import(url)).default;
```

<!-- apply: edit src/lectern/web/shell.js -->
Replace:

```js
  const nav = document.querySelector(".modnav");
  state.project.modules.forEach((m) => {
    const a = document.createElement("a");
    a.href = "#/" + m.name;
```

with:

```js
  const nav = document.querySelector(".modnav");
  [{ name: "home", title: "Home" }].concat(state.project.modules).forEach((m) => {
    const a = document.createElement("a");
    a.href = m.name === "home" ? "#/" : "#/" + m.name;
```

- [ ] **Step 6: The home view**

<!-- apply: write src/lectern/web/home.js -->
`src/lectern/web/home.js`:

```js
/* The home page (core). The first card is drawn full width; below it, a grid of the status
   panel ("Who owes what", one column per person) and the remaining cards. Cards come from
   GET /api/home in nav order. A module whose view.js exports homeCard(el, card, ctx) draws
   its own card and may return thread-panel hooks {threadTargets, locate, orderKey,
   selectionAnchor, reveal}; this view merges them, so such a card keeps anchored comments and
   click-sync here too. Any other card is drawn from its generic `rows`. */
import { NO_POSITION } from "./anchors.js";

function h(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

const BADGE_TITLES = { "open-threads": "open threads", "pending-decisions": "decisions to make" };

function badgeEls(badges) {
  return (badges || []).filter((b) => b.count).map((b) => {
    const span = h("span", "count", String(b.count));
    span.dataset.kind = b.kind;
    span.title = BADGE_TITLES[b.kind] || b.kind;
    return span;
  });
}

/* The generic card: a title and one linked row per item. */
export function renderRows(el, card, ctx) {
  el.appendChild(h("h2", "card-title", card.title));
  const rows = card.rows || [];
  if (!rows.length) {
    el.appendChild(h("p", "card-empty", "Nothing here yet."));
    return;
  }
  const list = h("ul", "card-rows");
  for (const row of rows) {
    const li = h("li");
    const a = h("a", "row-label", row.label);
    a.href = ctx.link(row.address);
    li.appendChild(a);
    if (row.detail) li.appendChild(h("span", "row-detail", row.detail));
    li.append(...badgeEls(row.badges));
    list.appendChild(li);
  }
  el.appendChild(list);
}

/* "Who owes what": one column per person, each owed thing linking to its item. */
export function renderStatus(el, status, ctx) {
  el.appendChild(h("h2", "card-title", "Who owes what"));
  const cols = h("div", "owes-cols");
  for (const person of status.people) {
    const col = h("div", "owes-col");
    col.dataset.person = person.key;
    const head = h("h3", null, person.key + " ");
    head.appendChild(h("span", "owes-name", person.name + " · " + person.role));
    col.appendChild(head);
    if (!person.owes.length) {
      col.appendChild(h("p", "owes-none", "Nothing owed."));
    } else {
      const list = h("ul", "owes-list");
      for (const owe of person.owes) {
        const li = h("li");
        li.dataset.kind = owe.kind;
        if (owe.n !== undefined) li.dataset.n = String(owe.n);
        const a = h("a", null, owe.what);
        a.href = ctx.link(owe.address);
        li.appendChild(a);
        list.appendChild(li);
      }
      col.appendChild(list);
    }
    cols.appendChild(col);
  }
  el.appendChild(cols);
}

const home = {
  ctx: null,
  hooks: [],
  owner: new Map(),

  async render(el, route, ctx) {
    this.ctx = ctx;
    this.hooks = [];
    this.owner = new Map();
    const data = await ctx.api.get("/api/home");
    const page = h("div", "home");
    page.dataset.scrollKey = "home";
    page.dataset.primaryPane = "";
    page.tabIndex = -1;
    el.appendChild(page);
    const cards = data.cards || [];
    if (cards.length) {
      const main = h("section", "card home-main");
      page.appendChild(main);
      await this.renderCard(main, cards[0], ctx);
    }
    const grid = h("div", "home-grid");
    page.appendChild(grid);
    const status = h("section", "card status-card");
    renderStatus(status, data.status, ctx);
    grid.appendChild(status);
    for (const card of cards.slice(1)) {
      const section = h("section", "card");
      grid.appendChild(section);
      await this.renderCard(section, card, ctx);
    }
  },

  async renderCard(el, card, ctx) {
    el.dataset.module = card.module;
    let mod = null;
    try {
      mod = await import("/modules/" + encodeURIComponent(card.module) + "/view.js");
    } catch (e) {
      mod = null;   // a module without a view: the generic card
    }
    if (mod && typeof mod.homeCard === "function") {
      const hooks = await mod.homeCard(el, card, ctx);
      if (hooks) this.hooks.push(hooks);
    } else {
      renderRows(el, card, ctx);
    }
  },

  /* ------------------------------------------------ the view contract, merged over cards */

  threadTargets(route) {
    this.owner = new Map();
    const out = [];
    for (const hook of this.hooks) {
      if (!hook.threadTargets) continue;
      for (const target of hook.threadTargets(route)) {
        out.push(target);
        this.owner.set(target.address, hook);
      }
    }
    return out;
  },

  hookFor(address) {
    return this.owner.get(address) || null;
  },

  locate(anchor, address) {
    const hook = this.hookFor(address);
    return hook && hook.locate ? hook.locate(anchor, address) : null;
  },

  /* A draft restored after a reload is keyed with no address: the first card that orders
     threads orders it. */
  orderKey(thread, loc) {
    const hook = thread.address ? this.hookFor(thread.address)
                                : this.hooks.find((x) => x.orderKey) || null;
    return hook && hook.orderKey ? hook.orderKey(thread, loc) : NO_POSITION.slice();
  },

  selectionAnchor() {
    for (const hook of this.hooks) {
      const s = hook.selectionAnchor ? hook.selectionAnchor() : null;
      if (s) return s;
    }
    return null;
  },

  reveal(address) {
    const hook = this.hookFor(address);
    if (hook && hook.reveal) hook.reveal(address);
  },
};

export default home;
```

- [ ] **Step 7: Home styles**

<!-- apply: edit src/lectern/web/theme.css -->
In `src/lectern/web/theme.css`, replace:

```css
/* Narrow: one flowing column; the page scrolls again and the panes do not. */
@media (max-width: 1100px) {
  .app { grid-template-columns: minmax(0, 1fr); height: auto; overflow: visible; padding: 0 24px 24px; }
  .view, .thread-panel { overflow: visible; padding: 0; }
}
```

with:

```css
/* ---- the home page (web/home.js): the first card full width, then a grid of the status
   panel and the other cards. It scrolls on its own, like every pane. ---- */
.home {
  height: 100%; min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 24px 0;
}
.card {
  background: var(--panel); border: 1px solid var(--line); border-radius: 8px;
  padding: 16px 18px; box-shadow: var(--shadow); min-width: 0;
}
.home-main { margin-bottom: 18px; }
.home-grid {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: 18px; align-items: start;
}
.card-title {
  font: 600 11.5px/1.3 var(--sans); letter-spacing: .04em; text-transform: uppercase;
  color: var(--ink-dim); margin: 0 0 10px;
}
.card-empty, .owes-none { color: var(--ink-dim); font-size: 13px; margin: 0; }
.card-rows, .owes-list { list-style: none; margin: 0; padding: 0; font-size: 13.5px; }
.card-rows li { display: flex; gap: 8px; align-items: baseline; padding: 3px 0; min-width: 0; }
.card-rows .row-label { text-decoration: none; min-width: 0; overflow-wrap: anywhere; }
.row-detail { color: var(--ink-dim); font-size: 12px; }
.card .count { margin-left: auto; color: var(--accent-2); font-size: 12px;
  font-variant-numeric: tabular-nums; }
.owes-cols { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 16px; }
.owes-col h3 { font: 600 14px/1.4 var(--sans); margin: 0 0 6px; }
.owes-name { font-weight: 400; color: var(--ink-dim); font-size: 12.5px; }
.owes-list li { margin-bottom: 6px; line-height: 1.45; overflow-wrap: anywhere; }
.owes-list a { color: var(--ink); text-decoration: none; }
.owes-list a:hover { color: var(--accent); }

/* Narrow: one flowing column; the page scrolls again and the panes do not. */
@media (max-width: 1100px) {
  .app { grid-template-columns: minmax(0, 1fr); height: auto; overflow: visible; padding: 0 24px 24px; }
  .view, .thread-panel { overflow: visible; padding: 0; }
  .home { height: auto; overflow: visible; padding: 0; }
}
```

- [ ] **Step 8: Run the tests to verify they pass**

Run: `python -m pytest tests/test_web_shell.py tests/test_web_reviewer.py tests/test_web_panel.py`
Expected: PASS (all tests; the reviewer's text-layer tests are unchanged apart from the import
path, which is the parity check for the move).

- [ ] **Step 9: Update the layout note**

<!-- apply: edit AGENTS.md -->
In `AGENTS.md`, replace:

```markdown
  `modules/` (one package per module: `reviewer/`, `checkpoints/`), `web/` (shell, API client,
  thread panel, anchors mirror, theme, vendored KaTeX).
```

with:

```markdown
  `modules/` (one package per module: `reviewer/`, `checkpoints/`), `web/` (shell, home page,
  API client, thread panel, shared text layer `text.js`, anchors mirror, theme, vendored KaTeX).
```

- [ ] **Step 10: Run the whole suite and the browser check**

Run: `python -m pytest`
Expected: PASS (no failures).

Run: `python tests/browser/run_check.py`
Expected: every line `PASS`, last line `OK` (the P1 parity gate: the reviewer is unchanged after
the move).

- [ ] **Step 11: Commit**

```bash
cd <lectern-repo>
git add src/lectern/web src/lectern/modules/reviewer/static AGENTS.md tests/jsharness.py tests/test_web_reviewer.py tests/test_web_shell.py
git commit -m "Web: shared text.js, the home route and view, ctx.refresh()

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 9: The checkpoints views — list, record, home card

The browser half of the module: the list page, the record page and the compact record on the
home card, all drawn by one `RecordView`. Blocks carry their pids, so anchored comments,
double-click comments and click-sync work as in the reviewer; decision chips and buttons,
evidence links and touched links sit outside the blocks. Writes re-render through
`ctx.refresh()`; a 409 shows the checkpoint toast and refreshes.

**Files:**
- Create: `src/lectern/modules/checkpoints/static/record.js`, `src/lectern/modules/checkpoints/static/view.js`, `src/lectern/modules/checkpoints/static/view.css`
- Modify: `AGENTS.md` (the `homeCard` export in the module contract)
- Test: `tests/test_web_checkpoints.py`

**Interfaces:**
- Consumes: `GET /api/checkpoints/items`, `GET /api/checkpoints/items/<id|latest>` (Task 3); the write routes (Task 5); `web/text.js` (`anchorFromSelection`, `rangeFor`, `sectionBlocks`) and `web/anchors.js` (`NO_POSITION`, `pidOrdinal`, `resolveAnchor`, `threadSortKey`); the shell's `ctx` incl. `ctx.refresh()` (Task 8); the panel's `openDraft(target)`, `hasTypedDraft()`, `hideButton()`; `ApiError.status` from `web/api.js`.
- Produces:
  - `record.js` exports: `CONFLICT_TOAST` (`"This checkpoint changed on disk — showing the current version."`), `CSS_HREF`, `ensureStylesheet(href)`, `listRow(ctx, summary) -> li.cp-row[data-id][data-status]`, `class RecordView(ctx, item, {compact})` with `render() -> article`, `finish()` (typesets math; call after the element is in the page), `threadTargets()`, `locate(anchor, address)`, `orderKey(thread, loc)`, `selectionAnchor()`, `reveal(address)` (opens folded `<details>`).
  - `view.js`: default export (the view contract) and `export async function homeCard(el, card, ctx)` returning the `RecordView` (its hooks) or `null` when there is no checkpoint.
  - DOM (used by the browser checks in Task 10): `article.cp-record[data-address][data-id]` (+ `.compact`, `.history`) > `header.cp-head` (`h2.cp-title`, `span.cp-author`, `span.cp-chip[data-state=new|acknowledged|history]`, `button.cp-ack` when writable and unacknowledged, `button.cp-comment` unless history) + `section|details.cp-section[data-section]` (`details` for done/next/commits when compact). Blocks: `p.cp-block[data-pid]` (summary) and `span.cp-block[data-pid]`. Decisions: `ol.cp-items > li.cp-decision[data-n][data-state]` > block + `span.cp-marker` (`span.cp-chip[data-state]`; when proposed and writable `button.cp-approve`, `button.cp-reject`; Reject opens `div.cp-reason-box` > `input.cp-reason` + `button.cp-reject-confirm` + `button.cp-cancel`). Evidence: `span.cp-evidence > (a|code).cp-ref[data-kind]`. Touched: block + `a.cp-link`. Owes: `span.cp-who` + block. Commits: `code.cp-commit` + block. Pages: `div.cp-page[data-scroll-key="checkpoints"][data-primary-pane]` with `h1.cp-page-title` + `ol.cp-list` (list) or `p.cp-back` + the record. Home card: `header.cp-card-head` + record (compact) + `div.cp-recent > ol.cp-list`.

- [ ] **Step 1: Write the failing tests**

<!-- apply: write tests/test_web_checkpoints.py -->
`tests/test_web_checkpoints.py`:

```python
import re

from helpers import raw_request, running_server
from jsharness import PKG, run_node
from lectern.context import load_context
from lectern.modules.checkpoints.module import build_blocks
from lectern.modules.checkpoints.records import Decision, Record
from test_web_reviewer import FAKE_DOM, tree

STATIC = PKG / "modules" / "checkpoints" / "static"

BLOCK_TEXTS = """
import fs from "node:fs";
""" + FAKE_DOM + """
const { blockText } = await import("./web/text.js");
const input = JSON.parse(fs.readFileSync(process.argv[2], "utf-8"));
process.stdout.write(JSON.stringify(input.map((json) => blockText(build(json, null)).text)));
"""


def element(block):
    return {"tag": block["tag"], "attrs": {"data-pid": block["pid"]},
            "children": tree(block["html"])}


def test_block_text_equals_the_browsers_block_text(tmp_path, example_project):
    """P1 decision 8, for checkpoints: every block's `text` is what blockText() reads from its
    `html` in the browser, so anchors made on either side agree."""
    ctx = load_context(example_project)
    cp = ctx.module("checkpoints")
    blocks = [b for item_id in cp.item_ids() for b in cp.item(item_id)["blocks"]]
    rec = Record(id="2026-02-02-a", date="2026-02-02", title="T", author="AI",
                 summary="Use <b>bold</b> & $x_0$ here, \\cite{smith2020}.\n\nSecond one.",
                 decisions=[Decision(1, "Keep a < b & c > d; see $$E = mc^2$$.", "proposed")],
                 next=["Quote \"this\" and 'that'."])
    blocks += build_blocks(rec)
    assert len(blocks) == 31
    texts = run_node(tmp_path, BLOCK_TEXTS, [element(b) for b in blocks])
    assert texts == [b["text"] for b in blocks]


def test_view_contract():
    view = (STATIC / "view.js").read_text(encoding="utf-8")
    for member in ("async render(", "threadTargets(", "locate(", "orderKey(",
                   "selectionAnchor(", "reveal(", "export default view",
                   "export async function homeCard("):
        assert member in view, member
    record = (STATIC / "record.js").read_text(encoding="utf-8")
    assert "This checkpoint changed on disk — showing the current version." in record
    for needle in ("ctx.refresh()", '"../../web/text.js"', '"../../web/anchors.js"',
                   "cp-ack", "cp-approve", "cp-reject", "cp-reject-confirm", "cp-comment",
                   '"details"', "e.status === 409", "hasTypedDraft()", "openDraft("):
        assert needle in record, needle
    css = (STATIC / "view.css").read_text(encoding="utf-8")
    page = re.search(r"\.cp-page \{([^}]*)\}", css)
    assert page and "overflow-y: auto" in page.group(1)
    assert "@media (max-width: 1100px)" in css


def test_view_assets_are_served(example_project):
    ctx = load_context(example_project)
    with running_server(ctx) as port:
        for name, ctype in (("view.js", "text/javascript"), ("record.js", "text/javascript"),
                            ("view.css", "text/css")):
            status, headers, _ = raw_request(port, "GET", "/modules/checkpoints/" + name)
            assert status == 200 and headers["Content-Type"].startswith(ctype), name
```

- [ ] **Step 2: Run the tests to verify they fail**

Run: `python -m pytest tests/test_web_checkpoints.py`
Expected: `test_block_text_equals_the_browsers_block_text` PASSES already (it checks the Python
side of Task 3 against the moved `web/text.js`); the other two FAIL — `FileNotFoundError` for
`static/view.js`, and 404 for `/modules/checkpoints/view.js`.

- [ ] **Step 3: The record renderer**

<!-- apply: write src/lectern/modules/checkpoints/static/record.js -->
`src/lectern/modules/checkpoints/static/record.js`:

```js
/* One checkpoint record, drawn for the record page and, compact, for the home card.

   The text layer is the item's `blocks`: each block's html goes into an element carrying its
   pid, so anchored comments work exactly as in the reviewer (../../web/text.js). A decision's
   chip and buttons, a done item's evidence links and a touched item's link sit outside the
   blocks, so a comment anchors to the text alone. Writes post to the checkpoint routes, then
   re-render through ctx.refresh(); a 409 shows CONFLICT_TOAST and refreshes. */
import { NO_POSITION, pidOrdinal, resolveAnchor, threadSortKey } from "../../web/anchors.js";
import { anchorFromSelection, rangeFor, sectionBlocks } from "../../web/text.js";

export const CONFLICT_TOAST = "This checkpoint changed on disk — showing the current version.";
export const CSS_HREF = "/modules/checkpoints/view.css";

const SECTIONS = [["summary", "Summary"], ["done", "Done"], ["decisions", "Decisions"],
  ["owes", "Owes"], ["touched", "Touched"], ["next", "Next"], ["commits", "Commits"]];
const COMPACT_FOLDED = new Set(["done", "next", "commits"]);
const BADGE_TITLES = { "open-threads": "open threads", "pending-decisions": "decisions to make" };

function h(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

function chip(state, label) {
  const c = h("span", "cp-chip", label);
  c.dataset.state = state;
  return c;
}

function button(cls, label) {
  const b = h("button", cls, label);
  b.type = "button";
  return b;
}

export function ensureStylesheet(href) {
  if (document.querySelector('link[href="' + href + '"]')) return Promise.resolve();
  return new Promise((resolve) => {
    const link = document.createElement("link");
    link.rel = "stylesheet";
    link.href = href;
    link.addEventListener("load", resolve, { once: true });
    link.addEventListener("error", resolve, { once: true });
    document.head.appendChild(link);
  });
}

/* One row of a checkpoint list (the list page, the home card's "Earlier"). */
export function listRow(ctx, s) {
  const li = h("li", "cp-row");
  li.dataset.id = s.id;
  li.dataset.status = s.status;
  const a = h("a");
  a.href = ctx.link(s.address);
  a.append(h("span", "cp-date", s.date), h("span", "cp-row-title", s.title),
           chip(s.status, s.status));
  for (const b of s.badges || []) {
    if (!b.count) continue;
    const c = h("span", "count", String(b.count));
    c.dataset.kind = b.kind;
    c.title = BADGE_TITLES[b.kind] || b.kind;
    a.appendChild(c);
  }
  li.appendChild(a);
  return li;
}

export class RecordView {
  constructor(ctx, item, opts) {
    this.ctx = ctx;
    this.item = item;
    this.compact = !!(opts && opts.compact);
    this.el = null;
    this.blockCache = null;
  }

  render() {
    const item = this.item;
    const art = h("article", "cp-record" + (this.compact ? " compact" : "") +
                             (item.history ? " history" : ""));
    art.dataset.address = item.address;
    art.dataset.id = item.id;
    this.el = art;
    art.appendChild(this.header());
    const bySection = new Map();
    for (const b of item.blocks) {
      if (!bySection.has(b.section)) bySection.set(b.section, []);
      bySection.get(b.section)[b.index] = b;
    }
    for (const [name, label] of SECTIONS) {
      art.appendChild(this.section(name, label, bySection.get(name) || []));
    }
    this.wireDblclick();
    return art;
  }

  /* After the element is in the page: typeset math (block text excludes it either way). */
  finish() {
    this.ctx.renderMath(this.el);
    this.blockCache = null;
  }

  header() {
    const item = this.item;
    const head = h("header", "cp-head");
    const title = h("h2", "cp-title");
    title.append(h("span", "cp-date", item.date), " ");
    if (this.compact) {
      const a = h("a", "cp-title-text", item.title);
      a.href = this.ctx.link(item.address);
      title.appendChild(a);
    } else {
      title.appendChild(h("span", "cp-title-text", item.title));
    }
    head.appendChild(title);
    if (item.author) head.appendChild(h("span", "cp-author", "by " + item.author));
    if (item.history) {
      head.appendChild(chip("history", "history"));
      return head;   // history items are read-only: no buttons at all
    }
    if (item.acknowledged) {
      head.appendChild(chip("acknowledged", "acknowledged · " + item.acknowledged.by + " " +
                                            item.acknowledged.date));
    } else {
      head.appendChild(chip("new", "new"));
      if (item.writable) {
        const ack = button("cp-ack", "Acknowledge");
        ack.addEventListener("click", () => this.write("/ack", {}, [ack]));
        head.appendChild(ack);
      }
    }
    const comment = button("cp-comment", "Comment on this checkpoint");
    comment.addEventListener("click", () => this.ctx.panel.openDraft(
      { address: item.address, anchor: null, key: NO_POSITION.slice() }));
    head.appendChild(comment);
    return head;
  }

  section(name, label, blocks) {
    const entries = name === "summary" ? blocks : (this.item[name] || []);
    const folded = this.compact && COMPACT_FOLDED.has(name);
    const sec = h(folded ? "details" : "section", "cp-section");
    sec.dataset.section = name;
    sec.appendChild(h(folded ? "summary" : "h3", "cp-section-title",
                      folded ? label + " (" + entries.length + ")" : label));
    if (!entries.length) {
      sec.appendChild(h("p", "cp-none", "none"));
      return sec;
    }
    if (name === "summary") {
      const body = h("div", "cp-summary");
      blocks.forEach((b) => body.appendChild(this.block(b)));
      sec.appendChild(body);
      return sec;
    }
    const list = h(name === "decisions" ? "ol" : "ul", "cp-items");
    entries.forEach((entry, i) => list.appendChild(this.entry(name, entry, blocks[i])));
    sec.appendChild(list);
    return sec;
  }

  block(b) {
    const el = document.createElement(b && b.tag === "p" ? "p" : "span");
    el.className = "cp-block";
    if (b) {
      el.dataset.pid = b.pid;
      el.innerHTML = b.html;   // server-rendered: escaped text, math and cite spans only
    }
    return el;
  }

  entry(name, entry, b) {
    const li = h("li", "cp-item");
    const text = this.block(b);
    if (name === "done") {
      li.appendChild(text);
      if (entry.evidence.length) {
        const ev = h("span", "cp-evidence");
        entry.evidence.forEach((e) => ev.appendChild(this.evidence(e)));
        li.append(" ", ev);
      }
    } else if (name === "decisions") {
      li.classList.add("cp-decision");
      li.value = entry.n;
      li.dataset.n = String(entry.n);
      li.dataset.state = entry.state;
      li.append(text, " ", this.marker(entry, li));
    } else if (name === "owes") {
      li.append(h("span", "cp-who", entry.who), " ", text);
    } else if (name === "touched") {
      const a = h("a", "cp-link", entry.title || "open");
      a.href = this.ctx.link(entry.address);
      li.append(text, " ", a);
    } else if (name === "commits") {
      li.append(h("code", "cp-commit", entry.repo + " " + entry.sha), " ", text);
    } else {
      li.appendChild(text);
    }
    return li;
  }

  evidence(e) {
    let el;
    if (e.kind === "address") {
      el = h("a", "cp-ref", e.ref);
      el.href = this.ctx.link(e.ref);
    } else if ((e.kind === "url" && /^https?:\/\//i.test(e.href || "")) ||
               (e.kind === "path" && /^\/files\//.test(e.href || ""))) {
      el = h("a", "cp-ref", e.ref);
      el.href = e.href;
      el.target = "_blank";
      el.rel = "noopener";
    } else {
      el = h("code", "cp-ref", e.ref);
    }
    el.dataset.kind = e.kind;
    return el;
  }

  marker(d, li) {
    const box = h("span", "cp-marker");
    if (d.state === "proposed") {
      box.appendChild(chip("proposed", "proposed"));
      if (this.item.writable) {
        const approve = button("cp-approve", "Approve");
        const reject = button("cp-reject", "Reject");
        approve.addEventListener("click", () => this.write(
          "/decisions/" + d.n, { verdict: "approved" }, [approve, reject]));
        reject.addEventListener("click", () => this.openReason(d, li, [approve, reject]));
        box.append(approve, reject);
      }
      return box;
    }
    const verdict = d.state === "rejected" ? "rejected" : "approved";
    box.appendChild(chip(verdict, verdict + " · " + d.by + " " + d.date +
                                  (d.reason ? " — " + d.reason : "")));
    if (d.state === "applied") {
      box.appendChild(chip("applied", "applied · " + d.applied_by + " " + d.applied_date +
                                      (d.note ? " — " + d.note : "")));
    }
    return box;
  }

  /* Reject asks for an optional reason first; Enter or the second Reject sends it. */
  openReason(d, li, buttons) {
    if (li.querySelector(".cp-reason-box")) return;
    const box = h("div", "cp-reason-box");
    const input = h("input", "cp-reason");
    input.type = "text";
    input.placeholder = "reason (optional)";
    const confirm = button("cp-reject-confirm", "Reject");
    const cancel = button("cp-cancel", "Cancel");
    confirm.addEventListener("click", () => this.write(
      "/decisions/" + d.n, { verdict: "rejected", reason: input.value.trim() || null },
      buttons.concat([confirm])));
    cancel.addEventListener("click", () => box.remove());
    input.addEventListener("keydown", (ev) => { if (ev.key === "Enter") confirm.click(); });
    box.append(input, confirm, cancel);
    li.appendChild(box);
    input.focus({ preventScroll: true });
  }

  /* One write, then a re-render from disk. The buttons are disabled while it is in flight,
     so a double click posts once. */
  async write(suffix, body, buttons) {
    const ctx = this.ctx;
    if (buttons.some((b) => b.disabled)) return;
    buttons.forEach((b) => { b.disabled = true; });
    const path = "/api/checkpoints/" + encodeURIComponent(this.item.id) + suffix;
    try {
      await ctx.api.post(path, Object.assign({ sha: this.item.sha }, body));
    } catch (e) {
      buttons.forEach((b) => { b.disabled = false; });
      if (e.status === 409) {
        ctx.toast(CONFLICT_TOAST);
        await ctx.refresh();
      } else {
        ctx.toast(e.message);
      }
      return;
    }
    await ctx.refresh();
  }

  /* A double-click on a block (nothing else) comments on the whole block, as in the reviewer.
     An open draft with typed text wins: touch nothing. */
  wireDblclick() {
    this.el.addEventListener("dblclick", (ev) => {
      if (ev.target.closest("button, a, input, textarea, summary")) return;
      const panel = this.ctx.panel;
      if (panel.hasTypedDraft()) return;
      const sel = window.getSelection();
      if (sel && sel.removeAllRanges) sel.removeAllRanges();
      panel.hideButton();
      if (ev.target.closest(".hl")) return;
      const block = ev.target.closest("[data-pid]");
      if (!block || !this.el.contains(block)) return;
      const pid = block.dataset.pid;
      panel.openDraft({ address: this.item.address,
                        anchor: { pid: pid, quote: "", prefix: "", suffix: "" },
                        key: [pidOrdinal(pid), -1] });
    });
  }

  /* ------------------------------------------------------------ view contract (hooks) */

  threadTargets() {
    return [{ address: this.item.address, title: this.item.date + " " + this.item.title }];
  }

  blocks() {
    if (!this.blockCache) this.blockCache = this.el ? sectionBlocks(this.el) : [];
    return this.blockCache;
  }

  locate(anchor, address) {
    if (!this.el || address !== this.item.address) return null;
    const head = this.el.querySelector(".cp-head");
    const blocks = this.blocks();
    const blockOf = (pid) => (pid && blocks.find((b) => b.pid === pid)) || null;
    anchor = anchor || {};
    if (!anchor.quote) {
      const b = blockOf(anchor.pid);
      return { status: anchor.pid ? (b ? "block" : "orphan") : null, res: null, range: null,
               target: b ? b.el : head };
    }
    const res = resolveAnchor(anchor, blocks);
    if (res.status === "orphan" || !res.pid) {
      const b = blockOf(anchor.pid);
      return { status: "orphan", res: res, range: null, target: b ? b.el : head };
    }
    const block = blockOf(res.pid);
    const range = rangeFor(block.el, res.start, res.end);
    if (!range) {
      const b = blockOf(anchor.pid);
      return { status: "orphan", res: null, range: null, target: b ? b.el : head };
    }
    return { status: res.status, res: res, range: range, target: block.el };
  }

  orderKey(thread, loc) {
    return threadSortKey(loc ? loc.res : null, thread.anchor || {});
  }

  selectionAnchor() {
    const s = anchorFromSelection(window.getSelection());
    if (!s || !this.el || !this.el.contains(s.block)) return null;
    // Clone: the selection's range is live and the next click can change it.
    return { target: { address: this.item.address, anchor: s.anchor, key: s.key },
             range: s.range.cloneRange ? s.range.cloneRange() : s.range };
  }

  reveal() {
    if (this.el) this.el.querySelectorAll("details").forEach((d) => { d.open = true; });
  }
}
```

- [ ] **Step 4: The view and the home card**

<!-- apply: write src/lectern/modules/checkpoints/static/view.js -->
`src/lectern/modules/checkpoints/static/view.js`:

```js
/* The checkpoints views: the list (#/checkpoints), one record (#/checkpoints/<id>, where
   <id> may be `latest`), and the home page's main card (homeCard). All records are drawn by
   RecordView (record.js). */
import { NO_POSITION } from "../../web/anchors.js";
import { CSS_HREF, RecordView, ensureStylesheet, listRow } from "./record.js";

function h(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

function allLink(cls) {
  const a = h("a", cls, "All checkpoints");
  a.href = "#/checkpoints";
  return a;
}

const view = {
  record: null,

  async render(el, route, ctx) {
    this.record = null;
    await ensureStylesheet(CSS_HREF);
    const page = h("div", "cp-page");
    page.dataset.scrollKey = "checkpoints";
    page.dataset.primaryPane = "";
    page.tabIndex = -1;
    el.appendChild(page);
    if (!route.item) {
      const items = await ctx.api.get("/api/checkpoints/items");
      page.appendChild(h("h1", "cp-page-title", "Checkpoints"));
      if (!items.length) {
        page.appendChild(h("p", "cp-none", "No checkpoints yet."));
        return;
      }
      const list = h("ol", "cp-list");
      items.forEach((s) => list.appendChild(listRow(ctx, s)));
      page.appendChild(list);
      return;
    }
    const item = await ctx.api.get("/api/checkpoints/items/" + encodeURIComponent(route.item));
    const back = h("p", "cp-back");
    back.appendChild(allLink(null));
    page.appendChild(back);
    this.record = new RecordView(ctx, item, { compact: false });
    page.appendChild(this.record.render());
    this.record.finish();
  },

  threadTargets(route) {
    return this.record ? this.record.threadTargets() : [];
  },

  locate(anchor, address) {
    return this.record ? this.record.locate(anchor, address) : null;
  },

  orderKey(thread, loc) {
    return this.record ? this.record.orderKey(thread, loc) : NO_POSITION.slice();
  },

  selectionAnchor() {
    return this.record ? this.record.selectionAnchor() : null;
  },

  reveal(address) {
    if (this.record) this.record.reveal(address);
  },
};

export default view;

/* The home page's card: the latest checkpoint, compact (Done, Next and Commits folded), then
   the recent ones. Returns the record's hooks so comments work on the home page too. */
export async function homeCard(el, card, ctx) {
  await ensureStylesheet(CSS_HREF);
  const head = h("header", "cp-card-head");
  head.append(h("h2", "card-title", card.title), allLink("cp-all"));
  el.appendChild(head);
  if (!card.checkpoint) {
    el.appendChild(h("p", "cp-none", "No checkpoints yet."));
    return null;
  }
  const record = new RecordView(ctx, card.checkpoint, { compact: true });
  el.appendChild(record.render());
  if (card.recent && card.recent.length) {
    const recent = h("div", "cp-recent");
    recent.appendChild(h("h3", "cp-section-title", "Earlier"));
    const list = h("ol", "cp-list");
    card.recent.forEach((s) => list.appendChild(listRow(ctx, s)));
    recent.appendChild(list);
    el.appendChild(recent);
  }
  record.finish();
  return record;
}
```

- [ ] **Step 5: Styles**

<!-- apply: write src/lectern/modules/checkpoints/static/view.css -->
`src/lectern/modules/checkpoints/static/view.css`:

```css
/* The checkpoints views: the list, one record, and the compact record on the home card. */
.cp-page {
  height: 100%; min-height: 0;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding: 24px 0;
}
.cp-page-title { font: 600 20px/1.3 var(--sans); margin: 0 0 16px; }
.cp-back { margin: 0 0 12px; font-size: 13px; }

.cp-list { list-style: none; margin: 0; padding: 0; max-width: 46em; }
.cp-row a {
  display: flex; gap: 10px; align-items: baseline; min-width: 0;
  padding: 5px 8px; border-radius: 5px; color: var(--ink); text-decoration: none;
}
.cp-row a:hover { background: var(--panel-2); }
.cp-row-title { flex: 1 1 auto; min-width: 0; overflow-wrap: anywhere; }
.cp-row .count { color: var(--accent-2); font-size: 12px; font-variant-numeric: tabular-nums; }
.cp-date { color: var(--ink-dim); font-variant-numeric: tabular-nums; }

.cp-chip {
  font: 11px/1.6 var(--sans); padding: 0 8px; border-radius: 999px; white-space: nowrap;
  color: var(--ink-soft); border: 1px solid var(--line);
}
.cp-chip[data-state="new"] { color: var(--accent-2); border-color: var(--accent-2); }
.cp-chip[data-state="proposed"] { color: var(--warn); border-color: var(--warn); background: var(--warn-bg); }
.cp-chip[data-state="acknowledged"], .cp-chip[data-state="approved"],
.cp-chip[data-state="applied"] { color: var(--good); border-color: var(--good); background: var(--good-bg); }
.cp-chip[data-state="rejected"] { color: var(--stop); border-color: var(--stop); background: var(--stop-bg); }
.cp-chip[data-state="history"] { color: var(--ink-dim); }

.cp-record { max-width: 46em; }
.cp-head {
  display: flex; flex-wrap: wrap; align-items: baseline; gap: 8px 10px; min-width: 0;
  padding-bottom: 8px; margin-bottom: 14px; border-bottom: 1px solid var(--line);
}
.cp-title {
  font: 600 20px/1.3 var(--sans); margin: 0; flex: 1 1 auto; min-width: 0;
  overflow-wrap: anywhere;
}
.cp-record.compact .cp-title { font-size: 17px; }
.cp-title .cp-date { font-weight: 400; }
.cp-title a { color: var(--ink); text-decoration: none; }
.cp-author { font-size: 12px; color: var(--ink-dim); }
.cp-record button {
  font: inherit; font-size: 12px; padding: 3px 9px; cursor: pointer;
  background: var(--panel-2); color: var(--ink-soft);
  border: 1px solid var(--line); border-radius: 5px;
}
.cp-record button:disabled { opacity: .6; cursor: default; }
.cp-record .cp-ack, .cp-record .cp-approve { color: var(--good); border-color: var(--good); }
.cp-record .cp-reject, .cp-record .cp-reject-confirm { color: var(--stop); border-color: var(--stop); }

.cp-section { margin: 0 0 14px; }
.cp-section-title {
  font: 600 11.5px/1.3 var(--sans); letter-spacing: .04em; text-transform: uppercase;
  color: var(--ink-dim); margin: 0 0 6px;
}
details.cp-section > summary { cursor: pointer; }
.cp-summary p { margin: 0 0 .6em; font: 16px/1.6 var(--serif); }
.cp-items { margin: 0; padding-left: 1.4em; font-size: 14.5px; }
.cp-items li { margin-bottom: 6px; overflow-wrap: anywhere; }
.cp-evidence { display: inline-flex; flex-wrap: wrap; gap: 4px 8px; font-size: 12.5px; }
.cp-marker { display: inline-flex; flex-wrap: wrap; gap: 6px; align-items: baseline; }
.cp-reason-box { display: flex; gap: 6px; margin-top: 6px; max-width: 32em; }
.cp-reason-box input {
  flex: 1 1 auto; min-width: 0; font: inherit; font-size: 13px; padding: 3px 7px;
  background: var(--panel-2); color: var(--ink);
  border: 1px solid var(--line); border-radius: 5px;
}
.cp-who { font-weight: 600; }
.cp-link { font-size: 12.5px; }
.cp-none { color: var(--ink-dim); font-size: 13px; margin: 0; }
.cp-record .math { font-family: var(--mono); font-size: .93em; }
.cp-record .cite { color: var(--ink-dim); font-size: .85em; }

.cp-card-head { display: flex; align-items: baseline; gap: 12px; }
.cp-card-head .card-title { margin-right: auto; }
.cp-all { font-size: 12.5px; }
.cp-recent { margin-top: 16px; }

@media (max-width: 1100px) {
  .cp-page { height: auto; overflow: visible; padding: 0; }
}
```

- [ ] **Step 6: Document the `homeCard` export**

<!-- apply: edit AGENTS.md -->
In `AGENTS.md`, replace:

```markdown
  Optional: `owes()` (entries for `lectern status`), `home_card()` (a card for the home page),
  `routes()`, `check()`. The name `home` is reserved.
```

with:

```markdown
  Optional: `owes()` (entries for `lectern status`), `home_card()` (a card for the home page),
  `routes()`, `check()`. The name `home` is reserved. A card is drawn from its generic `rows`
  unless the module's `view.js` exports `async homeCard(el, card, ctx)`, which may return
  thread-panel hooks (`threadTargets`, `locate`, `orderKey`, `selectionAnchor`, `reveal`).
```

- [ ] **Step 7: Run the tests to verify they pass**

Run: `python -m pytest tests/test_web_checkpoints.py tests/test_web_shell.py`
Expected: PASS (all tests; `test_no_script_calls_scroll_into_view` now also covers the two
new files).

- [ ] **Step 8: Run the whole suite and the browser check**

Run: `python -m pytest`
Expected: PASS (no failures).

Run: `python tests/browser/run_check.py`
Expected: every line `PASS`, last line `OK` (the new views are exercised in Task 10).

- [ ] **Step 9: Commit**

```bash
cd <lectern-repo>
git add src/lectern/modules/checkpoints/static AGENTS.md tests/test_web_checkpoints.py
git commit -m "Checkpoints: list, record and home-card views

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```

---

### Task 10: Browser checks for the home page and the checkpoints views

Adds the spec's P2 end-to-end checks to `tests/browser/check.js`. They run after every P1
check, against the same throwaway copy, then return to the reviewer for the dark screenshot
and the narrow-layout check. `(2a)` runs for every project; `(2b)`–`(2h)` only when the
project enables the checkpoints module (an adopting project without it prints one `SKIP`
line, which is not a failure). `(2h)` is not in the spec's list: it covers the spec's 409
behaviour (toast, then refresh) by answering the write with a stubbed 409, so nothing is
written. The final "(no uncaught page errors)" check now also covers the home, list and
record pages.

**Files:**
- Modify: `tests/browser/check.js`, `tests/browser/run_check.py` (docstring only)

**Interfaces:**
- Consumes: the DOM of Tasks 8 and 9 (`.home`, `.home-main`, `.status-card .owes-col[data-person] li[data-kind][data-n] a`, `section.card[data-module="reviewer"] .card-rows li`, `article.cp-record[data-id]`, `details.cp-section[data-section]`, `.cp-ack`, `li.cp-decision[data-n][data-state]`, `.cp-approve`, `.cp-reject`, `.cp-reason-box input`, `.cp-reject-confirm`, `.cp-chip[data-state]`, `section[data-section="next"] [data-pid]`, `.cp-list > li.cp-row[data-id]`); `GET /api/project`, `/api/checkpoints/items`, `/api/checkpoints/items/<id|latest>`, `/api/threads?target=`; the panel's `.thread.draft` (`data-address`, `data-target-pid`, `.save`).
- Produces: checks `(2a)`–`(2h)`; screenshots `2a-home.png`, `2d-record.png`, `2g-list.png`; page helper `window.__cp` (`until(fn, ms)`, `owes(person)`, `item(id)`), installed with the P1 helpers after every load; `go(cdp, hash)` (hash navigation that waits for the new render, also when the hash is unchanged).

- [ ] **Step 1: List the new checks in the header**

<!-- apply: edit tests/browser/check.js -->
In `tests/browser/check.js`, replace:

```js
     (g) under 1100 px: one column, a card click scrolls the window
     (no uncaught page errors)
```

with:

```js
     (2a) the home page renders the latest checkpoint, the status panel and the reviewer card
     (2b) Acknowledge persists across a reload                 (2b-2h: only when the project
     (2c) Approve moves a decision from the reviewer's owes     enables the checkpoints module)
          to the agent's
     (2h) a 409 on a checkpoint write shows the checkpoint toast and re-renders
     (2d) Reject with a reason writes the reason
     (2e) a double-click comment on a record line lands in the thread file and the panel
     (2f) a history item shows no buttons
     (2g) the checkpoint list shows every item, newest first, with its status
     (g) under 1100 px: one column, a card click scrolls the window
     (no uncaught page errors: reviewer, home, list and record pages)
```

- [ ] **Step 2: Install the P2 page helpers with the P1 ones**

<!-- apply: edit tests/browser/check.js -->
Replace:

```js
  reset() { getSelection().removeAllRanges(); document.getElementById('expand-all').click(); },
};
true`;
```

with:

```js
  reset() { getSelection().removeAllRanges(); document.getElementById('expand-all').click(); },
};
window.__cp = {
  async until(fn, ms) {
    const end = Date.now() + (ms || 5000);
    while (Date.now() < end) {
      const value = fn();
      if (value) return value;
      await new Promise(r => setTimeout(r, 50));
    }
    return null;
  },
  owes(person) {
    const col = document.querySelector('.status-card .owes-col[data-person="' + person + '"]');
    return col ? [...col.querySelectorAll('li')].map(li => ({ kind: li.dataset.kind,
      n: li.dataset.n || null, href: li.querySelector('a').getAttribute('href') })) : [];
  },
  item(id) { return fetch('/api/checkpoints/items/' + encodeURIComponent(id)).then(r => r.json()); },
};
true`;
```

- [ ] **Step 3: Add the P2 checks**

<!-- apply: edit tests/browser/check.js -->
Insert the checks before the main runner: replace

```js
(async () => {
  fs.mkdirSync(outDir, { recursive: true });
```

with:

```js
/* ------------------------------------------------------ P2: the home page and checkpoints
   These navigate by hash. go() clears body[data-ready] first, so waitReady() waits for the
   NEW render, and re-renders the current route when the hash is already the one wanted. A
   write re-renders through ctx.refresh(), which also sets data-ready again when it is done. */

async function go(cdp, hash) {
  await evaluate(cdp, `(() => {
    document.body.dataset.ready = '';
    if (location.hash === ${JSON.stringify(hash)}) window.dispatchEvent(new HashChangeEvent('hashchange'));
    else location.hash = ${JSON.stringify(hash)};
    return true;
  })()`);
  await waitReady(cdp);
  await sleep(200);
}

async function checkHome(cdp, report) {
  const name = '(2a) the home page renders the latest checkpoint, the status panel and the reviewer card';
  try {
    await go(cdp, '#/');
    const res = await evaluate(cdp, `(async () => {
      await __cp.until(() => document.querySelector('.home .status-card'));
      const project = await (await fetch('/api/project')).json();
      const names = project.modules.map(m => m.name);
      const detail = {
        cols: [...document.querySelectorAll('.status-card .owes-col')].map(c => c.dataset.person),
        people: project.people.map(p => p.key),
        homeNav: !!document.querySelector('.modnav a[data-module="home"].here'),
      };
      let ok = JSON.stringify(detail.cols) === JSON.stringify(detail.people) && detail.homeNav;
      if (names.includes('reviewer')) {
        const card = document.querySelector('.home section.card[data-module="reviewer"]');
        detail.reviewerRows = card ? card.querySelectorAll('.card-rows li').length : 0;
        ok = ok && detail.reviewerRows > 0;
      }
      if (names.includes('checkpoints')) {
        const latest = await __cp.item('latest');
        const main = document.querySelector('.home > .home-main');
        const rec = main && main.querySelector('article.cp-record.compact');
        detail.latest = latest.id;
        detail.shown = rec ? rec.dataset.id : null;
        detail.folded = rec ? [...rec.querySelectorAll('details.cp-section')].map(d => d.dataset.section) : [];
        detail.panelGroup = !!document.querySelector('#thread-panel .thread-group[data-address="' + latest.address + '"]');
        detail.highlights = rec ? rec.querySelectorAll('.hl').length : 0;
        ok = ok && main.dataset.module === 'checkpoints' && detail.shown === latest.id &&
          JSON.stringify(detail.folded) === '["done","next","commits"]' && detail.panelGroup;
      }
      return { ok, detail };
    })()`);
    report(name, res);
    await shot(cdp, '2a-home.png');
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

async function checkAcknowledge(cdp, report) {
  const name = '(2b) Acknowledge persists across a reload';
  try {
    await go(cdp, '#/');
    const clicked = await evaluate(cdp, `(async () => {
      const btn = await __cp.until(() => document.querySelector('.home-main .cp-ack'));
      if (!btn) return { ok: false, detail: 'no Acknowledge button on the home card' };
      document.body.dataset.ready = '';
      btn.click();
      return { ok: true };
    })()`);
    if (!clicked.ok) { report(name, clicked); return; }
    await waitReady(cdp);
    await loadAndPrepare(cdp, () => cdp.send('Page.reload', {}));
    const res = await evaluate(cdp, `(async () => {
      const project = await (await fetch('/api/project')).json();
      const head = await __cp.until(() => document.querySelector('.home-main .cp-head'));
      const chip = head && head.querySelector('.cp-chip');
      const item = await __cp.item('latest');
      const detail = { chip: chip ? chip.dataset.state : null,
        button: !!(head && head.querySelector('.cp-ack')), acknowledged: item.acknowledged };
      return { ok: detail.chip === 'acknowledged' && !detail.button && !!item.acknowledged &&
        item.acknowledged.by === project.reviewer, detail };
    })()`);
    report(name, res);
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

async function checkApprove(cdp, report) {
  const name = "(2c) Approve moves a decision out of the reviewer's owes and into the agent's";
  try {
    await go(cdp, '#/');
    const setup = await evaluate(cdp, `(async () => {
      const project = await (await fetch('/api/project')).json();
      const agent = (project.people.find(p => p.role === 'agent') || {}).key;
      const latest = await __cp.item('latest');
      const li = await __cp.until(() => document.querySelector('.home-main li.cp-decision[data-state="proposed"]'));
      if (!li || !agent) return { ok: false, detail: 'no proposed decision on the home card, or no agent' };
      const n = li.dataset.n, href = '#/' + latest.address;
      const count = (person, kind) => __cp.owes(person).filter(o => o.kind === kind && o.n === n && o.href === href).length;
      const before = { reviewer: count(project.reviewer, 'decide'), agent: count(agent, 'apply') };
      document.body.dataset.ready = '';
      li.querySelector('.cp-approve').click();
      return { ok: true, n, href, reviewer: project.reviewer, agent, before };
    })()`);
    if (!setup.ok) { report(name, setup); return; }
    await waitReady(cdp);
    const res = await evaluate(cdp, `(async () => {
      const n = ${JSON.stringify(setup.n)}, href = ${JSON.stringify(setup.href)};
      const count = (person, kind) => __cp.owes(person).filter(o => o.kind === kind && o.n === n && o.href === href).length;
      const li = await __cp.until(() => document.querySelector('.home-main li.cp-decision[data-n="' + n + '"]'));
      return { detail: { reviewer: count(${JSON.stringify(setup.reviewer)}, 'decide'),
        agent: count(${JSON.stringify(setup.agent)}, 'apply'), state: li ? li.dataset.state : null } };
    })()`);
    res.detail.before = setup.before;
    res.ok = setup.before.reviewer === 1 && setup.before.agent === 0 &&
      res.detail.reviewer === 0 && res.detail.agent === 1 && res.detail.state === 'approved';
    report(name, res);
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

async function checkConflictToast(cdp, report) {
  const name = '(2h) a 409 on a checkpoint write shows the checkpoint toast and re-renders';
  try {
    const latest = await evaluate(cdp, `__cp.item('latest').then(i => i.id)`);
    await go(cdp, '#/checkpoints/' + latest);
    const res = await evaluate(cdp, `(async () => {
      const li = await __cp.until(() => document.querySelector('.cp-page li.cp-decision[data-state="proposed"]'));
      if (!li) return { ok: false, detail: 'no proposed decision on the record page' };
      const n = li.dataset.n;
      // Answer every POST with a 409 (nothing is written); reads go through.
      const realFetch = window.fetch;
      let posts = 0;
      window.fetch = function (u, init) {
        if (init && init.method === 'POST') {
          posts++;
          return Promise.resolve({ status: 409, ok: false, json: () => Promise.resolve({}) });
        }
        return realFetch(u, init);
      };
      document.body.dataset.ready = '';
      li.querySelector('.cp-approve').click();
      const rerendered = await __cp.until(() => document.body.dataset.ready === '1' && !li.isConnected);
      window.fetch = realFetch;
      const toasts = [...document.querySelectorAll('.toast')].map(t => t.textContent);
      const again = document.querySelector('.cp-page li.cp-decision[data-n="' + n + '"]');
      const detail = { posts, rerendered: !!rerendered, toasts, state: again ? again.dataset.state : null };
      return { ok: posts === 1 && detail.rerendered && detail.state === 'proposed' &&
        toasts.includes('This checkpoint changed on disk \u2014 showing the current version.'), detail };
    })()`);
    report(name, res);
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

async function checkReject(cdp, report) {
  const name = '(2d) Reject with a reason writes the reason';
  const REASON = 'keep it for now (check 2d)';
  try {
    const latest = await evaluate(cdp, `__cp.item('latest').then(i => i.id)`);
    await go(cdp, '#/checkpoints/' + latest);
    const setup = await evaluate(cdp, `(async () => {
      const li = await __cp.until(() => document.querySelector('.cp-page li.cp-decision[data-state="proposed"]'));
      if (!li) return { ok: false, detail: 'no proposed decision left on the record page' };
      li.querySelector('.cp-reject').click();
      const input = await __cp.until(() => li.querySelector('.cp-reason-box input'));
      if (!input) return { ok: false, detail: 'Reject did not open a reason field' };
      input.value = ${JSON.stringify(REASON)};
      document.body.dataset.ready = '';
      li.querySelector('.cp-reject-confirm').click();
      return { ok: true, n: li.dataset.n };
    })()`);
    if (!setup.ok) { report(name, setup); return; }
    await waitReady(cdp);
    const res = await evaluate(cdp, `(async () => {
      const n = ${JSON.stringify(setup.n)};
      const item = await __cp.item(${JSON.stringify(latest)});
      const d = item.decisions.find(x => String(x.n) === n);
      const li = await __cp.until(() => document.querySelector('.cp-page li.cp-decision[data-n="' + n + '"][data-state="rejected"]'));
      const chip = li && li.querySelector('.cp-chip');
      const detail = { state: d && d.state, reason: d && d.reason, chip: chip ? chip.textContent : null };
      return { ok: detail.state === 'rejected' && detail.reason === ${JSON.stringify(REASON)} &&
        !!detail.chip && detail.chip.includes(${JSON.stringify(REASON)}), detail };
    })()`);
    report(name, res);
    await shot(cdp, '2d-record.png');
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

async function checkDblclickComment(cdp, report) {
  const name = '(2e) a double-click comment on a record line lands in the thread file and the panel';
  const TEXT = 'a double-click comment on a record line (check 2e)';
  try {
    const latest = await evaluate(cdp, `__cp.item('latest').then(i => ({ id: i.id, address: i.address }))`);
    await go(cdp, '#/checkpoints/' + latest.id);
    const setup = await evaluate(cdp, `(async () => {
      const block = await __cp.until(() => document.querySelector('.cp-page section[data-section="next"] [data-pid]'));
      if (!block) return { ok: false, detail: 'no Next block on the record page' };
      block.dispatchEvent(new MouseEvent('dblclick', { bubbles: true }));
      const draft = await __cp.until(() => document.querySelector('#thread-panel .thread.draft'));
      if (!draft) return { ok: false, detail: 'the double-click opened no draft' };
      const ta = draft.querySelector('textarea');
      ta.value = ${JSON.stringify(TEXT)};
      ta.dispatchEvent(new Event('input', { bubbles: true }));
      return { ok: true, pid: block.dataset.pid, draftAddress: draft.dataset.address,
               draftPid: draft.dataset.targetPid };
    })()`);
    if (!setup.ok) { report(name, setup); return; }
    // Save writes the thread, then the panel reloads the page.
    await loadAndPrepare(cdp, () => evaluate(cdp,
      `(() => { document.querySelector('#thread-panel .thread.draft .save').click(); return true; })()`));
    const res = await evaluate(cdp, `(async () => {
      const data = await (await fetch('/api/threads?target=' + encodeURIComponent(${JSON.stringify(latest.address)}))).json();
      const onDisk = data.threads.filter(t => t.entries.length &&
        t.entries[t.entries.length - 1].text === ${JSON.stringify(TEXT)});
      const card = await __cp.until(() => [...document.querySelectorAll('#thread-panel .thread')]
        .find(c => c.textContent.includes(${JSON.stringify(TEXT)})));
      return { detail: { onDisk: onDisk.length, pid: onDisk.length ? onDisk[0].anchor.pid : null,
        file: onDisk.length ? onDisk[0].file : null, inPanel: !!card } };
    })()`);
    res.detail.expected = setup;
    res.ok = setup.draftAddress === latest.address && setup.draftPid === setup.pid &&
      res.detail.onDisk === 1 && res.detail.pid === setup.pid && res.detail.inPanel;
    report(name, res);
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

async function checkHistoryReadOnly(cdp, report) {
  const name = '(2f) a history item shows no buttons';
  try {
    const id = await evaluate(cdp, `fetch('/api/checkpoints/items').then(r => r.json())
      .then(items => (items.find(i => i.history) || {}).id || null)`);
    if (!id) { console.log('SKIP  ' + name + '  (this project has no history items)'); return; }
    await go(cdp, '#/checkpoints/' + id);
    const res = await evaluate(cdp, `(async () => {
      const rec = await __cp.until(() => document.querySelector('.cp-page article.cp-record'));
      const chip = rec && rec.querySelector('.cp-head .cp-chip');
      const detail = { id: rec ? rec.dataset.id : null,
        history: !!(rec && rec.classList.contains('history')),
        buttons: rec ? rec.querySelectorAll('button').length : -1,
        chip: chip ? chip.dataset.state : null };
      return { ok: detail.id === ${JSON.stringify(id)} && detail.history && detail.buttons === 0 &&
        detail.chip === 'history', detail };
    })()`);
    report(name, res);
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

async function checkList(cdp, report) {
  const name = '(2g) the checkpoint list shows every item, newest first, with its status';
  try {
    await go(cdp, '#/checkpoints');
    const res = await evaluate(cdp, `(async () => {
      await __cp.until(() => document.querySelector('.cp-page .cp-list'));
      const items = await (await fetch('/api/checkpoints/items')).json();
      const rows = [...document.querySelectorAll('.cp-page .cp-list > li.cp-row')].map(li => ({
        id: li.dataset.id, chip: (li.querySelector('.cp-chip') || {}).textContent }));
      const ok = rows.length === items.length && rows.length > 0 &&
        rows.every((r, i) => r.id === items[i].id && r.chip === items[i].status);
      return { ok, detail: { rows: rows.map(r => r.id + ':' + r.chip) } };
    })()`);
    report(name, res);
    await shot(cdp, '2g-list.png');
  } catch (e) {
    report(name, { ok: false, detail: String(e) });
  }
}

(async () => {
  fs.mkdirSync(outDir, { recursive: true });
```

- [ ] **Step 4: Run them after the P1 checks**

<!-- apply: edit tests/browser/check.js -->
In the main runner, replace:

```js
    await checkReplyCancelClearsStorage(cdp, report);

    await cdp.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: 'dark' }] });
```

with:

```js
    await checkReplyCancelClearsStorage(cdp, report);

    // P2: the home page for every project; the checkpoint views where the module is enabled.
    await checkHome(cdp, report);
    const modules = await evaluate(cdp,
      `fetch('/api/project').then(r => r.json()).then(p => p.modules.map(m => m.name))`);
    if (modules.includes('checkpoints')) {
      await checkAcknowledge(cdp, report);
      await checkApprove(cdp, report);
      await checkConflictToast(cdp, report);
      await checkReject(cdp, report);
      await checkDblclickComment(cdp, report);
      await checkHistoryReadOnly(cdp, report);
      await checkList(cdp, report);
    } else {
      console.log('SKIP  (2b)-(2h) the checkpoints module is not enabled in this project');
    }
    // Back to the reviewer, freshly loaded, for the dark screenshot and the narrow check.
    await go(cdp, '#/reviewer');
    await ensureSettled(cdp);

    await cdp.send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: 'dark' }] });
```

- [ ] **Step 5: Mention the new checks in the runner's docstring**

<!-- apply: edit tests/browser/run_check.py -->
In `tests/browser/run_check.py`, replace:

```python
"""End-to-end browser check of the reviewer view and the shared thread panel.
```

with:

```python
"""End-to-end browser check of the reviewer view, the shared thread panel, the home page and
(when the project enables them) the checkpoint views.
```

- [ ] **Step 6: Run the browser check**

Run: `python tests/browser/run_check.py`
Expected: every check line `PASS` — the 27 P1 lines plus `(2a)`–`(2h)` — and the last line
`OK`. Screenshots `2a-home.png`, `2d-record.png` and `2g-list.png` land in the screenshot
directory (default: `<tmp>/lectern-browser-check`); look at them once.

- [ ] **Step 7: Run the whole suite**

Run: `python -m pytest`
Expected: PASS (no failures; the browser directory is not collected).

- [ ] **Step 8: Commit**

```bash
cd <lectern-repo>
git add tests/browser/check.js tests/browser/run_check.py
git commit -m "Browser check: home page, acknowledge, approve, 409, reject, record comments, history, list

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>"
```
