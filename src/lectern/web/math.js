/* KaTeX for every span.math. html-only output: the default also emits a MathML branch whose
   text nodes (per-symbol markup plus the raw LaTeX) would pollute the block text that anchors
   are computed from. The html branch is aria-hidden, which blockText() skips. */
export function renderMath(root, katexLib = globalThis.katex) {
  if (!katexLib || !root) return;
  root.querySelectorAll("span.math").forEach((el) => {
    try {
      katexLib.render(el.textContent, el, {
        displayMode: el.dataset.display === "1",
        throwOnError: false,
        output: "html",
      });
    } catch (e) { /* leave the LaTeX source visible */ }
  });
}
