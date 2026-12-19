"""Streaming of the reader: small ``read()`` sizes, ``seek()``, text mode (audit v5-2).

Until 2.0.1 every ``DecryptReader.read(size)`` pulled a 64 KiB block of ciphertext, even when
plaintext was already decrypted and waiting, and kept the surplus as ``bytes`` that was sliced
again at each call. With a ``size`` smaller than a block (the 8 KiB of ``io.BufferedReader``,
``io.TextIOWrapper``...) the reader decrypted faster than it was read: the plaintext piled up
to the size of the file (memory proportional to the file) and the copies made the time
quadratic. ``seek()`` skipped by blocks of 8 KiB, with the same cost.

The tests use the identity cipher of the base :class:`Cryptor`: the defects are in the
framing and in the reader, not in a cipher.
"""
import gc
import io
import os
import random
import time
import tracemalloc

import pytest

import cofferfile
from cofferfile import BUFFER_SIZE, Cryptor, DecryptReader, EncryptFile
from cofferfile.errors import IntegrityError, TruncatedError


@pytest.fixture(autouse=True)
def identity_cryptor(monkeypatch):
    """``cryptor='plain'`` is the identity cipher: no installed cipher is needed."""
    monkeypatch.setattr(EncryptFile, "cryptor_factory",
        classmethod(lambda cls, name=None: Cryptor))


class Keep(io.BytesIO):
    """A BytesIO which survives close(), to read back what an EncryptFile wrote."""

    def close(self):
        pass


class CountingFile(io.BytesIO):
    """Counts the bytes taken from the encrypted file."""

    consumed = 0

    def read(self, size=-1):
        data = super().read(size)
        self.consumed += len(data)
        return data


def encrypt(data, chunk_size=64):
    out = Keep()
    with EncryptFile(fileobj=out, mode="wb", cryptor="plain", chunk_size=chunk_size) as f:
        f.write(data)
    return out.getvalue()


def open_read(blob):
    return EncryptFile(fileobj=io.BytesIO(blob), mode="rb", cryptor="plain")


def peak_memory(func):
    gc.collect()
    tracemalloc.start()
    try:
        func()
        return tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()


# ------------------------------------------------------------------------------ the decryptor

def test_unsent_data_starts_empty():
    assert not Cryptor().unsent_data
    assert Cryptor().unsent_data == b""


def test_decrypt_delivers_the_surplus_in_order_and_returns_bytes():
    data = bytes(range(256)) * 40
    cryptor = Cryptor()
    first = cryptor.decrypt(encrypt(data, 100), 7)
    assert type(first) is bytes and len(first) == 7
    pending = cryptor.unsent_data
    pieces = [first]
    while True:
        piece = cryptor.decrypt(b"", 7)
        if piece is None:
            break
        assert type(piece) is bytes and 0 < len(piece) <= 7
        assert cryptor.unsent_data is pending          # consumed in place, never copied again
        pieces.append(piece)
    assert b"".join(pieces) == data
    assert not cryptor.unsent_data


def test_a_big_chunk_read_by_small_blocks_costs_linear_time():
    """Before: ``unsent_data[size:]`` copied what was left at every call, so a 32 MiB chunk read
    by 8 KiB blocks copied some 64 GiB (several seconds); now it takes a few milliseconds."""
    chunk = 32 << 20
    blob = encrypt(bytes(chunk), chunk)
    cryptor = Cryptor(chunk_size=chunk)
    started = time.perf_counter()
    total = len(cryptor.decrypt(blob, 8192))
    while (piece := cryptor.decrypt(b"", 8192)) is not None:
        total += len(piece)
    elapsed = time.perf_counter() - started
    assert total == chunk
    assert elapsed < 1.5


@pytest.mark.parametrize("size", [-1, 0, 1, 99, 100, 101, 10 ** 9])
def test_decrypt_with_any_size_returns_everything_eventually(size):
    data = os.urandom(1000)
    cryptor = Cryptor()
    out = cryptor.decrypt(encrypt(data, 100), size)
    while size > 0 and (piece := cryptor.decrypt(b"", size)) is not None:
        out += piece
    assert out == data


# ------------------------------------------------------------------------------- the reader

def test_reader_does_not_take_more_ciphertext_while_plaintext_is_pending():
    """Before: 300 reads of 100 bytes consumed the whole 2 MiB file (64 KiB per call)."""
    data = os.urandom(2 << 20)
    blob = encrypt(data, 64 * 1024)
    source = CountingFile(blob)
    reader = DecryptReader(source, Cryptor)
    got = b"".join(reader.read(100) for _ in range(300))
    assert got == data[:30000]
    assert source.consumed <= 3 * BUFFER_SIZE          # the first chunk (two blocks), not the file
    assert source.consumed < len(blob) // 8


@pytest.mark.parametrize("read_size", [100, 8888, 65536])
def test_small_reads_keep_the_memory_bounded(read_size):
    data = os.urandom(1 << 20) * 8
    blob = encrypt(data, 64 * 1024)

    def read_all():
        total = 0
        with open_read(blob) as f:
            while piece := f.read(read_size):
                total += len(piece)
        assert total == len(data)

    assert peak_memory(read_all) < 1 << 20             # before: about 2.6 times the 8 MiB file


def test_text_mode_keeps_the_memory_bounded():
    line = b"lorem ipsum dolor sit amet\n"
    data = line * ((6 << 20) // len(line))
    blob = encrypt(data, 64 * 1024)

    def read_lines():
        with io.TextIOWrapper(open_read(blob), encoding="ascii") as text:
            assert sum(1 for _ in text) == len(data) // len(line)

    assert peak_memory(read_lines) < 1 << 20           # before: about 63 MiB for 24 MiB


def test_readlines_and_readline_still_work_at_chunk_boundaries():
    lines = [b"line %d\n" % i for i in range(400)]
    blob = encrypt(b"".join(lines), 13)
    with open_read(blob) as f:
        assert f.readline() == lines[0]
        assert f.peek(3)[:3] == b"lin"
        assert f.readlines() == lines[1:]


# ------------------------------------------------------------------------------------ seek

def test_seek_skips_by_large_blocks(monkeypatch):
    block = cofferfile.SEEK_BLOCK_SIZE
    assert block >= 1 << 20
    data = os.urandom(3 << 20)
    blob = encrypt(data, 64 * 1024)
    sizes = []
    original = DecryptReader.read

    def spy(self, size=-1):
        sizes.append(size)
        return original(self, size)

    with open_read(blob) as f:
        monkeypatch.setattr(DecryptReader, "read", spy)
        assert f.seek(0, 2) == len(data)               # SEEK_END: the size is unknown
        assert sizes and set(sizes) == {block}
        sizes.clear()
        assert f.seek(5 * (1 << 19)) == 5 * (1 << 19)  # backward: decrypt again, then skip
        assert sizes[0] == block and max(sizes) == block
        assert f.read(10) == data[5 * (1 << 19):5 * (1 << 19) + 10]


def test_seek_past_the_end_stops_at_the_end_and_before_the_start_at_zero():
    data = os.urandom(5000)
    with open_read(encrypt(data, 100)) as f:
        assert f.seek(10 ** 9) == len(data)
        assert f.read() == b""
        assert f.seek(-10 ** 9, 2) == 0
        assert f.read(5) == data[:5]
        assert f.seek(-3, 1) == 2
        assert f.read(3) == data[2:5]


def test_seeks_and_reads_drop_the_pending_plaintext():
    data = os.urandom(10000)
    with open_read(encrypt(data, 1000)) as f:
        assert f.read(10) == data[:10]                 # 990 bytes of the chunk are pending
        assert f.seek(0) == 0                          # a new decryptor: nothing pending
        assert f.read() == data


class Model:
    """What a file does: positions are clamped to [0, len], like gzip."""

    def __init__(self, data):
        self.data, self.pos = data, 0

    def read(self, size=-1):
        end = len(self.data) if size < 0 else min(len(self.data), self.pos + size)
        out, self.pos = self.data[self.pos:end], end
        return out

    def seek(self, offset, whence=0):
        target = offset if whence == 0 else (self.pos + offset if whence == 1 else len(self.data) + offset)
        self.pos = min(max(target, 0), len(self.data))
        return self.pos

    def readline(self):
        index = self.data.find(b"\n", self.pos)
        end = len(self.data) if index < 0 else index + 1
        out, self.pos = self.data[self.pos:end], end
        return out


def test_random_operations_match_a_model():
    rnd = random.Random(2026)
    for _ in range(120):
        size = rnd.choice([0, 1, 2, 31, 32, 33, 100, 1000, 4097])
        chunk_size = rnd.choice([1, 2, 3, 7, 16, 100, 4096])
        data = bytes(rnd.choice(b"ab\n") for _ in range(size))
        model = Model(data)
        with open_read(encrypt(data, chunk_size)) as f:
            for _ in range(50):
                op = rnd.choice(["read", "seek_set", "seek_cur", "seek_end", "tell", "readline", "read1"])
                if op == "read":
                    k = rnd.choice([-1, 0, 1, 5, 64, 70000])
                    assert f.read(k) == model.read(k)
                elif op == "seek_set":
                    k = rnd.randrange(0, size + 6)
                    assert f.seek(k) == model.seek(k)
                elif op == "seek_cur":
                    k = rnd.randrange(-size - 3, size + 3)
                    assert f.seek(k, 1) == model.seek(k, 1)
                elif op == "seek_end":
                    k = -rnd.randrange(0, size + 3)
                    assert f.seek(k, 2) == model.seek(k, 2)
                elif op == "tell":
                    assert f.tell() == model.pos
                elif op == "readline":
                    assert f.readline() == model.readline()
                else:
                    piece = f.read1(rnd.choice([-1, 1, 7, 100]))
                    assert piece == model.data[model.pos:model.pos + len(piece)]
                    model.pos += len(piece)


# -------------------------------------------------------------------- integrity is unchanged

def chunks_of(blob):
    out, pos = [], 0
    while pos < len(blob):
        length = int.from_bytes(blob[pos:pos + 4], "little")
        out.append(blob[pos:pos + cofferfile.META_SIZE + length])
        pos += cofferfile.META_SIZE + length
    return out


def read_by_small_blocks(blob, size):
    got = b""
    with open_read(blob) as f:
        while piece := f.read(size):
            got += piece
    return got


def test_truncation_is_reported_at_the_end_with_small_reads():
    data = os.urandom(1000)
    chunks = chunks_of(encrypt(data, 100))
    truncated = b"".join(chunks[:-1])                  # the end-of-stream marker is missing
    received = b""
    with pytest.raises(TruncatedError), open_read(truncated) as f:
        while piece := f.read(10):                     # 10 divides 1000: the error of a call that
            received += piece                          # hits the end drops what that call collected
    assert received == data                            # everything decrypted, the cut is reported


def test_a_dropped_chunk_is_reported_and_nothing_after_it_is_delivered():
    data = os.urandom(1000)
    chunks = chunks_of(encrypt(data, 100))
    damaged = b"".join(chunks[:3] + chunks[4:])
    received = b""
    with pytest.raises(IntegrityError), open_read(damaged) as f:
        while piece := f.read(7):
            received += piece
    assert data.startswith(received) and len(received) <= 300


@pytest.mark.parametrize("size", [1, 7, 100, 4096, 1 << 20])
def test_round_trip_with_any_read_size(size):
    data = os.urandom(50000)
    assert read_by_small_blocks(encrypt(data, 1000), size) == data
