/* The browser shell: project header, module navigation, hash router (#/module/item),
   pane positions across reloads. A module's view is loaded from /modules/<name>/view.js
   and the shared thread panel is shown beside it. */
import { api, toast } from "./api.js";
import { renderMath } from "./math.js";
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
   restore, scrolling to an item) happen on the final layout. */
function imagesSettled(root) {
  const waiting = [...root.querySelectorAll("img")].filter((img) => !img.complete);
  return Promise.all(waiting.map((img) => new Promise((resolve) => {
    img.addEventListener("load", resolve, { once: true });
    img.addEventListener("error", resolve, { once: true });
  })));
}

function makeCtx() {
  return {
    api, panel, toast, renderMath, imagesSettled,
    project: state.project,
    link: (address) => "#/" + address,
    storageKey,
  };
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
  if (!route.module) {
    if (modules.length) { location.replace("#/" + modules[0].name); return; }
    return finish("No modules are enabled in this project.");
  }
  if (!modules.some((m) => m.name === route.module)) {
    return finish("No module named “" + route.module + "” is enabled.");
  }
  document.querySelectorAll(".modnav a").forEach((a) => {
    a.classList.toggle("here", a.dataset.module === route.module);
  });
  const view = (await import("/modules/" + route.module + "/view.js")).default;
  viewEl.replaceChildren();
  const ctx = makeCtx();
  await view.render(viewEl, route, ctx);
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
  const nav = document.querySelector(".modnav");
  state.project.modules.forEach((m) => {
    const a = document.createElement("a");
    a.href = "#/" + m.name;
    a.textContent = m.title;
    a.dataset.module = m.name;
    nav.appendChild(a);
  });
  window.addEventListener("pagehide", savePanes);
  window.addEventListener("hashchange", () => { show(parseRoute(location.hash)).catch(fail); });
  await show(parseRoute(location.hash));
}

boot().catch(fail);
