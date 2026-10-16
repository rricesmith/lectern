/* Column handles (P5 spec §5): the thread panel's width on every page, and the reviewer's
   contents column. A handle sits in the 32 px gap between two columns: drag it, or focus it and
   use ←/→ (with Shift, four times the step); a double-click restores the default width; Enter,
   or dragging past the minimum, collapses the contents column. Widths are a browser preference,
   saved per project in localStorage (P5 decision 8), and applied before the view is painted, so
   the reload after a save does not jump. The bounds are pure functions, tested under Node. */

export const GAP = 32;
export const DOC_MIN = 360;
export const PANEL = { min: 260, def: 340 };
export const TOC = { min: 140, max: 400, def: 220 };
const STEP = 16;
const COLLAPSE_SLACK = 40;      // dragging this far past the minimum collapses the contents
const TOC_OPEN_FROM = 1100;     // narrower windows start with the contents collapsed

export function clampWidth(want, bounds) {
  return Math.round(Math.min(bounds.max, Math.max(bounds.min, want)));
}

/* The panel in an app whose content box is `inner` px wide: 260 px up to half of it, and never
   so wide that the document column drops under 360 px. */
export function panelBounds(inner) {
  const max = Math.min(Math.floor(inner / 2), inner - GAP - DOC_MIN);
  return { min: PANEL.min, max: Math.max(PANEL.min, max) };
}

/* The contents column in a view `inner` px wide: 140-400 px, and never so wide that the
   document column drops under 360 px. */
export function tocBounds(inner) {
  return { min: TOC.min, max: Math.max(TOC.min, Math.min(TOC.max, inner - GAP - DOC_MIN)) };
}

function load(key) {
  try { return localStorage.getItem(key); } catch (e) { return null; }
}

function save(key, value) {
  try {
    if (value === null) localStorage.removeItem(key); else localStorage.setItem(key, String(value));
  } catch (e) { /* storage unavailable: the width lasts until the next reload */ }
}

function storedWidth(key, fallback) {
  const n = parseInt(load(key), 10);
  return Number.isFinite(n) && n > 0 ? n : fallback;
}

function contentWidth(el) {
  const cs = getComputedStyle(el);
  return el.clientWidth - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight);
}

/* Wire one handle. `o`: {label, sign: +1 when dragging right widens the column, -1 when it
   narrows it; width(), apply(w), bounds(), def, keep(w or null: the saved preference);
   collapse: {get(), set(on)} for a column that can collapse}. */
function makeSplitter(handle, o) {
  handle.setAttribute("role", "separator");
  handle.setAttribute("aria-orientation", "vertical");
  handle.setAttribute("aria-label", o.label);
  handle.tabIndex = 0;
  const collapsed = () => !!(o.collapse && o.collapse.get());
  const show = () => {
    const b = o.bounds();
    handle.setAttribute("aria-valuemin", String(b.min));
    handle.setAttribute("aria-valuemax", String(b.max));
    handle.setAttribute("aria-valuenow", String(collapsed() ? 0 : Math.round(o.width())));
  };
  const set = (want) => { o.apply(clampWidth(want, o.bounds())); show(); };

  // Move and up are listened for on the window, not captured on the handle, so the drag keeps
  // following the pointer over any pane (and a synthetic drag in the browser check works).
  handle.addEventListener("pointerdown", (ev) => {
    if (ev.button !== 0) return;
    ev.preventDefault();
    const x0 = ev.clientX;
    const w0 = collapsed() ? o.bounds().min - COLLAPSE_SLACK : o.width();
    handle.classList.add("dragging");
    document.body.classList.add("resizing");
    const move = (e) => {
      const want = w0 + o.sign * (e.clientX - x0);
      if (o.collapse) {
        const off = want < o.bounds().min - COLLAPSE_SLACK;
        if (off !== collapsed()) o.collapse.set(off);
        if (off) { show(); return; }
      }
      set(want);
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", up);
      handle.classList.remove("dragging");
      document.body.classList.remove("resizing");
      if (!collapsed()) o.keep(Math.round(o.width()));
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    window.addEventListener("pointercancel", up);
  });
  handle.addEventListener("keydown", (ev) => {
    if (ev.key === "Enter" && o.collapse) {
      ev.preventDefault();
      o.collapse.set(!collapsed());
      show();
      return;
    }
    if (ev.key !== "ArrowLeft" && ev.key !== "ArrowRight") return;
    ev.preventDefault();
    if (collapsed()) return;
    const step = (ev.shiftKey ? 4 : 1) * STEP * (ev.key === "ArrowRight" ? 1 : -1) * o.sign;
    set(o.width() + step);
    o.keep(Math.round(o.width()));
  });
  handle.addEventListener("dblclick", () => {
    if (collapsed()) o.collapse.set(false);
    set(o.def);
    o.keep(null);
  });
  show();
  return { show };
}

/* The thread panel's handle, in the shell (#panel-splitter between the view and the panel).
   The width is the CSS variable --panel-w on the root element. */
export function installPanelSplitter(handle, app, storageKey) {
  const key = storageKey("layout:panel-w");
  let pref = storedWidth(key, PANEL.def);
  let width = pref;
  const bounds = () => panelBounds(contentWidth(app));
  const apply = (w) => {
    width = w;
    document.documentElement.style.setProperty("--panel-w", w + "px");
  };
  apply(clampWidth(pref, bounds()));
  const handleApi = makeSplitter(handle, {
    label: "Resize the thread panel", sign: -1, def: PANEL.def, width: () => width, apply,
    bounds, keep: (w) => { pref = w === null ? PANEL.def : w; save(key, w); },
  });
  // A smaller window clamps the width it shows, never the preference it keeps.
  new ResizeObserver(() => { apply(clampWidth(pref, bounds())); handleApi.show(); })
    .observe(app);
}

/* The reviewer's contents handle (P5 spec §5): `wrap` is the .reviewer grid (contents | handle
   | document), `toc` the contents column holding a .toc-toggle button. The width is the CSS
   variable --toc-w on `wrap`; .toc-collapsed narrows the column to a strip with the button. */
export function installTocSplitter(wrap, toc, handle, storageKey) {
  const widthKey = storageKey("layout:toc-w");
  const stateKey = storageKey("layout:toc");
  const button = toc.querySelector(".toc-toggle");
  let pref = storedWidth(widthKey, TOC.def);
  let width = pref;
  const stored = load(stateKey);
  let collapsed = stored ? stored === "collapsed" : window.innerWidth < TOC_OPEN_FROM;
  const bounds = () => tocBounds(contentWidth(wrap));
  const apply = (w) => {
    width = w;
    wrap.style.setProperty("--toc-w", w + "px");
  };
  const setCollapsed = (on, keep) => {
    collapsed = on;
    wrap.classList.toggle("toc-collapsed", on);
    button.setAttribute("aria-expanded", String(!on));
    button.title = on ? "Show the contents" : "Hide the contents";
    button.textContent = on ? "»" : "«";
    if (keep !== false) save(stateKey, on ? "collapsed" : "open");
  };
  apply(clampWidth(pref, bounds()));
  setCollapsed(collapsed, false);
  const handleApi = makeSplitter(handle, {
    label: "Resize the contents", sign: 1, def: TOC.def, width: () => width, apply, bounds,
    keep: (w) => { pref = w === null ? TOC.def : w; save(widthKey, w); },
    collapse: { get: () => collapsed, set: (on) => setCollapsed(on) },
  });
  button.addEventListener("click", () => { setCollapsed(!collapsed); handleApi.show(); });
  new ResizeObserver(() => { apply(clampWidth(pref, bounds())); handleApi.show(); })
    .observe(wrap);
}
