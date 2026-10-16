# lectern P6 — anchors that survive revisions (seed)

**Date:** 2026-10-16
**Status:** seed. It records the problem, its causes and a direction, found while scoping P5. It is
not approved; it becomes the P6 spec when that phase starts.

## Problem

After a round of agent edits, clicking a thread can scroll to an unrelated paragraph. The error
grows further into a document and with each round of edits.

## Causes (found 2026-10-16)

1. **Pids are positions.** `<item>-p<n>` is the n-th block of the item, so inserting or deleting a
   block shifts every later pid.
2. **The pid is trusted as a fallback**, in three places:
   - A whole-paragraph anchor (no quote) always resolves to the block its pid names now (status
     `block` in `anchors.resolve` and `resolveAnchor`).
   - An anchor whose quote is gone is an orphan, and the reviewer view scrolls to the block its pid
     names (`locate` in `modules/reviewer/static/view.js`). The quote is usually gone because the
     agent rewrote exactly the commented text.
   - A quote found once in the pid's block is painted there as `exact`, without checking its
     context. A common phrase therefore lands in whatever paragraph now holds that pid.
3. **The server does the same** in `ReviewerModule._locator`. A thread's `source` (the file and
   lines given to the agent) can therefore point at the wrong paragraph too.

Answered threads are the ones whose text changed, so the misplacement falls on exactly the threads
waiting for approval.

## Direction

- **Snapshot.** A new anchor also stores the text of its block at comment time. The field name and
  any size cap are still open.
- **Content first, the pid as a hint.** Resolution checks the context even for a single hit in the
  pid's block. A whole-paragraph anchor, or one whose quote is gone, is relocated by its similarity
  to each block. The similarity is measured against the snapshot or, for an anchor without one,
  against its prefix, quote and suffix. The pid only breaks ties.
- **Honest failure.** Below a confidence threshold the thread is shown as "text changed". The card
  says so, and a click goes to the item head or to the best candidate marked as approximate (open
  question). It never goes silently to a wrong paragraph.
- **One resolver, two mirrors.** `anchors.py` and `anchors.js` change together under the parity
  test, and the server's `source` uses the same resolution.
- **Backfill.** `lectern threads reanchor` writes snapshots into existing anchors that resolve
  confidently now.
- **Markdown source lines.** Markdown blocks get `source` lines (a P4 backlog item). The agent is
  then pointed at lines in both formats, and P7 can edit by lines.
- **Change view.** A "Show changes" button on a thread card shows a word diff between the snapshot
  and the block's current text: deletions struck through in red, insertions in green. The owner
  chose to start with the card (2026-10-16). The diff renderer is a shared module, which P7 reuses
  to mark edits in the document.

## Tests

Start from P5's revision round (`tests/browser/revision_round.py`). Its `round.json` expectations
become a browser check on both example projects. The check fails before this phase and passes after
it.

## Open questions

- The similarity measure and its threshold: word-shingle overlap, or a diff ratio.
- Should an agent's reply also refresh a stored "last seen" text, beside the snapshot? Relocation
  would then keep up over several rounds, while the diff still starts from the commented text.
- How math shows in the diff: block text excludes math today, so a changed equation would not show.
- How a diff shows a paragraph that was split in two, or two that were merged.
