# Lectern

Lectern is a co-work application for writing and editing with AI agent(s).

You read your project's documents (markdown or LaTeX) in a browser and comment on them; agents
read and answer the same threads through a command line, an HTTP API or the plain files.
Everything lives in files in your project, and it runs locally (127.0.0.1 only).

> **Note:** this is not broadly tested. Features are only added as I've needed them (and fixed as
> I use them). Suggestions or additions are welcome.

## Main features

- **Reviewer**
  - Keep track of pinned conversational threads attached to locations in your document. Threads
    follow their text as the document is revised.
  - Make suggested edits, reviewed by an agent.
  - Highlight concerns or fixes, opening threads for an agent to resolve and respond to.
- **Checkpoint**
  - Designed for active research projects. When working in a coding harness, use the checkpoint
    skill when done for the agent to write up an automatic summary of the session and the work
    performed: what was done (with evidence), decisions for you to approve or reject, and who owes
    what next.

## Design choices

- Only humans choose when to close threads
- Agents review all human edits for catching prose mistakes and comment when edits change the
  shape or direction of the content
- Comments are attached to text, not position
- Files act as the only database, so everything is readable and versioned with git
- Runs locally with nothing beyond Python

## Examples

A chapter excerpt in the reviewer: comment threads in the panel on the right, an agent's reply
waiting on the reviewer, and a reviewer's edit shown as a tracked change until the agent reviews it.

![The reviewer: a LaTeX document with its thread panel](docs/images/reviewer.png)

The home page: counts across the top, then what waits on you (decisions approve or reject in
place), the latest activity, and the documents and figures.

![The home page: tiles, "Your turn", Activity and the module cards](docs/images/home.png)

## Quick start

Needs Python 3.11 or later.

    python -m pip install git+https://github.com/rricesmith/lectern
    cd <your project>
    python -m lectern init        # writes lectern.toml and LECTERN.md (never overwrites);
                                  # --format latex for a LaTeX project
    python -m lectern check       # validates the config, readers and paths
    python -m lectern launch      # opens the project list; click a project to open it

`init` adds the project to the list on this computer (`lectern register` adds an existing one).
`launch` starts a small background server for that list and the projects you open from it, so no
terminal has to stay open; Shut down on the list stops them all. `python -m lectern shortcut`
puts a desktop shortcut to it on Windows (`--start-menu`, `--startup` for the other places).
To serve one project directly instead: `python -m lectern serve --open`.

Agents working in a project read the `LECTERN.md` that `init` writes there: it tells them how to
find the threads waiting on them, reply, review edits and write a checkpoint.

## How it works

- **People**: `lectern.toml` names who takes part, and every comment, reply and edit is
  recorded under one of their keys. The starter config has `HM` (the human reviewer: whatever
  you do on the page is written as them) and `AI` (the agent); rename them as you like.
- **Threads** are markdown files next to your documents (`**HM:** …` / `**AI:** …`). Only the
  human closes a thread (Approve or Reject on the page); an agent replies and the thread waits on
  the human again. A thread is found again by its paragraph's content, not its position, and
  "Show changes" on its card shows what changed since the comment.
- **Edits**: Edit opens a paragraph's source lines in place and Save writes them to the file
  (`editing = false` under `[modules.reviewer]` makes the page read-only). Each edit shows as a tracked
  change until an agent reviews it with `lectern edits`: it accepts it, with a note when it fixed
  a slip, or flags it, which opens a thread. Until then the human can revert it.
- **Checkpoints**: an agent writes one at the end of a session (`lectern checkpoint new`). The
  human reads it, comments on any line, acknowledges it and approves or rejects each proposed
  decision; `lectern status` tells an agent what it owes as a result.
- **LaTeX**: `lectern init --format latex` points the reviewer at the main file. Lectern renders
  it for review (it never compiles), numbers headings, figures, tables and equations (from the
  last compile's `.aux` when it is up to date), and resolves references and citations.
- **Figures**: the `figures` module keeps a manifest of the project's figures (a reference
  image, candidates and a final pick), cited from documents as `**Figure <id>**` (markdown) or
  by `\label{fig:<id>}` (LaTeX). `init` writes an empty manifest at `figures/manifest.md` for the
  agent to fill in.
- **Runs**: the `runs` module lists the records the agent keeps of each simulation, test, sweep
  or data job (`lectern/runs/<id>/run.md`: purpose, command, code commit, inputs, config,
  outputs, metrics, assumptions, conclusions), grouped by series with their parameters and
  metrics side by side. `lectern run -- <program>` records a run for you: the commit of each
  code root, fingerprints of the inputs, config files and outputs, and the program's log. A
  kept run whose tracked code, inputs or probes changed since is marked stale; the agent either
  reruns it or proposes a check saying why the result stands, and you approve or reject it. A
  figure links to the run that made it. Comment on a run's assumptions and conclusions as on a
  document. Lectern only reads the code and data a run points at.
- **Map**: every item as a node in its lane (documents, figures, runs, data, with the
  checkpoints along the bottom), linked to what it cites, shows, was made by or reads. A node's
  size weighs how connected it is, how much attention it had and how much evidence supports it;
  three sliders set the weights, so you can see which sections had the most work and which are
  least supported. `lectern graph --dot` gives the same graph to other tools.

The HTTP API and the CLI are described in [docs/api.md](docs/api.md). Working on lectern itself:
[AGENTS.md](AGENTS.md).

## License

MIT (see [LICENSE](LICENSE)). The vendored KaTeX under `src/lectern/web/katex/` carries its own
license.
