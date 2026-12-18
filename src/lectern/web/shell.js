/* The browser shell: project header, module navigation, hash router (#/module/item; #/ is
   the home page), pane positions across reloads. A module's view is loaded from
   /modules/<name>/view.js, the home view from /web/home.js, and the shared thread panel is
   shown beside it. */
import { api, toast } from "./api.js";
import { installLightbox } from "./lightbox.js";
import { renderMath } from "./math.js";
import { installPanelSplitter } from "./splitter.js";
import { ThreadPanel } from "./threads.js";

const viewEl = document.getElementById("view");
const panel = new ThreadPanel(document.getElementById("thread-panel"),
                              document.getElementById("comment-button"));
const state = { project: null };

export function parseRoute(hash) {
  const parts = (hash || "").replace(/^#\/?/, "").split("/").filter(Boolean);
  return { module: parts[0] || null, item: parts.length > 1 ? decodeURIComponent(parts[1]) : null };
}

function storageKey(name) {
  return state.project.name + ":" + state.project.title + ":" + name;
}

/* Resolves once every <img> under root has loaded or failed, so measurements (scroll
   restore, scrolling to an item) happen on the final layout. A `loading="lazy"` image far
   below the fold (e.g. a figure manifest slot near the end of a long, many-document reviewer
   page) may sit well past the browser's own load-distance heuristic and never fire on its
   own -- settling the layout on demand is exactly this function's job, so it flips such an
   image to eager once it is asked to wait for it, rather than waiting on a heuristic that may
   never trigger. */
function imagesSettled(root) {
  const waiting = [...root.querySelectorAll("img")].filter((img) => !img.complete);
  return Promise.all(waiting.map((img) => new Promise((resolve) => {
    img.addEventListener("load", resolve, { once: true });
    img.addEventListener("error", resolve, { once: true });
    if (img.loading === "lazy") img.loading = "eager";
  })));
}

function makeCtx() {
  return {
    api, panel, toast, renderMath, imagesSettled,
    project: state.project,
    link: (address) => "#/" + address,
    storageKey,
    refresh,
  };
}

/* Re-render the current route in place, e.g. after a write: pane positions are kept, and
   typed thread drafts survive because the panel persists them. */
function refresh() {
  savePanes();
  return show(parseRoute(location.hash)).catch(fail);
}

/* Chromium restores the window's scroll position on reload but never an inner scroll
   container's, and the window never scrolls in the wide layout: save every pane on pagehide
   (sessionStorage: per tab, survives a reload) and restore after the next render. */
function savePanes() {
  if (!state.project) return;
  const pos = {};
  document.querySelectorAll("[data-scroll-key]").forEach((el) => {
    pos[el.dataset.scrollKey] = el.scrollTop;
  });
  try { sessionStorage.setItem(storageKey("scroll"), JSON.stringify(pos)); }
  catch (e) { /* storage unavailable: start at the top */ }
}

function restorePanes() {
  let pos = null;
  try {
    const saved = sessionStorage.getItem(storageKey("scroll"));
    if (saved) {
      sessionStorage.removeItem(storageKey("scroll"));
      pos = JSON.parse(saved);
    }
  } catch (e) { pos = null; }
  if (!pos) return false;
  document.querySelectorAll("[data-scroll-key]").forEach((el) => {
    const top = pos[el.dataset.scrollKey];
    if (typeof top === "number") el.scrollTop = top;
  });
  return true;
}

function finish(message) {
  if (message) viewEl.textContent = message;
  document.body.dataset.ready = "1";
}

async function show(route) {
  document.body.dataset.ready = "";
  const modules = state.project.modules;
  const name = route.module || "home";
  if (name !== "home" && !modules.some((m) => m.name === name)) {
    return finish("No module named “" + name + "” is enabled.");
  }
  document.querySelectorAll(".modnav a").forEach((a) => {
    a.classList.toggle("here", a.dataset.module === name);
  });
  const url = name === "home" ? "/web/home.js" : "/modules/" + name + "/view.js";
  const view = (await import(url)).default;
  viewEl.replaceChildren();
  const ctx = makeCtx();
  await view.render(viewEl, route, ctx);
  // The home page has no thread panel unless one of its cards holds commentable text; a view
  // that sets `wide` (the map) has none at all.
  document.body.classList.toggle("no-panel", view.wide === true ||
    (name === "home" && !view.threadTargets(route).length));
  await panel.show(view, route, ctx);
  restorePanes();
  const primary = document.querySelector("[data-primary-pane]");
  if (primary) primary.focus({ preventScroll: true });
  finish();
}

function fail(e) {
  console.error(e);
  toast("Could not show this page: " + (e && e.message ? e.message : e));
  document.body.dataset.ready = "1";
}

async function boot() {
  try {
    state.project = await api.get("/api/project");
  } catch (e) {
    return finish("Could not load the project: " + e.message);
  }
  document.title = state.project.title;
  document.querySelector(".brand").textContent = state.project.title;
  // The panel's saved width, before the first route renders.
  installPanelSplitter(document.getElementById("panel-splitter"),
                       document.getElementById("app"), storageKey);
  const nav = document.querySelector(".modnav");
  [{ name: "home", title: "Home" }].concat(state.project.modules).forEach((m) => {
    const a = document.createElement("a");
    a.href = m.name === "home" ? "#/" : "#/" + m.name;
    a.textContent = m.title;
    a.dataset.module = m.name;
    nav.appendChild(a);
  });
  window.addEventListener("pagehide", savePanes);
  installLightbox(document);           // the figure viewer, for every view
  // A malformed hash (e.g. a bad %-escape decodeURIComponent chokes on) must not crash the
  // router uncaught -- parseRoute runs synchronously, before show()'s own .catch(fail) can see
  // it, so it needs its own try/catch here.
  window.addEventListener("hashchange", () => {
    try {
      show(parseRoute(location.hash)).catch(fail);
    } catch (e) {
      fail(e);
    }
  });
  // A real navigation away (not an in-app hash change, which restoreUnsaved() handles) would
  // otherwise silently drop a typed draft or reply; sessionStorage already keeps the text
  // (ThreadPanel's per-keystroke save), so this only needs to ask the browser to confirm.
  //
  // A save's own post-success location.reload() is a navigation too, and without the flag
  // check below this same handler would fire for it -- at that instant the draft/reply text is
  // still technically in the DOM (save() clears it, but that happens moments before reload()
  // and the check here runs synchronously during the reload, a race this code must not depend
  // on winning). navigatingAfterWrite is set unconditionally right before that reload, so this
  // handler recognises its own navigation and never prompts for it.
  window.addEventListener("beforeunload", (ev) => {
    if (panel.navigatingAfterWrite) return;
    if (panel.hasTypedDraft() || panel.hasTypedReplies()) {
      ev.preventDefault();
      ev.returnValue = "";
    }
  });
  await show(parseRoute(location.hash));
}

boot().catch(fail);
