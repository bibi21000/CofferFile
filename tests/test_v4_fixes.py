"""Regression tests for the findings of the audit v4.0 which were real bugs.

* ``EncryptFile.tell()`` (v4-C-6) flushed the write buffer, so a caller asking for the
  position after every small write got one chunk (header + tag) per write.
* ``read_format_info()`` (v4-C-5) allocated a whole chunk (up to 64 MiB) to skip it on a
  stream which can not seek, had no ``max_chunk_size``, and took a short read of a raw
  stream (socket, pipe) for the end of the file: a valid file raised ``TruncatedError``.
* ``ZstdTarFile`` (v4-C-3) ignored ``fileobj``.
"""
import array
import importlib.util
import io
import os
import tarfile

import pytest

from cofferfile import META_SIZE, META_STRUCT, WRITE_BUFFER_SIZE, TruncatedError, read_format_info

from .conftest import KeepBytesIO, split_chunks


# --------------------------------------------------------------------------- tell()

def _write_with(cipher, pieces, tell):
    """Write ``pieces`` one by one; call ``tell()`` after each one if ``tell``."""
    buf = KeepBytesIO()
    positions = []
    with cipher.mod.open(buf, "wb", **cipher.key_kw) as f:
        for piece in pieces:
            f.write(piece)
            if tell:
                positions.append(f.tell())
    return buf, positions


def test_tell_does_not_fragment_the_chunks(cipher):
    pieces = [b"x"] * 200
    with_tell, positions = _write_with(cipher, pieces, tell=True)
    without_tell, _ = _write_with(cipher, pieces, tell=False)

    # One byte per write used to give one chunk per write
    assert len(split_chunks(with_tell.getvalue())) == len(split_chunks(without_tell.getvalue()))
    assert len(split_chunks(with_tell.getvalue())) <= 3
    assert len(with_tell.getvalue()) == len(without_tell.getvalue())
    assert positions == list(range(1, 201))


def test_tell_does_not_write_anything(cipher):
    buf = KeepBytesIO()
    with cipher.mod.open(buf, "wb", **cipher.key_kw) as f:
        f.write(b"hello")
        before = len(buf.getvalue())
        assert f.tell() == 5
        assert f.tell() == 5
        assert len(buf.getvalue()) == before


def test_data_is_unchanged_by_tell(cipher):
    data = os.urandom(3 * WRITE_BUFFER_SIZE + 123)
    buf = KeepBytesIO()
    with cipher.mod.open(buf, "wb", **cipher.key_kw) as f:
        pos = 0
        for i in range(0, len(data), 1000):
            f.write(data[i:i + 1000])
            pos += len(data[i:i + 1000])
            assert f.tell() == pos
    assert cipher.decrypt(buf.getvalue()) == data


def test_tell_counts_bytes_of_any_buffer(cipher):
    buf = KeepBytesIO()
    with cipher.mod.open(buf, "wb", **cipher.key_kw) as f:
        f.write(array.array("I", [1, 2, 3]))        # 3 items, 12 bytes
        assert f.tell() == 12
        f.write(memoryview(b"abcd"))
        f.write(bytearray(b"ef"))
        assert f.tell() == 18


def test_tell_follows_forward_seek_and_flush(cipher):
    buf = KeepBytesIO()
    with cipher.mod.open(buf, "wb", **cipher.key_kw) as f:
        f.write(b"abc")
        assert f.seek(10) == 10
        assert f.tell() == 10
        f.write(b"d")
        assert f.tell() == 11
        f.flush()
        assert f.tell() == 11
        f.write(b"e")
        assert f.tell() == 12
    assert cipher.decrypt(buf.getvalue()) == b"abc" + b"\0" * 7 + b"de"


def test_tell_in_read_mode_is_unchanged(cipher):
    blob = cipher.encrypt(b"0123456789" * 300)
    with cipher.mod.open(KeepBytesIO(blob), "rb", **cipher.key_kw) as f:
        assert f.tell() == 0
        f.read(7)
        assert f.tell() == 7
        f.seek(2500)
        assert f.tell() == 2500


def test_tell_on_a_closed_file_raises(cipher):
    f = cipher.mod.open(KeepBytesIO(), "wb", **cipher.key_kw)
    f.close()
    with pytest.raises(ValueError):
        f.tell()


def test_unused_write_state_is_gone(cipher):
    with cipher.mod.open(KeepBytesIO(), "wb", **cipher.key_kw) as f:
        assert not hasattr(f, "writebuf")
        assert not hasattr(f, "bufsize")


# ------------------------------------------------------------- read_format_info()

class ShortReads(io.RawIOBase):
    """A raw stream which can not seek and returns at most ``step`` bytes per read(),
    like a socket or a pipe: a short read is not the end of the stream."""

    def __init__(self, data, step):
        self._buf = io.BytesIO(data)
        self.step = step
        self.requested = []

    def readable(self):
        return True

    def seekable(self):
        return False

    def read(self, n=-1):
        self.requested.append(n)
        return self._buf.read(n if n < 0 else min(n, self.step))


@pytest.mark.parametrize("step", [1, 7, 31, 32, 33, 100, 4096])
def test_read_format_info_accepts_short_reads(cipher, step):
    blob = cipher.encrypt(os.urandom(5000), chunk_size=700)
    expected = read_format_info(io.BytesIO(blob))
    assert expected.chunks > 3
    assert read_format_info(ShortReads(blob, step)) == expected


@pytest.mark.parametrize("step", [1, 5, 1000])
def test_read_format_info_short_reads_do_not_hide_a_truncation(cipher, step):
    blob = cipher.encrypt(os.urandom(2000), chunk_size=500)
    first = split_chunks(blob)[0]
    with pytest.raises(TruncatedError, match="header"):
        read_format_info(ShortReads(blob[:len(first) + 10], step))
    with pytest.raises(TruncatedError, match="inside a chunk"):
        read_format_info(ShortReads(blob[:len(first) - 5], step))
    with pytest.raises(TruncatedError, match="inside a chunk"):
        read_format_info(ShortReads(blob[:-1], step))


def test_read_format_info_does_not_allocate_a_whole_chunk_to_skip_it():
    size = 300_000
    blob = META_STRUCT.pack(size, 1, 1, 0, 0, 0, 0, 0) + bytes(size)
    stream = ShortReads(blob, step=10 ** 9)
    info = read_format_info(stream)
    assert info.chunks == 1
    assert max(stream.requested) <= 65536       # it used to ask for 300000 at once

    cut = ShortReads(blob[:-1], step=10 ** 9)
    with pytest.raises(TruncatedError):
        read_format_info(cut)
    assert max(cut.requested) <= 65536


def test_read_format_info_max_chunk_size(cipher, tmp_path):
    blob = cipher.encrypt(os.urandom(4000), chunk_size=1000)
    biggest = max(len(c) - META_SIZE for c in split_chunks(blob))

    # Enough: same result as the default
    assert read_format_info(io.BytesIO(blob), max_chunk_size=biggest) == read_format_info(io.BytesIO(blob))
    assert read_format_info(ShortReads(blob, 50), max_chunk_size=biggest).chunks > 1

    # Too small: refused whatever the kind of stream
    with pytest.raises(ValueError, match="too large"):
        read_format_info(io.BytesIO(blob), max_chunk_size=biggest - 1)
    with pytest.raises(ValueError, match="too large"):
        read_format_info(ShortReads(blob, 50), max_chunk_size=biggest - 1)

    path = tmp_path / "f.coffer"
    path.write_bytes(blob)
    assert read_format_info(path, max_chunk_size=biggest).chunks > 1
    with pytest.raises(ValueError, match="too large"):
        read_format_info(str(path), max_chunk_size=biggest - 1)


@pytest.mark.parametrize("bad", [0, -1, True, 1.5, "10", None])
def test_read_format_info_refuses_an_invalid_max_chunk_size(bad):
    with pytest.raises(ValueError, match="max_chunk_size"):
        read_format_info(io.BytesIO(b""), max_chunk_size=bad)


def test_read_format_info_default_limit_is_unchanged():
    from cofferfile import MAX_CHUNK_SIZE
    bad = META_STRUCT.pack(MAX_CHUNK_SIZE + 1, 1, 1, 0, 0, 0, 0, 0)
    with pytest.raises(ValueError, match="too large"):
        read_format_info(io.BytesIO(bad))
    with pytest.raises(ValueError, match="too large"):
        read_format_info(ShortReads(bad, 4))


def test_read_format_info_non_blocking_stream_without_data():
    class NoData(ShortReads):
        def read(self, n=-1):
            return None                     # what a non-blocking raw stream returns

    with pytest.raises(BlockingIOError):
        read_format_info(NoData(b"", 1))


def test_read_format_info_empty_stream_is_still_empty():
    info = read_format_info(ShortReads(b"", 3))
    assert info.chunks == 0
    assert read_format_info(io.BytesIO(b"")).chunks == 0


# ------------------------------------------------------------------ ZstdTarFile

# cofferfile.zstd imports pyzstd, an optional dependency: only these tests need it.
requires_zstd = pytest.mark.skipif(importlib.util.find_spec("pyzstd") is None,
                                   reason="requires the pyzstd library")


@pytest.fixture
def ZstdTarFile():
    from cofferfile.zstd import ZstdTarFile
    return ZstdTarFile


def _members(tar):
    return {m.name: tar.extractfile(m).read() for m in tar.getmembers()}


def _add(tar, name, data):
    info = tarfile.TarInfo(name)
    info.size = len(data)
    tar.addfile(info, io.BytesIO(data))


@requires_zstd
def test_zstd_tar_file_uses_the_fileobj(ZstdTarFile):
    buf = io.BytesIO()
    with ZstdTarFile(None, mode="w", fileobj=buf) as tar:
        _add(tar, "a.txt", b"hello")
        _add(tar, "b.txt", b"world" * 1000)
    # What is written is a zstd stream, into the object of the caller...
    assert buf.getvalue()[:4] == b"\x28\xb5\x2f\xfd"
    # ... which is not closed by close(), like for tarfile.TarFile
    assert not buf.closed

    buf.seek(0)
    with ZstdTarFile(None, mode="r", fileobj=buf) as tar:
        assert _members(tar) == {"a.txt": b"hello", "b.txt": b"world" * 1000}
    assert not buf.closed


@requires_zstd
def test_zstd_tar_file_fileobj_wins_over_name(ZstdTarFile, tmp_path):
    name = tmp_path / "never-created.tar.zst"
    buf = io.BytesIO()
    with ZstdTarFile(str(name), mode="w", fileobj=buf) as tar:
        _add(tar, "a.txt", b"hello")
    assert not name.exists()
    assert len(buf.getvalue()) > 0


@requires_zstd
def test_zstd_tar_file_with_a_name_still_works(ZstdTarFile, tmp_path):
    name = str(tmp_path / "x.tar.zst")
    with ZstdTarFile(name, mode="w") as tar:
        _add(tar, "a.txt", b"hello")
    with ZstdTarFile(name, mode="r") as tar:
        assert _members(tar) == {"a.txt": b"hello"}
    # And the same file read through a file object
    with open(name, "rb") as fp, ZstdTarFile(None, mode="r", fileobj=fp) as tar:
        assert _members(tar) == {"a.txt": b"hello"}


@requires_zstd
def test_zstd_tar_file_closes_the_zstd_file_when_the_tar_is_corrupt(ZstdTarFile):
    buf = io.BytesIO(b"not-a-valid-zstd-frame")
    with pytest.raises(Exception):
        ZstdTarFile(None, mode="r", fileobj=buf)
    assert not buf.closed                   # the caller's object is left alone
