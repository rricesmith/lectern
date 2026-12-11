# lectern

A local web workspace for a research project run by one human with one or more AI agents. The
human reads the project's documents in a browser and comments on them; agents read and answer the
same threads through the CLI, the HTTP API or the files.

At the end of a session an agent writes a checkpoint record (`lectern checkpoint new`); the home
page opens on the latest one, with who owes what. The human reads it, comments on any line,
acknowledges it and approves or rejects each proposed decision; `lectern status` tells an agent
what it owes as a result.

Only the human closes a thread (Approve or Reject on the page); an agent replies and the thread
waits on the human again.

Comments follow their text as the documents are revised: a thread is found again by the
paragraph's content, not its position. "Show changes" on its card shows what changed since the
comment, and a card says so when its text was edited or can no longer be found for certain.

With `editing = true` under `[modules.reviewer]` (it is off by default), the human can also
change wording on the page: Edit opens a paragraph's source lines in its place, and Save writes
them to the file at once, changing nothing else in it. Each edit shows as a tracked change until
an agent reviews it with `lectern edits`. The agent accepts it, with a note when it fixed a slip,
or flags it, which opens a thread. Until then the human can revert it. A text editor holding a
document in an old buffer can still overwrite such an edit when it saves, so re-read a document
before editing it by hand.

Documents are markdown or LaTeX. Either way, lectern tells an agent which source lines a comment
is about. For LaTeX, `lectern init --format latex` points the reviewer at the main file; lectern
renders it for review (it never compiles), numbers headings, figures, tables and equations (from
the last compile's `.aux` when it is up to date), and resolves references and citations.

A project can also enable a `figures` module: a manifest of the project's figures (a reference
image, candidates, and a final pick), cited from documents as `**Figure <id>**` (markdown) or by
`\label{fig:<id>}` (LaTeX). Comments on a figure are threads like any other; an agent updates the
manifest, never the images themselves.

## Quick start

Needs Python 3.11 or later. From the unpacked lectern folder (`-e` instead keeps the install
pointed at the folder, for working on lectern itself):

    python -m pip install <path-to-lectern>
    cd <your project>
    python -m lectern init        # writes lectern.toml and LECTERN.md (never overwrites);
                                  # --format latex for a LaTeX project
    python -m lectern check       # validates the config, readers and paths
    python -m lectern guide --write   # after a config change or a lectern update: refresh
                                      # LECTERN.md (check reports a stale one)
    python -m lectern serve --open

Everything lectern knows is in plain files under your project. It binds 127.0.0.1 only.

### Every project from one page

`lectern init` also registers the project on this computer (`python -m lectern register` does it
for a project made earlier). Then:

    python -m lectern launch             # opens the project hub at http://127.0.0.1:8760/
    python -m lectern shortcut           # Windows: a desktop shortcut that does the same
                                         # (--start-menu; --startup starts the hub at login)

The hub lists every registered project. Open starts that project's server in the background on
its own port (8770 and up, kept from registration, so a bookmark keeps working) and goes there;
no terminal has to stay open. Stop and Restart act on it (Restart picks up an updated lectern);
Shut down stops every server the hub started, then the hub. Closing a browser tab stops nothing.
`python -m lectern projects` lists the projects and whether each is running.

The HTTP API and the CLI are described in [docs/api.md](docs/api.md). Agents working in a
project read the `LECTERN.md` that `lectern init` writes there. Working on lectern itself:
[AGENTS.md](AGENTS.md).

The vendored KaTeX under `src/lectern/web/katex/` carries its own license.
