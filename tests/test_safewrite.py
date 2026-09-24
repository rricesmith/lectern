import os
import threading

import pytest

from lectern import safewrite


def test_read_file_is_lossless_and_missing_reads_empty(tmp_path):
    p = tmp_path / "a.md"
    p.write_bytes(b"one\r\ntwo\n")
    text, sha = safewrite.read_file(p)
    assert text == "one\r\ntwo\n"
    assert sha == safewrite.sha256_bytes(b"one\r\ntwo\n")
    assert safewrite.read_file(tmp_path / "missing.md") == ("", "")


def test_update_writes_and_returns_new_sha(tmp_path):
    p = tmp_path / "sub" / "a.md"
    new_sha = safewrite.update(p, "", lambda cur: cur + "hello\n")
    assert p.read_bytes() == b"hello\n"
    assert new_sha == safewrite.sha256_bytes(b"hello\n")
    again = safewrite.update(p, new_sha, lambda cur: cur + "more\n")
    assert p.read_bytes() == b"hello\nmore\n"
    assert again == safewrite.sha256_bytes(b"hello\nmore\n")


def test_stale_sha_is_refused_and_nothing_written(tmp_path):
    p = tmp_path / "a.md"
    p.write_text("x\n", encoding="utf-8")
    with pytest.raises(safewrite.StaleError):
        safewrite.update(p, "deadbeef", lambda cur: "y\n")
    assert p.read_text(encoding="utf-8") == "x\n"
    with pytest.raises(safewrite.StaleError):
        safewrite.update(p, "", lambda cur: "y\n")


def test_transform_error_writes_nothing(tmp_path):
    p = tmp_path / "a.md"
    p.write_text("x\n", encoding="utf-8")
    _, sha = safewrite.read_file(p)

    def boom(cur):
        raise ValueError("refused")

    with pytest.raises(ValueError):
        safewrite.update(p, sha, boom)
    assert p.read_text(encoding="utf-8") == "x\n"
    assert os.listdir(tmp_path) == ["a.md"]


def test_no_temp_file_left_behind(tmp_path):
    p = tmp_path / "a.md"
    safewrite.update(p, "", lambda cur: "content\n")
    assert os.listdir(tmp_path) == ["a.md"]


def test_replace_retries_transient_permission_errors(tmp_path, monkeypatch):
    p = tmp_path / "a.md"
    p.write_text("old\n", encoding="utf-8")
    real = os.replace
    calls = {"n": 0}

    def flaky(src, dst):
        calls["n"] += 1
        if calls["n"] < 3:
            raise PermissionError("simulated transient lock")
        return real(src, dst)

    monkeypatch.setattr(safewrite.os, "replace", flaky)
    monkeypatch.setattr(safewrite, "REPLACE_BASE_DELAY", 0.001)
    safewrite.atomic_write_bytes(p, b"new\n")
    assert calls["n"] == 3
    assert p.read_bytes() == b"new\n"


def test_replace_exhausted_raises_and_cleans_up(tmp_path, monkeypatch):
    p = tmp_path / "a.md"
    p.write_bytes(b"old\n")

    def always(src, dst):
        raise PermissionError("simulated permanent lock")

    monkeypatch.setattr(safewrite.os, "replace", always)
    monkeypatch.setattr(safewrite, "REPLACE_BASE_DELAY", 0.001)
    with pytest.raises(PermissionError):
        safewrite.atomic_write_bytes(p, b"new\n")
    assert p.read_bytes() == b"old\n"
    assert os.listdir(tmp_path) == ["a.md"]


def test_cleanup_failure_does_not_shadow_original_error(tmp_path, monkeypatch):
    p = tmp_path / "a.md"
    p.write_text("old\n", encoding="utf-8")

    def fail_replace(src, dst):
        raise PermissionError("simulated permanent lock on replace")

    def fail_unlink(path):
        raise OSError("simulated lock on cleanup unlink")

    monkeypatch.setattr(safewrite.os, "replace", fail_replace)
    monkeypatch.setattr(safewrite.os, "unlink", fail_unlink)
    monkeypatch.setattr(safewrite, "REPLACE_BASE_DELAY", 0.001)
    with pytest.raises(PermissionError) as exc:
        safewrite.atomic_write_bytes(p, b"new\n")
    assert "replace" in str(exc.value)


def test_concurrent_updates_with_the_same_sha_cannot_both_win(tmp_path):
    p = tmp_path / "a.md"
    p.write_text("base\n", encoding="utf-8")
    _, sha = safewrite.read_file(p)
    results = []
    barrier = threading.Barrier(2)

    def worker(tag):
        barrier.wait()
        try:
            safewrite.update(p, sha, lambda cur: cur + tag + "\n")
            results.append("ok")
        except safewrite.StaleError:
            results.append("stale")

    ts = [threading.Thread(target=worker, args=(t,)) for t in ("a", "b")]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert sorted(results) == ["ok", "stale"]
