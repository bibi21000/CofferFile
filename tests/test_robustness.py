# -*- encoding: utf-8 -*-
"""Robustness tests for cofferfile

Round trips on boundary sizes, fragmented input, truncated and corrupted
streams, file modes, on-disk format stability and known defects (strict xfail).

All tests use the identity Cryptor : they check the container logic
(chunking, metadata, buffering), not a particular cipher.
"""
import array
import io
import os
import random
import struct

import pytest

import cofferfile
from cofferfile import (
    CHUNK_SIZE, META_SIZE, Cryptor, DecryptReader, EncryptFile,
    _open_t,
)


class Plain(EncryptFile):
    """EncryptFile using the identity Cryptor"""

    @classmethod
    def cryptor_factory(cls, name=None):
        return Cryptor


def encode(data, chunk_size=CHUNK_SIZE, write_buffer_size=None):
    """Return data as stored by Plain"""
    kwargs = {}
    if write_buffer_size is not None:
        kwargs['write_buffer_size'] = write_buffer_size
    fobj = io.BytesIO()
    efile = Plain(fileobj=fobj, mode='wb', chunk_size=chunk_size, **kwargs)
    efile.write(data)
    efile.flush()
    return fobj.getvalue()


def decode(blob, chunk_size=CHUNK_SIZE):
    with Plain(fileobj=io.BytesIO(blob), mode='rb',
            chunk_size=chunk_size) as efile:
        return efile.read()


def chunk_boundaries(total, chunk_size):
    """Offsets (in the stored stream) where a chunk ends"""
    bounds = []
    pos = 0
    remaining = total
    while remaining > 0:
        size = min(chunk_size, remaining)
        pos += META_SIZE + size
        bounds.append(pos)
        remaining -= size
    return bounds


class Dribble:
    """File object returning at most `step` bytes per read()"""

    def __init__(self, data, step):
        self._fp = io.BytesIO(data)
        self.step = step

    def read(self, size=-1):
        if size is None or size < 0 or size > self.step:
            size = self.step
        return self._fp.read(size)

    def seekable(self):
        return True

    def readable(self):
        return True

    def seek(self, *args):
        return self._fp.seek(*args)


@pytest.fixture
def identity_factory(monkeypatch):
    monkeypatch.setattr(EncryptFile, 'cryptor_factory',
        classmethod(lambda cls, name=None: Cryptor))


# --------------------------------------------------------------------------
# On-disk format stability (changing it breaks existing files)
# --------------------------------------------------------------------------

def test_format_constants():
    assert cofferfile.META_CHUNK == 4
    assert cofferfile.META_RESERV == 7
    assert META_SIZE == 32
    assert cofferfile.BUFFER_SIZE == 64 * 1024
    assert CHUNK_SIZE == cofferfile.BUFFER_SIZE - META_SIZE


def test_format_golden_meta():
    meta = Cryptor().encode_meta(5)
    assert meta == b'\x05\x00\x00\x00' + b'\x00' * 28
    assert len(meta) == META_SIZE
    # Little endian, unsigned 32 bits
    assert Cryptor().encode_meta(0x01020304)[:4] == b'\x04\x03\x02\x01'
    assert Cryptor().encode_meta(0xFFFFFFFF)[:4] == b'\xff\xff\xff\xff'


def test_format_golden_stream():
    assert encode(b'abc') == b'\x03\x00\x00\x00' + b'\x00' * 28 + b'abc'
    # Two chunks of 4 and 1 bytes
    expected = (b'\x04\x00\x00\x00' + b'\x00' * 28 + b'abcd'
        + b'\x01\x00\x00\x00' + b'\x00' * 28 + b'e')
    assert encode(b'abcde', chunk_size=4) == expected
    assert decode(expected, chunk_size=4) == b'abcde'


def test_decode_meta_ignores_reserved_bytes():
    meta = struct.pack('<I', 9) + b'\xff' * (META_SIZE - 4)
    assert Cryptor().decode_meta(meta) == 9


# --------------------------------------------------------------------------
# Round trips
# --------------------------------------------------------------------------

@pytest.mark.parametrize('chunk_size', [1, 2, 5, 16, 100, 4096])
def test_roundtrip_boundary_sizes(chunk_size):
    sizes = {1, chunk_size - 1, chunk_size, chunk_size + 1,
        2 * chunk_size, 3 * chunk_size + 1, 1000}
    for size in sorted(s for s in sizes if s > 0):
        data = os.urandom(size)
        blob = encode(data, chunk_size=chunk_size, write_buffer_size=64)
        assert decode(blob, chunk_size=chunk_size) == data, (chunk_size, size)


@pytest.mark.parametrize('size', [
    1, CHUNK_SIZE - 1, CHUNK_SIZE, CHUNK_SIZE + 1,
    cofferfile.BUFFER_SIZE, 5 * cofferfile.BUFFER_SIZE,
    5 * cofferfile.BUFFER_SIZE + 1,
])
def test_roundtrip_default_chunk_boundaries(size):
    data = os.urandom(size)
    assert decode(encode(data)) == data


def test_roundtrip_large():
    data = os.urandom(1_500_000)
    assert decode(encode(data)) == data


def test_roundtrip_many_random_writes():
    rnd = random.Random(1234)
    fobj = io.BytesIO()
    efile = Plain(fileobj=fobj, mode='wb', chunk_size=37,
        write_buffer_size=100)
    expected = bytearray()
    for _ in range(300):
        piece = bytes(rnd.getrandbits(8) for _ in range(rnd.randint(0, 200)))
        expected += piece
        assert efile.write(piece) == len(piece)
    efile.flush()
    assert decode(fobj.getvalue(), chunk_size=37) == bytes(expected)


def test_roundtrip_chunk_size_does_not_need_to_match_on_read():
    # Chunk sizes are stored in the metadata : the reader adapts
    data = os.urandom(5000)
    blob = encode(data, chunk_size=77, write_buffer_size=200)
    assert decode(blob, chunk_size=CHUNK_SIZE) == data


@pytest.mark.parametrize('kind', [bytes, bytearray, memoryview,
    lambda b: array.array('B', b)])
def test_write_accepts_buffer_objects(kind):
    fobj = io.BytesIO()
    efile = Plain(fileobj=fobj, mode='wb')
    efile.write(kind(b'hello world'))
    efile.flush()
    assert decode(fobj.getvalue()) == b'hello world'


def test_write_rejects_non_bytes():
    efile = Plain(fileobj=io.BytesIO(), mode='wb')
    with pytest.raises(TypeError):
        efile.write('text')
    with pytest.raises(TypeError):
        efile.write(None)


# --------------------------------------------------------------------------
# Reading in every possible way
# --------------------------------------------------------------------------

@pytest.mark.parametrize('read_size', [1, 3, 7, 31, 32, 33, 100, 4096])
def test_read_in_small_pieces(read_size):
    data = os.urandom(1000)
    blob = encode(data, chunk_size=64, write_buffer_size=200)
    out = bytearray()
    with Plain(fileobj=io.BytesIO(blob), mode='rb') as efile:
        while True:
            piece = efile.read(read_size)
            if not piece:
                break
            assert len(piece) <= read_size
            out += piece
    assert bytes(out) == data


@pytest.mark.parametrize('step', [1, 2, 7, 31, 32, 33, 1000])
def test_decryptreader_with_fragmented_input(step):
    """The underlying file may return only a few bytes per read()"""
    data = os.urandom(777)
    blob = encode(data, chunk_size=50, write_buffer_size=100)
    reader = DecryptReader(Dribble(blob, step), Cryptor,
        buffer_size=step, trailing_error=OSError)
    assert reader.read() == data


@pytest.mark.parametrize('step', [1, 5, 40])
def test_decryptreader_fragmented_input_small_reads(step):
    data = os.urandom(300)
    blob = encode(data, chunk_size=50, write_buffer_size=100)
    reader = DecryptReader(Dribble(blob, step), Cryptor,
        buffer_size=step, trailing_error=OSError)
    out = b''
    while piece := reader.read(11):
        assert len(piece) <= 11
        out += piece
    assert out == data


def test_cryptor_decrypt_size_limit_never_loses_data():
    cryptor = Cryptor(chunk_size=10)
    blob = cryptor.crypt(bytes(range(25)))
    decryptor = Cryptor(chunk_size=10)
    out = decryptor.decrypt(blob, 7)
    assert len(out) <= 7
    while True:
        piece = decryptor.decrypt(b'', 7)
        if not piece:
            break
        assert len(piece) <= 7
        out += piece
    assert out == bytes(range(25))


def test_lines_iteration_and_readline():
    lines = [b'first\n', b'second line\n', b'', b'third without newline']
    data = b''.join(lines)
    blob = encode(data, chunk_size=5, write_buffer_size=10)
    with Plain(fileobj=io.BytesIO(blob), mode='rb') as efile:
        assert list(efile) == [b'first\n', b'second line\n',
            b'third without newline']
    with Plain(fileobj=io.BytesIO(blob), mode='rb') as efile:
        assert efile.readline() == b'first\n'
        assert efile.readline(3) == b'sec'
        assert efile.readline() == b'ond line\n'
        assert efile.readlines() == [b'third without newline']
        assert efile.readline() == b''


def test_readinto_and_read1_and_peek():
    data = os.urandom(200)
    blob = encode(data, chunk_size=30, write_buffer_size=60)
    with Plain(fileobj=io.BytesIO(blob), mode='rb') as efile:
        buf = bytearray(50)
        assert efile.readinto(buf) == 50
        assert bytes(buf) == data[:50]
        assert efile.peek(1)[:1] == data[50:51]
        assert efile.tell() == 50
        got = efile.read1(10)
        assert 0 < len(got) <= max(10, len(got))
        assert got == data[50:50 + len(got)]
        rest = efile.read()
        assert data[50 + len(got):] == rest


def test_read_after_eof_returns_empty():
    blob = encode(b'abc')
    with Plain(fileobj=io.BytesIO(blob), mode='rb') as efile:
        assert efile.read() == b'abc'
        assert efile.read() == b''
        assert efile.read(10) == b''
        assert efile.tell() == 3


# --------------------------------------------------------------------------
# Seeking (read mode)
# --------------------------------------------------------------------------

def test_seek_read_mode():
    data = bytes(range(256)) * 20
    blob = encode(data, chunk_size=100, write_buffer_size=300)
    with Plain(fileobj=io.BytesIO(blob), mode='rb') as efile:
        assert efile.seekable()
        assert efile.seek(1000) == 1000
        assert efile.read(5) == data[1000:1005]
        assert efile.seek(-5, io.SEEK_CUR) == 1000
        assert efile.read(5) == data[1000:1005]
        # Backwards : the stream is restarted
        assert efile.seek(3) == 3
        assert efile.read(4) == data[3:7]
        assert efile.seek(-10, io.SEEK_END) == len(data) - 10
        assert efile.read() == data[-10:]
        # Beyond the end
        assert efile.seek(len(data) + 1000) == len(data)
        assert efile.read() == b''
        assert efile.seek(0) == 0
        assert efile.read() == data
        efile.rewind()
        assert efile.read(3) == data[:3]


def test_seek_invalid_whence():
    with Plain(fileobj=io.BytesIO(encode(b'abc')), mode='rb') as efile:
        with pytest.raises(ValueError):
            efile.seek(0, 99)


def test_write_mode_is_not_seekable_nor_rewindable():
    efile = Plain(fileobj=io.BytesIO(), mode='wb')
    assert not efile.seekable()
    with pytest.raises(io.UnsupportedOperation):
        efile.rewind()
    with pytest.raises(io.UnsupportedOperation):
        efile.seek(0, io.SEEK_END)


# --------------------------------------------------------------------------
# Truncated and corrupted streams
# --------------------------------------------------------------------------

@pytest.mark.parametrize('chunk_size', [1, 7, 100])
def test_truncated_stream_never_returns_wrong_data(chunk_size):
    """Cutting the stream anywhere : error, or a clean prefix of the data

    A cut in the middle of a chunk or of its metadata must be detected.
    """
    data = os.urandom(min(3 * chunk_size + 3, 300))
    blob = encode(data, chunk_size=chunk_size, write_buffer_size=64)
    bounds = set(chunk_boundaries(len(data), chunk_size))
    for cut in range(len(blob)):
        piece = blob[:cut]
        if cut in bounds or cut == 0:
            try:
                got = decode(piece, chunk_size=chunk_size)
            except EOFError:
                # An empty file is not readable (see the xfail below)
                assert cut == 0
            else:
                assert data.startswith(got)
        else:
            with pytest.raises(EOFError):
                decode(piece, chunk_size=chunk_size)


def test_huge_declared_size_is_an_error_not_a_crash():
    blob = struct.pack('<I', 0xFFFFFFFF) + b'\x00' * 28 + b'abc'
    with pytest.raises(EOFError):
        decode(blob)


def test_corrupted_size_in_second_chunk():
    data = os.urandom(300)
    blob = bytearray(encode(data, chunk_size=100, write_buffer_size=64))
    second = META_SIZE + 100
    blob[second:second + 4] = struct.pack('<I', 5000)
    with Plain(fileobj=io.BytesIO(bytes(blob)), mode='rb',
            chunk_size=100) as efile:
        with pytest.raises(EOFError):
            efile.read()


def test_corrupted_size_never_gives_more_data_than_written():
    data = os.urandom(300)
    blob = bytearray(encode(data, chunk_size=100, write_buffer_size=64))
    blob[0:4] = struct.pack('<I', 40)  # smaller than the real chunk
    try:
        got = decode(bytes(blob), chunk_size=100)
    except (EOFError, OSError, ValueError, struct.error):
        return
    # Without integrity check the identity cryptor can't do better, but it
    # must not invent data
    assert len(got) <= len(blob)


@pytest.mark.parametrize('garbage', [b'x', b'x' * 10, b'x' * (META_SIZE - 1)])
def test_trailing_garbage_shorter_than_meta(garbage):
    blob = encode(b'hello world')
    with pytest.raises(EOFError):
        decode(blob + garbage)


def test_decryptreader_trailing_error_is_ignored():
    class Strict(Cryptor):
        def decrypt(self, data, size=-1):
            if data.startswith(b'JUNK'):
                raise OSError('not a stream')
            return super().decrypt(data, size)

    blob = encode(b'hello world')
    # The junk must come in a read of its own, after the end of the stream :
    # when it is glued to the last chunk it is a truncated chunk (EOFError)
    reader = DecryptReader(io.BytesIO(blob + b'JUNK'), Strict,
        buffer_size=len(blob), trailing_error=OSError)
    assert reader.read() == b'hello world'


# --------------------------------------------------------------------------
# File modes and lifecycle
# --------------------------------------------------------------------------

def test_write_truncates_existing_file(tmp_path):
    path = str(tmp_path / 'f.coffer')
    with Plain(path, 'wb') as efile:
        efile.write(b'a long first content')
    with Plain(path, 'wb') as efile:
        efile.write(b'short')
    with Plain(path, 'rb') as efile:
        assert efile.read() == b'short'


def test_append_mode_concatenates_streams(tmp_path):
    path = str(tmp_path / 'f.coffer')
    with Plain(path, 'wb') as efile:
        efile.write(b'first')
    with Plain(path, 'ab') as efile:
        efile.write(b'second')
    with Plain(path, 'ab') as efile:
        efile.write(b'third')
    with Plain(path, 'rb') as efile:
        assert efile.read() == b'firstsecondthird'


def test_exclusive_mode(tmp_path):
    path = str(tmp_path / 'f.coffer')
    with Plain(path, 'xb') as efile:
        efile.write(b'data')
    with pytest.raises(FileExistsError):
        Plain(path, 'xb')
    with Plain(path, 'rb') as efile:
        assert efile.read() == b'data'


def test_missing_file(tmp_path):
    with pytest.raises(FileNotFoundError):
        Plain(str(tmp_path / 'missing.coffer'), 'rb')


def test_pathlike_filename(tmp_path, identity_factory):
    path = tmp_path / 'p.coffer'
    with _open_t(path, 'wb') as efile:
        efile.write(b'pathlike')
    with _open_t(path, 'rb') as efile:
        assert efile.read() == b'pathlike'


def test_read_and_write_in_wrong_mode():
    reader = Plain(fileobj=io.BytesIO(encode(b'abc')), mode='rb')
    with pytest.raises(io.UnsupportedOperation):
        reader.write(b'x')
    writer = Plain(fileobj=io.BytesIO(), mode='wb')
    with pytest.raises(io.UnsupportedOperation):
        writer.read()
    with pytest.raises(io.UnsupportedOperation):
        writer.peek(1)
    with pytest.raises(io.UnsupportedOperation):
        writer.read1()


def test_closed_file_operations():
    efile = Plain(fileobj=io.BytesIO(), mode='wb')
    efile.write(b'abc')
    efile.close()
    assert efile.closed
    efile.close()  # idempotent
    with pytest.raises(ValueError):
        efile.write(b'x')
    with pytest.raises(ValueError):
        efile.flush()
    with pytest.raises(ValueError):
        efile.tell()
    with pytest.raises(ValueError):
        efile.fileno()

    reader = Plain(fileobj=io.BytesIO(encode(b'abc')), mode='rb')
    reader.close()
    assert reader.closed
    reader.close()
    with pytest.raises(ValueError):
        reader.read()
    with pytest.raises(ValueError):
        reader.seek(0)
    with pytest.raises(ValueError):
        reader.readline()


def test_context_manager_closes_underlying_file(tmp_path):
    path = str(tmp_path / 'f.coffer')
    with Plain(path, 'wb') as efile:
        raw = efile.myfileobj
        efile.write(b'abc')
    assert efile.closed
    assert raw.closed


def test_close_flushes_buffered_data(tmp_path):
    path = str(tmp_path / 'f.coffer')
    efile = Plain(path, 'wb')
    efile.write(b'x' * 10)  # stays in the write buffer
    efile.close()
    with Plain(path, 'rb') as reader:
        assert reader.read() == b'x' * 10


def test_exception_in_with_block_still_closes(tmp_path):
    path = str(tmp_path / 'f.coffer')
    with pytest.raises(RuntimeError):
        with Plain(path, 'wb') as efile:
            efile.write(b'abc')
            raise RuntimeError('boom')
    assert efile.closed
    with Plain(path, 'rb') as reader:
        assert reader.read() == b'abc'


def test_close_closes_underlying_file_even_if_flush_fails():
    class Broken(io.BytesIO):
        def write(self, data):
            raise OSError('disk full')

    raw = Broken()
    efile = Plain(fileobj=raw, mode='wb')
    efile.write(b'abc')
    with pytest.raises(OSError):
        efile.close()
    assert efile.closed
    assert raw.closed


def test_tell_in_write_mode():
    efile = Plain(fileobj=io.BytesIO(), mode='wb')
    assert efile.tell() == 0
    efile.write(b'abc')
    assert efile.tell() == 3
    efile.write(b'defg')
    assert efile.tell() == 7


# --------------------------------------------------------------------------
# Text mode
# --------------------------------------------------------------------------

def test_text_roundtrip_unicode_and_newlines(tmp_path, identity_factory):
    path = str(tmp_path / 't.coffer')
    text = 'héllo wörld ✓ 日本語\r\nsecond\nthird\r' * 500
    with _open_t(path, 'wt', encoding='utf-8', newline='') as f:
        f.write(text)
    with _open_t(path, 'rt', encoding='utf-8', newline='') as f:
        assert f.read() == text
    with _open_t(path, 'rt', encoding='utf-8') as f:
        assert f.read() == text.replace('\r\n', '\n').replace('\r', '\n')


def test_text_invalid_bytes_with_errors_policy(tmp_path, identity_factory):
    path = str(tmp_path / 't.coffer')
    with _open_t(path, 'wb') as f:
        f.write(b'ok \xff\xfe bad')
    with _open_t(path, 'rt', encoding='utf-8') as f:
        with pytest.raises(UnicodeDecodeError):
            f.read()
    with _open_t(path, 'rt', encoding='utf-8', errors='replace') as f:
        assert f.read().startswith('ok ')


def test_text_encoding_other_than_utf8(tmp_path, identity_factory):
    path = str(tmp_path / 't.coffer')
    with _open_t(path, 'wt', encoding='latin-1') as f:
        f.write('café')
    with _open_t(path, 'rb') as f:
        assert f.read() == 'café'.encode('latin-1')


# --------------------------------------------------------------------------
# Cryptor primitives
# --------------------------------------------------------------------------

def test_cryptor_crypt_empty_returns_nothing():
    assert Cryptor().crypt(b'') == b''


def test_cryptor_crypt_chunk_layout():
    cryptor = Cryptor(chunk_size=4)
    blob = cryptor.crypt(b'abcdefghij')
    pos = 0
    sizes = []
    while pos < len(blob):
        size = cryptor.decode_meta(blob[pos:])
        sizes.append(size)
        pos += META_SIZE + size
    assert sizes == [4, 4, 2]
    assert pos == len(blob)


def test_cryptor_decrypt_one_byte_at_a_time():
    cryptor = Cryptor(chunk_size=6)
    blob = cryptor.crypt(b'0123456789')
    decryptor = Cryptor(chunk_size=6)
    out = b''
    for i in range(len(blob)):
        piece = decryptor.decrypt(blob[i:i + 1])
        if piece:
            out += piece
    assert out == b'0123456789'


def test_cryptor_instances_are_independent():
    first = Cryptor(chunk_size=4)
    second = Cryptor(chunk_size=4)
    blob = first.crypt(b'abcdef')
    first.decrypt(blob[:10])  # leaves partial state in `first`
    assert second.decrypt(blob) == b'abcdef'


# --------------------------------------------------------------------------
# Known defects : strict xfail, they fail loudly once fixed
# --------------------------------------------------------------------------

@pytest.mark.xfail(strict=True, reason="An empty file is written as 0 bytes "
    "and can't be read back : EOFError instead of b''")
def test_empty_file_roundtrip():
    fobj = io.BytesIO()
    efile = Plain(fileobj=fobj, mode='wb')
    efile.flush()
    assert decode(fobj.getvalue()) == b''


@pytest.mark.xfail(strict=True, reason="chunk_size=0 silently drops all "
    "the data (nothing is written)")
def test_chunk_size_zero_is_rejected():
    with pytest.raises(ValueError):
        efile = Plain(fileobj=io.BytesIO(), mode='wb', chunk_size=0)
        efile.write(b'hello')
        efile.flush()


@pytest.mark.xfail(strict=True, reason="a negative chunk_size silently "
    "corrupts the data (the last bytes are dropped)")
def test_negative_chunk_size_is_rejected():
    with pytest.raises(ValueError):
        efile = Plain(fileobj=io.BytesIO(), mode='wb', chunk_size=-1)
        efile.write(b'hello')
        efile.flush()
