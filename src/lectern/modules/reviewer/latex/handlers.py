"""What each LaTeX command and environment does (P4 spec §4, §5): handler functions
`handler(conv, tok)` for commands and `handler(conv, tok, name)` for environments, collected in
COMMANDS and ENVIRONMENTS. The reader passes both tables to the converter; a project plugin can
subclass the reader with extended copies (spec §4.9). Each section below adds its own entries."""
from __future__ import annotations

import unicodedata
from pathlib import Path

from . import mathenv
from . import tables
from .convert import (COUNTER_OF_LEVEL, LEVELS, ContainerSink, EnvEntry, FigCtx, NullSink,
                      SubGroup, TableCtx)
from .lexer import BGROUP, CS, EGROUP, PARAM, RAWARG, TEXT, Token, detokenize
from .macros import EnvMacro, Macro
from .nodes import (NAMED_COLOURS, Block, Heading, ItemEnd, ItemMark, Numbered, Panel, Slot,
                    esc, label_slug, letters, safe_href, slug)
from .sources import resolve_input


# -- text -------------------------------------------------------------------------------------

def _font(open_, close, typewriter=False):
    def handler(conv, tok):
        conv.with_frame(conv.read_arg(), open_, close, typewriter=typewriter)
    return handler


def _plain_arg(conv, tok):
    conv.with_frame(conv.read_arg())


def _declaration(open_, close, typewriter=False):
    def handler(conv, tok):
        conv.add_tag(open_, close, typewriter=typewriter)
    return handler


def _symbol(text):
    def handler(conv, tok):
        conv.inline(esc(text), tok)
    return handler


def _noop(spec=""):
    def handler(conv, tok):
        conv.consume(spec)
    return handler


ACCENTS = {
    "'": "\N{COMBINING ACUTE ACCENT}", "`": "\N{COMBINING GRAVE ACCENT}",
    "^": "\N{COMBINING CIRCUMFLEX ACCENT}", '"': "\N{COMBINING DIAERESIS}",
    "~": "\N{COMBINING TILDE}", "=": "\N{COMBINING MACRON}",
    ".": "\N{COMBINING DOT ABOVE}", "u": "\N{COMBINING BREVE}", "v": "\N{COMBINING CARON}",
    "H": "\N{COMBINING DOUBLE ACUTE ACCENT}", "c": "\N{COMBINING CEDILLA}",
    "r": "\N{COMBINING RING ABOVE}", "k": "\N{COMBINING OGONEK}",
    "d": "\N{COMBINING DOT BELOW}", "b": "\N{COMBINING MACRON BELOW}",
}
LETTERS = {"i": "ı", "j": "ȷ", "ss": "ß", "o": "ø", "O": "Ø",
           "aa": "å", "AA": "Å", "ae": "æ", "AE": "Æ", "oe": "œ",
           "OE": "Œ", "l": "ł", "L": "Ł"}
DOTLESS = {LETTERS["i"]: "i", LETTERS["j"]: "j"}
SYMBOLS = {
    "%": "%", "&": "&", "$": "$", "#": "#", "_": "_", "{": "{", "}": "}", " ": " ",
    ",": "\N{THIN SPACE}", "thinspace": "\N{THIN SPACE}", ";": " ", ":": " ", ">": " ", "quad": " ",
    "qquad": " ", "enspace": " ", "enskip": " ", "/": "", "@": "", "-": "",
    "ldots": "…", "dots": "…", "textellipsis": "…", "textdegree": "°",
    "textgreater": ">", "textless": "<", "copyright": "©", "textcopyright": "©",
    "S": "§", "P": "¶", "dag": "†", "ddag": "‡", "pounds": "£",
    "texttrademark": "™", "textregistered": "®", "textbackslash": "\\",
    "textasciitilde": "~", "textasciicircum": "^", "textbar": "|", "textbullet": "•",
    "textendash": "–", "textemdash": "—", "textquoteleft": "‘",
    "textquoteright": "’", "textquotedblleft": "“", "textquotedblright": "”",
    "textperiodcentered": "·", "textmu": "µ", "LaTeX": "LaTeX", "TeX": "TeX",
    "textunderscore": "_", "textsection": "§", "textpm": "±", "texttimes": "×",
    "*": "",                              # a discretionary times sign: nothing unless broken
}


def accent(conv, tok):
    arg = conv.read_arg()
    base = ""
    for t in arg:
        if t.kind == CS and t.value in LETTERS:
            base += LETTERS[t.value]
        elif t.kind == TEXT:
            base += t.value
    if not base:
        conv.inline(esc(ACCENTS[tok.value]), tok)
        return
    base = DOTLESS.get(base[0], base[0]) + base[1:]   # \'{\i} is an i with an acute
    conv.inline(esc(unicodedata.normalize("NFC", base[0] + ACCENTS[tok.value] + base[1:])),
                tok)


def letter(conv, tok):
    conv.inline(esc(LETTERS[tok.value]), tok)


def linebreak(conv, tok):
    conv.read_star()
    conv.read_optional()
    conv.sink.linebreak(tok)


def par_command(conv, tok):
    conv.sink.par()


def heading(conv, tok):
    level = LEVELS[tok.value]
    star = conv.read_star()
    conv.read_optional()
    title_tokens = conv.read_arg()
    if conv.preamble:
        return
    if level >= 4:                       # run-in: \paragraph{x} Text...
        conv.sink.par()
        title = conv.render_inline(title_tokens, tok)
        conv.inline("<b>" + title + "</b> ", tok)
        return
    conv.sink.par()
    num = None
    if not star and level >= 0:
        depth = conv.secnumdepth
        if depth is None:
            depth = 2 if conv.numbering == "chapter" else 3
        if level <= depth or level == 0:
            num = conv.refstep(COUNTER_OF_LEVEL[level])
    target, first = conv.label_target, len(conv.labels)
    title = conv.render_inline(title_tokens, tok)
    end = conv.last or tok
    node = Heading(level, num, title, (tok.src, tok.line), (end.src, end.line))
    if num is not None:
        num.node = node
    # A \label in the title names the heading as one right after it does (spec §3.2); one in
    # a footnote there names the footnote.
    node.label = next((key for key in list(conv.labels)[first:]
                       if conv.labels[key][0] is target), None)
    if conv.sink is conv.top:
        conv.top.nodes.append(node)
        conv.flush_slots()
    else:
        conv.inline("<b>" + title + "</b>", tok)
        conv.sink.linebreak(tok)
    conv.awaiting = node


def label(conv, tok):
    key = conv.read_text_arg()
    if conv.preamble:
        return
    if conv.awaiting is not None and conv.awaiting.label is None:
        conv.awaiting.label = key
    if conv.floats and isinstance(conv.floats[-1], FigCtx):
        ctx = conv.floats[-1]
        if ctx.groups:
            group = ctx.groups[-1]
            if group.panels and group.panels[0].label is None:
                group.panels[0].label = key
        else:
            ctx.slot.labels.append(key)
    conv.add_label(key, tok)


REF_KINDS = ("ref", "eqref", "autoref", "cref", "Cref", "pageref", "vref", "cpageref",
             "Autoref", "nameref")


def ref(conv, tok):
    conv.read_star()
    keys = [k.strip() for k in conv.read_text_arg().split(",") if k.strip()]
    kind = tok.value
    conv.inline(conv.defer(lambda aux, kind=kind, keys=keys, tok=tok:
                           conv.render_ref(kind, keys, tok, aux)), tok)


CITE_COMMANDS = ("cite", "citep", "citet", "citealp", "citealt", "citeauthor", "citeyear",
                 "parencite", "textcite", "autocite", "footcite", "Cite", "Citep", "Citet",
                 "citeyearpar", "nocite", "supercite")


def cite(conv, tok):
    conv.read_star()
    first = conv.read_optional()
    second = conv.read_optional()
    keys = [k.strip() for k in conv.read_text_arg().split(",") if k.strip()]
    if tok.value == "nocite" or conv.preamble:
        return
    pre, post = (first, second) if second is not None else (None, first)
    pre_html = conv.render_inline(pre, tok) if pre else ""
    post_html = conv.render_inline(post, tok) if post else ""
    conv.inline(conv.defer(lambda aux, keys=keys, tok=tok, pre=pre_html, post=post_html:
                           conv.render_cite(keys, pre, post, tok)), tok)


def footnote(conv, tok):
    conv.read_optional()
    arg = conv.read_arg()
    saved = conv.label_target            # a \label after the footnote names what it did before
    num = conv.refstep("footnote", conv.target_node(None))
    body = conv.render_inline(arg, tok)
    conv.label_target = saved
    conv.inline('<sup class="fn">' + conv.number_placeholder(num) + '</sup>'
                '<span class="tex-footnote">' + body + "</span>", tok)


def url(conv, tok):
    t = conv.peek()
    if t is not None and t.kind == RAWARG:
        conv.next()
        target = t.value.strip()
    else:
        target = conv.read_text_arg()
    if safe_href(target):
        conv.inline(f'<a href="{esc(target)}" target="_blank" rel="noopener">{esc(target)}</a>',
                    tok)
    else:
        conv.inline(esc(target), tok)


def href(conv, tok):
    t = conv.peek()
    if t is not None and t.kind == RAWARG:
        conv.next()
        target = t.value.strip()
    else:
        target = conv.read_text_arg()
    body = conv.render_inline(conv.read_arg(), tok)
    if safe_href(target):
        conv.inline(f'<a href="{esc(target)}" target="_blank" rel="noopener">{body}</a>', tok)
    else:
        conv.inline(body, tok)


def textcolor(conv, tok):
    model = conv.read_optional()
    colour = conv.read_text_arg()
    arg = conv.read_arg()
    if model is None and colour in conv.note_colours:
        conv.with_frame(arg, '<span class="tex-note">', "</span>",
                        '<span class="tex-note cont">')
    elif model is None and colour in NAMED_COLOURS:
        conv.with_frame(arg, f'<span class="tex-color" data-color="{colour}">', "</span>")
    else:
        conv.with_frame(arg)


def colorbox(conv, tok):
    conv.read_optional()
    conv.read_arg()
    if tok.value == "fcolorbox":
        conv.read_arg()
    conv.with_frame(conv.read_arg())


def multicolumn_outside(conv, tok):
    conv.read_arg()
    conv.read_arg()
    conv.with_frame(conv.read_arg())


def multirow_outside(conv, tok):
    conv.read_optional()
    conv.read_arg()
    conv.read_optional()
    conv.read_arg()
    conv.read_optional()
    conv.with_frame(conv.read_arg())


def makebox(conv, tok):
    while conv.read_optional() is not None:
        pass
    conv.with_frame(conv.read_arg())



# -- definitions ------------------------------------------------------------------------------

def _cs_name(tokens):
    for t in tokens:
        if t.kind == CS:
            return t.value
    return None


def newcommand(conv, tok):
    conv.read_star()
    name = _cs_name(conv.read_arg())
    nargs = conv.read_optional()
    default = conv.read_optional() if nargs is not None else None
    body = conv.read_arg()
    if name is None:
        return
    if tok.value == "providecommand" and (name in conv.macros or name in conv.commands):
        return
    try:
        n = int(detokenize(nargs).strip()) if nargs is not None else 0
    except ValueError:
        conv.macros[name] = Macro(unsupported="its argument count is not a number")
        return
    conv.macros[name] = Macro(n, default, body)
    conv.aliases.pop(name, None)


def define(conv, tok):
    """\\def\\name#1#2{body} (and \\gdef, \\edef, \\xdef). Delimited parameters are recorded
    as unsupported, and reported only if the macro is used. One cut off by the end of its file
    or argument defines nothing (it never reads past that end)."""
    t = conv.peek()
    if conv.at_end(t):
        conv.problem(tok, f"\\{tok.value}: incomplete definition; ignored")
        return
    conv.next()
    if t.kind != CS:
        return
    name = t.value
    params = []
    while True:
        p = conv.peek()
        if conv.at_end(p):
            conv.problem(tok, f"\\{tok.value}\\{name}: incomplete definition; ignored")
            return
        if p.kind == BGROUP:
            break
        params.append(conv.next())
    body = conv.read_arg()
    numbered = [p for p in params if p.kind == PARAM]
    plain = all(p.kind == PARAM and p.value == str(i + 1) for i, p in enumerate(params))
    if not plain:
        conv.macros[name] = Macro(unsupported="it has delimited parameters (\\def)")
        return
    conv.macros[name] = Macro(len(numbered), None, body)
    conv.aliases.pop(name, None)


def let(conv, tok):
    t = conv.peek()
    if conv.at_end(t):
        conv.problem(tok, "\\let: incomplete definition; ignored")
        return
    conv.next()
    if t.kind != CS:
        return
    conv.skip_spaces()
    nxt = conv.peek()
    if nxt is not None and nxt.kind == TEXT and nxt.value.startswith("="):
        conv.next()
        if len(nxt.value) > 1:
            conv.unread(Token(TEXT, nxt.value[1:], nxt.src, nxt.line))
        conv.skip_spaces()
    target = conv.peek()
    if conv.at_end(target):
        conv.problem(tok, f"\\let\\{t.value}: incomplete definition; ignored")
        return
    conv.next()
    if target.kind == CS:
        if target.value in conv.macros:
            conv.macros[t.value] = conv.macros[target.value]
        else:
            conv.macros.pop(t.value, None)
            conv.aliases[t.value] = conv.aliases.get(target.value, target.value)
    else:
        conv.macros[t.value] = Macro(0, None, [target])


def declare_math_operator(conv, tok):
    star = conv.read_star()
    name = _cs_name(conv.read_arg())
    body = conv.read_arg()
    if name is None:
        return
    op = Token(CS, "operatorname", tok.src, tok.line)
    head = [op, Token(TEXT, "*", tok.src, tok.line)] if star else [op]
    conv.macros[name] = Macro(0, None, head + [Token(BGROUP, "{", tok.src, tok.line), *body,
                                                 Token(EGROUP, "}", tok.src, tok.line)])


def newenvironment(conv, tok):
    conv.read_star()
    name = conv.read_text_arg()
    nargs = conv.read_optional()
    default = conv.read_optional() if nargs is not None else None
    begin = conv.read_arg()
    end = conv.read_arg()
    if tok.value == "provideenvironment" and name in conv.env_macros:
        return
    try:
        n = int(detokenize(nargs).strip()) if nargs is not None else 0
    except ValueError:
        return
    conv.env_macros[name] = EnvMacro(n, default, begin, end)


def graphicspath(conv, tok):
    tokens = conv.expand_all(conv.read_arg())
    conv.graphicspath = []
    i = 0
    while i < len(tokens):
        if tokens[i].kind == BGROUP:
            depth, j = 0, i
            while j < len(tokens):
                if tokens[j].kind == BGROUP:
                    depth += 1
                elif tokens[j].kind == EGROUP:
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            conv.graphicspath.append(detokenize(tokens[i + 1:j]).strip())
            i = j
        i += 1


def bibliography(conv, tok):
    if tok.value == "addbibresource":
        conv.read_optional()
    names = [n.strip() for n in conv.read_text_arg().split(",") if n.strip()]
    for name in names:
        conv.bibliography.append(name if name.endswith(".bib") else name + ".bib")


def setcounter(conv, tok):
    name = conv.read_text_arg()
    value = conv.read_text_arg()
    try:
        n = int(value)
    except ValueError:
        return
    if name == "secnumdepth":
        conv.secnumdepth = n
    elif name in conv.counters and not conv.preamble:
        if tok.value == "setcounter":
            conv.counters[name] = n
        else:
            conv.counters[name] += n


def stepcounter(conv, tok):
    name = conv.read_text_arg()
    if name in conv.counters and not conv.preamble:
        conv.refstep(name)


def appendix(conv, tok):
    conv.appendix = True
    conv.counters[conv.top_counter()] = 0


def input_command(conv, tok):
    name = conv.read_text_arg()
    candidates = resolve_input(name, conv.main_dir)
    if candidates is None:
        conv.problem(tok, f"\\{tok.value}{{{name}}}: an absolute path is not read")
        return
    src, problem = None, None
    for path in candidates:
        src, why = conv.files.load(path)
        problem = problem or why          # report the first candidate (name.tex), not the last
        if src is not None:
            problem = why
            break
    top = (not conv.preamble and conv.file_depth == 0 and conv.split == "file")
    if src is None:
        conv.problem(tok, f"\\{tok.value}{{{name}}}: {problem}")
        if top:
            conv.top.par()
            path = candidates[0]
            conv.top.nodes.append(ItemMark(None, path.name, path, missing=True))
            conv.top.nodes.append(ItemEnd())
        return
    refused = conv.refuse_input(src)
    if refused:
        conv.problem(tok, f"\\{tok.value}{{{name}}}: {refused}")
        return
    if problem and src not in conv.encoding_reported:     # a decode problem, once per file
        conv.encoding_reported.add(src)
        conv.problem(tok, problem)
    if top:
        conv.top.par()
        conv.top.nodes.append(ItemMark(src, conv.files.paths[src].name, conv.files.paths[src]))
    conv.push_file(src, top)


# -- environments -------------------------------------------------------------------------------

def begin(conv, tok):
    name = conv.env_name()
    open_ = len(conv.env_stack)
    conv.push_frame(arg=True)            # an environment is a group (spec §4.2)
    frame = conv.frames[-1]
    _begin(conv, tok, name)
    if len(conv.env_stack) > open_:
        conv.env_stack[open_].frame = frame
    else:                                # read whole (display math, a list of references)
        conv.end_group(frame)


def _begin(conv, tok, name):
    if name in conv.env_macros:
        env = conv.env_macros[name]
        origin = tok.origin or conv.next_origin
        if not tok.origin:
            conv.next_origin += 1
        # The same limits as a macro (spec §4.3); past one, \begin{name} shows as source and
        # its \end ends nothing more.
        out = conv.expansion(tok, f"\\begin{{{name}}}", env.begin, env, origin)
        if out is None:
            conv.env_stack.append(EnvEntry(name, lambda t: None, tok))
            return

        def end_user(end_tok, env=env, origin=origin):
            end_out = conv.expansion(end_tok, f"\\end{{{name}}}", env.end, origin=origin)
            if end_out is not None:
                conv.stream.push(end_out)
        conv.env_stack.append(EnvEntry(name, end_user, tok, origin=origin))
        conv.stream.push(out)
        return
    handler = conv.environments.get(name)
    if handler is not None:
        handler(conv, tok, name)
        return
    if conv.preamble:
        conv.env_stack.append(EnvEntry(name, lambda t: None, tok))
        return
    unknown_env(conv, tok, name)


def end(conv, tok):
    conv.end_env(conv.env_name(), tok)


def _container(conv, tok, name, node, kind="env"):
    conv.sink.par()
    sink = ContainerSink(conv, kind, tok, node)
    conv.push_sink(sink)
    saved = conv.label_target

    def finish(end_tok, sink=sink, node=node, saved=saved):
        if sink.list_tag and sink.item_open:
            sink.parts.append("</dd>" if sink.list_tag == "dl" else "</li>")
        if conv.sinks[-1] is sink:
            conv.pop_sink()
        node.inner = sink.html()
        node.end = ((end_tok or tok).src, (end_tok or tok).line)
        if sink.enum_level:
            conv.enum_depth -= 1
        conv.label_target = saved        # what was numbered inside (a list item) ends here
        conv.add_block(node)
    conv.env_stack.append(EnvEntry(name, finish, tok))
    return sink


def unknown_env(conv, tok, name):
    node = Block("div", "", (tok.src, tok.line), (tok.src, tok.line),
                 f' class="tex-env" data-env="{esc(name)}"')
    _container(conv, tok, name, node)
    if not conv.quiet:
        entry = conv.unknown_envs.setdefault(name, [0, tok.src, tok.line])
        entry[0] += 1


def quote_env(conv, tok, name):
    _container(conv, tok, name, Block("blockquote", "", (tok.src, tok.line),
                                      (tok.src, tok.line)), "quote")


def transparent_env(spec=""):
    def handler(conv, tok, name):
        conv.consume(spec)
        conv.sink.par()

        def finish(end_tok):
            conv.sink.par()
        conv.env_stack.append(EnvEntry(name, finish, tok))
    return handler


def appendices_env(conv, tok, name):
    appendix(conv, tok)
    transparent_env()(conv, tok, name)


def ignored_env(conv, tok, name):
    conv.collect_env(name, tok)


def list_env(conv, tok, name):
    conv.read_optional()
    tag = {"itemize": "ul", "enumerate": "ol", "description": "dl"}[name]
    node = Block(tag, "", (tok.src, tok.line), (tok.src, tok.line))
    sink = _container(conv, tok, name, node, "list")
    sink.list_tag = tag
    if tag == "ol":
        conv.enum_depth += 1
        sink.enum_level = conv.enum_depth


def item(conv, tok):
    opt = conv.read_optional()
    sink = conv.sink
    if not sink.container or not sink.list_tag:
        conv.inline("• ", tok)
        return
    # An item is not a group: a declaration open in the list goes on into the next item, its
    # tags closed before the item ends and reopened in the next (as at a paragraph break).
    sink.parts.append(conv.close_tags(sink))
    if sink.item_open:
        sink.parts.append("</dd>" if sink.list_tag == "dl" else "</li>")
    label_html = conv.render_inline(opt, tok) if opt is not None else None
    if sink.list_tag == "dl":
        sink.parts.append("<dt>" + conv.reopen_tags(sink) + (label_html or "")
                          + conv.close_tags(sink) + "</dt><dd>" + conv.reopen_tags(sink))
    else:
        sink.parts.append("<li>" + conv.reopen_tags(sink)
                          + (f"<b>{label_html}</b> " if label_html else ""))
    sink.item_open = True
    sink.fresh = True
    if sink.list_tag == "ol":
        sink.counter += 1
        if sink.enum_level == 1:
            conv.label_target = Numbered("item", str(sink.counter), node=conv.target_node(None))


def math_env(conv, tok, name):
    env_arg = ""
    if name.startswith("alignat"):
        env_arg = "{" + conv.read_text_arg() + "}"
    body = conv.collect_env(name, tok)
    if conv.preamble:
        return
    conv.display_math(name, body, tok, env_arg)


def bracket_math(conv, tok):
    closer_name = ")" if tok.value == "(" else "]"
    body, ok = conv.collect_math(lambda t: t.kind == CS and t.value == closer_name, tok)
    if not ok:
        conv.raw(tok, "\\" + tok.value + detokenize(body))
        conv.problem(tok, f"unterminated math: \\{tok.value} is never closed")
        return
    if tok.value == "(":
        conv.inline_math(body, tok)
    else:
        conv.display_math("equation*", body, tok)


# -- the tables (figures and tables add theirs below) ---------------------------------------

def _fonts():
    out = {
        "textbf": _font("<b>", "</b>"), "textit": _font("<i>", "</i>"),
        "textsl": _font("<i>", "</i>"), "emph": _font("<em>", "</em>"),
        "texttt": _font("<code>", "</code>", True), "textsc": _font('<span class="sc">', "</span>"),
        "underline": _font("<u>", "</u>"), "textsuperscript": _font("<sup>", "</sup>"),
        "textsubscript": _font("<sub>", "</sub>"), "hl": _font("<mark>", "</mark>"),
        "uline": _font("<u>", "</u>"),
        "bfseries": _declaration("<b>", "</b>"), "bf": _declaration("<b>", "</b>"),
        "itshape": _declaration("<i>", "</i>"), "it": _declaration("<i>", "</i>"),
        "slshape": _declaration("<i>", "</i>"), "sl": _declaration("<i>", "</i>"),
        "em": _declaration("<em>", "</em>"), "ttfamily": _declaration("<code>", "</code>", True),
        "tt": _declaration("<code>", "</code>", True),
        "scshape": _declaration('<span class="sc">', "</span>"),
        "sc": _declaration('<span class="sc">', "</span>"),
    }
    for name in ("textrm", "textsf", "textup", "textmd", "textnormal", "mbox", "hbox", "text",
                 "fbox", "centerline", "ensuremath", "protect"):
        out[name] = _plain_arg
    return out


NOOPS = dict.fromkeys(
    ("centering raggedright raggedleft noindent indent clearpage cleardoublepage newpage "
     "pagebreak nopagebreak phantomsection maketitle tableofcontents listoffigures "
     "listoftables smallskip medskip bigskip vfill hfill hfil vfil null relax makeatletter "
     "makeatother frenchspacing nonfrenchspacing sloppy fussy FloatBarrier onecolumn "
     "twocolumn balance tiny scriptsize footnotesize small normalsize large Large LARGE huge "
     "Huge normalfont rmfamily sffamily mdseries upshape hline toprule midrule bottomrule "
     "endhead endfirsthead endfoot endlastfoot strut break allowbreak ignorespaces unskip "
     "hrulefill dotfill appendixpage noappendicestocpagenum addappheadtotoc "
     "preliminarypages frontmatter mainmatter backmatter").split(), "")
NOOPS.update({
    "vspace": "*{}", "hspace": "*{}", "addvspace": "{}", "bibliographystyle": "{}",
    "thispagestyle": "{}", "pagestyle": "{}", "pagenumbering": "{}", "enlargethispage": "*{}",
    "hypersetup": "{}", "captionsetup": "[]{}", "sisetup": "{}", "includeonly": "{}",
    "index": "{}", "glossary": "{}", "markboth": "{}{}", "markright": "{}",
    "pdfbookmark": "[]{}{}", "settowidth": "{}{}", "setlength": "{}{}", "addtolength": "{}{}",
    "addtocontents": "{}{}", "addcontentsline": "{}{}{}", "linespread": "{}", "color": "[]{}",
    "definecolor": "{}{}{}", "usepackage": "[]{}[]", "RequirePackage": "[]{}[]",
    "documentclass": "[]{}[]", "printbibliography": "[]", "newtheorem": "*{}[]{}[]",
    "theoremstyle": "{}", "newlength": "{}", "newcounter": "{}[]", "numberwithin": "{}{}",
    "DeclareGraphicsExtensions": "{}", "title": "[]{}", "author": "[]{}", "date": "{}",
    "thanks": "{}", "keywords": "{}", "cline": "{}", "cmidrule": "[]{}",
    "rule": "[]{}{}", "raisebox": "{}[][]", "vskip": "", "hskip": "", "kern": "",
    "bibentry": "{}", "includepdf": "[]{}", "listfiles": "",
    "newgeometry": "{}", "restoregeometry": "", "geometry": "{}", "AtBeginDocument": "{}",
    "urlstyle": "{}", "setcaptionsubtype": "{}", "captionof": "*[]{}{}",
})

COMMANDS = {
    **_fonts(),
    **{name: _noop(spec) for name, spec in NOOPS.items()},
    **{name: _symbol(text) for name, text in SYMBOLS.items()},
    **{name: accent for name in ACCENTS},
    **{name: letter for name in LETTERS},
    "\\": linebreak, "newline": linebreak, "linebreak": linebreak, "par": par_command,
    **{name: heading for name in LEVELS},
    "label": label, **{name: ref for name in REF_KINDS},
    **{name: cite for name in CITE_COMMANDS},
    "footnote": footnote, "url": url, "path": url, "href": href, "nolinkurl": url,
    "textcolor": textcolor, "colorbox": colorbox, "fcolorbox": colorbox,
    "multicolumn": multicolumn_outside, "multirow": multirow_outside,
    "makebox": makebox, "framebox": makebox, "parbox": makebox,
    "newcommand": newcommand, "renewcommand": newcommand, "providecommand": newcommand,
    "def": define, "gdef": define, "edef": define, "xdef": define, "let": let,
    "DeclareMathOperator": declare_math_operator,
    "newenvironment": newenvironment, "renewenvironment": newenvironment,
    "provideenvironment": newenvironment,
    "graphicspath": graphicspath, "bibliography": bibliography, "addbibresource": bibliography,
    "setcounter": setcounter, "addtocounter": setcounter, "stepcounter": stepcounter,
    "refstepcounter": stepcounter, "appendix": appendix,
    "input": input_command, "include": input_command,
    "begin": begin, "end": end, "item": item,
    "(": bracket_math, "[": bracket_math,
}

ENVIRONMENTS = {
    **{name: math_env for name in mathenv.DISPLAY_ENVS},
    "itemize": list_env, "enumerate": list_env, "description": list_env,
    "quote": quote_env, "quotation": quote_env, "verse": quote_env,
    "center": transparent_env(), "flushleft": transparent_env(),
    "flushright": transparent_env(), "minipage": transparent_env("[][][]{}"),
    "landscape": transparent_env(), "singlespace": transparent_env(),
    "doublespace": transparent_env(), "spacing": transparent_env("{}"),
    "small": transparent_env(), "footnotesize": transparent_env(),
    "appendices": appendices_env, "thebibliography": ignored_env,
}


# -- figures and tables (spec §5) ---------------------------------------------------------------

def figure_env(conv, tok, name):
    if name == "wrapfigure":
        conv.consume("[]{}[]{}")
    elif name == "SCfigure":
        conv.consume("[][]")
    else:
        conv.read_optional()
    body = conv.collect_env(name, tok)
    if conv.preamble:
        return
    end_tok = conv.last or tok
    conv.sink.par()
    slot = Slot((tok.src, tok.line), (end_tok.src, end_tok.line))
    _run_figure(conv, slot, body, tok)


def _run_figure(conv, slot, body, tok):
    saved = conv.label_target            # the figure's number names nothing after it (§4.5)
    conv.floats.append(FigCtx(slot))
    sink = NullSink(conv, "figure", tok)
    conv.push_sink(sink)
    try:
        conv.run_tokens(body)
    finally:
        conv.pop_sink()
        conv.floats.pop()
    conv.label_target = saved
    conv.last_subcount = slot.subcount   # a \ContinuedFloat's letters go on from these
    if sink.content:
        conv.problem(tok, "text inside a figure environment is not shown")
    _finish_slot(conv, slot)


def _finish_slot(conv, slot):
    base = None
    for key in slot.labels:
        base = label_slug(key)
        break
    if base is None:
        for panel in slot.panels:
            if panel.label:
                base = label_slug(panel.label)
                break
    if base is None:
        for panel in slot.panels:
            if panel.raw:
                base = slug(Path(panel.raw.replace("\\", "/")).stem)
                break
    base = base or "figure"
    fid, n = base, 1
    while fid in conv.fids:
        n += 1
        fid = f"{base}-{n}"
    conv.fids.add(fid)
    slot.fid = fid
    slot.order = len(conv.slots)
    conv.slots.append(slot)
    if conv.sink is conv.top:
        conv.top.par()
        conv.top.nodes.append(slot)
        if slot.caption is not None:
            conv.top.nodes.append(slot.caption)
    else:
        conv.pending_slots.append(slot)


def _fig_ctx(conv):
    return conv.floats[-1] if conv.floats and isinstance(conv.floats[-1], FigCtx) else None


def includegraphics(conv, tok):
    conv.read_star()
    conv.read_optional()
    conv.read_optional()
    raw = conv.read_text_arg().replace("{", "").replace("}", "").strip()
    ctx = _fig_ctx(conv)
    if conv.preamble:
        return
    if ctx is None:                      # outside a figure: a slot of its own, no caption
        conv.sink.par()
        slot = Slot((tok.src, tok.line), (tok.src, tok.line), [Panel(raw)])
        _finish_slot(conv, slot)
        return
    panel = Panel(raw)
    ctx.slot.panels.append(panel)
    if ctx.groups:
        group = ctx.groups[-1]
        if not group.panels and group.letter is not None:
            panel.letter, panel.caption_html = group.letter, group.caption_html
        group.panels.append(panel)


def caption(conv, tok):
    star = conv.read_star()              # \caption*: no number, still the caption
    conv.read_optional()                 # the short form; the long one is shown (§5.1)
    arg = conv.read_arg()
    if conv.preamble:
        return
    ctx = conv.floats[-1] if conv.floats else None
    if isinstance(ctx, FigCtx):
        if ctx.groups:                   # a subfigure's caption
            _subcaption(conv, ctx, arg, tok, lettered=not star)
            return
        slot = ctx.slot
        if slot.caption is not None:     # one caption block per figure (§5.2), never silent
            conv.problem(tok, "a second \\caption in one figure is not shown; split the figure "
                              "or use subfigures")
            if not star and not slot.continued:
                conv.refstep("figure", slot)     # LaTeX numbers it: later figures keep theirs
            return
        if star:
            num = None
        elif slot.continued:
            num = Numbered("figure", conv.number_of("figure"), node=slot)
            conv.label_target = num
        else:
            num = conv.refstep("figure", slot)
        slot.numbered = num
        caption_block = Block("span", "", (tok.src, tok.line), (tok.src, tok.line),
                              ' class="caption-text"', in_figure=slot)
        caption_block.inner = conv.render_inline(arg, tok, caption_block)
        end_tok = conv.last or tok
        caption_block.end = (end_tok.src, end_tok.line)
        slot.caption = caption_block
        return
    if isinstance(ctx, TableCtx):
        # A table inside a list or a quotation is part of that block: refer to it.
        num = None if star else conv.refstep("table", conv.target_node(ctx.node))
        body = conv.render_inline(arg, tok, ctx.node)
        head = "" if num is None else "<b>Table " + conv.number_placeholder(num) + "</b> "
        conv.inline('<p class="caption">' + head + body + "</p>", tok)
        return
    conv.inline(conv.render_inline(arg, tok), tok)


def _open_group(conv, ctx):
    """A subfigure begins. Until it ends, a \\label in it names it (spec §5.1: "3.2a"), its
    letter known once its caption is read."""
    slot = ctx.slot
    group = SubGroup(saved=conv.label_target)
    group.numbered = Numbered(
        "subfigure", lambda aux, slot=slot, group=group:
        (slot.numbered.final(aux) if slot.numbered else "") + (group.letter or ""), node=slot)
    ctx.groups.append(group)
    conv.label_target = group.numbered
    return group


def _subcaption(conv, ctx, arg, tok, lettered=True):
    """A subfigure's caption: the next letter, shown on the subfigure's first image. A label
    in it or after it names the subfigure, "<figure number><letter>", known once the figure's
    own caption is read."""
    slot = ctx.slot
    group = ctx.groups[-1]
    if lettered:
        slot.subcount += 1
        group.letter = letters(slot.subcount).lower()
    conv.label_target = group.numbered   # before the argument: a \label in it names it
    group.caption_html = conv.render_inline(arg, tok)
    if group.panels:
        group.panels[0].letter = group.letter
        group.panels[0].caption_html = group.caption_html


def _close_group(conv, ctx):
    """End a subfigure; one that held no image but has a caption still shows as a panel."""
    group = ctx.groups.pop()
    conv.label_target = group.saved
    if not group.panels and (group.letter is not None or group.caption_html):
        ctx.slot.panels.append(Panel(None, group.letter, group.caption_html))


def continued_float(conv, tok):
    ctx = _fig_ctx(conv)
    if ctx is not None:
        ctx.slot.continued = True
        ctx.slot.subcount = conv.last_subcount


def subfigure_env(conv, tok, name):
    ctx = _fig_ctx(conv)
    conv.consume("[][][]{}")             # [pos][height][inner-pos]{width}
    if ctx is None:
        transparent_env()(conv, tok, name)
        return
    _open_group(conv, ctx)

    def finish(end_tok, ctx=ctx):
        _close_group(conv, ctx)
    conv.env_stack.append(EnvEntry(name, finish, tok))


def subfloat(conv, tok):
    first = conv.read_optional()
    second = conv.read_optional()
    body = conv.read_arg()
    cap = second if second is not None else first
    ctx = _fig_ctx(conv)
    if ctx is None:
        conv.with_frame(body)
        return
    _open_group(conv, ctx)
    if cap is not None:
        _subcaption(conv, ctx, cap, tok)
    conv.run_tokens(body)
    _close_group(conv, ctx)


def subcaptionbox(conv, tok):
    conv.read_optional()
    cap = conv.read_arg()
    conv.read_optional()
    conv.read_optional()
    body = conv.read_arg()
    ctx = _fig_ctx(conv)
    if ctx is None:
        conv.with_frame(body)
        return
    _open_group(conv, ctx)
    _subcaption(conv, ctx, cap, tok)
    conv.run_tokens(body)
    _close_group(conv, ctx)


def table_env(conv, tok, name):
    conv.read_optional()
    body = conv.collect_env(name, tok)
    if conv.preamble:
        return
    end_tok = conv.last or tok
    conv.sink.par()
    node = Block("div", "", (tok.src, tok.line), (end_tok.src, end_tok.line),
                 ' class="tex-table"')
    sink = ContainerSink(conv, "table", tok, node)
    saved = conv.label_target            # the table's number names nothing after it (§4.5)
    conv.floats.append(TableCtx(node))
    conv.push_sink(sink)
    try:
        conv.run_tokens(body)
    finally:
        conv.pop_sink()
        conv.floats.pop()
    conv.label_target = saved
    node.inner = sink.html()
    conv.add_block(node)


def tabular_env(conv, tok, name):
    if name in ("tabular*", "tabularx", "tabulary"):
        conv.read_arg()
    conv.read_optional()
    spec = conv.read_arg()
    body = conv.collect_env(name, tok)
    if conv.preamble:
        return
    end_tok = conv.last or tok
    node = Block("div", "", (tok.src, tok.line), (end_tok.src, end_tok.line),
                 ' class="tex-table"')
    # A longtable is its own table float: its \caption is numbered, its \label names it.
    own = name == "longtable" and not (conv.floats and isinstance(conv.floats[-1], TableCtx))
    saved = conv.label_target
    if own:
        conv.floats.append(TableCtx(node))
    try:
        html = tables.convert(conv, conv.text_of(spec), body, tok, name)
    finally:
        if own:
            conv.floats.pop()
    conv.label_target = saved
    if conv.sink is conv.top:
        node.inner = html
        conv.add_block(node)
    else:
        conv.inline(html, tok)


def makecell(conv, tok):
    """\\makecell[pos]{a \\\\ b}, \\shortstack[pos]{...}: the lines joined with br (§5.3)."""
    conv.read_optional()
    body = conv.read_arg()
    if conv.preamble:
        return
    try:
        conv.inline(tables.render_inline(conv, conv.expand_all(body), tok), tok)
    except tables.TableError as exc:
        conv.problem(tok, f"\\{tok.value}: {exc}; shown as source")
        conv.raw(tok, f"\\{tok.value}{{{detokenize(body)}}}")


COMMANDS.update({
    "includegraphics": includegraphics, "caption": caption, "ContinuedFloat": continued_float,
    "subfloat": subfloat, "subcaptionbox": subcaptionbox,
    "makecell": makecell, "shortstack": makecell,
})
ENVIRONMENTS.update({
    "figure": figure_env, "figure*": figure_env, "wrapfigure": figure_env,
    "SCfigure": figure_env, "sidewaysfigure": figure_env, "subfigure": subfigure_env,
    "table": table_env, "table*": table_env, "sidewaystable": table_env,
    "tabular": tabular_env, "tabular*": tabular_env, "tabularx": tabular_env,
    "tabulary": tabular_env, "longtable": tabular_env, "array": tabular_env,
})
