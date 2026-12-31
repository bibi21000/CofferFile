"""Integrity of the *sequence* of chunks (chunk format version 1).

Each chunk is an independent AEAD message, so the format puts a stream id, a
counter and an end-of-stream flag inside the authenticated payload. Removing,
moving, duplicating or splicing chunks, and truncating the file, must all be
detected.

Documented limit: a whole stream can still be removed from, or replayed at, the
end of a file made of several streams (append mode), since each stream is valid
on its own.
"""
import io
import os
import struct

import pytest

import cofferfile
from cofferfile import IntegrityError, TruncatedError, read_format_info
from .conftest import KeepBytesIO, split_chunks

META = cofferfile.META_SIZE


def _is_rejected(cipher, blob, **options):
    try:
        cipher.decrypt(blob, **options)
    except IntegrityError:
        return True
    except Exception as exc:  # noqa: BLE001
        pytest.fail(f"rejected, but not as an integrity error: {type(exc).__name__}: {exc}")
    return False


def test_truncation_at_chunk_boundary_is_detected(cipher, sample_data):
    chunks = split_chunks(cipher.encrypt(sample_data))
    with pytest.raises(TruncatedError):
        cipher.decrypt(b"".join(chunks[:-1]))


def test_every_truncation_point_is_detected(cipher, sample_data):
    chunks = split_chunks(cipher.encrypt(sample_data))
    for keep in range(1, len(chunks)):
        with pytest.raises(EOFError):   # TruncatedError is an EOFError too
            cipher.decrypt(b"".join(chunks[:keep]))


def test_dropping_the_first_chunk_is_detected(cipher, sample_data):
    chunks = split_chunks(cipher.encrypt(sample_data))
    assert _is_rejected(cipher, b"".join(chunks[1:]))


def test_dropping_a_middle_chunk_is_detected(cipher, sample_data):
    chunks = split_chunks(cipher.encrypt(sample_data))
    assert _is_rejected(cipher, b"".join(chunks[:2] + chunks[3:]))


def test_reordering_chunks_is_detected(cipher, sample_data):
    chunks = split_chunks(cipher.encrypt(sample_data))
    assert _is_rejected(cipher, b"".join([chunks[1], chunks[0]] + chunks[2:]))


def test_duplicating_a_chunk_is_detected(cipher, sample_data):
    chunks = split_chunks(cipher.encrypt(sample_data))
    assert _is_rejected(cipher, b"".join(chunks[:1] + chunks))
    assert _is_rejected(cipher, b"".join(chunks + chunks[-2:]))


def test_splicing_a_chunk_from_another_file_is_detected(cipher, sample_data):
    chunks = split_chunks(cipher.encrypt(sample_data))
    other = split_chunks(cipher.encrypt(sample_data[::-1]))
    assert _is_rejected(cipher, b"".join([chunks[0], other[1]] + chunks[2:]))


def test_dropping_the_end_marker_chunk_is_detected(cipher, sample_data):
    chunks = split_chunks(cipher.encrypt(sample_data))
    assert len(chunks[-1]) < len(chunks[0]) // 2  # the last one is the (empty) end marker
    with pytest.raises(TruncatedError):
        cipher.decrypt(b"".join(chunks[:-1]))


def test_strict_mode_reads_current_files(cipher, sample_data):
    assert cipher.decrypt(cipher.encrypt(sample_data), allow_legacy=False) == sample_data


def test_current_file_header(cipher, sample_data):
    blob = cipher.encrypt(sample_data)
    for chunk in split_chunks(blob):
        words = struct.unpack("<8I", chunk[:META])
        assert words[0] == len(chunk) - META
        assert words[1] == cofferfile.CURRENT_FORMAT_VERSION
        # cipher suite: 1 for the AEAD ciphers which authenticate the header (tink)
        assert words[2] == (1 if cipher.name in ("tink", "aes", "fernet", "nacl") else 0)
        assert words[3:] == (0, 0, 0, 0, 0)       # reserved
    info = read_format_info(io.BytesIO(blob))
    assert info.is_current and info.chunks == len(split_chunks(blob))


def test_upgrading_the_version_word_of_a_legacy_chunk_is_detected(cipher):
    """Relabeling a legacy chunk as version 1 does not give valid data."""
    blob = bytearray(cipher.encrypt(b"x" * 100, format_version=0))
    blob[4:8] = struct.pack("<I", 1)
    assert _is_rejected(cipher, bytes(blob))


def test_unknown_format_version_is_refused_clearly(cipher):
    blob = bytearray(cipher.encrypt(b"x" * 100))
    blob[4:8] = struct.pack("<I", 99)
    with pytest.raises(cofferfile.UnsupportedVersionError, match="newer release"):
        cipher.decrypt(bytes(blob))


def test_unknown_cipher_suite_is_refused_clearly(cipher):
    blob = bytearray(cipher.encrypt(b"x" * 100))
    blob[8:12] = struct.pack("<I", 99)
    with pytest.raises(cofferfile.UnsupportedVersionError, match="cipher suite"):
        cipher.decrypt(bytes(blob))


def test_legacy_chunk_inside_a_current_stream_is_refused(cipher, sample_data):
    """After a current chunk, the stream is open: a legacy chunk (downgrade of
    one header) can not be accepted before the end marker."""
    chunks = split_chunks(cipher.encrypt(sample_data))
    bad = bytearray(chunks[1])
    bad[4:8] = struct.pack("<I", 0)
    assert _is_rejected(cipher, b"".join([chunks[0], bytes(bad)] + chunks[2:]),
        allow_legacy=True)


def test_several_streams_in_append_mode(cipher, tmp_path):
    path = tmp_path / "multi.enc"
    parts = [b"a" * 3000, b"", b"b" * 10, b"c" * 5000]
    with cipher.mod.open(path, "wb", chunk_size=1024, **cipher.key_kw) as f:
        f.write(parts[0])
    for part in parts[1:]:
        with cipher.mod.open(path, "ab", chunk_size=1024, **cipher.key_kw) as f:
            f.write(part)
    with cipher.mod.open(path, "rb", **cipher.key_kw) as f:
        assert f.read() == b"".join(parts)
    # a stream cut in the middle, followed by another one: detected
    chunks = split_chunks(path.read_bytes())
    with pytest.raises(IntegrityError):
        cipher.decrypt(b"".join(chunks[:2] + chunks[5:]))


def test_append_without_writing_adds_nothing(cipher, tmp_path):
    path = tmp_path / "x.enc"
    with cipher.mod.open(path, "wb", **cipher.key_kw) as f:
        f.write(b"data")
    size = path.stat().st_size
    with cipher.mod.open(path, "ab", **cipher.key_kw):
        pass
    assert path.stat().st_size == size


def test_empty_file_has_only_the_end_marker(cipher):
    blob = cipher.encrypt(b"")
    assert read_format_info(io.BytesIO(blob)).chunks == 1
    assert cipher.decrypt(blob) == b""


def test_read_in_small_pieces_and_seek_keep_the_checks(cipher, sample_data):
    blob = cipher.encrypt(sample_data)
    with cipher.mod.open(KeepBytesIO(blob), "rb", **cipher.key_kw) as f:
        out = b""
        while piece := f.read(777):
            out += piece
        assert out == sample_data
        f.seek(10)
        assert f.read(5) == sample_data[10:15]
        f.seek(0)
        assert f.read() == sample_data
    chunks = split_chunks(blob)
    with cipher.mod.open(KeepBytesIO(b"".join(chunks[:-1])), "rb", **cipher.key_kw) as f:
        with pytest.raises(TruncatedError):
            while f.read(777):
                pass
        with pytest.raises(TruncatedError):   # stays refused when asked again
            f.read(777)


def test_read_format_info_does_not_need_the_key_and_detects_truncation(cipher, sample_data):
    blob = cipher.encrypt(sample_data)
    assert read_format_info(io.BytesIO(blob)).chunks > 5
    with pytest.raises(TruncatedError):
        read_format_info(io.BytesIO(blob[:-3]))
    with pytest.raises(TruncatedError):
        read_format_info(io.BytesIO(blob + b"\x01\x02"))
    assert read_format_info(io.BytesIO(b"")).chunks == 0
    with pytest.raises(ValueError, match="too large"):
        read_format_info(io.BytesIO(struct.pack("<I", 0xFFFFFFFF) + os.urandom(28)))
