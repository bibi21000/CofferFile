"""Confidentiality and integrity properties, for every cipher."""
import io
import logging
import os
import struct

import pytest

import cofferfile
from cofferfile import UnsupportedVersionError

from .conftest import KeepBytesIO, split_chunks

META = cofferfile.META_SIZE


def test_roundtrip(cipher, sample_data):
    assert cipher.decrypt(cipher.encrypt(sample_data)) == sample_data


def test_empty_content_roundtrip_and_zero_byte_file(cipher):
    """Writing nothing used to give a 0 byte file that could not be read back.
    A real 0 byte file is still refused : it can not be told from a truncation."""
    blob = cipher.encrypt(b"")
    assert len(blob) > 0
    assert cipher.decrypt(blob) == b""
    with pytest.raises(EOFError):
        cipher.decrypt(b"")


def test_end_of_stream_chunk_is_a_plain_chunk_for_the_framing_code():
    writer = cofferfile.Cryptor()
    blob = writer.finish(new_file=True)
    assert len(blob) > cofferfile.META_SIZE        # header + the authenticated header
    reader = cofferfile.Cryptor()
    assert reader.decrypt(blob) in (None, b"")
    reader.check_complete()


def test_roundtrip_empty_and_boundaries(cipher):
    for n in (0, 1, 1023, 1024, 1025, 2048):
        data = os.urandom(n)
        assert cipher.decrypt(cipher.encrypt(data, chunk_size=1024)) == data


def test_roundtrip_text_mode(cipher, tmp_path):
    path = tmp_path / "t.enc"
    text = "héllo wörld ✓\n" * 200
    with cipher.mod.open(path, "wt", encoding="utf-8", **cipher.key_kw) as f:
        f.write(text)
    with cipher.mod.open(path, "rt", encoding="utf-8", **cipher.key_kw) as f:
        assert f.read() == text


def test_append_mode_concatenates_streams(cipher, tmp_path):
    path = tmp_path / "a.enc"
    with cipher.mod.open(path, "wb", **cipher.key_kw) as f:
        f.write(b"first;")
    with cipher.mod.open(path, "ab", **cipher.key_kw) as f:
        f.write(b"second")
    with cipher.mod.open(path, "rb", **cipher.key_kw) as f:
        assert f.read() == b"first;second"


def test_plaintext_not_in_ciphertext(cipher):
    secret = b"TOP-SECRET-MARKER-0123456789" * 50
    assert b"TOP-SECRET-MARKER" not in cipher.encrypt(secret)


def test_encryption_is_randomized(cipher):
    """Same plaintext, same key : different ciphertexts (fresh nonce/IV)."""
    data = b"A" * 4096
    assert cipher.encrypt(data) != cipher.encrypt(data)


def test_identical_plaintext_chunks_give_different_ciphertext_chunks(cipher):
    """No ECB-like leak : repeated blocks must not be visible."""
    chunks = split_chunks(cipher.encrypt(b"B" * 8192, chunk_size=1024))
    payloads = [c[META:] for c in chunks]
    assert len(payloads) >= 8
    assert len(set(payloads)) == len(payloads)


# ---------------------------------------------------------------- wrong keys

def test_wrong_key_is_rejected(cipher, sample_data):
    from . import conftest
    blob = cipher.encrypt(sample_data)
    other = {cipher.key_arg: conftest.make_key(cipher.name)}
    with pytest.raises(Exception) as exc:  # exception type depends on the backend
        with cipher.mod.open(KeepBytesIO(blob), "rb", **other) as f:
            f.read()
    assert not isinstance(exc.value, (EOFError, KeyboardInterrupt))


def test_missing_key_is_rejected(cipher):
    with pytest.raises(ValueError):
        cipher.mod.open(KeepBytesIO(b""), "rb", **{cipher.key_arg: None})
    with pytest.raises(ValueError):
        cipher.mod.open(KeepBytesIO(), "wb", **{cipher.key_arg: None})


# ----------------------------------------------------------------- tampering

def test_bitflip_in_any_chunk_is_detected(cipher, sample_data):
    blob = cipher.encrypt(sample_data)
    chunks = split_chunks(blob)
    assert len(chunks) > 5
    for index, chunk in enumerate(chunks):
        # flip one bit in the first, the middle and the last byte of the payload
        for offset in (META, META + (len(chunk) - META) // 2, len(chunk) - 1):
            bad = bytearray(blob)
            bad[sum(len(c) for c in chunks[:index]) + offset] ^= 0x01
            with pytest.raises(Exception):  # noqa: B017 (backend specific)
                cipher.decrypt(bytes(bad))


def test_tampered_chunk_header_is_detected(cipher, sample_data):
    """The size is not authenticated, but lying about it must never give data."""
    blob = bytearray(cipher.encrypt(sample_data))
    first = len(split_chunks(bytes(blob))[0]) - META
    for lie in (first - 1, first + 1, first + 100, 0, 1):
        bad = bytearray(blob)
        bad[0:4] = struct.pack("<I", lie)
        with pytest.raises(Exception):  # noqa: B017
            cipher.decrypt(bytes(bad))


def test_zero_size_chunk_is_rejected_without_hanging(cipher):
    junk = struct.pack("<I", 0) + b"\0" * (META - 4)
    with pytest.raises(Exception):  # noqa: B017
        cipher.decrypt(junk * 3)


def test_truncated_inside_a_chunk_is_detected(cipher, sample_data):
    blob = cipher.encrypt(sample_data)
    for cut in (1, 3, META - 1, META + 1, len(blob) // 2 + 3, len(blob) - 1):
        with pytest.raises(Exception):  # noqa: B017
            cipher.decrypt(blob[:cut])


def test_trailing_garbage_is_not_silently_accepted(cipher, sample_data):
    blob = cipher.encrypt(sample_data)
    for junk in (b"\x01", os.urandom(META - 1), b"\0" * 64, os.urandom(300)):
        with pytest.raises(Exception):  # noqa: B017
            cipher.decrypt(blob + junk)


def test_reserved_header_words_are_written_as_zero_and_refused_otherwise(cipher, sample_data):
    """Words 3 to 7 of the header are reserved for later: written as 0. No cipher
    authenticates them, so the reader refuses a chunk where one is not 0 (2.0.2,
    audit v6-C-10): a release which gives them a meaning is refused by this one
    instead of being silently misread."""
    blob = bytearray(cipher.encrypt(sample_data, chunk_size=1024))
    assert cipher.decrypt(bytes(blob)) == sample_data
    positions, pos = [], 0
    while pos < len(blob):
        size = struct.unpack("<I", blob[pos:pos + 4])[0]
        assert bytes(blob[pos + 12:pos + META]) == b"\0" * (META - 12)
        positions.append(pos)
        pos += META + size
    for word in range(3, 8):
        for target in (positions[0], positions[-1]):      # first and last chunk
            mutated = bytearray(blob)
            mutated[target + 4 * word] = 1
            with pytest.raises(UnsupportedVersionError):
                cipher.decrypt(bytes(mutated))


# ------------------------------------------------------------ keys and logs

def test_key_never_appears_in_repr_or_logs(cipher, sample_data, caplog):
    key = cipher.key_kw[cipher.key_arg]
    needle = key if isinstance(key, bytes) else key.encode()
    caplog.set_level(logging.DEBUG)
    buf = KeepBytesIO()
    with cipher.mod.open(buf, "wb", chunk_size=1024, **cipher.key_kw) as f:
        assert needle.decode(errors="ignore") not in repr(f)
        f.write(sample_data)
    assert needle.decode(errors="ignore") not in caplog.text


@pytest.mark.parametrize("bad_key", [b"SENTINEL-KEY-MATERIAL", "SENTINEL-KEY-MATERIAL"])
def test_invalid_key_error_does_not_echo_the_key(cipher, bad_key):
    with pytest.raises(Exception) as exc:  # noqa: B017
        cipher.mod.open(io.BytesIO(), "wb", **{cipher.key_arg: bad_key})
    assert "SENTINEL-KEY-MATERIAL" not in str(exc.value)


# ------------------------------------------------------------------ plugins

def test_cryptor_factory(cipher):
    cls = cofferfile.EncryptFile.cryptor_factory(cipher.name)
    assert issubclass(cls, cofferfile.Cryptor)
    with pytest.raises(ValueError):
        cofferfile.EncryptFile.cryptor_factory("does-not-exist")
