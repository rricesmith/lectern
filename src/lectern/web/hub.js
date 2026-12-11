/* The project hub page (served by `lectern hub`): one card per registered project, with Open
   (start its server if needed, then go there), Stop, Restart and Unregister. Actions name a
   project by its registry index; the hub looks up the folder itself. The list is read again
   after every action and whenever the page comes back into view. Closing the page stops
   nothing; Shut down stops the servers the hub started, then the hub, and the page then says
   how to start it again. */

// The tool's name comes from the hub (GET /hub/api/projects), never spelled here; it is
// remembered so the page can still say how to start the hub once the hub is gone.
let toolName = "";

function h(tag, cls, text) {
  const el = document.createElement(tag);
  if (cls) el.className = cls;
  if (text !== undefined && text !== null) el.textContent = text;
  return el;
}

async function call(method, path) {
  const init = { method, headers: { Accept: "application/json" }, cache: "no-store" };
  if (method === "POST") {
    init.headers["Content-Type"] = "application/json";
    init.body = "{}";
  }
  const r = await fetch(path, init);   // a network failure throws: the hub is gone
  const data = await r.json().catch(() => ({}));
  if (!r.ok) {
    const err = new Error(data.error || "HTTP " + r.status);
    err.status = r.status;
    throw err;
  }
  return data;
}

const main = document.getElementById("hub");
const shutdownButton = document.getElementById("hub-shutdown");

/* The hub is off (shut down here, or not answering): say so and how to start it again. */
function showOff(heading, stoppedHere = false) {
  shutdownButton.hidden = true;
  main.replaceChildren();
  const card = h("section", "card hub-off");
  card.appendChild(h("h2", "card-title", heading));
  if (stoppedHere) {
    card.appendChild(h("p", null, "The project servers it started are stopped too. (Closing " +
                                  "a tab never stops anything.)"));
  }
  const hint = h("p");
  hint.append("Start it again with the desktop shortcut, or run ",
              h("code", null, `python -m ${toolName || "<tool>"} launch`), " in a terminal.");
  card.appendChild(hint);
  main.appendChild(card);
}

function showError(card, message) {
  let el = card.querySelector(".hub-action-error");
  if (!el) {
    el = h("p", "card-error hub-action-error");
    card.appendChild(el);
  }
  el.textContent = message;
}

const STATE_LABELS = { up: "running", down: "stopped", conflict: "port in use" };

function stateOf(p) {
  if (!p.exists) return ["missing", "folder not found"];
  return [p.state, STATE_LABELS[p.state] || p.state];
}

function owesText(owes) {
  if (!owes) return "";
  return owes.map((o) => `${o.key} owes ${o.count}`).join(" · ");
}

function button(label, onClick, title) {
  const b = h("button", "hub-button", label);
  b.type = "button";
  if (title) b.title = title;
  b.addEventListener("click", onClick);
  return b;
}

function projectCard(p) {
  const card = h("section", "card hub-project");
  card.dataset.index = String(p.index);
  const [state, stateLabel] = stateOf(p);
  card.dataset.state = state;

  const head = h("div", "hub-head");
  const title = p.state === "up" ? h("a", "hub-title", p.title || p.path)
                                 : h("span", "hub-title", p.title || p.path);
  if (p.state === "up") title.href = p.url;
  head.appendChild(title);
  const pill = h("span", "hub-state", stateLabel);
  pill.dataset.state = state;
  head.appendChild(pill);
  card.appendChild(head);

  card.appendChild(h("div", "hub-path", `${p.path}  ·  port ${p.port}`));
  if (p.error && p.exists) card.appendChild(h("p", "card-error", p.error));
  if (p.detail) card.appendChild(h("p", "card-error", p.detail));
  if (p.state === "up" && !p.started_here) {
    card.appendChild(h("p", "row-detail", "Started outside the hub; stop it where it was " +
                                          "started."));
  }
  const owes = owesText(p.owes);
  if (owes) card.appendChild(h("p", "hub-owes", owes));

  const actions = h("div", "hub-actions");
  const run = (label, path, after) => async (event) => {
    const all = actions.querySelectorAll("button");
    all.forEach((b) => { b.disabled = true; });
    event.target.textContent = label;
    try {
      const data = await call("POST", path);
      if (after) after(data);
      else await refresh();
    } catch (e) {
      if (e.status === undefined) return showOff("The hub is not answering");
      all.forEach((b) => { b.disabled = false; });
      await refresh();
      const again = main.querySelector(`.hub-project[data-index="${p.index}"]`);
      if (again) showError(again, e.message);
    }
  };
  const base = `/hub/api/projects/${p.index}`;
  const usable = p.exists && !p.error && p.state !== "conflict";
  if (usable) {
    actions.appendChild(button("Open", run(p.state === "up" ? "Opening…" : "Starting…",
                                           `${base}/open`,
                                           (data) => { window.location.href = data.url; })));
  }
  if (p.started_here) {
    actions.appendChild(button("Stop", run("Stopping…", `${base}/stop`)));
    actions.appendChild(button("Restart", run("Restarting…", `${base}/restart`),
                               "Start it again, running the code as it is now"));
  }
  const unregister = run("Removing…", `/hub/api/unregister/${p.index}`);
  actions.appendChild(button("Unregister", (event) => {
    if (window.confirm(`Remove ${p.title || p.path} from this list? Its files are not ` +
                       "touched; the register command adds it back.")) unregister(event);
  }, "Remove from this list (the project's files are untouched)"));
  card.appendChild(actions);
  return card;
}

async function refresh() {
  let data;
  try {
    data = await call("GET", "/hub/api/projects");
  } catch (e) {
    if (e.status === undefined) return showOff("The hub is not answering");
    main.replaceChildren(h("p", "card-error", e.message));
    return;
  }
  toolName = data.name;
  main.replaceChildren();
  if (!data.projects.length) {
    const card = h("section", "card");
    const p = h("p", "card-empty");
    p.append("No projects registered yet. Run ",
             h("code", null, `python -m ${toolName} register`),
             " in a project folder (", h("code", null, `${toolName} init`),
             " registers a new one), then reload this page.");
    card.appendChild(p);
    main.appendChild(card);
    return;
  }
  for (const p of data.projects) main.appendChild(projectCard(p));
}

shutdownButton.addEventListener("click", async () => {
  if (!window.confirm("Shut down the hub and every project server it started?")) return;
  shutdownButton.disabled = true;
  try {
    await call("POST", "/hub/api/shutdown");
  } catch (e) {
    if (e.status !== undefined) {
      shutdownButton.disabled = false;
      main.prepend(h("p", "card-error", e.message));
      return;
    }
  }
  showOff("The hub is off", true);
});

document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible" && !shutdownButton.hidden) refresh();
});

refresh();
