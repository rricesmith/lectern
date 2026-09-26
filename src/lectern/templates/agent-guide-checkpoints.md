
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
3. Write the draft (`python -m {{name}} checkpoint template` prints the skeleton) **outside the
   repository** (for example a temp file), or pipe it straight in; then run
   `python -m {{name}} checkpoint new --as {{agent}} --input <path>` (or `--input -` to read the
   draft from stdin). The record is written to `{{records}}/`; a draft with problems is refused
   with every problem listed.
   - Every Done item cites evidence you read yourself this session: a file, a commit
     (`repo@sha`) or an address (`module/item`). **A subagent's report that something passed
     or was verified is not evidence;** cite the file or output it verified. A number cites
     the file it was read from.
   - A decision the reviewer has not approved is `proposed`. Record one as approved
     (`"state": "approved", "by": "{{reviewer}}"`) only if the reviewer approved it in this
     session.
   - Checkpoint text renders `$…$` as math, so never write a bare `$` for money or anything
     else non-math — write "USD 40", not "$40".
4. Commit the record, and push if the project keeps a remote. **Do not stop to ask.** The
   reviewer reviews the committed checkpoint afterwards, and a revert is the safety net.
5. End with one line: *"Checkpoint complete — review it on the home page (checkpoint `<id>`,
   dated `<date>`). Say now if you have feedback or decisions; otherwise this session is
   closed."*
