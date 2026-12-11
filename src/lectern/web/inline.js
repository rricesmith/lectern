/* Inline markup in thread entries: [label](url) links, bare http(s) URLs, **bold** and
   `code`. Everything else stays literal text, line breaks included (the entry is pre-wrap).

   The text is split into segments by `segments` (pure, so it runs under Node) and turned into
   DOM nodes by `appendInline`, which only ever creates text nodes and <a>/<strong>/<code>
   elements: no HTML is parsed, so a comment cannot inject markup. Only http and https URLs
   become links; they open in a new tab, so following one never leaves the page. */

// One alternation, tried left to right at each position:
//   1 label, 2 url   -- a markdown link; the url may hold one level of balanced parentheses
//                       (e.g. a Wikipedia title), which markdown itself allows.
//   3 url            -- a bare URL.
//   4                -- **bold**
//   5                -- `code`
const INLINE = new RegExp(
  String.raw`\[([^\]\n]+)\]\((https?:\/\/(?:[^\s()]|\([^\s()]*\))+)\)` +
  String.raw`|(https?:\/\/[^\s<>"]+)` +
  String.raw`|\*\*([^*\n]+?)\*\*` +
  String.raw`|` + "`" + String.raw`([^` + "`" + String.raw`\n]+)` + "`",
  "g");

// Punctuation that ends a sentence rather than a bare URL ("see https://x.org/a.").
const TRAILING = /[.,;:!?'"*]+$/;

/* Strip a bare URL's trailing punctuation, and a closing parenthesis it does not open
   ("(see https://x.org/a)" keeps the parenthesis out; "https://x.org/A_(b)" keeps it in). */
function trimBare(url) {
  for (;;) {
    let next = url.replace(TRAILING, "");
    if (next.endsWith(")") &&
        (next.match(/\(/g) || []).length < (next.match(/\)/g) || []).length) {
      next = next.slice(0, -1);
    }
    if (next === url) return url;
    url = next;
  }
}

/* The text as a list of segments: {type: "text"|"link"|"bold"|"code", text, href?}. Joining
   every segment's source gives back the input exactly (adjacent text is merged). */
export function segments(text) {
  const out = [];
  const pushText = (s) => {
    if (!s) return;
    const last = out[out.length - 1];
    if (last && last.type === "text") last.text += s;
    else out.push({ type: "text", text: s });
  };
  let at = 0;
  INLINE.lastIndex = 0;
  for (let m; (m = INLINE.exec(text)); ) {
    pushText(text.slice(at, m.index));
    if (m[1] !== undefined) {
      out.push({ type: "link", text: m[1], href: m[2] });
      at = m.index + m[0].length;
    } else if (m[3] !== undefined) {
      const url = trimBare(m[3]);
      out.push({ type: "link", text: url, href: url });
      at = m.index + url.length;
      INLINE.lastIndex = at;   // the trimmed tail is read again as ordinary text
    } else if (m[4] !== undefined) {
      out.push({ type: "bold", text: m[4] });
      at = m.index + m[0].length;
    } else {
      out.push({ type: "code", text: m[5] });
      at = m.index + m[0].length;
    }
  }
  pushText(text.slice(at));
  return out;
}

/* Append `text` to `parent` with its inline markup rendered. */
export function appendInline(parent, text) {
  const doc = parent.ownerDocument;
  for (const seg of segments(text)) {
    if (seg.type === "text") {
      parent.appendChild(doc.createTextNode(seg.text));
      continue;
    }
    const tag = { link: "a", bold: "strong", code: "code" }[seg.type];
    const node = doc.createElement(tag);
    node.textContent = seg.text;
    if (seg.type === "link") {
      node.href = seg.href;
      node.target = "_blank";
      node.rel = "noopener noreferrer";
    }
    parent.appendChild(node);
  }
}
