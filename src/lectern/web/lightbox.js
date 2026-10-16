/* The figure viewer (P5 spec §6): a plain click on a figure image opens it in a full-window
   dialog. The wheel or a pinch zooms around the pointer (fit up to 8x), + - 0 and the buttons
   zoom around the centre or back to fit, dragging pans a zoomed image, and a click without a
   drag -- on the image or around it -- closes it again, as do Esc and the x button. A figure
   with several images (panels, gallery candidates, reference and current columns) steps with
   the arrow keys. A modified or middle click keeps the link's own behaviour (the file in a new
   tab). Nothing behind the dialog scrolls, and focus returns where it was.

   The geometry is pure (fitScale, zoomAt, clampView), tested under Node. A view is
   {scale, x, y}: scale 1 is the image fitted to the stage; x, y offset the image's centre from
   the stage's centre, in px. */

export const MAX_SCALE = 8;
const IMAGES = ".figure img, .fig-tile img";
const GROUPS = "figure.figure, figure.fig-item";
const OPEN_GRACE = 300;   // ms: a click this soon after opening (a double-click) keeps it open
const DRAG = 4;           // px: a press that moves this far pans; it is not a click
const KEY_ZOOM = 1.5;

/* The scale that fits an image of natural size `nat` into `box`, up or down. */
export function fitScale(nat, box) {
  return Math.min(box.w / nat.w, box.h / nat.h);
}

/* `view` with its scale in [1, MAX_SCALE] and its offset keeping the image over the box: an
   image larger than the box never shows past its edge, a smaller one stays centred. `size` is
   the fitted image's size (at scale 1). */
export function clampView(view, size, box) {
  const scale = Math.min(MAX_SCALE, Math.max(1, view.scale));
  const mx = Math.max(0, (size.w * scale - box.w) / 2);
  const my = Math.max(0, (size.h * scale - box.h) / 2);
  const clamp = (v, m) => Math.max(-m, Math.min(m, v)) + 0;   // + 0: never -0
  return { scale: scale, x: clamp(view.x, mx), y: clamp(view.y, my) };
}

/* Zoom by `factor` about the point `p` of the box (from its top-left corner), keeping the
   image point under it where it is, then clamp. */
export function zoomAt(view, factor, p, size, box) {
  const scale = Math.min(MAX_SCALE, Math.max(1, view.scale * factor));
  const k = scale / view.scale;
  const cx = p.x - box.w / 2;
  const cy = p.y - box.h / 2;
  return clampView({ scale: scale, x: cx - (cx - view.x) * k, y: cy - (cy - view.y) * k },
                   size, box);
}

function el(tag, cls, text) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (text !== undefined) node.textContent = text;
  return node;
}

function button(cls, label, text) {
  const b = el("button", "lb-btn " + cls, text);
  b.type = "button";
  b.setAttribute("aria-label", label);
  b.title = label;
  return b;
}

/* A read-only copy of the figure's caption: no block ids (it must not be commentable), no
   highlights, and links flattened to their text (a reference must not navigate from here). */
function captionCopy(group) {
  const own = group.querySelector(":scope > figcaption");
  if (!own) {
    const title = group.querySelector(".fig-item-title");
    return title ? el("div", "lb-label", title.textContent) : null;
  }
  const copy = own.cloneNode(true);
  copy.querySelectorAll("[data-pid], [data-thread-id], [id]").forEach((n) => {
    n.removeAttribute("data-pid");
    n.removeAttribute("data-thread-id");
    n.removeAttribute("id");
  });
  copy.querySelectorAll(".hl, a").forEach((n) => n.replaceWith(...n.childNodes));
  const label = el("div", "lb-label");
  label.append(...copy.childNodes);
  return label;
}

function fileName(img) {
  const tile = img.closest(".fig-tile, .panel, .gallery-item");
  const name = tile && tile.querySelector(".fig-file, .filename");
  return (name && name.textContent) || img.getAttribute("alt") || "";
}

function srcOf(img) {
  return img.currentSrc || img.src || "";
}

function open(img) {
  const group = img.closest(GROUPS) || img.closest(".fig-cols") || img.parentElement;
  const images = [...group.querySelectorAll(IMAGES)].filter(srcOf);
  let index = Math.max(0, images.indexOf(img));
  const opener = document.activeElement;
  const openedAt = Date.now();

  const dialog = el("dialog", "lightbox");
  dialog.setAttribute("aria-label", "Figure viewer");
  const stage = el("div", "lb-stage");
  const shown = el("img", "lb-img");
  shown.alt = "";
  shown.draggable = false;
  stage.appendChild(shown);
  const bar = el("div", "lb-bar");
  const prev = button("lb-prev", "Previous image", "‹");
  const count = el("span", "lb-count");
  const next = button("lb-next", "Next image", "›");
  const out = button("lb-out", "Zoom out", "−");
  const fit = button("lb-fit", "Fit to the window", "Fit");
  const zin = button("lb-in", "Zoom in", "+");
  const close = button("lb-close", "Close", "×");
  bar.append(prev, count, next, out, fit, zin, close);
  const caption = el("div", "lb-caption");
  const label = captionCopy(group);
  if (label) caption.appendChild(label);
  const file = el("div", "lb-file");
  caption.appendChild(file);
  dialog.append(stage, bar, caption);

  let view = { scale: 1, x: 0, y: 0 };
  let size = { w: 0, h: 0 };
  const box = () => {
    const r = stage.getBoundingClientRect();
    return { w: r.width, h: r.height, left: r.left, top: r.top };
  };
  const draw = () => {
    shown.style.width = size.w + "px";
    shown.style.height = size.h + "px";
    shown.style.transform = "translate(-50%, -50%) translate(" + view.x + "px, " + view.y +
      "px) scale(" + view.scale + ")";
    dialog.dataset.scale = String(Math.round(view.scale * 100) / 100);
    stage.classList.toggle("zoomed", view.scale > 1);
  };
  const layout = () => {
    const b = box();
    const source = images[index];
    const nat = { w: shown.naturalWidth || source.naturalWidth || source.width || b.w,
                  h: shown.naturalHeight || source.naturalHeight || source.height || b.h };
    const s = fitScale(nat, b);
    size = { w: nat.w * s, h: nat.h * s };
    view = clampView(view, size, b);
    draw();
  };
  const show = (i) => {
    index = i;
    view = { scale: 1, x: 0, y: 0 };
    shown.src = srcOf(images[index]);
    file.textContent = fileName(images[index]);
    count.textContent = (index + 1) + " / " + images.length;
    const many = images.length > 1;
    prev.hidden = next.hidden = count.hidden = !many;
    prev.disabled = index === 0;
    next.disabled = index === images.length - 1;
    if (shown.complete) layout(); else shown.addEventListener("load", layout, { once: true });
  };
  const zoom = (factor, p) => {
    const b = box();
    view = zoomAt(view, factor, p || { x: b.w / 2, y: b.h / 2 }, size, b);
    draw();
  };
  const finish = () => {
    window.removeEventListener("resize", layout);
    dialog.close();
    dialog.remove();
    const back = images[index] && images[index].closest("a") || img.closest("a") || opener;
    if (back && back.focus) back.focus({ preventScroll: true });
  };

  stage.addEventListener("wheel", (ev) => {
    ev.preventDefault();
    const b = box();
    zoom(Math.exp(-ev.deltaY * (ev.ctrlKey ? 0.01 : 0.0015)),
         { x: ev.clientX - b.left, y: ev.clientY - b.top });
  }, { passive: false });
  // A press anywhere but the buttons: a drag pans, a click closes.
  dialog.addEventListener("pointerdown", (ev) => {
    if (ev.button !== 0 || ev.target.closest("button")) return;
    ev.preventDefault();
    const x0 = ev.clientX, y0 = ev.clientY, from = view;
    let dragged = false;
    const move = (e) => {
      const dx = e.clientX - x0, dy = e.clientY - y0;
      if (!dragged && Math.hypot(dx, dy) < DRAG) return;
      dragged = true;
      if (from.scale > 1) {
        view = clampView({ scale: from.scale, x: from.x + dx, y: from.y + dy }, size, box());
        draw();
      }
    };
    const up = () => {
      window.removeEventListener("pointermove", move);
      window.removeEventListener("pointerup", up);
      window.removeEventListener("pointercancel", up);
      if (!dragged && Date.now() - openedAt > OPEN_GRACE) finish();
    };
    window.addEventListener("pointermove", move);
    window.addEventListener("pointerup", up);
    window.addEventListener("pointercancel", up);
  });
  dialog.addEventListener("keydown", (ev) => {
    const keys = {
      "Escape": finish,
      "+": () => zoom(KEY_ZOOM), "=": () => zoom(KEY_ZOOM),
      "-": () => zoom(1 / KEY_ZOOM), "_": () => zoom(1 / KEY_ZOOM),
      "0": () => { view = { scale: 1, x: 0, y: 0 }; draw(); },
      "ArrowLeft": () => { if (index > 0) show(index - 1); },
      "ArrowRight": () => { if (index < images.length - 1) show(index + 1); },
    };
    if (!keys[ev.key]) return;
    ev.preventDefault();
    keys[ev.key]();
  });
  dialog.addEventListener("cancel", (ev) => { ev.preventDefault(); finish(); });
  prev.addEventListener("click", () => { if (index > 0) show(index - 1); });
  next.addEventListener("click", () => { if (index < images.length - 1) show(index + 1); });
  out.addEventListener("click", () => zoom(1 / KEY_ZOOM));
  zin.addEventListener("click", () => zoom(KEY_ZOOM));
  fit.addEventListener("click", () => { view = { scale: 1, x: 0, y: 0 }; draw(); });
  close.addEventListener("click", finish);
  window.addEventListener("resize", layout);

  document.body.appendChild(dialog);
  dialog.showModal();
  close.focus({ preventScroll: true });
  show(index);
}

/* Open the viewer on a plain click on any figure image, once for the whole page. */
export function installLightbox(doc) {
  doc.addEventListener("click", (ev) => {
    const img = ev.target.closest ? ev.target.closest(IMAGES) : null;
    if (!img || img.closest(".lightbox") || !srcOf(img)) return;
    if (ev.button !== 0 || ev.ctrlKey || ev.metaKey || ev.shiftKey || ev.altKey) return;
    ev.preventDefault();
    open(img);
  });
}
