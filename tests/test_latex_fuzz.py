"""A seeded fuzz regression test of the LaTeX reader (P4 final review): the LaTeX example,
mutated -- cut short, spans deleted, lines swapped, braces, environments, math, macros, inputs,
`\\verb` and NULs inserted -- and read in file, section and chapter mode in a child process
(latexkit.in_child). Whatever the input, the reader keeps the promises the reviewer relies on.
The seed is fixed, so a failure names a case that can be read again."""
import html.parser
import json
import random
from pathlib import Path

from latexkit import in_child, unbalanced
from lectern.modules.reviewer.documents import html_text

SEED = 20261007
CASES = 50
SPLITS = ("file", "section", "chapter")
EXAMPLE = Path(__file__).resolve().parent / "fixtures" / "example-latex-project"
SOURCES = ("main.tex", "macros.tex", "chapters/intro.tex", "chapters/method.tex",
           "chapters/method-table.tex", "chapters/results.tex", "chapters/appendix.tex")
SNIPPETS = (
    "{", "}", "$", "$$", "&", "\\\\", "%", "\n\n", "[", "]", "#", "~", "\N{NULL}",
    "\\begin{itemize}", "\\end{itemize}", "\\item ", "\\item[", "\\begin{enumerate}",
    "\\end{enumerate}", "\\begin{description}", "\\end{description}", "\\begin{quote}",
    "\\end{quote}", "\\begin{unknown}", "\\end{unknown}", "\\begin{figure}", "\\end{figure}",
    "\\begin{table}", "\\end{table}", "\\begin{tabular}{ll}", "\\end{tabular}",
    "\\begin{longtable}{l}", "\\end{longtable}", "\\begin{subfigure}{1}", "\\end{subfigure}",
    "\\begin{equation}", "\\end{equation}", "\\begin{align}a&=b\\\\c", "\\nonumber", "\\tag{",
    "\\[", "\\]", "\\(", "\\)", "\\begin{verbatim}", "\\end{verbatim}", "\\verb|",
    "\\caption{X", "\\caption*{", "\\label{", "\\ref{", "\\footnote{", "\\textbf{",
    "\\bfseries ", "\\itshape ", "\\em ", "\\textcolor{red}{", "\\todo{", "\\cite[p]{",
    "\\footnote{\\em n}", "\\section{\\itshape S}", "\\caption{\\bfseries C}",
    "\\href{https://a.org}{\\tt t}", "\\begin{table}\\itshape", "\\cite[\\em see]{k}",
    "\\url{", "\\href{javascript:x}{y}", "\\includegraphics{x}", "\\ContinuedFloat",
    "\\subfloat[", "\\multicolumn{2}{c}{", "\\multirow{2}{*}{", "\\makecell{a\\\\b}", "\\hline",
    "\\section{S}", "\\chapter{C}", "\\subsection*{T}", "\\paragraph{P}", "\\appendix",
    "\\input{chapters/intro}", "\\input{main}", "\\include{nothere}",
    "\\def\\q#1{#1#1}", "\\q{\\q{\\q{x}}}", "\\newcommand{\\z}[1]{\\begin{quote}#1}", "\\z{a}",
    "\\newenvironment{yy}{\\begin{center}}{\\end{center}}", "\\begin{yy}", "\\end{yy}",
    "\\let\\a", "\\def", "\\renewcommand{\\item}{x}", "\\newcommand{\\label}{}",
    "\\setcounter{chapter}{-5}", "\\setcounter{secnumdepth}{-1}",
    "\\begin{document}", "\\end{document}",
)
CHILD = """\
import json, sys, time, traceback
from pathlib import Path
from types import SimpleNamespace
from lectern.modules.reviewer.latex.reader import LatexDocuments
out = []
for root, split in json.loads(Path(sys.argv[1]).read_text(encoding="utf-8")):
    start = time.perf_counter()
    try:
        rdr = LatexDocuments(SimpleNamespace(root=Path(root)),
                             {"main": "main.tex", "split": split,
                              "notes": ["todo", "textcolor:red"]}, "modules.reviewer")
        docs = [rdr.load(entry) for entry in rdr.entries()]
        result = {"check": rdr.check(), "documents": [
            {"id": d.id, "title": d.title,
             "blocks": [{"pid": b.pid, "html": b.html, "text": b.text, "source": b.source,
                         "in_figure": b.in_figure} for b in d.blocks],
             "figures": [{"fid": f.fid, "caption_pid": f.caption_pid, "after_pid": f.after_pid,
                          "caption_html": f.caption_html, "source": f.source}
                         for f in d.figures]} for d in docs]}
    except Exception:
        result = {"error": traceback.format_exc()}
    result.update(root=root, split=split, seconds=time.perf_counter() - start)
    out.append(result)
print(json.dumps(out))
"""


def mutate(rng: random.Random, text: str) -> str:
    """One mutation: cut short, a span deleted, snippets inserted, or two lines swapped."""
    if not text:
        return text
    kind = rng.randrange(4)
    if kind == 0:
        return text[:rng.randrange(len(text))]
    if kind == 1:
        i = rng.randrange(len(text))
        return text[:i] + text[i + rng.randrange(1, 30):]
    if kind == 2:
        for _ in range(rng.randrange(1, 6)):
            i = rng.randrange(len(text) + 1)
            text = text[:i] + rng.choice(SNIPPETS) + text[i:]
        return text
    lines = text.split("\n")
    a, b = rng.randrange(len(lines)), rng.randrange(len(lines))
    lines[a], lines[b] = lines[b], lines[a]
    return "\n".join(lines)


def write_cases(base: Path) -> list:
    """CASES copies of the example's sources under `base`, one file of each mutated."""
    originals = {name: (EXAMPLE / name).read_text(encoding="utf-8")
                 for name in SOURCES + ("refs.bib",)}
    cases = []
    for i in range(CASES):
        rng = random.Random(SEED * 1000 + i)
        root = base / f"case-{i}"
        target = rng.choice(SOURCES)
        for name, text in originals.items():
            if name == target:
                for _ in range(rng.randrange(1, 4)):
                    text = mutate(rng, text)
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text, encoding="utf-8", newline="\n")
        cases.extend((str(root), split) for split in SPLITS)
    return cases


class _Pids(html.parser.HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.pids = []                   # each start tag's data-pid, in order (None: none)

    def handle_starttag(self, tag, attrs):
        self.pids.append(dict(attrs).get("data-pid"))


def _pids(html_: str) -> list:
    parser = _Pids()
    parser.feed(html_)
    parser.close()
    return parser.pids


def _lines(root: Path, rel: str, cache: dict) -> int:
    if rel not in cache:
        path = root / rel
        cache[rel] = path.read_bytes().count(b"\n") + 1 if path.is_file() else 0
    return cache[rel]


def problems(result: dict) -> list:
    """What `result` (one parse) breaks of the reader's promises."""
    if "error" in result:
        return [result["error"]]
    out, root, lines = [], Path(result["root"]), {}
    if "\\u0000" in json.dumps(result):
        out.append("a NUL in the output")

    def located(what, source):
        if source is None:
            out.append(f"{what}: no source")
            return
        n = _lines(root, source["path"], lines)
        if not 1 <= source["line_start"] <= source["line_end"] <= n:
            out.append(f"{what}: source {source} outside the file's {n} lines")

    for doc in result["documents"]:
        blocks = {b["pid"]: b for b in doc["blocks"]}
        figures = {f["fid"]: f for f in doc["figures"]}
        captions = {pid for pid, b in blocks.items() if b["in_figure"] is not None}
        for pid, b in blocks.items():
            tags = _pids(b["html"])
            if not tags or tags[0] != pid or [p for p in tags if p is not None] != [pid]:
                out.append(f"{pid}: data-pid {tags[:3]} is not once on the outer tag")
            if b["text"] != html_text(b["html"]):
                out.append(f"{pid}: text is not the browser's text of its html")
            out.extend(f"{pid}: {e}" for e in unbalanced(b["html"]))
            located(pid, b["source"])
            fig = figures.get(b["in_figure"]) if b["in_figure"] is not None else None
            if b["in_figure"] is not None and (fig is None or fig["caption_pid"] != pid):
                out.append(f"{pid}: caption of {b['in_figure']}, which is not its slot here")
        for fid, f in figures.items():
            if f["caption_pid"] is not None and f["caption_pid"] not in captions:
                out.append(f"figure {fid}: caption_pid {f['caption_pid']} is no caption block")
            if f["after_pid"] is not None and (f["after_pid"] not in blocks
                                               or f["after_pid"] in captions):
                out.append(f"figure {fid}: after_pid {f['after_pid']} is no standalone block")
            located(f"figure {fid}", f["source"])
    return out


def test_mutated_examples_keep_the_readers_promises(tmp_path):
    cases = write_cases(tmp_path)
    (tmp_path / "cases.json").write_text(json.dumps(cases), encoding="utf-8")
    results = in_child(CHILD, str(tmp_path / "cases.json"), seconds=120)
    assert len(results) == CASES * len(SPLITS)
    slow = [(r["root"], r["split"], round(r["seconds"], 2)) for r in results if r["seconds"] > 3]
    assert slow == []
    broken = {f"{Path(r['root']).name} {r['split']}": problems(r) for r in results}
    assert {case: found for case, found in broken.items() if found} == {}
