"""CofferFile 3.0: chain of the appended streams, lock, and the new defaults."""
import io
import os
import subprocess
import sys

import pytest

from cofferfile import (
    META_SIZE,
    Cryptor,
    EncryptFile,
    IntegrityError,
    LegacyFormatError,
    TruncatedError,
    UnsupportedVersionError,
)


class Keep(io.BytesIO):
    def close(self):
        pass


class Plain(EncryptFile):
    """The identity cipher."""

    @classmethod
    def cryptor_factory(cls, name=None):
        return Cryptor


def writer(path, mode="ab", **kwargs):
    return Plain(path, mode, **kwargs)


def read(source, **kwargs):
    where = {"filename": source} if not isinstance(source, bytes) else {"fileobj": io.BytesIO(source)}
    with Plain(mode="rb", **where, **kwargs) as f:
        return f.read()


def sessions(path, *data, **kwargs):
    """The bytes of each write session of a file."""
    parts, size = [], 0
    for number, item in enumerate(data):
        with writer(path, "wb" if number == 0 else "ab", **kwargs) as f:
            f.write(item)
        blob = path.read_bytes()
        parts.append(blob[size:])
        size = len(blob)
    return parts


@pytest.fixture
def three(tmp_path):
    return sessions(tmp_path / "log", b"one;", b"two;", b"three;")


@pytest.mark.parametrize("order", [(1, 2), (0, 2), (1, 0, 2), (0, 2, 1), (0, 1, 1, 2), (0, 1, 2, 0),
    (2,), (0, 0)])
def test_removed_reordered_or_replayed_sessions_are_refused(three, order):
    with pytest.raises(IntegrityError):
        read(b"".join(three[i] for i in order))


def test_every_session_in_order_reads(three):
    assert read(b"".join(three)) == b"one;two;three;"


def test_a_session_of_another_file_is_refused(tmp_path, three):
    other = sessions(tmp_path / "other", b"ONE;", b"TWO;")
    with pytest.raises(IntegrityError):
        read(three[0] + other[1])


def anchor_of(path, **kwargs):
    with Plain(path, "rb", **kwargs) as f:
        f.verify()
        return f.anchor


def test_the_anchor_detects_removed_sessions(tmp_path, three):
    path = tmp_path / "log"
    anchor = anchor_of(path)
    assert anchor.startswith("3:")
    assert read(path, anchor=anchor) == b"one;two;three;"
    with pytest.raises(TruncatedError, match="anchor"):
        read(three[0] + three[1], anchor=anchor)


def test_the_anchor_detects_removal_followed_by_appends(tmp_path, three):
    """What a count of sessions (the former min_streams) could not see."""
    path = tmp_path / "log"
    anchor = anchor_of(path)
    path.write_bytes(three[0] + three[1])
    with pytest.raises(IntegrityError, match="anchor"):
        writer(path, anchor=anchor)
    with writer(path) as f:
        f.write(b"forged history")
    with pytest.raises(IntegrityError, match="anchor"):
        read(path, anchor=anchor)


def test_appends_after_the_anchor_are_accepted(tmp_path, three):
    path = tmp_path / "log"
    anchor = anchor_of(path)
    with writer(path, anchor=anchor) as f:
        f.write(b"four;")
    assert f.anchor.startswith("4:") and f.anchor == anchor_of(path)
    assert read(path, anchor=anchor) == b"one;two;three;four;"


def test_the_writer_and_the_reader_give_the_same_anchor(tmp_path):
    path = tmp_path / "f"
    with writer(path, "wb") as f:
        f.write(b"x")
        assert f.anchor is None  # not sealed yet
    assert f.anchor == anchor_of(path)
    with pytest.raises(RuntimeError), writer(path) as f:
        raise RuntimeError
    assert f.anchor is None


@pytest.mark.parametrize("value", ["", "0:" + "a" * 32, "1:zz", 3, "1:" + "a" * 31])
def test_a_bad_anchor_is_refused(value):
    with pytest.raises(ValueError, match="anchor"):
        Cryptor(anchor=value)


def test_an_anchor_refuses_an_older_format(tmp_path):
    new, old = tmp_path / "new", tmp_path / "old"
    sessions(new, b"a")
    sessions(old, b"a", format_version=1)
    with pytest.raises((TruncatedError, IntegrityError)):
        read(old, anchor=anchor_of(new))


@pytest.mark.parametrize("context", ["user:42", b"\x00\xff", "é"])
def test_a_context_binds_the_file(tmp_path, context):
    path = tmp_path / "f"
    sessions(path, b"a", b"b", context=context)
    assert read(path, context=context) == b"ab"
    for wrong in (None, "user:43"):
        with pytest.raises(IntegrityError, match="context"):
            read(path, context=wrong)


def test_two_files_can_not_be_swapped(tmp_path):
    sessions(tmp_path / "alice", b"100", context="alice")
    sessions(tmp_path / "bob", b"999", context="bob")
    os.replace(tmp_path / "bob", tmp_path / "alice")
    with pytest.raises(IntegrityError, match="context"):
        read(tmp_path / "alice", context="alice")


@pytest.mark.parametrize("own, asked", [(None, "c"), ("c", None), ("c", "d")])
def test_appending_needs_the_context_of_the_file(tmp_path, own, asked):
    path = tmp_path / "f"
    sessions(path, b"a", context=own)
    before = path.read_bytes()
    with pytest.raises(IntegrityError, match="context"):
        writer(path, context=asked)
    assert path.read_bytes() == before


@pytest.mark.parametrize("value", ["", b"", 4])
def test_a_bad_context_is_refused(value):
    with pytest.raises(ValueError, match="context"):
        Cryptor(context=value)


@pytest.mark.parametrize("version", [0, 1])
def test_old_formats_have_no_context(tmp_path, version):
    with pytest.raises(ValueError, match="context"):
        writer(tmp_path / "f", "wb", format_version=version, context="c")
    sessions(tmp_path / "old", b"a", format_version=version)
    with pytest.raises(IntegrityError, match="context"):
        read(tmp_path / "old", context="c", allow_legacy=True)


def test_an_empty_session_adds_no_stream(tmp_path):
    path = tmp_path / "f"
    sessions(path, b"a", b"", b"b")
    with Plain(path, "rb") as f:
        assert f.read() == b"ab" and f.streams == 2


def test_format_1_stays_readable_and_is_not_mixed(tmp_path):
    path = tmp_path / "old"
    sessions(path, b"a", b"b", format_version=1)
    assert read(path) == b"ab"
    before = path.read_bytes()
    with pytest.raises(UnsupportedVersionError, match="format"):
        writer(path)
    assert path.read_bytes() == before
    new = sessions(tmp_path / "new", b"c")[0]
    for mixed in (before + new, new + before):
        with pytest.raises(IntegrityError):
            read(mixed)


def test_legacy_is_refused_unless_asked_for(tmp_path):
    path = tmp_path / "legacy"
    sessions(path, b"abc", format_version=0)
    with pytest.raises(LegacyFormatError):
        read(path)
    assert read(path, allow_legacy=True) == b"abc"


# ------------------------------------------------------------------------ lock

posix = pytest.mark.skipif(os.name != "posix", reason="flock")


@posix
def test_a_second_appender_is_refused_in_another_process(tmp_path):
    path = tmp_path / "f"
    sessions(path, b"a")
    code = ("import sys\nfrom cofferfile import Cryptor, EncryptFile\n"
        "class P(EncryptFile):\n    cryptor_factory = classmethod(lambda c, n=None: Cryptor)\n"
        "try: P(sys.argv[1], 'ab')\n"
        "except BlockingIOError: sys.exit(3)\n")
    with writer(path) as f:
        f.write(b"b")
        assert subprocess.run([sys.executable, "-c", code, str(path)], check=False).returncode == 3
    with writer(path) as f:  # released
        f.write(b"c")
    assert read(path) == b"abc"


@posix
@pytest.mark.parametrize("end", ["close", "abort", "with-error", "caller-closes-first"])
def test_the_lock_is_released(tmp_path, end):
    path = tmp_path / "f"
    sessions(path, b"a")
    if end == "caller-closes-first":
        raw = open(path, "a+b")  # noqa: SIM115
        f = Plain(fileobj=raw, mode="ab")
        raw.close()
        f.close()
    else:
        f = writer(path)
        if end == "abort":
            f.abort()
        if end == "with-error":
            with pytest.raises(KeyError), f:
                raise KeyError
        f.close()
    writer(path).close()


@posix
def test_a_failed_open_releases_the_lock(tmp_path):
    path = tmp_path / "f"
    sessions(path, b"a", format_version=1)
    with pytest.raises(UnsupportedVersionError):
        writer(path)
    writer(path, format_version=1).close()


# ------------------------------------------------- the caller's file object

@pytest.mark.parametrize("mode", ["wb", "ab"])
def test_the_caller_s_file_object_stays_open_and_flushed(tmp_path, mode):
    path = tmp_path / "f"
    with open(path, "w+b", buffering=1 << 20) as raw:
        with Plain(fileobj=raw, mode=mode) as f:
            f.write(b"data")
        assert not raw.closed
        assert read(path) == b"data"  # flushed although raw is still open


def test_a_reader_does_not_close_the_caller_s_file_object(tmp_path):
    source = io.BytesIO(sessions(tmp_path / "f", b"data")[0])
    with Plain(fileobj=source, mode="rb") as f:
        f.read()
    assert not source.closed


# -------------------------------------------------------------------- nofollow

@posix
@pytest.mark.parametrize("mode", ["wb", "ab"])
def test_writing_through_a_link_is_refused_by_default(tmp_path, mode):
    sessions(tmp_path / "target", b"keep")
    before = (tmp_path / "target").read_bytes()
    os.symlink(tmp_path / "target", tmp_path / "link")
    with pytest.raises(OSError):
        writer(tmp_path / "link", mode)
    assert (tmp_path / "target").read_bytes() == before
    assert read(tmp_path / "link") == b"keep"  # reading follows it
    writer(tmp_path / "link", mode, nofollow=False).close()


# -------------------------------------------------------------------- KDF cost

@pytest.mark.parametrize("kwargs", [{"N": 2 ** 22}, {"p": 10 ** 6}, {"r": 2 ** 20}])
def test_an_excessive_kdf_cost_is_refused_even_with_allow_weak(kwargs):
    for allow_weak in (False, True):
        with pytest.raises(ValueError, match="too high"):
            Cryptor.derive("password", allow_weak=allow_weak, **kwargs)


def test_the_header_of_format_2_is_as_documented(tmp_path):
    blob = sessions(tmp_path / "f", b"x")[0]
    assert blob[4] == 2 and len(blob) > 2 * META_SIZE


@pytest.mark.parametrize("old_version", [0, 1])
def test_old_chunks_can_not_be_glued_to_a_format_2_file(tmp_path, old_version):
    """Even with allow_legacy=True: after or before the chained streams."""
    old = sessions(tmp_path / "old", b"OLD", format_version=old_version)[0]
    new = sessions(tmp_path / "new", b"new")[0]
    for mixed in (new + old, old + new):
        with pytest.raises(IntegrityError):
            read(mixed, allow_legacy=True)
