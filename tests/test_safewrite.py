import os
import threading
import time

import pytest

from lectern import safewrite
from lectern.errors import LecternError


def test_read_file_is_lossless_and_missing_reads_empty(tmp_path):
    p = tmp_path / "a.md"
    p.write_bytes(b"one\r\ntwo\n")
    text, sha = safewrite.read_file(p)
    assert text == "one\r\ntwo\n"
    assert sha == safewrite.sha256_bytes(b"one\r\ntwo\n")
    assert safewrite.read_file(tmp_path / "missing.md") == ("", "")


def test_read_file_names_the_file_on_bad_utf8_instead_of_a_bare_unicode_error(tmp_path):
    p = tmp_path / "broken.md"
    p.write_bytes(b"## t\n\n**AB:** bad byte \xff here\n")
    with pytest.raises(LecternError) as exc:
        safewrite.read_file(p)
    assert "broken.md" in str(exc.value)
    assert exc.value.status in (400, 404, 409, 422, 500)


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


def test_refused_write_creates_no_new_directory(tmp_path):
    """A refused write must leave no trace: the parent directory is created only after the sha
    check passes, and any of it that was made just to give the lock file somewhere to live is
    removed again on a StaleError."""
    p = tmp_path / "brand-new-subdir" / "a.md"
    with pytest.raises(safewrite.StaleError):
        safewrite.update(p, "deadbeef", lambda cur: "y\n")
    assert not p.parent.exists()
    assert os.listdir(tmp_path) == []
    # A successful write into the same never-existed directory still creates and keeps it.
    safewrite.update(p, "", lambda cur: "y\n")
    assert p.parent.is_dir()
    assert p.read_text(encoding="utf-8") == "y\n"


def test_refused_write_removes_multiple_newly_created_ancestors(tmp_path):
    p = tmp_path / "a" / "b" / "c" / "x.md"
    with pytest.raises(safewrite.StaleError):
        safewrite.update(p, "deadbeef", lambda cur: "y\n")
    assert not (tmp_path / "a").exists()


def test_refused_write_does_not_remove_a_directory_that_already_existed(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "sub" / "other.md").write_text("keep me\n", encoding="utf-8")
    p = tmp_path / "sub" / "a.md"
    with pytest.raises(safewrite.StaleError):
        safewrite.update(p, "deadbeef", lambda cur: "y\n")
    assert (tmp_path / "sub").is_dir()
    assert (tmp_path / "sub" / "other.md").read_text(encoding="utf-8") == "keep me\n"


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


def test_held_lock_makes_a_second_writer_wait_then_fail(tmp_path, monkeypatch):
    """A held `<name>.lock` file simulates a second OS process (a CLI write racing a running
    server, say) mid-write on the same file. The in-process threading.RLock cannot see that;
    only a filesystem-level advisory lock can.

    Uses the file's real, current sha (not a sha that would also fail the ordinary sha check on
    its own) -- otherwise "nothing written" would hold even if the lock were not enforced at
    all, and the test would not actually be exercising the lock."""
    p = tmp_path / "a.md"
    p.write_text("x\n", encoding="utf-8")
    _current, sha = safewrite.read_file(p)
    monkeypatch.setattr(safewrite, "LOCK_TIMEOUT_SECONDS", 0.2)
    monkeypatch.setattr(safewrite, "LOCK_RETRY_DELAY", 0.01)
    lock_path = tmp_path / "a.md.lock"
    fd = os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    try:
        start = time.monotonic()
        with pytest.raises(safewrite.LockTimeout) as exc:
            safewrite.update(p, sha, lambda cur: cur + "y\n")
        elapsed = time.monotonic() - start
        assert elapsed >= 0.15, "should have waited out the retry budget, not failed instantly"
        assert "a.md" in str(exc.value)
    finally:
        os.close(fd)
        os.unlink(lock_path)
    assert p.read_text(encoding="utf-8") == "x\n"   # refused: nothing written (a correct sha
                                                      # would otherwise have let the write through)


def test_lock_unlink_retries_transient_permission_errors(tmp_path, monkeypatch):
    p = tmp_path / "a.md"
    real_unlink = os.unlink
    calls = {"n": 0}

    def flaky(target):
        if str(target).endswith(".lock"):
            calls["n"] += 1
            if calls["n"] < 3:
                raise PermissionError("simulated transient lock on the lock file")
        return real_unlink(target)

    monkeypatch.setattr(safewrite.os, "unlink", flaky)
    monkeypatch.setattr(safewrite, "REPLACE_BASE_DELAY", 0.001)
    safewrite.update(p, "", lambda cur: "hello\n")
    assert calls["n"] == 3
    assert not (tmp_path / "a.md.lock").exists()
    assert p.read_bytes() == b"hello\n"


def test_lock_unlink_exhausted_warns_naming_the_file_but_does_not_raise(tmp_path, monkeypatch, capsys):
    p = tmp_path / "a.md"
    real_unlink = os.unlink

    def always_fails(target):
        if str(target).endswith(".lock"):
            raise PermissionError("simulated permanent lock on the lock file")
        return real_unlink(target)

    monkeypatch.setattr(safewrite.os, "unlink", always_fails)
    monkeypatch.setattr(safewrite, "REPLACE_BASE_DELAY", 0.001)
    # The write itself still succeeds -- an unremovable lock file degrades to "stale after
    # LOCK_STALE_SECONDS", it does not fail the write that just happened.
    safewrite.update(p, "", lambda cur: "hello\n")
    assert p.read_bytes() == b"hello\n"
    assert (tmp_path / "a.md.lock").exists()   # left behind, as warned
    err = capsys.readouterr().err
    assert "a.md.lock" in err


def test_stale_lock_is_broken_and_the_write_proceeds(tmp_path, monkeypatch):
    p = tmp_path / "a.md"
    p.write_text("x\n", encoding="utf-8")
    _current, sha = safewrite.read_file(p)
    monkeypatch.setattr(safewrite, "LOCK_STALE_SECONDS", 0.05)
    monkeypatch.setattr(safewrite, "LOCK_TIMEOUT_SECONDS", 1.0)
    monkeypatch.setattr(safewrite, "LOCK_RETRY_DELAY", 0.01)
    lock_path = tmp_path / "a.md.lock"
    os.close(os.open(str(lock_path), os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    old = time.time() - 10
    os.utime(lock_path, (old, old))   # a crashed writer's lock, long past the stale threshold
    safewrite.update(p, sha, lambda cur: cur + "y\n")
    assert p.read_text(encoding="utf-8") == "x\ny\n"
    assert not lock_path.exists()   # this writer's own lock was cleaned up afterward


def test_atomic_write_fsyncs_the_temp_file_before_replace(tmp_path, monkeypatch):
    p = tmp_path / "a.md"
    calls = []
    real_fsync = os.fsync

    def spy_fsync(fd):
        calls.append(fd)
        real_fsync(fd)

    monkeypatch.setattr(safewrite.os, "fsync", spy_fsync)
    safewrite.atomic_write_bytes(p, b"hello\n")
    assert calls, "fsync was never called"
    assert p.read_bytes() == b"hello\n"
