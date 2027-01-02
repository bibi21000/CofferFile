"""Tests of the last uncovered lines and branches of the library.

They need no crypto backend: the identity cipher (base ``Cryptor``) is enough
to exercise the framing, the append checks, the atomic writer and the error
helpers. Every test names the code path it pins.
"""
import errno
import io
import os
import stat

import pytest

import cofferfile
from cofferfile import (
    FORMAT_LEGACY,
    META_SIZE,
    META_STRUCT,
    Cryptor,
    EncryptFile,
    IntegrityError,
    LegacyFormatError,
    TruncatedError,
    errors,
    formats,
)


class IdentityCryptor(Cryptor):
    """The base (identity) cipher: framing without a backend."""


class IdentityFile(EncryptFile):

    @classmethod
    def cryptor_factory(cls, name=None):
        return IdentityCryptor


class KeepBytesIO(io.BytesIO):
    """BytesIO surviving the close() of the encrypted file."""

    def close(self):
        pass


def make_blob(data=b"0123456789abcdef", **kwargs):
    buf = KeepBytesIO()
    with IdentityFile(fileobj=buf, mode="wb", **kwargs) as f:
        f.write(data)
    return buf.getvalue()


# ------------------------------------------------------------ derive (salt)

@pytest.mark.parametrize("salt", [123, 1.5, [1, 2, 3], object()])
def test_derive_refuses_a_salt_which_is_not_bytes_like(salt):
    with pytest.raises(TypeError, match="salt must be bytes, not"):
        Cryptor.derive("pw", salt=salt, N=2 ** 10, allow_weak=True)


# --------------------------------------------------------------- verify_tail

def test_verify_tail_refuses_a_file_ending_inside_a_chunk_header():
    blob = make_blob()
    with pytest.raises(TruncatedError, match="chunk header"):
        IdentityCryptor().verify_tail(io.BytesIO(blob[:META_SIZE - 1]))


def test_verify_tail_refuses_a_chunk_bigger_than_max_chunk_size():
    blob = make_blob()
    with pytest.raises(ValueError, match="too large"):
        IdentityCryptor(max_chunk_size=2).verify_tail(io.BytesIO(blob))


def test_verify_tail_refuses_a_legacy_chunk_when_legacy_is_not_allowed():
    blob = make_blob(format_version=FORMAT_LEGACY)
    # allowed on demand...
    assert IdentityCryptor(allow_legacy=True, format_version=FORMAT_LEGACY).verify_tail(io.BytesIO(blob)) >= 1
    # ...refused by default
    with pytest.raises(LegacyFormatError):
        IdentityCryptor().verify_tail(io.BytesIO(blob))


def test_verify_tail_refuses_a_payload_shorter_than_announced():
    """The header walk trusts ``size``; the last payload read comes back short."""
    blob = make_blob()
    cut = blob[:-3]
    with pytest.raises(TruncatedError, match="inside a chunk"):
        IdentityCryptor().verify_tail(io.BytesIO(cut), size=len(blob))


def test_verify_tail_header_is_read_with_the_structure_of_the_format():
    """Sanity check of the helper used above: a hand-made header is parsed."""
    head = META_STRUCT.pack(4, FORMAT_LEGACY, 0, 0, 0, 0, 0, 0)
    assert len(head) == META_SIZE
    assert IdentityCryptor(allow_legacy=True, format_version=FORMAT_LEGACY).verify_tail(io.BytesIO(head + b"abcd")) == 1


# ------------------------------------------------------------------- modes

@pytest.mark.parametrize("mode", ["z", "", "?b", 3, b"wb", object()])
def test_invalid_mode_is_refused(mode):
    with pytest.raises(ValueError, match="Invalid mode"):
        IdentityFile(fileobj=io.BytesIO(), mode=mode)


@pytest.mark.parametrize("mode", [3, "zz", "", None.__class__])
def test_invalid_mode_inherited_from_the_file_object_is_refused(mode):
    """With ``mode=None`` the mode comes from ``fileobj.mode``, which is not
    validated by the checks made on an explicit mode (e.g. ``GzipFile.mode``
    is an int)."""
    sink = _Sink()
    sink.mode = mode
    with pytest.raises(ValueError, match="Invalid mode"):
        IdentityFile(fileobj=sink)


# ------------------------------------------------------------- append checks

def test_append_to_a_character_device_is_not_inspected():
    """Not a regular file: ``_prepare_append`` does not try to read it."""
    if not os.path.exists(os.devnull) or not stat.S_ISCHR(os.stat(os.devnull).st_mode):
        pytest.skip("no character device")
    with IdentityFile(os.devnull, "ab", format_version=1) as f:
        f.write(b"gone")


def test_append_to_a_file_which_cannot_be_read_is_not_inspected(tmp_path, monkeypatch):
    path = tmp_path / "wo.bin"
    path.write_bytes(make_blob(b"first", format_version=1))
    real = IdentityFile._open_file

    def fake(filename, mode, *args, **kwargs):
        if mode == "rb":
            raise PermissionError(errno.EACCES, "write-only", str(filename))
        return real(filename, mode, *args, **kwargs)

    monkeypatch.setattr(IdentityFile, "_open_file", staticmethod(fake))
    with IdentityFile(path, "ab", format_version=1) as f:
        f.write(b"second")
    monkeypatch.undo()
    with IdentityFile(path, "rb") as f:
        assert f.read() == b"firstsecond"


class _Sink:
    """A file object which can only be written to (no ``readable``)."""
    mode = "ab"

    def __init__(self):
        self.data = bytearray()

    def write(self, b):
        self.data += b
        return len(b)

    def flush(self):
        pass

    def close(self):
        pass


class _ClosedLikeSink(_Sink):
    def readable(self):
        raise ValueError("I/O operation on closed file")


@pytest.mark.parametrize("sink_cls", [_Sink, _ClosedLikeSink])
def test_append_to_an_object_whose_state_cannot_be_told(sink_cls):
    sink = sink_cls()
    with IdentityFile(fileobj=sink, mode="ab", format_version=1) as f:
        f.write(b"data")
    assert len(sink.data) > 0


# ------------------------------------------------------------- atomic writer

def test_atomic_gives_up_when_no_temporary_name_is_free(tmp_path, monkeypatch):
    real = os.open

    def fake(path, *args, **kwargs):
        if ".coffer-" in os.fsdecode(path):
            raise FileExistsError(errno.EEXIST, "exists", path)
        return real(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", fake)
    with pytest.raises(FileExistsError, match="No free temporary file name"):
        IdentityFile(tmp_path / "x.bin", "wb", atomic=True)
    monkeypatch.undo()
    assert list(tmp_path.iterdir()) == []


def test_atomic_removes_its_temporary_file_when_fdopen_fails(tmp_path, monkeypatch):
    def boom(*args, **kwargs):
        raise OSError(errno.EMFILE, "too many open files")

    monkeypatch.setattr(os, "fdopen", boom)
    with pytest.raises(OSError, match="too many open files"):
        IdentityFile(tmp_path / "x.bin", "wb", atomic=True)
    monkeypatch.undo()
    assert list(tmp_path.iterdir()) == []


def test_fsync_dir_is_best_effort(tmp_path, monkeypatch):
    # directory which can not be opened
    IdentityFile._fsync_dir(str(tmp_path / "missing"))

    # directory which can be opened but not synced: the descriptor is closed
    closed = []
    real_close = os.close
    monkeypatch.setattr(os, "fsync", lambda fd: (_ for _ in ()).throw(OSError(errno.EINVAL, "no")))
    monkeypatch.setattr(os, "close", lambda fd: (closed.append(fd), real_close(fd))[1])
    IdentityFile._fsync_dir(str(tmp_path))
    assert len(closed) == 1


def test_atomic_write_replaces_the_destination(tmp_path):
    path = tmp_path / "x.bin"
    with IdentityFile(path, "wb") as f:
        f.write(b"old")
    with IdentityFile(path, "wb", atomic=True) as f:
        f.write(b"new")
    with IdentityFile(path, "rb") as f:
        assert f.read() == b"new"
    assert [p.name for p in tmp_path.iterdir()] == ["x.bin"]


# -------------------------------------------------------------------- errors

def test_authentication_error_falls_back_when_the_class_cannot_be_built(monkeypatch):
    class Weird(Exception):
        pass

    real_type = type

    def fake_type(*args):
        if len(args) == 3:
            raise TypeError("multiple bases have instance lay-out conflict")
        return real_type(*args)

    monkeypatch.setattr(errors, "type", fake_type, raising=False)
    errors._AUTH_CLASSES.pop(Weird, None)
    err = errors.authentication_error(Weird("nope"))
    assert real_type(err) is errors.AuthenticationError
    assert isinstance(err, IntegrityError)


def test_authentication_error_falls_back_when_the_constructor_fails():
    class Picky(ValueError):
        def __init__(self, a, b):
            super().__init__(a, b)

    errors._AUTH_CLASSES.pop(Picky, None)
    exc = Picky(1, 2)
    exc.args = (1,)  # replayed on the derived class: one argument is missing
    err = errors.authentication_error(exc)
    assert type(err) is errors.AuthenticationError
    assert "Authentication failed" in str(err)


# ------------------------------------------------------------------- formats

def test_base_chunk_format_has_no_is_final():
    class Bare(formats.ChunkFormat):
        version = 99

    with pytest.raises(NotImplementedError):
        Bare().is_final(b"")


def test_v1_is_final_refuses_a_chunk_of_another_format_version():
    fmt = formats.get_chunk_format(1)
    state = formats.StreamState()
    plain = fmt.seal(state, b"data", final=True)
    assert fmt.is_final(plain) is True
    wrong = bytes([plain[0] ^ 0xFF]) + plain[1:]
    with pytest.raises(IntegrityError, match="does not match"):
        fmt.is_final(wrong)
    with pytest.raises(IntegrityError, match="too short"):
        fmt.is_final(plain[:3])


def test_module_exports_used_by_this_file():
    assert cofferfile.META_SIZE == META_SIZE


# ------------------------------------------------------------------- close()

class _FalsyBytesIO(io.BytesIO):
    """A valid file object which is false in a boolean context."""

    def __bool__(self):
        return False

    def close(self):
        self.was_closed = True      # keep the content readable for the test


def test_close_with_a_file_object_which_is_false_still_writes_everything():
    """A falsy file object is handled like any other (audit v8-C-10), and the data
    and the end-of-stream marker are written."""
    buf = _FalsyBytesIO()
    f = IdentityFile(fileobj=buf, mode="wb")
    f.write(b"payload")
    f.close()
    assert f.closed and not buf.closed
    buf.seek(0)
    with IdentityFile(fileobj=buf, mode="rb") as r:
        assert r.read() == b"payload"


def test_v2_chunk_parser_rejects_malformed_headers():
    fmt = formats.get_chunk_format(2)
    with pytest.raises(IntegrityError, match="too short"):
        fmt._parse(b"")

    wrong_version = fmt.HEADER.pack(1, bytes(16), 0, 0, 0)
    with pytest.raises(IntegrityError, match="does not match"):
        fmt._parse(wrong_version)

    unknown_flags = fmt.HEADER.pack(2, bytes(16), 0, 0x80, 0)
    with pytest.raises(errors.UnsupportedVersionError, match="Unknown chunk flags"):
        fmt._parse(unknown_flags)
