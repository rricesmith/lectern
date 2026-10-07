"""`lectern init --format latex` (P4 spec §2.3) and the LaTeX agent-guide variants (§10)."""
import argparse
import tomllib

from lectern.cli import build_parser, main
from lectern.context import load_context
from lectern.guide import FORMATS, render_agent_guide, render_config

PAPER = "% a comment: \\documentclass{fake}\n\\documentclass{article}\n\\begin{document}\nHi.\n" \
        "\\end{document}\n"


def test_render_config_markdown_is_unchanged_and_latex_names_main():
    markdown = render_config("T")
    assert 'reader = "markdown-documents"\ndocuments = "docs/*.md"\nexclude = []\n' in markdown
    assert "# **Figure <id>**. Uncomment to enable." in markdown
    latex = render_config("T", "latex", "paper.tex")
    data = tomllib.loads(latex)
    assert data["modules"]["reviewer"] == {"enabled": True, "reader": "latex-documents",
                                           "main": "paper.tex", "threads": {
                                               "live": "reviews/reviewer/{item}.md"}}
    assert "# \\label{fig:<id>} in the figure environment. Uncomment to enable." in latex
    assert tomllib.loads(render_config("T", "latex"))["modules"]["reviewer"]["main"] == \
        "main.tex"


def test_init_offers_the_formats_the_guide_renders():
    sub = next(a for a in build_parser()._actions if isinstance(a, argparse._SubParsersAction))
    (fmt,) = [a for a in sub.choices["init"]._actions if a.dest == "format"]
    assert fmt.choices is FORMATS


def test_init_latex_finds_the_main_file(tmp_path, capsys):
    (tmp_path / "paper.tex").write_text(PAPER, encoding="utf-8")
    (tmp_path / "notes.tex").write_text("% \\documentclass only in a comment\n",
                                        encoding="utf-8")
    assert main(["--root", str(tmp_path), "init", "--format", "latex"]) == 0
    assert "wrote lectern.toml" in capsys.readouterr().out
    ctx = load_context(tmp_path)
    assert ctx.module("reviewer").reader.main_rel == "paper.tex"
    assert ctx.module("reviewer").item("front")["blocks"][0]["text"] == "Hi."
    guide = (tmp_path / "LECTERN.md").read_text(encoding="utf-8")
    assert "| Reviewer: main file | `paper.tex` |" in guide and "## Documents" in guide
    assert "2. Include it with `\\includegraphics` from a path under one of the file roots." \
        in guide


def test_init_latex_without_a_single_main(tmp_path, capsys):
    (tmp_path / "a.tex").write_text(PAPER, encoding="utf-8")
    (tmp_path / "b.tex").write_text(PAPER, encoding="utf-8")
    assert main(["--root", str(tmp_path), "init", "--format", "latex"]) == 0
    out = capsys.readouterr().out
    assert "no single *.tex file with \\documentclass here; set main in lectern.toml" in out
    text = (tmp_path / "lectern.toml").read_text(encoding="utf-8")
    assert 'main = "main.tex"' in text and "change to your main file" in text


def test_init_latex_with_an_explicit_main(tmp_path):
    (tmp_path / "thesis").mkdir()
    (tmp_path / "thesis" / "t.tex").write_text(PAPER, encoding="utf-8")
    assert main(["--root", str(tmp_path), "init", "--format", "latex",
                 "--main", "thesis/t.tex"]) == 0
    assert load_context(tmp_path).module("reviewer").reader.main_rel == "thesis/t.tex"


def test_markdown_guides_do_not_change_shape(example_project):
    guide = render_agent_guide(load_context(example_project))
    assert "## Documents" not in guide
    assert "| Reviewer: documents | `docs/*.md` |" in guide
    assert "gives each reviewer thread a `source`" in guide


def test_agent_guide_for_a_latex_project(example_latex_project):
    guide = render_agent_guide(load_context(example_latex_project))
    for expected in ("| Reviewer: main file | `main.tex` |",
                     "| Reviewer: documents | the files `main.tex` `\\include`s or `\\input`s, "
                     "one item each |",
                     "## Documents\n\nThe documents are LaTeX, rendered for review; lectern "
                     "never compiles them.",
                     "Note markers (`\\todo{…}`, `\\textcolor{red}{…}`) are highlighted",
                     "gives each reviewer thread a `source`",
                     "in a `figure` environment with `\\label{fig:<id>}`"):
        assert expected in guide, expected
    assert "**Figure <id>**" not in guide
