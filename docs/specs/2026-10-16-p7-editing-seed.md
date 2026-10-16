# lectern P7 — editing in the reviewer (seed)

**Date:** 2026-10-16
**Status:** seed. It records the request and a recommended shape, written while scoping P5. It is
not approved; it becomes the P7 spec when that phase starts, after P6.

## The request (owner, 2026-10-16)

The reviewer wants to change wording directly while reading, as in Overleaf, without opening the
source file and without prompting the agent for small things.

- The reviewer's changes show as tracked changes: deleted text red and struck through, added text
  green.
- At the next agent pass, the edits get an editorial review.
  - If there is no problem, they are accepted with no noise.
  - If the agent sees a problem (a typo, or a claim that disagrees with the rest of the document),
    it opens a thread on the edit, to be discussed and resolved.

## What it changes

This reverses architecture principle 5 ("comment-only on documents … one writer per file") and the
v1 non-goal "editing prose in the browser". The P7 spec must amend both.

A document then has two writers: the reviewer through lectern, and the agent through its own tools.
So every lectern write to a document must be checked against the file's sha, and must touch only
the lines being edited.

## Recommended shape

The owner agreed points 1 and 2 on 2026-10-16; the rest is to confirm when the phase starts.

1. **Edit the source of one block.** An edit control on a block opens that block's source lines
   (markdown or LaTeX) in place, and saving writes back just those lines. Editing the rendered text
   instead (WYSIWYG) would mean mapping each change back through math, macros, citations and
   escapes, which cannot be done reliably for LaTeX. A rendered-text editor for plain prose could
   come later. *(Agreed.)*
2. **The edit lands at once; the review follows.** The file holds the edit immediately, so the
   agent's own edits never meet a stale queue of suggestions. The alternative is to store the edit
   as a suggestion for the agent to apply. That keeps principle 5, but leaves the document behind
   what the reviewer sees. *(Agreed: the owner wants to make a small change to a LaTeX source and
   print it at once, without waiting for a review.)*
3. **An edit log, apart from threads.** Each item has its own log of entries:
   `{id, file, lines, before, after, before_text, author, date, state: unreviewed | accepted | flagged, thread}`.
   In a thread, the reviewer asks and the agent answers; an edit runs the other way. Keeping edits
   apart also keeps P5's rule that only a reviewer closes a thread.
4. **Display.**
   - Unreviewed and flagged edits show as tracked changes in the document, drawn by P6's diff
     renderer over the rendered text.
   - Accepted edits show as plain text.
   - A toggle hides the marks.
   - The thread panel lists the edits waiting for review.
5. **The agent's review.**
   - `lectern edits --unreviewed` lists the edits to review.
   - `lectern edits accept ID` accepts an edit silently.
   - `lectern edits flag ID --text "…"` opens a thread from the agent on the edited block, waiting
     on the reviewer. The edit stays flagged until that thread is resolved.
   - A new guide action asks the agent to check the reviewer's edits for typos, grammar,
     terminology, numbers, and consistency with the rest of the document.
   - Unreviewed edits count in `status` and in the agent's session start.
6. **Off by default.** A project turns editing on.

## Prerequisites

P6 must land first, for three things:
- relocation, because edits move and split paragraphs;
- the diff renderer;
- source lines for markdown blocks.

## Open questions

- May the agent fix a plain typo in an edit itself and accept the edit with a note, instead of
  opening a thread?
- What happens with blocks that share source lines with another block (LaTeX), and with headings,
  equations and captions: edit the shared span, or refuse?
- Undo: can an unreviewed edit be reverted from the page?
- If an edit falls inside a paragraph that has open threads, do those threads get a note?
- How long do accepted edits stay findable: a "show accepted edits" toggle, or only git history?
