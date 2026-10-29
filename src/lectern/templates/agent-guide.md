# {{title}}: working with {{name}}

This project is reviewed in **{{name}}**, a local web workspace. The human reviewer reads the
documents in a browser and comments on them; agents answer in the same threads through the
commands below. Read this file at the start of every session.

## People

| Key | Name | Role |
|---|---|---|
{{people}}

## Where things live

| What | Where |
|---|---|
{{files}}

{{documents}}## Threads

Every comment is a thread in a markdown file (see "Where things live"):

    ## ¶12 · "quoted text"
    <!-- anchor: {"pid": "...", "quote": "...", "prefix": "...", "suffix": "..."} -->

    **{{reviewer}}:** the comment

    **{{agent}}:** the reply

- Only the reviewer closes a thread: with Approve or Reject on the page, or with a
  `RESOLVED <date>` note of their own. After you make a change, reply saying what changed; the
  thread then waits on the reviewer. Never begin a reply with `APPROVED`, `REJECTED` or
  `RESOLVED`: {{name}} refuses it.
- Write only as yourself (`--as {{agent}}`), never as the reviewer.
- An anchor may also carry `snapshot` (the paragraph's text when the comment was made) and
  `seen` (its text when a reply last found it). {{name}} writes both: a reply refreshes `seen`
  in the same write. Leave them alone when editing a thread file by hand.
- A `[pending …]` entry is a placeholder: whoever wrote it owes the next entry, and their
  reply replaces it.
- A thread waits on the reviewer after an agent entry, and on the agents after a reviewer
  entry. `{{name}} threads --waiting-on {{agent}}` lists what you owe.
- Prefer `{{name}} reply` / `{{name}} comment` over editing a thread file by hand. Hand edits
  are allowed at any time -- e.g. moving resolved threads to an archive file. The sha check
  only protects `{{name}}`'s own writes from silently overwriting a hand edit they have not
  seen yet (a stale write gets a 409 instead); it does not work the other way -- a hand edit
  made from a stale editor buffer will happily overwrite whatever `{{name}}` wrote in between,
  with no warning at all. So re-read the thread file immediately before making a hand edit,
  and afterward -- archiving renumbers the remaining thread ids -- re-list
  (`{{name}} threads --json`) and pass the fresh `--sha` before replying to anything that
  could have shifted.
- {{name}} never edits documents. When a thread asks for a change, make it in the document
  yourself, then reply in the thread saying what changed.
- `{{name}} threads --json` gives each reviewer thread a `source`: the file and lines its
  anchor points at now (`{{name}} threads` prints them as `at <file>:<lines>`). Look there: the
  quoted text is what the page shows, which can differ from the source (rendered references,
  math, escapes). `source.status` says how sure the location is. `approximate` ("best guess")
  means the paragraph changed too much to be certain: read around it. `orphan` ("text not
  found") gives the whole document. `changed` means the commented words were edited.
- A `*.md.lock` file next to a thread file is transient (created and removed around each
  write); projects may add `*.md.lock` to `.gitignore`.

## Commands

| Command | Does |
|---|---|
| `python -m {{name}} serve --open` | start the local server and open the browser |
| `python -m {{name}} check` | validate the config, readers, paths and links |
| `python -m {{name}} threads --waiting-on {{agent}}` | list the threads you owe |
| `python -m {{name}} threads --target reviewer/<id> --json` | one item's threads as JSON |
| `python -m {{name}} reply <thread_id> --as {{agent}} --text "…" --sha <sha>` | reply to a thread |
| `python -m {{name}} comment reviewer/<id> --as {{agent}} --text "…" --sha <sha> [--pid P --quote Q]` | start a thread |
{{checkpoint_commands}}
**Pass `--sha`** (the value `threads --json` just gave you for that target) on `reply` and
`comment` -- the recommended form for agents. Without it the CLI does a fresh read instead,
which can silently retarget a write if the file changed underneath you (for example, threads
archived by hand, which renumbers every later thread's id); with `--sha` that same staleness
is refused with a 409 instead.

The same operations exist as HTTP calls; see the {{name}} repository's `docs/api.md`.

## Actions

### Session start

Trigger: the start of any working session.

1. `python -m {{name}} check`; fix or report anything it lists.
2. `python -m {{name}} threads --waiting-on {{agent}}` to see what you owe.
{{session_checkpoints}}
### Reply to waiting threads

Trigger: `threads --waiting-on {{agent}}` lists anything.

1. Read the thread and the text it anchors to.
2. If it asks for a change, make the change in the document first.
3. Reply with `python -m {{name}} reply <thread_id> --as {{agent}} --text "…" --sha <sha>`
   (the sha from the `threads --json` you just read), saying what you changed or why you
   did not.

{{figure_actions}}
{{checkpoint_actions}}
