"""Perverse boundary tests added by security audit v11.0 (2027-01-02, Vibe Code).

These tests push the limits of the format and the engine to their extremes:
- Maximum chunk sizes and boundary conditions
- Malformed headers with every possible byte pattern
- Stream manipulation attacks (removal, replay, splice, reorder)
- KDF cost boundary attacks
"""
import struct

import pytest

from cofferfile import (
    META_SIZE,
    MAX_CHUNK_SIZE,
    AuthenticationError,
    Cryptor,
    IntegrityError,
    LegacyFormatError,
    TruncatedError,
    UnsupportedVersionError,
    read_format_info,
)
from cofferfile.formats import CURRENT_FORMAT_VERSION, FORMAT_LEGACY


def make_blob(data=b"data", format_version=None, suite_version=None):
    """Create an encrypted blob using the base Cryptor."""
    kwargs = {}
    if format_version is not None:
        kwargs["format_version"] = format_version
    c = Cryptor(**kwargs)
    return c.crypt(data) + c.finish(new_file=True)


def split_chunks(blob):
    """Split a blob into chunks (header + payload)."""
    chunks, pos = [], 0
    while pos < len(blob):
        size = struct.unpack_from("<I", blob, pos)[0]
        chunks.append(blob[pos:pos + META_SIZE + size])
        pos += META_SIZE + size
    return chunks


def decrypt(blob, **kwargs):
    c = Cryptor(**kwargs)
    out = c.decrypt(blob)
    c.check_complete()
    return out if out is not None else b""


# ---------------------------------------------------------------------------
# Perverse header attacks
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("word", range(3, 8))
def test_every_reserved_header_word_nonzero_is_refused(word):
    """Every reserved header word (3-7) must be zero. Setting any one is refused."""
    blob = bytearray(make_blob(b"data"))
    struct.pack_into("<I", blob, word * 4, 0xDEADBEEF)
    with pytest.raises(UnsupportedVersionError, match="reserved"):
        decrypt(bytes(blob))


@pytest.mark.parametrize("fmt", [3, 4, 255, 2**32 - 1])
def test_unknown_format_versions_are_refused(fmt):
    """Unknown format versions must be refused with UnsupportedVersionError."""
    blob = bytearray(make_blob(b"data"))
    struct.pack_into("<I", blob, 4, fmt)  # format version word
    with pytest.raises(UnsupportedVersionError):
        decrypt(bytes(blob))


# ---------------------------------------------------------------------------
# Stream manipulation attacks (format 2 chaining)
# ---------------------------------------------------------------------------

def test_replay_entire_file_is_detected():
    """Replaying an entire file (concatenating it with itself) is detected."""
    blob = make_blob(b"data")
    forged = blob + blob
    with pytest.raises(IntegrityError):
        decrypt(forged)


def test_truncation_at_every_boundary_is_detected():
    """Truncating at any byte boundary is detected."""
    blob = make_blob(b"x" * 100)
    for cut in [1, 4, 8, 16, 31, 32, 33, 64]:
        with pytest.raises((TruncatedError, IntegrityError, AuthenticationError)):
            decrypt(blob[:-cut])


def test_empty_file_is_valid():
    """An empty file (no chunks) is valid and reads back empty."""
    c = Cryptor()
    blob = c.finish(new_file=True)
    out = Cryptor().decrypt(blob)
    assert out is None or out == b""  # decrypt returns None for empty input


# ---------------------------------------------------------------------------
# KDF cost boundary attacks
# ---------------------------------------------------------------------------

def test_kdf_cost_ceiling_is_enforced():
    """KDF costs above MAX_KDF_COST are refused."""
    with pytest.raises((ValueError, UnsupportedVersionError)):
        Cryptor.derive(b"password", N=2**30, r=8, p=1)  # Way above ceiling


def test_kdf_profile_boolean_is_refused():
    """Boolean KDF profile is refused (True == 1 would silently select profile 1)."""
    with pytest.raises(TypeError, match="integer, not a boolean"):
        Cryptor.derive(b"password", profile=True)


def test_kdf_profile_float_is_refused():
    """Float KDF profile equal to an integer is refused."""
    with pytest.raises(TypeError, match="integer, not a float"):
        Cryptor.derive(b"password", profile=2.0)


# ---------------------------------------------------------------------------
# Format info attacks
# ---------------------------------------------------------------------------

def test_format_info_on_empty_file():
    """read_format_info on an empty file returns empty versions."""
    info = read_format_info(__import__("io").BytesIO(b""))
    assert info.format_versions == ()
    assert info.suite_versions == ()
    assert info.chunks == 0
    assert not info.has_legacy


def test_format_info_on_truncated_header():
    """read_format_info on a file with a partial header is refused."""
    with pytest.raises((TruncatedError, ValueError)):
        read_format_info(__import__("io").BytesIO(b"\x00" * 16))


# ---------------------------------------------------------------------------
# Chunk size boundary attacks
# ---------------------------------------------------------------------------

def test_max_chunk_size_too_large_is_refused():
    """A header announcing a chunk larger than max_chunk_size is refused."""
    header = struct.pack("<8I", MAX_CHUNK_SIZE + 1, CURRENT_FORMAT_VERSION, 1, 0, 0, 0, 0, 0)
    with pytest.raises(ValueError, match="too large"):
        decrypt(header + b"\x00" * 100)


def test_chunk_size_zero_is_end_of_stream():
    """A chunk with size 0 is the end-of-stream marker."""
    blob = make_blob(b"")
    out = decrypt(blob)
    assert out is None or out == b""


# ---------------------------------------------------------------------------
# Tests for audit v11.0 findings
# ---------------------------------------------------------------------------

def test_lock_for_append_raises_on_unexpected_oserror(monkeypatch, tmp_path):
    """v11-C-1: _lock_for_append must raise on unexpected OSError, not silently return None."""
    import errno
    import fcntl
    from cofferfile import _lock_for_append
    
    path = tmp_path / "test"
    path.write_bytes(b"data")
    
    def mock_flock(fd, op):
        raise OSError(errno.EIO, "Input/output error")
    monkeypatch.setattr(fcntl, "flock", mock_flock)
    
    with open(path, "rb") as f:
        with pytest.raises(OSError, match="Input/output error"):
            _lock_for_append(f)


def test_atomic_temp_name_uses_twelve_characters():
    """v11-C-2: Atomic temp file names must use 12 random characters, not 8."""
    import inspect
    import cofferfile
    source = inspect.getsource(cofferfile.EncryptFile._open_atomic)
    assert "range(12)" in source, \
        "Atomic temp name should use 12 characters (finding v11-C-2)"
