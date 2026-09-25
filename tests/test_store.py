from pathlib import Path

import pytest

from lectern.errors import BadRequest, ConfigError
from lectern.threads.store import ThreadStore


def make(tmp_path, files):
    for rel in files:
        p = tmp_path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("x\n", encoding="utf-8")
    return tmp_path


def test_default_mapping(tmp_path):
    s = ThreadStore.from_options(tmp_path, "notes", None, "modules.notes.threads")
    assert s.live_path("alpha") is None
    assert s.create_path("alpha") == tmp_path / "reviews" / "notes" / "alpha.md"
    make(tmp_path, ["reviews/notes/alpha.md"])
    assert s.live_path("alpha") == tmp_path / "reviews" / "notes" / "alpha.md"


def test_glob_live_with_archive_and_stem_create(tmp_path):
    make(tmp_path, ["chapters/chapter-07-topic-review.md",
                    "chapters/chapter-07-topic-review-archive.md"])
    sources = {"07": tmp_path / "chapters" / "chapter-07-topic.md",
               "09": None}
    s = ThreadStore.from_options(
        tmp_path, "reviewer",
        {"live": "chapters/chapter-{item}-*-review.md",
         "archive": "chapters/chapter-{item}-*-review-archive.md",
         "create": "chapters/{stem}-review.md"},
        "modules.reviewer.threads", stem=lambda item: sources.get(item))
    assert s.live_path("07").name == "chapter-07-topic-review.md"
    assert s.archive_path("07").name == "chapter-07-topic-review-archive.md"
    assert s.create_path("07") == tmp_path / "chapters" / "chapter-07-topic-review.md"
    with pytest.raises(BadRequest, match="no source file"):
        s.create_path("09")


def test_live_glob_matching_two_files_is_a_config_error(tmp_path):
    make(tmp_path, ["r/a-1.md", "r/a-2.md"])
    s = ThreadStore.from_options(tmp_path, "m", {"live": "r/{item}-*.md",
                                                 "create": "r/{item}-new.md"}, "t")
    with pytest.raises(ConfigError, match="matches 2 files"):
        s.live_path("a")


def test_glob_live_without_create_cannot_create(tmp_path):
    s = ThreadStore.from_options(tmp_path, "m", {"live": "r/{item}-*.md"}, "t")
    with pytest.raises(BadRequest, match="create"):
        s.create_path("a")


@pytest.mark.parametrize("options, fragment", [
    ({"live": "r/{other}.md"}, "unknown placeholder"),
    ({"live": "r/fixed.md"}, "must contain {item} or {stem}"),
    ({"live": "../outside/{item}.md"}, "inside the project"),
    ({"live": "C:/abs/{item}.md"}, "inside the project"),
    ({"live": "r/{item}.md", "create": "r/{item}-*.md"}, "glob"),
    ({"colour": "red"}, "unknown key"),
    ({"live": "notes/{item:02d}-review.md"}, "format spec or conversion"),
    ({"live": "notes/{item!s}.md"}, "format spec or conversion"),
])
def test_invalid_store_options(tmp_path, options, fragment):
    with pytest.raises(ConfigError, match=fragment):
        ThreadStore.from_options(tmp_path, "m", options, "t")


def test_item_glob_characters_are_escaped(tmp_path):
    make(tmp_path, ["r/a.md"])
    s = ThreadStore.from_options(tmp_path, "m", {"live": "r/{item}.md"}, "t")
    assert s.live_path("a") is not None
    assert s.live_path("[a]") is None


def test_create_not_matching_live_glob_is_a_config_error_when_no_stem_is_involved(tmp_path):
    # The architecture spec's own §6.2 example, before it was fixed: "section-{item}-review.md"
    # has no wildcard segment, so a file lectern created there could never be found again by
    # "section-{item}-*-review.md". Detectable at load time -- no project data needed, since
    # both patterns use only {item}.
    with pytest.raises(ConfigError, match="could never find"):
        ThreadStore.from_options(
            tmp_path, "m", {"live": "drafts/section-{item}-*-review.md",
                           "create": "drafts/section-{item}-review.md"}, "t")


def test_create_in_a_subdirectory_that_fnmatch_would_wrongly_accept_is_a_config_error(tmp_path):
    # fnmatch.fnmatch treats the whole string as flat text, so a bare "*" in live can cross a
    # "/" -- it would wrongly accept a create path one directory deeper than a single "*"
    # segment can ever reach via Path.glob() (what live_path() actually uses to look the file
    # up again). "reviews/X*.md" must not be satisfied by "reviews/X/full-review.md".
    with pytest.raises(ConfigError, match="could never find"):
        ThreadStore.from_options(
            tmp_path, "m", {"live": "reviews/{item}*.md",
                           "create": "reviews/{item}/full-review.md"}, "t")


def test_create_matches_live_is_true_for_a_well_formed_glob(tmp_path):
    s = ThreadStore.from_options(
        tmp_path, "m", {"live": "drafts/section-{item}-*-review.md",
                       "create": "drafts/section-{item}-full-review.md"}, "t")
    assert s.create_matches_live("07") is True


def test_create_matches_live_per_item_when_stem_is_involved(tmp_path):
    # {stem} depends on project data (the source file's name), so this cannot be checked at
    # construction time -- only per item, once a real stem is known.
    sources = {"07": tmp_path / "chapters" / "chapter-07-topic.md", "09": None}
    s = ThreadStore.from_options(
        tmp_path, "reviewer",
        {"live": "chapters/chapter-{item}-*-review.md", "create": "chapters/{stem}.md"},
        "t", stem=lambda item: sources.get(item))
    assert s.create_matches_live("07") is False   # "chapter-07-topic.md" has no "-review.md"
    assert s.create_matches_live("09") is True     # no source file: create_path() 400s instead
