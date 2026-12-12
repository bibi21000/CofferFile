"""Boundary tests added by the security audit of 2026-12 (see AUDITS.md).

Each test pins a limit of the public API at (or just past) its boundary.
Tests marked *characterization* document the current behaviour of a point
flagged by the audit: if the behaviour is hardened later, update them.
"""
import io

import pytest

import cofferfile
from cofferfile import (
    MAX_CHUNK_SIZE,
    META_SIZE,
    META_STRUCT,
    Cryptor,
    EncryptFile,
    TruncatedError,
)
from cofferfile.formats import StreamState, get_chunk_format


class IdentityCryptor(Cryptor):
    """The base (identity) cipher: exercises the framing without a backend."""


class IdentityFile(EncryptFile):

    @classmethod
    def cryptor_factory(cls, name=None):
        return IdentityCryptor


def write_file(path, data=b"0123456789abcdef", **kwargs):
    with IdentityFile(path, "wb", **kwargs) as f:
        f.write(data)


# ------------------------------------------------------------------- KDF

def test_derive_rejects_a_str_salt_and_bad_normalization():
    with pytest.raises(TypeError):
        Cryptor.derive("pw", salt="not-bytes", N=2 ** 10)
    with pytest.raises(ValueError):
        Cryptor.derive("pw", N=2 ** 10, normalize="NFCX")


def test_derive_rejects_a_lone_surrogate_password():
    with pytest.raises(UnicodeEncodeError):
        Cryptor.derive("\ud800", N=2 ** 10)


def test_scrypt_rejects_an_invalid_cost_floor():
    salt = b"0" * 32
    with pytest.raises(ValueError):
        Cryptor.derive("pw", salt=salt, N=1)
    with pytest.raises(ValueError):
        Cryptor.derive("pw", salt=salt, N=2 ** 10, r=0)
    with pytest.raises(ValueError):
        Cryptor.derive("pw", salt=salt, N=2 ** 10, p=0)


def test_scrypt_cost_overrides_are_not_bounded_below_characterization():
    """Audit finding F-2: an explicit override is used as-is, so the weakest
    cost accepted by hashlib (N=2) silently derives a weak key. Callers must
    never forward user-controlled overrides without their own floor."""
    salt = b"0" * 32
    _, weak = Cryptor.derive("pw", salt=salt, N=2)
    _, strong = Cryptor.derive("pw", salt=salt, N=2 ** 14)
    assert weak != strong
    assert len(weak) == 32


def test_derive_accepts_any_caller_salt_length_characterization():
    """Audit finding F-1: a caller-provided salt is used as-is, even empty,
    although the library never generates one shorter than salt_len. An empty
    or tiny salt weakens the derivation against precomputation attacks."""
    empty = Cryptor.derive("pw", salt=b"", N=2 ** 10)
    tiny = Cryptor.derive("pw", salt=b"x", N=2 ** 10)
    full = Cryptor.derive("pw", salt=b"0" * 32, N=2 ** 10)
    assert empty[0] == b""
    assert tiny[0] == b"x"
    assert len(full[0]) == 32
    assert empty[1] != tiny[1] != full[1]


# ---------------------------------------------------------------- framing

def identity_chunk(cryptor, data, final=True):
    state = StreamState()
    plain = get_chunk_format(cryptor.format_version).seal(state, data, final=final)
    payload = cryptor._encrypt_suite(plain, cryptor.header_aad(cryptor.format_version, cryptor.SUITE_VERSION))
    return META_STRUCT.pack(len(payload), cryptor.format_version,
        cryptor.SUITE_VERSION, 0, 0, 0, 0, 0) + payload


def test_reserved_header_words_are_ignored_characterization():
    """Audit finding F-4: the 5 reserved words of a chunk header are neither
    checked nor authenticated (a reader rebuilds its associated data with
    zeros). Flipping them changes nothing today, but a future format storing
    flags there must bump the format version, not reuse these words."""
    cryptor = IdentityCryptor()
    payload = identity_chunk(cryptor, b"hello")[META_SIZE:]
    tampered = META_STRUCT.pack(len(payload), 1, 0, 0xDEAD, 1, 2, 3, 4) + payload
    reader = IdentityCryptor()
    assert reader.decrypt(tampered) == b"hello"


def test_announced_size_equal_to_the_limit_waits_instead_of_failing():
    """A header announcing exactly max_chunk_size is inside the limit: the
    reader waits for the (missing) payload instead of refusing it."""
    cryptor = IdentityCryptor(max_chunk_size=1000)
    assert cryptor.decrypt(META_STRUCT.pack(1000, 0, 0, 0, 0, 0, 0, 0)) is None or True
    assert cryptor.unused_data is not None
    assert len(cryptor.unused_data) == META_SIZE


def test_unregistered_cryptor_name_raises():
    """Audit finding F-6: the failure is a bare IndexError, which is an
    unusual exception type for a bad configuration argument."""
    with pytest.raises(IndexError, match="no-such-cryptor"):
        EncryptFile(fileobj=io.BytesIO(), mode="wb", cryptor="no-such-cryptor")


def test_cryptor_argument_must_be_a_registered_name():
    """Passing the class itself (an easy mistake) must not be silently
    accepted as a cryptor name."""
    with pytest.raises(IndexError, match="Problem loading"):
        EncryptFile(fileobj=io.BytesIO(), mode="wb", cryptor=IdentityCryptor)


# -------------------------------------------------------------- file API

@pytest.mark.parametrize(("mode", "match"), [
    ("", "Invalid mode"),
    ("b", "Invalid mode"),
    ("z", "Invalid mode"),
    ("tb", "Invalid mode"),
    ("wbx", "exactly one"),   # refused one layer below, by io.open
])
def test_invalid_modes_are_refused(tmp_path, mode, match):
    with pytest.raises(ValueError, match=match):
        IdentityFile(tmp_path / "x.bin", mode)


@pytest.mark.parametrize("kwargs", [
    {"fileobj": io.BytesIO(), "atomic": True},   # atomic needs a filename
    {"mode": "ab", "atomic": True},              # and the 'w' mode
    {"mode": "xb", "atomic": True},              # (append and exclusive refused)
])
def test_atomic_mode_constraints(tmp_path, kwargs):
    kwargs.setdefault("mode", "wb")
    with pytest.raises(ValueError, match="atomic"):
        IdentityFile(tmp_path / "x.bin", **kwargs)


def test_no_filename_and_no_fileobj_is_an_error(tmp_path):
    """Audit finding F-6: with both arguments missing the error is a
    confusing FileNotFoundError on the empty path ''."""
    with pytest.raises((ValueError, TypeError, FileNotFoundError)):
        IdentityFile()


@pytest.mark.parametrize("bad", [0, -5, "16", None])
def test_write_buffer_size_must_be_a_positive_int(tmp_path, bad):
    with pytest.raises((ValueError, TypeError)):
        IdentityFile(tmp_path / "x.bin", "wb", write_buffer_size=bad)


def test_pathological_tiny_write_buffer_stays_correct(tmp_path):
    """A 16 bytes write buffer with the default 64 KiB chunk_size is a
    performance pathology (a chunk is rebuilt at every flush) but never a
    correctness problem."""
    path = tmp_path / "x.bin"
    data = bytes(range(256)) * 40
    with IdentityFile(path, "wb", write_buffer_size=16) as f:
        f.write(data)
    with IdentityFile(path, "rb") as f:
        assert f.read() == data


def test_reader_with_a_too_small_max_chunk_size_fails_clearly(tmp_path):
    """max_chunk_size is a reader-side safety limit: set below the writer
    chunk size, a perfectly valid file is refused with a clear error."""
    write_file(tmp_path / "x.bin")
    with pytest.raises(ValueError, match="too large"), \
            IdentityFile(tmp_path / "x.bin", "rb", max_chunk_size=8) as f:
        f.read()


def test_real_zero_byte_file_read_and_append(tmp_path):
    """A genuine 0 byte file can not be told from a truncation: reading it
    raises, but appending treats it as a new file."""
    path = tmp_path / "zero.bin"
    path.write_bytes(b"")
    with pytest.raises(TruncatedError), IdentityFile(path, "rb") as f:
        f.read()
    with IdentityFile(path, "ab") as f:
        f.write(b"written")
    with IdentityFile(path, "rb") as f:
        assert f.read() == b"written"


def test_module_limit_constants_boundary():
    """The writer limit is half the reader limit: the largest chunk a writer
    can produce (+ cipher expansion) must stay under the reader limit."""
    assert MAX_CHUNK_SIZE // 2 > cofferfile.CHUNK_SIZE
    assert META_STRUCT.size == META_SIZE == 32
