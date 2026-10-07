"""`lectern check` reports thread files that belong to no current item (P4 spec §9)."""
from lectern.check import check_project
from lectern.context import load_context


def test_a_thread_file_whose_item_is_gone_is_reported(example_project):
    assert not any("belongs to no" in p for p in check_project(load_context(example_project)))
    (example_project / "reviews" / "09-renamed-review.md").write_text(
        "## General comment\n\n**AB:** stranded\n", encoding="utf-8")
    problems = check_project(load_context(example_project))
    assert ("modules.reviewer: reviews/09-renamed-review.md matches "
            "modules.reviewer.threads.live but belongs to no reviewer item; its threads are not "
            "shown (rename it, or restore the item's id)") in problems


def test_stem_patterns_are_not_reversed(notes_project):
    cfg = notes_project / "lectern.toml"
    cfg.write_text(cfg.read_text(encoding="utf-8") +
                   '\n[modules.notes.threads]\nlive = "reviews/{stem}.md"\n', encoding="utf-8")
    (notes_project / "reviews").mkdir()
    (notes_project / "reviews" / "whatever.md").write_text("x\n", encoding="utf-8")
    assert not any("belongs to no" in p for p in check_project(load_context(notes_project)))


def test_latex_items_renamed_in_section_mode(tmp_path):
    (tmp_path / "lectern.toml").write_text(
        '[people.AB]\nname = "A"\nrole = "reviewer"\n\n[people.AI]\nname = "B"\nrole = "agent"\n'
        '\n[modules.reviewer]\nreader = "latex-documents"\nmain = "main.tex"\n',
        encoding="utf-8")
    (tmp_path / "main.tex").write_text(
        "\\begin{document}\\section{Renamed}\\label{sec:new}Text.\\end{document}",
        encoding="utf-8")
    (tmp_path / "reviews" / "reviewer").mkdir(parents=True)
    (tmp_path / "reviews" / "reviewer" / "old.md").write_text("x\n", encoding="utf-8")
    (tmp_path / "reviews" / "reviewer" / "new.md").write_text("x\n", encoding="utf-8")
    problems = check_project(load_context(tmp_path))
    assert [p for p in problems if "belongs to no" in p] == [
        "modules.reviewer: reviews/reviewer/old.md matches modules.reviewer.threads.live but "
        "belongs to no reviewer item; its threads are not shown (rename it, or restore the "
        "item's id)"]


def test_ambiguous_live_match_is_not_reported_as_orphan(example_project):
    """An item with multiple files matching live pattern reports the 'must match at most one'
    error, not 'belongs to no item'."""
    (example_project / "reviews" / "03-results-extra-review.md").write_text(
        "## Comment\n\n**AB:** extra\n", encoding="utf-8")
    problems = check_project(load_context(example_project))
    must_match_one = [p for p in problems if "must match at most one" in p]
    belongs_to_no = [p for p in problems if "belongs to no" in p and "03-results" in p]
    assert len(must_match_one) == 1
    assert not belongs_to_no


def test_archive_files_are_not_reported_as_orphans(example_project):
    """Archive files don't count toward the owned set; they don't get reported as orphans
    just because there's no corresponding item."""
    problems = check_project(load_context(example_project))
    assert not any("03-results-review-archive" in p and "belongs to no" in p for p in problems)


def test_mid_pattern_glob_with_vanished_item(example_project):
    """A pattern with * in the middle like reviews/{item}-*-review.md reports orphaned files."""
    (example_project / "reviews" / "99-gone-review.md").write_text(
        "## Comment\n\n**AB:** orphan\n", encoding="utf-8")
    problems = check_project(load_context(example_project))
    orphan_problems = [p for p in problems if "belongs to no" in p]
    assert len(orphan_problems) == 1
    assert "99-gone-review.md" in orphan_problems[0]
