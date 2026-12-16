"""Additional security, robustness, and branch-coverage tests (Audit v4.0)."""

import io
import os
import pytest

from cofferfile import (
    CHUNK_SIZE,
    MAX_CHUNK_SIZE,
    META_STRUCT,
    AbortOnErrorMixin,
    Cryptor,
    EncryptFile,
    _open_cls,
    _open_t,
    read_format_info,
)
from cofferfile.decorator import reify
from cofferfile.errors import (
    AuthenticationError,
    IntegrityError,
    LegacyFormatError,
    TruncatedError,
    UnsupportedVersionError,
    authentication_error,
)
from cofferfile.formats import (
    CHUNK_FORMATS,
    ChunkFormat,
    StreamState,
    V1ChunkFormat,
    get_chunk_format,
    register_chunk_format,
)
from cofferfile.kdf import KdfProfiles
from cofferfile.zstd import ZstdTarFile, clean_level_or_option

from .conftest import KeepBytesIO


class DummyCryptor(Cryptor):
    """Identity cryptor registered in-memory for testing core framing without external backends."""
    SUITE_VERSION = 1


@pytest.fixture(autouse=True)
def patch_dummy_cryptor(monkeypatch):
    monkeypatch.setattr(
        EncryptFile,
        "cryptor_factory",
        classmethod(lambda cls, name=None: DummyCryptor if name == "dummy" else []),
    )


def test_v4_c1_inter_stream_legacy_chunk_boundary():
    """Verify legacy v0 chunks between sealed v1 streams are blocked when allow_legacy=False."""
    buf = KeepBytesIO()
    with EncryptFile(fileobj=buf, mode="wb", cryptor="dummy", format_version=1) as f:
        f.write(b"stream-1")
    with EncryptFile(fileobj=buf, mode="ab", cryptor="dummy", format_version=0, verify_append=False) as f:
        f.write(b"injected-legacy")
    with EncryptFile(fileobj=buf, mode="ab", cryptor="dummy", format_version=1, verify_append=False) as f:
        f.write(b"stream-2")

    raw = buf.getvalue()
    info = read_format_info(io.BytesIO(raw))
    assert info.has_legacy is True
    assert info.is_current is False
    assert info.format_versions == (0, 1)

    # Default allow_legacy=True permits inter-stream legacy chunks
    with EncryptFile(fileobj=io.BytesIO(raw), mode="rb", cryptor="dummy", allow_legacy=True) as f:
        assert f.read() == b"stream-1injected-legacystream-2"

    # allow_legacy=False rejects the legacy chunk even between two valid v1 streams
    with pytest.raises(LegacyFormatError):
        with EncryptFile(fileobj=io.BytesIO(raw), mode="rb", cryptor="dummy", allow_legacy=False) as f:
            f.read()


def test_read_format_info_non_seekable_stream_branches():
    """Cover non-seekable branches in read_format_info (valid, truncated header, truncated payload, oversized)."""

    class NonSeekableReader(io.RawIOBase):
        def __init__(self, data):
            self._buf = io.BytesIO(data)

        def readable(self):
            return True

        def seekable(self):
            return False

        def read(self, n=-1):
            return self._buf.read(n)

    buf = KeepBytesIO()
    with EncryptFile(fileobj=buf, mode="wb", cryptor="dummy") as f:
        f.write(b"hello world")
    valid = buf.getvalue()

    info = read_format_info(NonSeekableReader(valid))
    assert info.chunks == 2
    assert info.is_current is True

    # Truncated inside header on non-seekable stream
    with pytest.raises(TruncatedError):
        read_format_info(NonSeekableReader(valid[:10]))

    # Truncated inside payload on non-seekable stream
    with pytest.raises(TruncatedError):
        read_format_info(NonSeekableReader(valid[:40]))

    # Oversized chunk header on non-seekable stream
    bad_header = META_STRUCT.pack(MAX_CHUNK_SIZE + 1, 1, 1, 0, 0, 0, 0, 0)
    with pytest.raises(ValueError, match="Encrypted chunk too large"):
        read_format_info(NonSeekableReader(bad_header))


def test_reader_readinto_peek_read1_and_negative_seek():
    """Cover readinto(), peek(), read1(), and negative SEEK_SET clamping in DecryptReader/EncryptFile."""
    payload = b"0123456789abcdefghijklmnopqrstuvwxyz" * 50
    buf = KeepBytesIO()
    with EncryptFile(fileobj=buf, mode="wb", cryptor="dummy", chunk_size=128) as f:
        f.write(payload)

    with EncryptFile(fileobj=io.BytesIO(buf.getvalue()), mode="rb", cryptor="dummy") as f:
        peeked = f.peek(5)
        assert len(peeked) >= 1
        assert f.tell() == 0

        first = f.read1(-1)
        assert len(first) > 0

        # Negative SEEK_SET clamps to 0 (matching gzip/bz2 semantics)
        assert f.seek(-25, io.SEEK_SET) == 0
        assert f.tell() == 0

        target = bytearray(len(payload))
        n = f.readinto(target)
        assert n == len(payload)
        assert bytes(target) == payload

        # Invalid whence raises ValueError. Through EncryptFile it is the
        # message of io.BufferedReader (stdlib) that is raised...
        with pytest.raises(ValueError, match="whence"):
            f.seek(0, 99)
        # ... the message of DecryptReader itself is seen on the raw reader.
        with pytest.raises(ValueError, match="Invalid value for whence"):
            f._buffer.raw.seek(0, 99)


def test_kdf_profiles_and_authentication_error_edge_cases():
    """Cover KdfProfiles validation, password buffer types, and authentication_error fallbacks."""
    with pytest.raises(ValueError, match="not defined"):
        KdfProfiles({1: {"N": 1024}}, default=2)

    profiles = KdfProfiles({1: {"N": 1024}}, default=1)
    with pytest.raises(UnsupportedVersionError):
        profiles.params(profile=["unhashable"])

    # bytearray and memoryview passwords + normalization
    salt, k1 = Cryptor.derive("e\u0301", normalize="NFC", allow_weak=True, N=1024)
    _, k2 = Cryptor.derive(bytearray("\u00e9".encode("utf-8")), salt=memoryview(salt), allow_weak=True, N=1024)
    assert k1 == k2

    with pytest.raises(TypeError):
        Cryptor.derive(12345)

    # Custom backend exception whose constructor requires 2 positional args (triggers fallback)
    class StrictBackendError(Exception):
        def __init__(self, code, detail):
            super().__init__(code, detail)

    wrapped = authentication_error(StrictBackendError(42, "bad tag"))
    assert isinstance(wrapped, AuthenticationError)
    assert isinstance(wrapped, StrictBackendError)

    # Exception with incompatible C layout (BaseException subclass with slots/layout)
    class CustomBase(BaseException):
        __slots__ = ("extra",)

    wrapped_base = authentication_error(CustomBase("fail"))
    assert isinstance(wrapped_base, AuthenticationError)


def test_formats_and_zstd_options_edge_cases(tmp_path):
    """Cover format registration validation, V1 flag checks, and ZstdTarFile option filtering."""
    from pyzstd import CParameter, DParameter

    with pytest.raises(ValueError, match="Invalid format version"):
        @register_chunk_format
        class NegativeFormat(ChunkFormat):
            version = -1

    with pytest.raises(ValueError, match="already registered"):
        @register_chunk_format
        class DuplicateFormat(ChunkFormat):
            version = 1

    # Unknown flags bit in V1ChunkFormat raises UnsupportedVersionError
    v1 = V1ChunkFormat()
    state = StreamState()
    bad_flag_plain = V1ChunkFormat.HEADER.pack(1, b"\x00" * 16, 0, 0x80)
    with pytest.raises(UnsupportedVersionError, match="Unknown chunk flags"):
        v1.unseal(state, bad_flag_plain)

    # Wrong version byte inside V1 payload raises IntegrityError
    bad_ver_plain = V1ChunkFormat.HEADER.pack(2, b"\x00" * 16, 0, 0x01)
    with pytest.raises(IntegrityError):
        v1.unseal(state, bad_ver_plain)
    with pytest.raises(IntegrityError):
        v1.is_final(bad_ver_plain)

    # clean_level_or_option filters mode-mismatched parameters to None and rejects invalid keys
    assert clean_level_or_option({DParameter.windowLogMax: 20}, mode="wb") is None
    assert clean_level_or_option({CParameter.compressionLevel: 3}, mode="rb") is None
    with pytest.raises(TypeError, match="Invalid zstd option key"):
        clean_level_or_option({"compressionLevel": 3}, mode="wb")

    # Corrupt zstd tar file closes inner zstd_file cleanly on TarFile init failure
    corrupt_path = tmp_path / "corrupt.tar.zst"
    corrupt_path.write_bytes(b"not-a-valid-zstd-frame")
    with pytest.raises(Exception):
        ZstdTarFile(str(corrupt_path), mode="r")


def test_open_helpers_and_reify_descriptor(tmp_path):
    """Cover _open_t, _open_cls, AbortOnErrorMixin without attr, and reify on class/instance."""
    p = tmp_path / "sample.txt"
    with _open_t(p, mode="wt", encoding="utf-8", cryptor="dummy") as f:
        f.write("bonjour")
    with _open_t(p, mode="rt", encoding="utf-8", cryptor="dummy") as f:
        assert f.read() == "bonjour"

    with pytest.raises(ValueError, match="Invalid mode"):
        _open_t(p, mode="rtb", cryptor="dummy")
    with pytest.raises(ValueError, match="not supported in binary mode"):
        _open_t(p, mode="rb", encoding="utf-8", cryptor="dummy")
    with pytest.raises(TypeError):
        _open_cls(12345, mode="rb", coffer_cls=EncryptFile, cryptor="dummy")

    # AbortOnErrorMixin with _encrypted_attr = None must not fail
    class BareAbort(AbortOnErrorMixin):
        pass

    BareAbort().abort()

    # reify descriptor invoked both on class and instance
    calls = []

    class Sample:
        @reify
        def computed(cls):
            calls.append(1)
            return 99

    assert Sample.computed == 99
    assert Sample().computed == 99
    assert len(calls) == 1
