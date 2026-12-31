"""The mechanisms which make the next format / cipher changes safe:
the chunk format registry and the cipher suite versions."""
import pytest

import cofferfile
from cofferfile import Cryptor, UnsupportedVersionError, formats
from cofferfile.formats import (
    CHUNK_FORMATS,
    CURRENT_FORMAT_VERSION,
    FORMAT_LEGACY,
    ChunkFormat,
    V1ChunkFormat,
    get_chunk_format,
    register_chunk_format,
)


@pytest.fixture
def restore_registry():
    before = dict(CHUNK_FORMATS)
    yield
    CHUNK_FORMATS.clear()
    CHUNK_FORMATS.update(before)


def _roundtrip(writer, reader, data=b"hello versions" * 100):
    blob = writer.crypt(data) + writer.finish(new_file=True)
    out = reader.decrypt(blob)
    reader.check_complete()
    return blob, out


# --------------------------------------------------------- format registry

def test_builtin_formats():
    assert sorted(CHUNK_FORMATS) == [0, 1, 2]
    assert FORMAT_LEGACY == 0
    assert CURRENT_FORMAT_VERSION == max(CHUNK_FORMATS)
    assert cofferfile.CURRENT_FORMAT_VERSION == CURRENT_FORMAT_VERSION
    assert isinstance(get_chunk_format(1), V1ChunkFormat)


def test_format_1_layout_is_frozen():
    """The authenticated header of format 1. Changing it breaks every v1 file."""
    assert V1ChunkFormat.HEADER.format == "<B16sQB"
    assert V1ChunkFormat.HEADER.size == 26
    assert V1ChunkFormat.FLAG_FINAL == 1


def test_unknown_format_is_refused():
    with pytest.raises(UnsupportedVersionError):
        get_chunk_format(42)
    with pytest.raises(UnsupportedVersionError):
        Cryptor(format_version=42)


def test_a_new_format_can_be_registered_and_old_ones_stay_readable(restore_registry):
    @register_chunk_format
    class Fake3(ChunkFormat):
        version = 3

        def seal(self, state, data, final=False):
            state.counter += 1
            return b"V3:" + data

        def unseal(self, state, plain):
            assert plain.startswith(b"V3:")
            return plain[3:]

        def needs_final(self, state, new_file):
            return False

    # written with the new format...
    writer, reader = Cryptor(format_version=3), Cryptor()
    blob, out = _roundtrip(writer, reader)
    assert out == b"hello versions" * 100
    assert blob[4:8] == (3).to_bytes(4, "little")
    # ... the same reader still reads formats 0 and 1
    for version in (0, 1):
        _, out = _roundtrip(Cryptor(format_version=version), Cryptor(allow_legacy=True))
        assert out == b"hello versions" * 100
    # and a mix in the same stream of bytes
    mixed = (Cryptor(format_version=0).crypt(b"A") + Cryptor(format_version=3).crypt(b"B")
        + Cryptor(format_version=1).crypt(b"C") + Cryptor(format_version=1).finish(new_file=True))
    reader = Cryptor(allow_legacy=True)
    # (the second v1 writer is another stream: its end marker is chunk 0, final)
    with pytest.raises(cofferfile.IntegrityError):
        reader.decrypt(mixed)


def test_register_rejects_duplicates_and_bad_versions(restore_registry):
    with pytest.raises(ValueError, match="already registered"):
        @register_chunk_format
        class Dup(ChunkFormat):
            version = 1
    with pytest.raises(ValueError):
        @register_chunk_format
        class Bad(ChunkFormat):
            version = -1


def test_default_writer_format_follows_current_version(restore_registry):
    assert Cryptor().format_version == CURRENT_FORMAT_VERSION
    assert Cryptor(format_version=0).format_version == 0


def test_legacy_stream_state_rules():
    state = formats.StreamState()
    legacy = get_chunk_format(0)
    assert legacy.unseal(state, b"abc") == b"abc"
    state.open = True
    with pytest.raises(cofferfile.IntegrityError):
        legacy.unseal(state, b"abc")


# ------------------------------------------------------------ cipher suites

class SuiteOne(Cryptor):
    """A cipher whose algorithm changed: suite 1 reverses the bytes, the old
    suite 0 (identity) is kept for the files already written."""

    SUITE_VERSION = 1

    def _encrypt(self, chunk):
        return chunk[::-1]

    def _decrypt(self, chunk):
        return chunk[::-1]

    def _decrypt_suite_0(self, chunk):
        return chunk


def test_suite_version_is_written_in_the_header():
    blob = SuiteOne().crypt(b"abc")
    assert blob[8:12] == (1).to_bytes(4, "little")
    assert Cryptor().crypt(b"abc")[8:12] == (0).to_bytes(4, "little")


def test_new_cipher_reads_files_of_the_old_suite():
    old_blob = Cryptor().crypt(b"written by the old suite") + Cryptor().finish(new_file=True)
    # (a different stream per Cryptor: use one writer for both parts)
    writer = Cryptor()
    old_blob = writer.crypt(b"written by the old suite") + writer.finish()
    reader = SuiteOne()
    assert reader.decrypt(old_blob) == b"written by the old suite"
    reader.check_complete()


def test_new_cipher_roundtrip_with_its_own_suite():
    writer = SuiteOne()
    blob = writer.crypt(b"new data") + writer.finish()
    assert b"new data" not in blob          # it is "encrypted" (reversed)
    assert SuiteOne().decrypt(blob) == b"new data"


def test_old_release_refuses_a_newer_suite_clearly():
    writer = SuiteOne()
    blob = writer.crypt(b"new data") + writer.finish()
    with pytest.raises(UnsupportedVersionError, match="newer release"):
        Cryptor().decrypt(blob)


def test_real_ciphers_declare_their_suite():
    for module, cls in (("aesfile", "AesCryptor"), ("fernetfile", "FernetCryptor"),
            ("naclfile", "NaclCryptor"), ("tinkfile", "TinkCryptor")):
        try:
            mod = pytest.importorskip(module)
        except Exception:
            continue
        assert isinstance(getattr(mod, cls).SUITE_VERSION, int)
        # tink, aes, fernet, nacl: suite 1 authenticates the header (AAD); the others are unchanged since format 0
        expected = 1 if module in ("tinkfile", "aesfile", "fernetfile", "naclfile") else 0
        assert getattr(mod, cls).SUITE_VERSION == expected
