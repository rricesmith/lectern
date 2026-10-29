### Review the reviewer's edits

Trigger: `python -m {{name}} edits --state unreviewed` lists anything.

The reviewer edits documents from the page. Each edit is already in the file, and the page shows
it as a tracked change until you review it. For each edit:

1. Read it in context: `edits` prints where its block is now and a diff of its source.
2. Check:
   - typos and grammar;
   - terminology and notation, against the rest of the document;
   - numbers, against their sources;
{{latex_check}}   - consistency with what the document says elsewhere.
3. Then do one of three things:
   - **Nothing wrong:** `python -m {{name}} edits accept <id> --as {{agent}}`.
   - **A plain typo or grammar slip:** fix the slip in the source yourself, then
     `python -m {{name}} edits accept <id> --as {{agent}} --note "what you fixed"`. The reviewer
     sees the note. Never change the reviewer's meaning this way.
   - **Anything that needs the reviewer** (a claim, a number, a term, a style choice):
     `python -m {{name}} edits flag <id> --as {{agent}} --text "…"`. This opens a thread on the
     edited block, waiting on the reviewer; leave the text as the reviewer wrote it.
