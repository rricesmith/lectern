### Add a figure

Trigger: you make or update a plot.

1. Save a **new** plot as SVG and as PNG, side by side, with the same name, so a person can edit
   the SVG without asking for a regeneration. Existing PNG-only plots are fine as they are.
2. Add or update its entry in the figure manifest (`{{manifest}}`): `Status`, the paths
   (`Reference`, `Candidates`, `Final`, each a backticked `root:path`), `Made by`.
3. Place it in the document in a `figure` environment with `\label{fig:<id>}`, where
   `<id>` is the manifest id, and `\includegraphics` of the manifest's `Final` file. The
   caption lives in `\caption`; everything else about the figure lives in the manifest.

Manifest entry format (`<id>` is a slug: lowercase letters, digits and hyphens; an entry with any
other id is skipped):

    ### <id>: <short title>
    - **Status:** to-make | candidate | final
    - **Key:** yes | no
    - **Reference:** `root:path` (note)
    - **Candidates:**
      - `root:path/` — a directory is a gallery
    - **Final:** `root:path`
    - **Made by:** script, arguments, input
    - **To make:** what would make it, and what it waits on
    - **Notes:** …

### Act on a figure thread

Trigger: a thread on `figures/<id>` waits on you (it is listed by
`threads --waiting-on {{agent}}`).

1. Read the thread: it asks for a manifest change (status, key plot, which candidate is final) or
   a remake.
2. Edit the manifest entry, or record the remake under `To make`. {{name}} never edits the
   manifest itself.
3. Reply with what changed, passing the thread file's current `--sha`.
