### Record a run

Trigger: you are about to run a simulation, test, sweep, benchmark or data job whose result
anyone may want later.

1. Start it through {{name}}: `python -m {{name}} run --series <name> --as {{agent}} --purpose
   "<why>" [--code ROOT] [--track ROOT:PATH] [--input ROOT:PATH] [--config-file ROOT:PATH]
   [--param name=value] [--output ROOT:PATH] [--cwd ROOT:PATH] -- <program and its arguments>`.
   A `[modules.runs.series.<name>]` table in `{{name}}.toml` gives a series its defaults
   (`code`, `track`, `inputs`, `config_files`, `outputs`, `cwd`), so the usual call is
   `python -m {{name}} run --series <name> --as {{agent}} -- <program>`.
   - {{name}} records the commit of each code root (and a fingerprint of uncommitted changes to
     the tracked paths), fingerprints the inputs and config files, copies the config files
     beside the record, runs the program (its console output is kept as the run's log), then
     fingerprints the outputs: a declared file, or each file the run wrote under a declared
     directory. It never writes into a code root or a data root; only the program does.
   - Pass every seed and parameter that matters as `--param`; the runs page compares them
     across a series.
2. The record is written to `{{runs}}/<id>/run.md`. Fill in what only you know with your own
   tools: Assumptions and Conclusions (`- ` bullets), and Metrics as `- name: value`. Leave the
   front matter, Code, Inputs, Config, Environment and Outputs as {{name}} wrote them.
3. Mark a run `kept` when its result is used or worth comparing against, `key` when a
   document's figure or conclusion rests on it:
   `python -m {{name}} runs status <id> kept --as {{agent}}`. When a newer run replaces a kept
   one: `python -m {{name}} runs status <old id> superseded --superseded-by <new id> --as
   {{agent}}`.
4. A figure links to its run by itself when its Final image is one of the run's outputs; you
   can also name the run in the manifest's `Made by:` (`runs/<id>`).
5. A run recorded by hand (not through `run`) is a `run.md` you write under `{{runs}}/<id>/`
   in the same format; put each file reference in backticks (`root:path`, `repo@sha`, a URL or
   an address) followed by its `sha256 <hex>` when you know it, or the run cannot go stale.

### Check a stale run

Trigger: `python -m {{name}} status` lists `Check run …` for you (a kept or key run whose code,
inputs, config files or probes changed since it ran). `python -m {{name}} runs show <id>` says
what moved.

1. Decide whether the change can affect the result: read the diff of the tracked code, compare
   the inputs.
2. If it can, rerun (`python -m {{name}} run …`), then mark the old run superseded by the new
   one.
3. If it cannot, say why in one line:
   `python -m {{name}} runs check <id> --as {{agent}} --note "<what moved and why the result
   stands>"`. {{name}} adds the current fingerprints as the check's basis; the run stays stale
   until the reviewer approves the check, which moves the run onto that basis. A rejected check
   leaves it stale: rerun.
