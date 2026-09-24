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
