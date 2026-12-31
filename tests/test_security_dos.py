"""Resistance to hostile files and bad parameters (CPU / memory exhaustion,
silent data loss).

The first tests use the base ``Cryptor`` (identity cipher) : they run without
any crypto backend and exercise the framing code shared by all the ciphers.
"""
import io
import os
import struct
import time
import tracemalloc

import pytest

import cofferfile
from cofferfile import MAX_CHUNK_SIZE, META_SIZE, Cryptor


def header(size):
    return struct.pack("<I", size) + b"\0" * (META_SIZE - 4)


def drain(cryptor, data, piece=64 * 1024):
    """Feed data like DecryptReader does (buffer_size reads) and collect output."""
    out = []
    for pos in range(0, len(data), piece):
        got = cryptor.decrypt(data[pos:pos + piece])
        if got:
            out.append(got)
    return b"".join(out)


# ------------------------------------------------------------- announced size

def test_announced_size_above_limit_is_refused_immediately():
    c = Cryptor(allow_legacy=True)
    with pytest.raises(ValueError, match="too large"):
        c.decrypt(header(0xFFFFFFFF) + b"x" * 100)


def test_announced_size_limit_is_configurable():
    c = Cryptor(allow_legacy=True, max_chunk_size=1000)
    with pytest.raises(ValueError, match="too large"):
        c.decrypt(header(1001))
    assert Cryptor(allow_legacy=True, max_chunk_size=1000).decrypt(header(10) + b"0123456789") == b"0123456789"


def test_hostile_header_through_the_public_api_is_fast_and_light(cipher):
    evil = header(0xFFFFFFFF) + b"\0" * (5 * 1024 * 1024)
    tracemalloc.start()
    start = time.monotonic()
    try:
        with pytest.raises(ValueError, match="too large"):
            cipher.decrypt(evil)
        peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
    assert time.monotonic() - start < 2
    assert peak < 4 * 1024 * 1024


def test_large_legit_chunk_is_reassembled_in_linear_time():
    """A chunk received in many small reads used to be re-concatenated at each
    read (quadratic : 80 MiB took 22 s). It must now be linear."""
    size = 48 * 1024 * 1024
    payload = os.urandom(size)
    stream = header(size) + payload
    start = time.monotonic()
    out = drain(Cryptor(allow_legacy=True), stream)
    elapsed = time.monotonic() - start
    assert out == payload
    assert elapsed < 3, f"reassembly too slow ({elapsed:.1f}s) : quadratic again ?"


def test_incomplete_chunk_waits_for_more_data():
    c = Cryptor(allow_legacy=True)
    stream = header(10) + b"0123456789"
    assert c.decrypt(stream[:3]) == b""          # header incomplete
    assert c.needs_input
    assert c.decrypt(stream[3:META_SIZE + 4]) == b""  # payload incomplete
    assert c.needs_input
    assert c.decrypt(stream[META_SIZE + 4:]) == b"0123456789"


@pytest.mark.parametrize("piece", [1, 2, 7, 31, 32, 33, 100])
def test_framing_whatever_the_read_size(piece):
    chunks = [os.urandom(n) for n in (1, 50, 0, 3, 200)]
    stream = b"".join(header(len(c)) + c for c in chunks)
    assert drain(Cryptor(allow_legacy=True), stream, piece=piece) == b"".join(chunks)


def test_many_zero_size_chunks_terminate():
    start = time.monotonic()
    assert drain(Cryptor(allow_legacy=True), header(0) * 50_000) == b""
    assert time.monotonic() - start < 3


def test_size_argument_limits_output_without_losing_data():
    c = Cryptor(allow_legacy=True)
    stream = header(100) + b"x" * 100
    first = c.decrypt(stream, 30)
    assert len(first) == 30
    assert first + c.decrypt(b"", 1000) == b"x" * 100


# ------------------------------------------------------------------ chunk_size

@pytest.mark.parametrize("bad", [0, -1, -4096, 1.5, "1024", None, True])
def test_invalid_chunk_size_is_rejected(bad):
    """chunk_size=0 used to write an empty file without any error."""
    with pytest.raises(ValueError, match="chunk_size"):
        Cryptor(chunk_size=bad)


def test_chunk_size_limit():
    Cryptor(chunk_size=MAX_CHUNK_SIZE // 2)
    with pytest.raises(ValueError, match="chunk_size"):
        Cryptor(chunk_size=MAX_CHUNK_SIZE // 2 + 1)


def test_invalid_chunk_size_never_writes_an_empty_file(cipher):
    buf = io.BytesIO()
    with pytest.raises(ValueError):
        cipher.mod.open(buf, "wb", chunk_size=0, **cipher.key_kw)
    assert buf.getvalue() == b""


def test_chunk_size_roundtrip_is_independent_of_reader(cipher):
    """A reader does not know the chunk_size of the writer : whatever it is
    (within limits), the file must be readable with the defaults."""
    data = os.urandom(50_000)
    for chunk_size in (1, 100, 4096, 200_000):
        assert cipher.decrypt(cipher.encrypt(data, chunk_size=chunk_size)) == data


def test_module_constants_are_coherent():
    assert 0 < cofferfile.CHUNK_SIZE < MAX_CHUNK_SIZE // 2
    # changing these breaks the format of every existing file
    assert cofferfile.META_SIZE == 32
    assert cofferfile.CHUNK_SIZE == 64 * 1024 - 32
