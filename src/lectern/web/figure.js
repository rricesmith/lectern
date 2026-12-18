/* Figure slots and cards: pure HTML builders shared by the reviewer view and the
   figures views, so both draw a figure the same way. Inputs are the server's shapes. Every
   string is escaped here except the *_html fields, which the server has
   already escaped (caption_html: HTML-escaped, math kept as spans). */

export const FIGURE_CSS = "/web/figure.css";

export function esc(s) {
  return String(s === undefined || s === null ? "" : s).replace(/[&<>"']/g, (c) => (
    { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

/* One image: the SVG when there is one (the raster stays linked), else the file itself. An
   unresolved path is an error tile naming it. */
export function imageTile(im) {
  if (!im.src) {
    return '<div class="fig-tile fig-error">missing: <code>' +
      esc((im.root ? im.root + ":" : "") + im.path) + "</code>" +
      (im.error ? '<span class="fig-error-why">' + esc(im.error) + "</span>" : "") +
      "</div>";
  }
  const shown = im.svg_src || im.src;
  const alt = im.svg_src
    ? ' <a class="fig-alt" href="' + esc(im.src) + '" target="_blank" rel="noopener">raster</a>'
    : "";
  const note = im.note_html ? ' <span class="fig-note">' + im.note_html + "</span>" : "";
  return '<figure class="fig-tile"><a class="fig-open" href="' + esc(shown) +
    '" target="_blank" rel="noopener"><img loading="lazy" src="' + esc(shown) + '" alt="' +
    esc(im.name) + '"></a><figcaption><span class="fig-file">' + esc(im.name) + "</span>" +
    alt + note + "</figcaption></figure>";
}

export function statusChip(status) {
  const s = status || "none";
  return '<span class="fig-chip fig-status" data-status="' + esc(s) + '">' +
    esc(status || "no status") + "</span>";
}

function keyStar(fig) {
  return fig.key ? '<span class="fig-key" title="key plot">★ key</span>' : "";
}

/* The reference column beside the current column. */
export function columnsHtml(fig) {
  const ref = fig.reference.length
    ? fig.reference.map(imageTile).join("")
    : '<p class="fig-empty">None</p>';
  const cur = fig.current;
  let body;
  if (cur.mode === "to-make") {
    body = '<div class="fig-tomake"><b>Not made yet</b>' +
      (fig.to_make ? '<div class="fig-tomake-note">' + fig.to_make + "</div>" : "") + "</div>" +
      cur.images.map(imageTile).join("");
  } else {
    body = (cur.mode === "final" ? '<span class="fig-chip fig-final">final</span>' : "") +
      '<div class="fig-grid' + (cur.images.length > 1 ? " multi" : "") + '">' +
      cur.images.map(imageTile).join("") + "</div>";
  }
  return '<div class="fig-cols"><div class="fig-col fig-ref"><h4 class="fig-col-title">' +
    esc(fig.labels.reference) + "</h4>" + ref + '</div><div class="fig-col fig-cur">' +
    '<h4 class="fig-col-title">' + esc(fig.labels.current) + "</h4>" + body + "</div></div>";
}

function threadCount(n) {
  if (!n) return "";
  return '<span class="fig-threads">' + n + (n === 1 ? " thread" : " threads") + "</span>";
}

/* "Figure N" for a slot, or "Figure" alone when the slot has no number (a LaTeX figure without
   a caption). Numbers are integers (markdown) or strings ("3.2"). */
export function slotLabel(noun, number) {
  return number === null || number === undefined ? noun : noun + " " + esc(number);
}

/* The runs a figure links to ("Made by", or a run's output that is this image), each with its
   freshness when the run is kept: a stale run's figure says so. */
export function runsHtml(runs) {
  if (!runs || !runs.length) return "";
  const HOW = { "made-by": "named in Made by", output: "a run's output", "same-file":
                "the same file as a run's output" };
  return '<span class="fig-runs">' + runs.map((r) => {
    const flag = r.state === "stale" || r.state === "missing";
    const changed = r.file === "changed";
    return '<a class="fig-run" data-state="' + esc(r.state || "") + '" href="#/runs/' +
      encodeURIComponent(r.id) + '" title="' + esc((HOW[r.how] || r.how) +
      (changed ? "; the file changed since the run" : "") +
      (flag ? "; the run is " + r.state : "")) + '">run ' + esc(r.id) + "</a>" +
      (flag ? '<span class="fig-stale">' + esc(r.state) + "</span>" : "") +
      (changed ? '<span class="fig-stale">file changed</span>' : "");
  }).join(" ") + "</span>";
}

export function manifestSlotHtml(slot) {
  const f = slot.figure;
  const head = '<header class="fig-head"><b class="fig-num">' + slotLabel("Figure", slot.number) +
    "</b>" +
    statusChip(f.status) + keyStar(f) + '<a class="fig-id" href="#/figures/' +
    encodeURIComponent(f.id) + '">' + esc(f.id) + "</a>" + runsHtml(f.runs) +
    threadCount(slot.open_threads) +
    '<button type="button" class="fig-comment" data-address="' + esc(slot.address) +
    '">Comment</button></header>';
  return '<figure class="figure manifest" data-fid="' + esc(slot.fid) + '" data-address="' +
    esc(slot.address) + '">' + head + columnsHtml(f) + "<figcaption>" + slot.caption_html +
    "</figcaption></figure>";
}

export function tableSlotHtml(slot) {
  return '<figure class="figure table-slot" data-fid="' + esc(slot.fid) + '">' +
    '<div class="table-box">' + slotLabel("Table", slot.number) + "</div><figcaption><b>" +
    slotLabel("Table", slot.number) + "</b> " + slot.caption_html + "</figcaption></figure>";
}

export function missingSlotHtml(slot) {
  return '<figure class="figure placeholder missing" data-fid="' + esc(slot.fid) + '">' +
    '<div class="figure-placeholder">Figure “' + esc(slot.wanted) +
    "” is not in the manifest</div><figcaption><b>" + slotLabel("Figure", slot.number) +
    "</b> " + slot.caption_html + "</figcaption></figure>";
}

/* One image of a `panels` slot: the image, or an error tile naming what is wanted (linking the
   file when it exists but a browser cannot show it, e.g. a PDF), then the panel's letter and
   subcaption. */
function panelError(p) {
  const name = p.name || p.wanted;
  const named = name ? "<code>" + esc(name) + "</code> " : "";
  const why = esc(p.error);
  return named + (p.href
    ? '<a href="' + esc(p.href) + '" target="_blank" rel="noopener">' + why + "</a>" : why);
}

function panelHtml(p) {
  const body = p.src
    ? '<a class="fig-open" href="' + esc(p.src) + '" target="_blank" rel="noopener">' +
      '<img loading="lazy" src="' + esc(p.src) + '" alt="' + esc(p.name) + '"></a>'
    : '<div class="fig-tile fig-error">' + panelError(p) + "</div>";
  const cap = (p.letter ? "(" + esc(p.letter) + ") " : "") + (p.caption_html || "");
  return '<figure class="panel">' + body + (cap ? '<figcaption>' + cap + "</figcaption>" : "") +
    "</figure>";
}

/* Several images of one figure (LaTeX subfigures, or any image that cannot be shown), then the
   figure's own caption. */
export function panelsSlotHtml(slot) {
  const label = slot.number === null || slot.number === undefined
    ? "" : "<b>" + slotLabel("Figure", slot.number) + "</b> ";
  const caption = label || slot.caption_html
    ? "<figcaption>" + label + slot.caption_html + "</figcaption>" : "";
  return '<figure class="figure panels" data-fid="' + esc(slot.fid) + '"><div class="panel-grid' +
    (slot.panels.length > 1 ? " multi" : "") + '">' + slot.panels.map(panelHtml).join("") +
    "</div>" + caption + "</figure>";
}

function thumb(im) {
  if (!im) return '<div class="fig-thumb fig-thumb-empty">—</div>';
  if (!im.src) return '<div class="fig-thumb fig-thumb-error">missing</div>';
  return '<div class="fig-thumb"><img loading="lazy" src="' + esc(im.svg_src || im.src) +
    '" alt="' + esc(im.name) + '"></div>';
}

/* One row of the figures list. `link` maps an address to an href. */
export function figureCardHtml(s, link) {
  const uses = s.used_in.map((u) => '<a href="' + esc(link(u.address)) + '">' + esc(u.title) +
    " · Fig. " + esc(u.number) + "</a>").join(", ");
  const open = (s.badges || []).find((b) => b.kind === "open-threads");
  return '<li class="fig-card" data-id="' + esc(s.id) + '">' +
    '<div class="fig-thumbs">' + thumb(s.thumb.reference) + thumb(s.thumb.current) + "</div>" +
    '<div class="fig-card-body"><div class="fig-card-head"><a class="fig-id" href="' +
    esc(link(s.address)) + '">' + esc(s.id) + "</a>" + statusChip(s.status) + keyStar(s) +
    (open && open.count ? '<span class="count">' + open.count + "</span>" : "") + "</div>" +
    '<div class="fig-card-title">' + esc(s.title) + "</div>" +
    (s.runs && s.runs.length ? '<div class="fig-card-runs">' + runsHtml(s.runs) + "</div>" : "") +
    '<div class="fig-card-uses">' + (uses || '<span class="fig-unplaced">unplaced</span>') +
    "</div>" + (s.problems ? '<div class="fig-card-problems">' + s.problems +
    (s.problems === 1 ? " problem" : " problems") + "</div>" : "") + "</div></li>";
}

/* The unclaimed-images list, drawn inside a closed <details>. */
export function unclaimedHtml(data) {
  const n = data.groups.reduce((a, g) => a + g.images.length, 0);
  const groups = data.groups.map((g) => '<section class="fig-unclaimed-group"><h4>' +
    esc(g.dir || "(root)") + "</h4><ul>" + g.images.map((im) => "<li>" + thumb(im) +
    '<code class="fig-path">' + esc(im.root + ":" + im.path) + "</code></li>").join("") +
    "</ul></section>").join("");
  return '<details class="fig-unclaimed"><summary>Unclaimed images (' + n +
    (data.truncated ? "+, scan stopped at the cap" : "") + ")</summary>" + groups +
    "</details>";
}
