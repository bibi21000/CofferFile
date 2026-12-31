"""The header of a chunk (format version, cipher suite) is authenticated as
associated data by the AEAD ciphers: it can not be rewritten to downgrade a
chunk to the legacy format and skip the checks of the sequence."""
import hashlib
import hmac
import io
import struct

import pytest
from cofferfile import UnsupportedVersionError

import cofferfile
from cofferfile import (
    META_SIZE,
    AuthenticationError,
    Cryptor,
    IntegrityError,
)

KEY = b"k" * 32
TAG = 16


class ToyAead(Cryptor):
    """Not secret (no encryption), but a real MAC over aad + data: enough to
    test the mechanism without any backend."""
    SUITE_VERSION = 1
    AAD_SUITE = 1

    def auth_errors(self):
        return (ValueError,)

    @staticmethod
    def _tag(aad, data):
        return hmac.new(KEY, struct.pack("<I", len(aad)) + aad + data, hashlib.sha256).digest()[:TAG]

    def _encrypt(self, chunk):  # suite 0: no associated data
        return chunk + self._tag(b"", chunk)

    def _decrypt(self, chunk):
        data, tag = chunk[:-TAG], chunk[-TAG:]
        if not hmac.compare_digest(tag, self._tag(b"", data)):
            raise ValueError("bad tag")
        return data

    _decrypt_suite_0 = _decrypt

    def _encrypt_aad(self, chunk, aad):
        return chunk + self._tag(aad, chunk)

    def _decrypt_aad(self, chunk, aad):
        data, tag = chunk[:-TAG], chunk[-TAG:]
        if not hmac.compare_digest(tag, self._tag(aad, data)):
            raise ValueError("bad tag")
        return data


class Suite0(ToyAead):
    """What the cipher was before it had associated data."""
    SUITE_VERSION = 0
    AAD_SUITE = None


def _write(cls=ToyAead, data=b"x" * 250, chunk_size=100, **kw):
    w = cls(chunk_size=chunk_size, **kw)
    return w.crypt(data) + w.finish(new_file=True)


def _chunks(blob):
    pos, out = 0, []
    while pos < len(blob):
        size = struct.unpack_from("<I", blob, pos)[0]
        out.append(blob[pos:pos + META_SIZE + size])
        pos += META_SIZE + size
    return out


def _set_header(chunk, format_version=None, suite=None):
    head = list(cofferfile.META_STRUCT.unpack(chunk[:META_SIZE]))
    if format_version is not None:
        head[1] = format_version
    if suite is not None:
        head[2] = suite
    return cofferfile.META_STRUCT.pack(*head) + chunk[META_SIZE:]


def _read(blob, **kw):
    r = ToyAead(**kw)
    out = r.decrypt(blob)
    r.check_complete()
    return out


def test_header_aad_is_the_header_without_the_size():
    aad = Cryptor.header_aad(1, 2)
    assert len(aad) == META_SIZE
    assert aad == struct.pack("<8I", 0, 1, 2, 0, 0, 0, 0, 0)


def test_roundtrip():
    assert _read(_write()) == b"x" * 250


def test_downgrade_of_every_header_to_legacy_is_detected():
    """The attack: v1 chunks relabelled legacy (format 0) so that the
    sequence checks (and the end marker) are bypassed."""
    chunks = [_set_header(c, format_version=0) for c in _chunks(_write())]
    with pytest.raises(AuthenticationError):
        _read(b"".join(chunks), allow_legacy=True)


def test_removed_chunk_with_downgraded_headers_is_detected():
    chunks = _chunks(_write())
    del chunks[1]
    blob = b"".join(_set_header(c, format_version=0) for c in chunks)
    with pytest.raises(AuthenticationError):
        _read(blob, allow_legacy=True)
    # and, as before, without the downgrade the sequence check catches it
    with pytest.raises(IntegrityError):
        _read(b"".join(chunks), allow_legacy=True)


def test_reordered_chunks_with_downgraded_headers_is_detected():
    chunks = _chunks(_write())
    chunks[0], chunks[1] = chunks[1], chunks[0]
    blob = b"".join(_set_header(c, format_version=0) for c in chunks)
    with pytest.raises(AuthenticationError):
        _read(blob, allow_legacy=True)


def test_suite_downgrade_is_detected():
    """Relabelling the suite as 0 (no associated data) does not work either:
    the data was authenticated with the header."""
    chunks = [_set_header(c, suite=0) for c in _chunks(_write())]
    with pytest.raises(AuthenticationError):
        _read(b"".join(chunks))


def test_authentication_error_is_also_the_backend_error():
    chunks = [_set_header(c, format_version=0) for c in _chunks(_write())]
    with pytest.raises(ValueError):
        _read(b"".join(chunks))


def test_modified_size_is_detected():
    chunk = _chunks(_write())[0]
    longer = struct.pack("<I", len(chunk) - META_SIZE + 1) + chunk[4:] + b"\0"
    with pytest.raises(AuthenticationError):
        _read(longer)


def test_legacy_format_written_on_purpose_still_reads():
    """format_version=0 is a choice of the writer (compat with an old
    reader): the header is bound too, the file reads back."""
    blob = _write(format_version=0)
    assert _read(blob, allow_legacy=True) == b"x" * 250
    # but the header of such a file can not be turned into a v1 one
    chunks = [_set_header(c, format_version=1) for c in _chunks(blob)]
    with pytest.raises(AuthenticationError):
        _read(b"".join(chunks), allow_legacy=True)


def test_files_written_before_the_aad_suite_are_still_readable():
    """Suite 0 files (no associated data) are read by the new cipher."""
    assert _read(_write(Suite0)) == b"x" * 250


def test_old_suite_header_is_not_authenticated_but_payload_version_is():
    """Known limit: nothing binds the header of a suite 0 chunk, but the copy of
    the version inside the v1 payload still rejects a relabelled chunk."""
    chunks = [_set_header(c, format_version=0) for c in _chunks(_write(Suite0))]
    # Relabelled legacy: not an authentication error (no AAD), the sequence is
    # simply no longer checked, and the payload keeps its v1 prefix.
    out = ToyAead(allow_legacy=True).decrypt(b"".join(chunks))
    assert out != b"x" * 250


def test_verify_tail_authenticates_the_header():
    blob = _write()
    last = _chunks(blob)
    tampered = b"".join(last[:-1]) + _set_header(last[-1], format_version=0)
    with pytest.raises((AuthenticationError, UnsupportedVersionError)):
        ToyAead(allow_legacy=True).verify_tail(io.BytesIO(tampered))
    assert ToyAead().verify_tail(io.BytesIO(blob)) == len(last)


def test_cipher_without_associated_data_is_unchanged():
    """AAD_SUITE None: the aad is ignored, nothing changes for Fernet-like ciphers."""
    class Plain(Cryptor):
        def _encrypt(self, chunk):
            return chunk[::-1]

        def _decrypt(self, chunk):
            return chunk[::-1]

    w = Plain(chunk_size=100)
    blob = w.crypt(b"abc" * 100) + w.finish(new_file=True)
    r = Plain()
    assert r.decrypt(blob) == b"abc" * 100


def test_base_class_has_no_associated_data_support():
    with pytest.raises(NotImplementedError):
        Cryptor()._encrypt_aad(b"x", b"aad")
    with pytest.raises(NotImplementedError):
        Cryptor()._decrypt_aad(b"x", b"aad")
