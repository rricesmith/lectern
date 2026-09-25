# lectern HTTP API and CLI

The server binds 127.0.0.1 only and reads everything from disk on every request. Every
response carries `Cache-Control: no-store` and `X-Content-Type-Options: nosniff`. Errors are
JSON `{"error": "message"}`.

| Status | Meaning |
|---|---|
| 400 | invalid input; the message names the field |
| 403 | wrong `Host` header, or a cross-origin write |
| 404 | unknown module, item, thread, file or route |
| 409 | the thread file changed since you read its sha; nothing was written |
| 500 | server error; details are on the server console only |

## Reads

| Request | Returns |
|---|---|
| `GET /api/project` | `{name, title, reviewer, people: [{key, name, role}], modules: [{name, title}]}` |
| `GET /api/<module>/items` | `[{address, module, id, title, status?, date?, stub?, badges: []}]` |
| `GET /api/<module>/items/<id>` | the module's item (reviewer: `{address, module, id, title, stub, source, meta: {status, touched, owner, links: [{label, href}]}, blocks: [{pid, tag, html, text}], figures: [...]}`) |
| `GET /api/threads?target=A&target=B&waiting_on=P&state=open\|resolved\|all` | `{threads: [Thread], targets: [{address, file, sha}]}` (no `target`: every item of every module) |
| `GET /files/<root>/<path>` | a file inside a configured root (containment checked after resolving links) |
| `GET /`, `/web/...`, `/modules/<name>/...` | the shell and module assets |

Thread: `{thread_id, address, index, header, anchor, entries: [{speaker, text, verdict?}],
state, archived, pending, waiting_on: [person], file, sha}`. `thread_id` is `module/item#N`
for live threads and `module/item#aN` for archived (read-only) ones.

## Writes

Writes need `Content-Type: application/json`; an `Origin` header, when sent, must be the
server's own. Every write carries the `sha` of the thread file as you last read it (`""` when
the file does not exist yet); a mismatch is a 409. `author` defaults to the reviewer.

| Request | Body | Returns |
|---|---|---|
| `POST /api/threads` | `{target, text, sha, anchor?, header?, author?}` | `{thread_id, sha, file}` |
| `POST /api/threads/entries` | `{thread_id, sha, text?, verdict?: "approved"\|"rejected", author?}` | `{thread_id, sha, file}` |

An anchor is `{pid, quote, prefix, suffix}`; `quote: ""` anchors the whole block.

## CLI

All commands take `--root DIR` before the command name (default: the nearest directory upward
holding `lectern.toml`; for `init`, the current directory).

| Command | Does |
|---|---|
| `lectern init` | write `lectern.toml` and `LECTERN.md` if absent; never overwrites |
| `lectern serve [--port N] [--open]` | run the server (default port 8765) |
| `lectern check` | validate config, readers, paths and links; exit 1 on problems |
| `lectern threads [--target A]... [--waiting-on P] [--state S] [--json]` | list threads; `--json` prints the API object |
| `lectern reply THREAD_ID --as P [--text T] [--verdict approved\|rejected] [--sha SHA] [--json]` | reply or give a verdict |
| `lectern comment ADDRESS --as P --text T [--pid PID [--quote Q]] [--header H] [--sha SHA] [--json]` | start a thread |

`python -m lectern` works everywhere the `lectern` script is not on PATH.

`--sha` is optional on both `reply` and `comment`: without it, the CLI does a fresh read of the
target's current sha before writing, same as always. **Pass `--sha` (the value `threads --json`
last gave you) when scripting a sequence of calls from a saved thread listing** -- otherwise a
file that changed on disk in between (for example: threads archived by hand, which renumbers
every later thread's id) is silently absorbed by the fresh read and the write can land on the
wrong thread. With `--sha` that same staleness is instead refused with the file's "changed on
disk" 409, exactly like the HTTP API. This is the recommended form for agents.
