"""Boundary tests and open findings of the audit v6.0 (2026-12-19, see AUDITS.md).

Two kinds of tests:

* the tests which pass pin the behaviour **at the limits** (sizes of one more or one less than a
  chunk, of the write buffer, of the header, offsets of a truncation, seeks to the first and
  last byte...) which the earlier suites exercise only in the middle of the ranges;
* a test marked ``xfail(strict=True)`` is a finding of the report which is still open.
  It fails the day the defect is fixed (``strict``): remove the marker, and update AUDITS.md.
  There is none left: every finding with a code fix is covered by a normal test.

The identity cipher of the base :class:`Cryptor` is used: what is tested is the framing, the
reader and the writer, not a cipher.
"""
import io
import os
import stat
import struct

import pytest

from cofferfile import BUFFER_SIZE, META_SIZE, META_STRUCT, Cryptor, EncryptFile
from cofferfile.errors import (
    CofferError,
    IntegrityError,
    TruncatedError,
    UnsupportedVersionError,
)


@pytest.fixture(autouse=True)
def identity_cryptor(monkeypatch):
    monkeypatch.setattr(EncryptFile, "cryptor_factory",
        classmethod(lambda cls, name=None: Cryptor))


class Keep(io.BytesIO):
    """A BytesIO which survives close()."""

    def close(self):
        pass


def encrypt(data, chunk_size=7, **kwargs):
    out = Keep()
    with EncryptFile(fileobj=out, mode="wb", cryptor="plain", chunk_size=chunk_size, **kwargs) as f:
        f.write(data)
    return out.getvalue()


def open_read(blob, **kwargs):
    return EncryptFile(fileobj=io.BytesIO(blob), mode="rb", cryptor="plain", **kwargs)


def header(size, fmt=1, suite=0, *reserved):
    reserved = list(reserved) + [0] * (5 - len(reserved))
    return META_STRUCT.pack(size, fmt, suite, *reserved)


# --------------------------------------------------------------------------------------
# Limits which pass
# --------------------------------------------------------------------------------------

@pytest.mark.parametrize("chunk_size", [1, 2, 16])
def test_round_trip_one_byte_either_side_of_every_size_boundary(chunk_size):
    """0, 1, a chunk -1/0/+1, twice a chunk, and the write buffer -1/0/+1, with any read size."""
    buffer_size = 5 * (chunk_size + META_SIZE)
    sizes = {0, 1, chunk_size - 1, chunk_size, chunk_size + 1, 2 * chunk_size,
             buffer_size - 1, buffer_size, buffer_size + 1, 2 * buffer_size + 1}
    for size in sorted(s for s in sizes if s >= 0):
        data = bytes(i % 251 for i in range(size))
        blob = encrypt(data, chunk_size)
        for read_size in (1, chunk_size, chunk_size + 1, 4096, -1):
            with open_read(blob) as f:
                got = bytearray()
                while True:
                    part = f.read(read_size)
                    if not part:
                        break
                    got += part
                    if read_size < 0:
                        break
                assert bytes(got) == data, (chunk_size, size, read_size)


def test_one_write_of_exactly_the_buffer_size_does_not_leave_a_short_chunk_in_the_middle():
    """A flush on a boundary must not change what is read, nor create an extra final marker."""
    chunk_size = 8
    buffer_size = 5 * (chunk_size + META_SIZE)
    data = os.urandom(buffer_size)
    one = encrypt(data, chunk_size)
    out = Keep()
    with EncryptFile(fileobj=out, mode="wb", cryptor="plain", chunk_size=chunk_size) as f:
        for i in range(0, len(data), 7):
            f.write(data[i:i + 7])
    with open_read(out.getvalue()) as f:
        assert f.read() == data
    with open_read(one) as f:
        assert f.read() == data


def test_a_file_cut_at_any_offset_is_never_read_as_complete():
    """Every one of the offsets 0 ... len-1 of a small file raises: no prefix is valid."""
    blob = encrypt(os.urandom(40), chunk_size=7)
    for cut in range(len(blob)):
        with pytest.raises((IntegrityError, ValueError, EOFError)), \
                open_read(blob[:cut], allow_legacy=False) as f:
            f.read()


def test_trailing_bytes_of_any_length_are_never_ignored():
    """1 byte to two headers of garbage after a complete file: never accepted silently."""
    blob = encrypt(os.urandom(20), chunk_size=7)
    for extra in range(1, 2 * META_SIZE + 2):
        with pytest.raises((CofferError, ValueError, EOFError)), \
                open_read(blob + b"\x00" * extra, allow_legacy=False) as f:
            f.read()


def test_a_zero_length_file_is_an_error_not_an_empty_plaintext():
    """FORMAT.md: an empty file is always an error (writers never produce one)."""
    with pytest.raises(TruncatedError):
        open_read(b"").read()


def test_announced_size_exactly_at_the_limit_waits_and_one_more_is_refused():
    limit = 1000
    # exactly the limit: accepted as a size, the body is missing: truncated, nothing allocated blindly
    with pytest.raises(TruncatedError):
        open_read(header(limit) + b"x" * 10, max_chunk_size=limit).read()
    # one more byte: refused from the header alone
    with pytest.raises(ValueError):
        open_read(header(limit + 1) + b"x" * 10, max_chunk_size=limit).read()


def test_announced_size_of_the_maximum_32_bit_value_is_refused_without_reading_it():
    blob = header(2 ** 32 - 1) + b"x" * 64

    class Counting(io.BytesIO):
        consumed = 0

        def read(self, size=-1):
            data = super().read(size)
            Counting.consumed += len(data)
            return data

    with pytest.raises(ValueError):
        EncryptFile(fileobj=Counting(blob), mode="rb", cryptor="plain").read()
    assert Counting.consumed <= BUFFER_SIZE


def test_seek_to_the_first_and_to_the_last_byte_and_around_them():
    data = bytes(range(100))
    blob = encrypt(data, chunk_size=10)
    with open_read(blob) as f:
        assert f.seek(0, io.SEEK_END) == 100
        assert f.read() == b""
        assert f.seek(99) == 99 and f.read() == b"\x63"
        assert f.seek(100) == 100 and f.read(5) == b""
        assert f.seek(101) == 100                      # past the end stops at the end
        assert f.seek(-1, io.SEEK_CUR) == 99
        assert f.seek(-100, io.SEEK_END) == 0
        assert f.seek(-101, io.SEEK_END) == 0          # before the start stops at 0
        assert f.read(1) == b"\x00"
        assert f.tell() == 1


def test_seek_and_read_on_a_file_without_data():
    blob = encrypt(b"", chunk_size=10)
    with open_read(blob) as f:
        assert f.seek(0, io.SEEK_END) == 0
        assert f.seek(5) == 0
        assert f.read() == b""
        assert f.tell() == 0


def test_reads_of_zero_bytes_do_not_consume_anything():
    data = b"abcdef"
    blob = encrypt(data, chunk_size=2)
    with open_read(blob) as f:
        assert f.read(0) == b""
        assert f.readinto(bytearray(0)) == 0
        assert f.read1(0) == b""
        assert f.read(3) == b"abc"
        assert f.read(0) == b""
        assert f.read() == b"def"
        assert f.read(0) == b""


@pytest.mark.parametrize("permissions", [0, 0o1, 0o400, 0o777])
def test_permissions_at_both_ends_of_the_range_are_accepted(tmp_path, permissions):
    for atomic in (False, True):
        path = tmp_path / f"p-{permissions}-{atomic}.enc"
        with EncryptFile(str(path), "wb", cryptor="plain", permissions=permissions, atomic=atomic) as f:
            f.write(b"x")
        assert stat.S_IMODE(os.stat(path).st_mode) & ~0o777 == 0


@pytest.mark.parametrize("permissions", [-1, 0o1000, 0o4755, 0o7777, 2 ** 32, True, "0600", 384.0])
def test_permissions_just_outside_the_range_are_refused_before_anything_is_created(tmp_path, permissions):
    path = tmp_path / "never.enc"
    with pytest.raises(ValueError):
        EncryptFile(str(path), "wb", cryptor="plain", permissions=permissions)
    assert not path.exists()


def test_close_closes_the_file_object_given_by_the_caller():
    """Characterisation (v6-C-12): gzip does not close a ``fileobj``, EncryptFile does."""
    sink = io.BytesIO()
    EncryptFile(fileobj=sink, mode="wb", cryptor="plain").close()
    assert sink.closed


# --------------------------------------------------------------------------------------
# Findings of the report which were open when it was written and are fixed since
# --------------------------------------------------------------------------------------

def test_atomic_write_applies_the_umask_like_a_plain_write(tmp_path):
    old = os.umask(0o077)
    try:
        plain, atomic = tmp_path / "plain.enc", tmp_path / "atomic.enc"
        with EncryptFile(str(plain), "wb", cryptor="plain", permissions=0o666) as f:
            f.write(b"x")
        with EncryptFile(str(atomic), "wb", cryptor="plain", permissions=0o666, atomic=True) as f:
            f.write(b"x")
    finally:
        os.umask(old)
    assert stat.S_IMODE(os.stat(atomic).st_mode) == stat.S_IMODE(os.stat(plain).st_mode) == 0o600


def test_atomic_write_does_not_replace_a_special_file(tmp_path):
    if not hasattr(os, "mkfifo"):
        pytest.skip("no FIFO on this platform")
    fifo = tmp_path / "pipe"
    os.mkfifo(fifo)
    try:
        with EncryptFile(str(fifo), "wb", cryptor="plain", atomic=True) as f:
            f.write(b"x")
    except (OSError, ValueError):
        pass
    assert stat.S_ISFIFO(os.lstat(fifo).st_mode)


def test_tell_works_on_a_non_seekable_source():
    class Unseekable(io.RawIOBase):
        def __init__(self, data):
            self._b = io.BytesIO(data)

        def readable(self):
            return True

        def seekable(self):
            return False

        def readinto(self, buf):
            return self._b.readinto(buf)

    f = EncryptFile(fileobj=Unseekable(encrypt(b"hello world")), mode="rb", cryptor="plain")
    assert f.read(5) == b"hello"
    assert f.tell() == 5


def test_a_short_write_on_the_sink_is_not_silently_lost():
    class Trickle(io.RawIOBase):
        """A raw sink taking at most 7 bytes per call, as a pipe or a socket may."""

        def __init__(self):
            self.data = bytearray()

        def writable(self):
            return True

        def write(self, b):
            n = min(7, len(b))
            self.data += bytes(b[:n])
            return n

        def close(self):
            pass

    sink = Trickle()
    payload = b"A" * 100
    try:
        with EncryptFile(fileobj=sink, mode="wb", cryptor="plain") as f:
            f.write(payload)
    except OSError:
        return                                          # an error is an acceptable fix
    assert open_read(bytes(sink.data)).read() == payload   # so is writing everything


class _Sink(io.RawIOBase):
    """A raw sink taking at most ``step`` bytes per call; ``step=None`` returns None."""

    def __init__(self, step):
        self.step, self.data = step, bytearray()

    def writable(self):
        return True

    def write(self, b):
        if self.step is None:
            self.data += bytes(b)
            return None
        n = min(self.step, len(b))
        self.data += bytes(b[:n])
        return n

    def close(self):
        pass


@pytest.mark.parametrize("step", [1, 2, 7, 31, 32, 33, 10_000])
def test_v6_c_5_every_byte_reaches_a_sink_which_takes_a_few_at_a_time(step):
    """Data, flush() and the end-of-stream chunk: all of them go through short writes."""
    sink = _Sink(step)
    payload = bytes(range(256)) * 5
    f = EncryptFile(fileobj=sink, mode="wb", cryptor="plain", chunk_size=100)
    f.write(payload[:300])
    f.flush()
    f.write(payload[300:])
    f.close()
    assert open_read(bytes(sink.data)).read() == payload


def test_v6_c_5_a_write_returning_none_is_taken_as_complete():
    sink = _Sink(None)
    with EncryptFile(fileobj=sink, mode="wb", cryptor="plain") as f:
        f.write(b"hello")
    assert open_read(bytes(sink.data)).read() == b"hello"


@pytest.mark.parametrize("returned", [0, -1])
def test_v6_c_5_a_sink_which_takes_nothing_raises_instead_of_looping(returned):
    class Stuck(io.RawIOBase):
        def writable(self):
            return True

        def write(self, b):
            return returned

        def close(self):
            pass

    with pytest.raises(OSError, match="accepted no data"), \
            EncryptFile(fileobj=Stuck(), mode="wb", cryptor="plain") as f:
        f.write(b"data")                                 # buffered: the error comes with close()


def test_v6_c_5_an_empty_write_does_not_call_the_sink():
    from cofferfile import _write_all
    sink = _Sink(1)
    _write_all(sink, b"")
    assert sink.data == b""


def test_non_zero_reserved_header_words_are_refused():
    """v6-C-10 (fixed in 2.0.2): every one of the reserved words 3 to 7, in any chunk."""
    blob = bytearray(encrypt(b"hello", chunk_size=2))
    pos = 0
    out = bytearray()
    while pos < len(blob):
        size = struct.unpack("<I", blob[pos:pos + 4])[0]
        words = list(META_STRUCT.unpack(blob[pos:pos + META_SIZE]))
        words[3] = 0xDEAD
        out += META_STRUCT.pack(*words) + blob[pos + META_SIZE:pos + META_SIZE + size]
        pos += META_SIZE + size
    with pytest.raises(UnsupportedVersionError, match="reserved"):
        open_read(bytes(out), allow_legacy=False).read()
    # one word of one chunk is enough, for each of the five words
    for word in range(3, 8):
        one = bytearray(blob)
        one[4 * word] = 1
        with pytest.raises(UnsupportedVersionError):
            open_read(bytes(one)).read()


def test_append_refuses_a_file_whose_headers_have_reserved_words_set(tmp_path):
    path = tmp_path / "a.enc"
    with EncryptFile(str(path), "wb", cryptor="plain", chunk_size=4) as f:
        f.write(b"hello world")
    raw = bytearray(path.read_bytes())
    raw[4 * 5] = 1                                       # word 5 of the first chunk
    path.write_bytes(bytes(raw))
    with pytest.raises(UnsupportedVersionError):
        EncryptFile(str(path), "ab", cryptor="plain", chunk_size=4)


def test_a_boolean_is_not_a_kdf_profile():
    aesfile = pytest.importorskip("aesfile")
    with pytest.raises((TypeError, ValueError)):
        aesfile.AesCryptor.kdf_params(True)


def test_zstd_tar_file_accepts_an_integer_level(tmp_path):
    pytest.importorskip("pyzstd")
    from cofferfile.zstd import ZstdTarFile
    with ZstdTarFile(str(tmp_path / "a.tar.zst"), "w", level_or_option=3):
        pass


@pytest.mark.skipif(os.name != "posix", reason="POSIX permissions")
@pytest.mark.parametrize("umask", [0o000, 0o022, 0o077])
@pytest.mark.parametrize("permissions", [None, 0o644, 0o666, 0o600, 0o000])
def test_v6_c_6_atomic_and_plain_files_get_the_same_mode(tmp_path, umask, permissions):
    old = os.umask(umask)
    try:
        plain, atomic = tmp_path / "p.enc", tmp_path / "a.enc"
        for path, kw in ((plain, {}), (atomic, {"atomic": True})):
            with EncryptFile(str(path), "wb", cryptor="plain", permissions=permissions, **kw) as f:
                f.write(b"x")
    finally:
        os.umask(old)
    assert stat.S_IMODE(os.stat(atomic).st_mode) == stat.S_IMODE(os.stat(plain).st_mode)
    assert not [p for p in os.listdir(tmp_path) if p.startswith(".coffer-")]


@pytest.mark.skipif(os.name != "posix", reason="POSIX permissions")
def test_v6_c_6_atomic_keeps_the_mode_of_the_file_it_replaces(tmp_path):
    dest = tmp_path / "a.enc"
    dest.write_bytes(b"old")
    os.chmod(dest, 0o640)
    with EncryptFile(str(dest), "wb", cryptor="plain", atomic=True) as f:
        f.write(b"x")
    assert stat.S_IMODE(os.stat(dest).st_mode) == 0o640
    assert open_read(dest.read_bytes()).read() == b"x"


def test_v6_c_6_atomic_temporary_name_collisions_are_retried(tmp_path, monkeypatch):
    import cofferfile
    names = iter("a" * 8 + "b" * 8 + "c" * 8)            # 'aaaaaaaa' twice is impossible: collide on purpose
    (tmp_path / ".coffer-aaaaaaaa.tmp").write_bytes(b"squatter")
    monkeypatch.setattr(cofferfile.secrets, "choice", lambda _alphabet: next(names))
    dest = tmp_path / "a.enc"
    with EncryptFile(str(dest), "wb", cryptor="plain", atomic=True) as f:
        f.write(b"x")
    assert open_read(dest.read_bytes()).read() == b"x"
    assert (tmp_path / ".coffer-aaaaaaaa.tmp").read_bytes() == b"squatter"


# --- v6-C-7: atomic=True on something which is not a regular file ---------------------

@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no FIFO on this platform")
def test_v6_c_7_the_refusal_is_raised_before_anything_is_created(tmp_path):
    fifo = tmp_path / "pipe"
    os.mkfifo(fifo)
    with pytest.raises(OSError, match="regular file"):
        EncryptFile(str(fifo), "wb", cryptor="plain", atomic=True)
    assert sorted(os.listdir(tmp_path)) == ["pipe"]          # no temporary file left


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no FIFO on this platform")
def test_v6_c_7_a_link_to_a_fifo_is_refused_too(tmp_path):
    os.mkfifo(tmp_path / "pipe")
    os.symlink("pipe", tmp_path / "link")
    with pytest.raises(OSError):
        EncryptFile(str(tmp_path / "link"), "wb", cryptor="plain", atomic=True)
    assert (tmp_path / "link").is_symlink()


def test_v6_c_7_a_regular_file_a_new_file_and_a_link_to_a_file_still_work(tmp_path):
    (tmp_path / "old").write_bytes(b"old")
    os.symlink(tmp_path / "missing", tmp_path / "dangling")
    for name in ("old", "new", "dangling"):
        with EncryptFile(str(tmp_path / name), "wb", cryptor="plain", atomic=True) as f:
            f.write(b"x")
        assert open_read((tmp_path / name).read_bytes()).read() == b"x"


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="no FIFO on this platform")
def test_v6_c_7_without_atomic_a_fifo_is_still_written(tmp_path):
    """The check belongs to atomic mode only: a plain write to a FIFO is a legitimate use."""
    import threading
    fifo = tmp_path / "pipe"
    os.mkfifo(fifo)
    got = []
    reader = threading.Thread(target=lambda: got.append((fifo).read_bytes()))
    reader.start()
    with EncryptFile(str(fifo), "wb", cryptor="plain") as f:
        f.write(b"x")
    reader.join(10)
    assert open_read(got[0]).read() == b"x"


# --- v6-C-8: tell() on a non-seekable source ------------------------------------------

def test_v6_c_8_tell_follows_every_read_on_a_non_seekable_source():
    class Unseekable(io.RawIOBase):
        def __init__(self, data):
            self._b = io.BytesIO(data)

        def readable(self):
            return True

        def seekable(self):
            return False

        def readinto(self, buf):
            return self._b.readinto(buf)

    payload = bytes(range(256)) * 20
    f = EncryptFile(fileobj=Unseekable(encrypt(payload, chunk_size=300)), mode="rb", cryptor="plain")
    assert f.tell() == 0
    pos = 0
    for size in (1, 299, 300, 301, 0, 1000, 5000):
        pos += len(f.read(size))
        assert f.tell() == pos
    assert f.read() == payload[pos:]
    assert f.tell() == len(payload)
    assert f.read() == b"" and f.tell() == len(payload)
    assert not f.seekable()


def test_v6_c_8_tell_is_unchanged_on_a_seekable_source():
    f = open_read(encrypt(b"0123456789", chunk_size=3))
    assert f.read(4) == b"0123" and f.tell() == 4
    f.seek(2)
    assert f.tell() == 2 and f.read(2) == b"23" and f.tell() == 4


# --- v6-C-13: a boolean is not a KDF profile ------------------------------------------

@pytest.mark.parametrize("value", [True, False])
def test_v6_c_13_a_boolean_profile_is_refused_by_the_profiles(value):
    from cofferfile.kdf import KdfProfiles
    profiles = KdfProfiles({0: {"N": 1}, 1: {"N": 2}}, default=1)
    with pytest.raises(TypeError, match="boolean"):
        profiles.params(value)
    assert profiles.params(1) == {"N": 2} and profiles.params(0) == {"N": 1} and profiles.params() == {"N": 2}


# --- v6-C-9: integer zstd level --------------------------------------------------------

def test_v6_c_9_clean_level_or_option():
    pytest.importorskip("pyzstd")
    from pyzstd import CParameter, DParameter

    from cofferfile.zstd import clean_level_or_option as clean
    assert clean(3, "w") == 3 and clean(-5, "wb") == -5 and clean(0, "w") == 0
    assert clean(3, "r") is None                              # meaningless when reading
    assert clean(None, "w") is None
    assert clean({CParameter.compressionLevel: 3}, "w") == {CParameter.compressionLevel: 3}
    assert clean({CParameter.compressionLevel: 3}, "r") is None
    assert clean({DParameter.windowLogMax: 20}, "r") == {DParameter.windowLogMax: 20}
    for bad in (True, False, "3", 3.0, [1], (CParameter.compressionLevel, 3)):
        with pytest.raises(TypeError):
            clean(bad, "w")
    with pytest.raises(TypeError):
        clean({"compressionLevel": 3}, "w")                   # a typo in a key is still refused


@pytest.mark.parametrize("level", [1, 3, 19])
def test_v6_c_9_a_tar_written_with_an_integer_level_is_read_back(tmp_path, level):
    pytest.importorskip("pyzstd")
    from cofferfile.zstd import ZstdTarFile
    src = tmp_path / "hello.txt"
    src.write_bytes(b"hello" * 100)
    out = tmp_path / "a.tar.zst"
    with ZstdTarFile(str(out), "w", level_or_option=level) as tar:
        tar.add(src, arcname="hello.txt")
    with ZstdTarFile(str(out), "r", level_or_option=level) as tar:   # same argument for both ways
        assert tar.getnames() == ["hello.txt"]
        assert tar.extractfile("hello.txt").read() == b"hello" * 100
