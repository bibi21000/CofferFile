"""Regression tests for finding v2-C-1: suite-0 downgrade of Fernet / NaCl chunks.

Fernet and NaCl bind the chunk header with a *copy* of it in front of the data.
The suite-0 path used not to know that copy, so a file whose format and suite
words were both rewritten to 0 was accepted as a legacy file.
``Cryptor._refuse_header_copy`` closes that door without touching the format:
nothing which is written changes, and every genuine suite-0 chunk still reads
(the golden files of ``test_compat_legacy.py`` cover the files of the original
releases).
"""
import pytest

from cofferfile import META_STRUCT, AuthenticationError, Cryptor, IntegrityError

from .conftest import split_chunks
from .test_audit_boundaries import CS, PAYLOAD, rewrite_headers


class _Suite1(Cryptor):
    """No cipher: only the guard is under test."""
    SUITE_VERSION = 1
    AAD_SUITE = 1


class _NoAad(Cryptor):
    """A cipher without header authentication (AAD_SUITE is None)."""


def _copy(fmt, suite, size=0, reserved=(0, 0, 0, 0, 0)):
    return META_STRUCT.pack(size, fmt, suite, *reserved)


@pytest.mark.parametrize("fmt", [0, 1])
def test_a_header_copy_is_refused(fmt):
    plain = _copy(fmt, 1) + b"data"
    with pytest.raises(AuthenticationError):
        _Suite1()._refuse_header_copy(plain)


def test_a_future_suite_header_copy_is_refused():
    with pytest.raises(AuthenticationError):
        _Suite1()._refuse_header_copy(_copy(1, 7) + b"data")


def test_the_refusal_is_an_integrity_error():
    with pytest.raises(IntegrityError):
        _Suite1()._refuse_header_copy(_copy(1, 1))


@pytest.mark.parametrize("plain", [
    b"",
    b"short",
    b"x" * 31,                                   # one byte too short for a header
    b"\x01" + bytes(range(16)) + b"\x00" * 40,  # a format-1 inner header (suite 0 file)
    _copy(1, 0),                                 # suite 0 is not a "binding" suite
    _copy(1, 1, size=1),                         # a real size: not a copy (copies have size 0)
    _copy(1, 1, reserved=(0, 0, 0, 0, 1)),       # reserved words are always 0 in a copy
    bytes(range(100)),
])
def test_genuine_suite_0_plaintexts_are_accepted(plain):
    assert _Suite1()._refuse_header_copy(plain) == plain


def test_a_cipher_without_header_authentication_never_refuses():
    plain = _copy(1, 1) + b"data"
    assert _NoAad()._refuse_header_copy(plain) == plain


def test_the_guard_leaves_the_written_bytes_alone(cipher):
    """The fix is on the reading side only: a round trip is unchanged."""
    blob = cipher.encrypt(PAYLOAD, chunk_size=CS)
    assert cipher.decrypt(blob) == PAYLOAD


def test_forged_00_header_is_refused_with_an_authentication_error(cipher):
    """All ciphers, with and without allow_legacy, raise the same family of error."""
    forged = rewrite_headers(cipher.encrypt(PAYLOAD, chunk_size=CS), 0, 0)
    with pytest.raises(AuthenticationError):
        cipher.decrypt(forged, allow_legacy=True)
    chunks = split_chunks(forged)
    with pytest.raises(AuthenticationError):
        cipher.decrypt(b"".join(chunks[:1] + chunks[2:-1]), allow_legacy=True)


def test_a_file_written_with_format_version_0_is_still_readable(cipher):
    """format_version=0 chunks of suite 1 carry a header copy with format word 0:
    they are read through the suite-1 path (checked header), not refused."""
    blob = cipher.encrypt(PAYLOAD, chunk_size=CS, format_version=0)
    assert cipher.decrypt(blob, allow_legacy=True) == PAYLOAD
