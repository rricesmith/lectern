### Record a run

Trigger: you ran a simulation, test, sweep, benchmark or data job whose result anyone may want
later, or one that failed in a way worth remembering.

1. Pick the id: the date and a letter, `YYYY-MM-DD-a`, the next letter free that day under
   `{{runs}}/`.
2. Write `{{runs}}/<id>/run.md`. Front matter between `---` lines: `title` and `started`
   (`YYYY-MM-DD`, optionally `THH:MM`) are required; `finished`, `exit`, `series` (the same
   name for every run of one sweep or campaign), `status` (`scratch`, the default; `kept`;
   `key`; `failed`; `superseded`, with `superseded_by: <id>`) and `author: {{agent}}`. Then any
   of these `## ` sections, as paragraphs: Purpose, Command, Notes; or as `- ` bullets: Code,
   Inputs, Config, Environment, Outputs, Metrics, Assumptions, Conclusions, Checks.
   - Put every reference in backticks: a file as `root:path` (a file root of this project),
     a commit as `repo@sha`, a URL, or an address (`module/item`).
   - Write Config and Metrics bullets as `name: value`; the runs page compares them across a
     series.
   - Record what the run actually used: the commit and whether the tree was clean, the input
     files, every parameter and seed.
3. Mark a run `kept` when its result is used or worth comparing against, `key` when a
   document's figure or conclusion rests on it. When a newer run replaces a kept one, set the
   old one's `status: superseded` and `superseded_by`.
4. Never write run records or anything else into the analysis code's repository: they live
   only under `{{runs}}/`.
5. `python -m {{name}} check` lists a record's problems (an unknown root, a missing output, a
   `superseded_by` that does not exist).
