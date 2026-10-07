"""tabular -> an HTML table (P4 spec §5.3). Rows end at `\\\\`, cells at `&`, both only at the
row's own group level; rules become border classes; `\\multicolumn` and `\\multirow` become
colspan and rowspan. What cannot be placed renders as its source, and `check` says where."""
from __future__ import annotations

from dataclasses import dataclass, field

from .convert import TableCtx
from .lexer import ALIGN, BGROUP, CS, EGROUP, PAR, SPACE, TEXT, Token, detokenize
from .nodes import esc

RULES = ("hline", "toprule", "midrule", "bottomrule", "cline", "cmidrule", "hdashline",
         "specialrule", "addlinespace", "noalign", "rowcolor", "endhead", "endfirsthead",
         "endfoot", "endlastfoot", "morecmidrules", "cdashline")
ROW_ENDS = ("\\", "tabularnewline")
MAX_COLUMNS = 1000
ALIGNS = {"l": "l", "c": "c", "r": "r", "L": "l", "C": "c", "R": "r", "J": "l"}   # J: tabulary
COLOUR_ONLY = ("cellcolor", "rowcolor")


class TableError(Exception):
    pass


@dataclass
class Column:
    align: str = "l"
    left: bool = False
    right: bool = False


@dataclass
class Row:
    cells: list = field(default_factory=list)       # token lists
    above: set = field(default_factory=set)          # row rule classes
    cell_rules: dict = field(default_factory=dict)   # column -> rule class
    caption: list | None = None
    labels: list = field(default_factory=list)       # \label commands at the row's start


def _group(text: str, i: int) -> int:
    """Index just past the {...} group starting at text[i] (which must be '{')."""
    depth = 0
    while i < len(text):
        if text[i] == "{":
            depth += 1
        elif text[i] == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    raise TableError("unbalanced column specification")


def parse_spec(spec: str) -> list:
    cols, i, pending_left = [], 0, False
    spec = spec.replace(" ", "")
    while i < len(spec):
        c = spec[i]
        if c == "|":
            if cols:
                cols[-1].right = True
            else:
                pending_left = True
            i += 1
        elif c in "@!><":
            i = _group(spec, i + 1) if i + 1 < len(spec) and spec[i + 1] == "{" else i + 1
        elif c == "*" and i + 1 < len(spec) and spec[i + 1] == "{":
            j = _group(spec, i + 1)
            k = _group(spec, j)
            try:
                n = int(spec[i + 2:j - 1])
            except ValueError:
                raise TableError("bad *{n}{...} in the column specification") from None
            repeated = spec[j + 1:k - 1]
            # Bounded before it is built: *{n}{*{n}{c}} grows as n squared.
            if n > MAX_COLUMNS or len(spec) + n * len(repeated) > 20 * MAX_COLUMNS:
                raise TableError(f"more than {MAX_COLUMNS} columns")
            spec = spec[:i] + repeated * n + spec[k:]
        elif c in "pmbw" and i + 1 < len(spec) and spec[i + 1] == "{":
            cols.append(Column("l", pending_left))
            pending_left = False
            i = _group(spec, i + 1)
        elif c == "{":
            i = _group(spec, i)
        elif c.isalpha():
            align = ALIGNS.get(c, "l")
            cols.append(Column(align, pending_left))
            pending_left = False
            i += 1
            if i < len(spec) and spec[i] == "{":     # S{...}, X{...} options
                i = _group(spec, i)
            elif i < len(spec) and spec[i] == "[":   # S[table-format=2.1]
                close = spec.find("]", i)
                i = len(spec) if close == -1 else close + 1
        else:
            i += 1
        if len(cols) > MAX_COLUMNS:
            raise TableError(f"more than {MAX_COLUMNS} columns")
    return cols


def _strip(tokens) -> list:
    i, j = 0, len(tokens)
    while i < j and tokens[i].kind in (SPACE, PAR):
        i += 1
    while j > i and tokens[j - 1].kind in (SPACE, PAR):
        j -= 1
    return tokens[i:j]


def _take_group(tokens, i):
    """(group tokens, index after) for tokens[i] == BGROUP; else the single token."""
    while i < len(tokens) and tokens[i].kind == SPACE:
        i += 1
    if i >= len(tokens):
        raise TableError("an argument is missing")
    if tokens[i].kind != BGROUP:
        return [tokens[i]], i + 1
    depth, j = 0, i
    while j < len(tokens):
        if tokens[j].kind == BGROUP:
            depth += 1
        elif tokens[j].kind == EGROUP:
            depth -= 1
            if depth == 0:
                return tokens[i + 1:j], j + 1
        j += 1
    raise TableError("unbalanced braces")


def _take_optional(tokens, i, opener="[", closer="]"):
    while i < len(tokens) and tokens[i].kind == SPACE:
        i += 1
    if i < len(tokens) and tokens[i].kind == TEXT and tokens[i].value.startswith(opener):
        j = i
        while j < len(tokens):
            if tokens[j].kind == TEXT and closer in tokens[j].value:
                return tokens[i:j + 1], j + 1
            j += 1
    return None, i


def _range(text: str):
    a, _, b = text.strip().partition("-")
    try:
        lo = int(a)
        hi = int(b) if b else lo
    except ValueError:
        return None
    return lo, hi


def split_rows(body: list) -> list:
    """Rows of token lists split into cells, rules lifted out of row starts."""
    rows, row, cell = [], Row(), []
    depth, envs, i = 0, 0, 0

    def at_row_start():
        return not row.cells and not _strip(cell)

    while i < len(body):
        t = body[i]
        if t.kind == BGROUP:
            depth += 1
        elif t.kind == EGROUP:
            depth -= 1
        elif t.kind == CS and t.value == "begin":
            envs += 1
        elif t.kind == CS and t.value == "end":
            envs -= 1
        if depth == 0 and envs == 0:
            if t.kind == CS and t.value in RULES and at_row_start():
                i += 1
                name = t.value
                if name in ("cline", "cmidrule", "cdashline"):
                    _, i = _take_optional(body, i)
                    _, i = _take_optional(body, i, "(", ")")
                    group, i = _take_group(body, i)
                    span = _range(detokenize(group))
                    if span:
                        for col in range(span[0] - 1, span[1]):
                            row.cell_rules[col] = "rule-above"
                elif name in ("specialrule",):
                    for _ in range(3):
                        _, i = _take_group(body, i)
                    row.above.add("rule-above")
                elif name == "addlinespace":
                    _, i = _take_optional(body, i)
                elif name in ("noalign", "rowcolor"):
                    _, i = _take_optional(body, i)
                    _, i = _take_group(body, i)
                elif name in ("toprule", "bottomrule"):
                    _, i = _take_optional(body, i)
                    row.above.add("rule-above")
                    row.above.add("thick")
                elif name in ("hline", "midrule", "hdashline"):
                    _, i = _take_optional(body, i)
                    row.above.add("rule-above")
                continue
            if t.kind == CS and t.value == "caption" and at_row_start():
                j = i + 1
                _, j = _take_optional(body, j)
                group, j = _take_group(body, j)
                row.caption = [t, Token(BGROUP, "{", t.src, t.line), *group,
                               Token(EGROUP, "}", t.src, t.line)]
                i = j
                continue
            if t.kind == CS and t.value == "label" and at_row_start():   # not a cell of its own
                group, j = _take_group(body, i + 1)
                row.labels.append([t, Token(BGROUP, "{", t.src, t.line), *group,
                                   Token(EGROUP, "}", t.src, t.line)])
                i = j
                continue
            if t.kind == CS and t.value in ROW_ENDS:
                row.cells.append(cell)
                rows.append(row)
                row, cell = Row(), []
                i += 1
                if i < len(body) and body[i].kind == TEXT and body[i].value == "*":
                    i += 1
                _, i = _take_optional(body, i)
                continue
            if t.kind == ALIGN:
                row.cells.append(cell)
                cell = []
                i += 1
                continue
        cell.append(t)
        i += 1
    if row.cells or _strip(cell) or row.above or row.cell_rules or row.caption or row.labels:
        row.cells.append(cell)
        rows.append(row)
    return rows


def _cell(conv, tokens, tok):
    """(html, colspan, rowspan, align or None) of one cell."""
    tokens = _strip(tokens)
    colspan, rowspan, align = 1, 1, None
    if tokens and tokens[0].kind == CS and tokens[0].value == "multicolumn":
        n, i = _take_group(tokens, 1)
        spec, i = _take_group(tokens, i)
        content, i = _take_group(tokens, i)
        try:
            colspan = int(detokenize(n).strip())
        except ValueError:
            raise TableError("\\multicolumn needs a number") from None
        cols = parse_spec(detokenize(spec))
        align = cols[0].align if cols else None
        tokens = _strip(content + tokens[i:])
    if tokens and tokens[0].kind == CS and tokens[0].value == "multirow":
        _, i = _take_optional(tokens, 1)
        n, i = _take_group(tokens, i)
        _, i = _take_optional(tokens, i)
        _, i = _take_group(tokens, i)
        _, i = _take_optional(tokens, i)
        content, i = _take_group(tokens, i)
        try:
            rowspan = int(detokenize(n).strip())
        except ValueError:
            raise TableError("\\multirow needs a number") from None
        tokens = _strip(content + tokens[i:])
    aligns = conv.stray_aligns
    html = conv.render_inline(tokens, tok, kind="cell") if tokens else ""
    if conv.stray_aligns != aligns:      # rows written in an \input file, an & in braces
        raise TableError("a cell holds an & that does not separate cells (one inside braces, "
                         "or from an \\input), so its row cannot be split")
    return html, colspan, max(rowspan, 1), align


def _empty(tokens) -> bool:
    return not _strip(tokens)


def _covered(tokens):
    """How many columns a cell under a \\multirow spans when it holds nothing -- written as
    nothing, a \\multicolumn of nothing, or only a \\cellcolor -- else None."""
    tokens, span = _strip(tokens), 1
    while tokens and tokens[0].kind == CS and tokens[0].value in COLOUR_ONLY:
        _, i = _take_optional(tokens, 1)
        _, i = _take_group(tokens, i)
        tokens = _strip(tokens[i:])
    if tokens and tokens[0].kind == CS and tokens[0].value == "multicolumn":
        n, i = _take_group(tokens, 1)
        _, i = _take_group(tokens, i)
        content, i = _take_group(tokens, i)
        try:
            span = int(detokenize(n).strip())
        except ValueError:
            return None
        if _covered(content) is None:
            return None
        tokens = _strip(tokens[i:])
    return None if tokens else max(span, 1)


def render(conv, spec: str, body: list, tok) -> str:
    cols = parse_spec(spec)
    rows = split_rows(body)
    ncols = max(len(cols), 1)
    remaining = [0] * ncols
    # In a table float (or a longtable, which is its own), the caption handler numbers the
    # caption and writes its paragraph; elsewhere the caption is plain text.
    numbered = bool(conv.floats) and isinstance(conv.floats[-1], TableCtx)
    out_rows, captions = [], []
    pending_above, pending_cells = set(), {}
    for row in rows:
        if row.caption is not None:
            html = conv.render_inline(row.caption, tok, kind="cell")
            captions.append(html if numbered else f'<p class="caption">{html}</p>')
        for label in row.labels:         # after the caption: a \label names its table
            conv.render_inline(label, tok, kind="cell")
        # A row with no cells is a rule-only row: it rules the next row (or the last). One
        # with & between empty cells is a row (it may sit under a \multirow).
        if len(row.cells) < 2 and all(_empty(c) for c in row.cells):
            pending_above |= row.above
            pending_cells.update(row.cell_rules)
            continue
        covered = [r > 0 for r in remaining]
        cells_html, col = [], 0
        for cell in row.cells:
            if col < ncols and covered[col]:   # under a \multirow: must be empty, dropped
                span = _covered(cell)
                if span is None:
                    raise TableError("a \\multirow covers a cell that is not empty")
                col += span
                continue
            if col >= ncols:
                if _empty(cell):
                    continue
                raise TableError(f"a row has more cells than the {ncols} columns")
            html, colspan, rowspan, align = _cell(conv, cell, tok)
            column = cols[col] if col < len(cols) else Column()
            last = cols[min(col + colspan - 1, len(cols) - 1)] if cols else Column()
            classes = [f"al-{align or column.align}"]
            if column.left:
                classes.append("bl")
            if last.right:
                classes.append("br")
            if (pending_cells.get(col) or row.cell_rules.get(col)):
                classes.append("rule-above")
            attrs = f' class="{" ".join(classes)}"'
            if colspan > 1:
                attrs += f' colspan="{colspan}"'
            if rowspan > 1:
                attrs += f' rowspan="{rowspan}"'
                for k in range(col, min(col + colspan, ncols)):
                    remaining[k] = max(remaining[k], rowspan)
            cells_html.append(f"<td{attrs}>{html}</td>")
            col += colspan
        remaining = [max(r - 1, 0) for r in remaining]
        out_rows.append((sorted(pending_above | row.above), "".join(cells_html)))
        pending_above, pending_cells = set(), {}
    if pending_above and out_rows:       # rules after the last row
        out_rows[-1][0].extend(sorted("rule-below" if c == "rule-above" else c
                                      for c in pending_above))
    rows_html = "".join((f'<tr class="{" ".join(cls)}">' if cls else "<tr>") + cells + "</tr>"
                        for cls, cells in out_rows)
    table = '<table class="tex-tabular"><tbody>' + rows_html + "</tbody></table>"
    return "".join(captions) + table


def render_inline(conv, body: list, tok) -> str:
    """A tabular nested in a cell, or a \\makecell / \\shortstack: its rows joined with line
    breaks."""
    lines = []
    for row in split_rows(body):
        for label in row.labels:
            conv.render_inline(label, tok, kind="cell")
        cells = [conv.render_inline(_strip(c), tok, kind="cell") for c in row.cells
                 if not _empty(c)]
        if cells:
            lines.append(" ".join(cells))
    return "<br>".join(lines)


def convert(conv, spec: str, body: list, tok, name: str) -> str:
    try:
        # User macros are expanded before the rows are split, so a command that writes a row
        # (`\newcommand{\row}{a & b \\}`) is split like one written out.
        expanded = conv.expand_all(body)
        if conv.sink.container and conv.sink.kind == "cell":
            return render_inline(conv, expanded, tok)
        return render(conv, spec, expanded, tok)
    except TableError as exc:
        conv.problem(tok, f"\\begin{{{name}}}: {exc}; shown as source")
        source = ("\\begin{" + name + "}{" + spec + "}" + detokenize(body) +
                  "\\end{" + name + "}")
        return '<pre class="tex-raw">' + esc(source) + "</pre>"
