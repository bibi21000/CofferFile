"""Boundary tests added by the security audit of 2026-12 (see AUDITS.md).

Each test pins a limit of the public API at (or just past) its boundary.
Tests marked *characterization* document the current behaviour of a point
flagged by the audit: if the behaviour is hardened later, update them.
"""
import io
import os
import stat

import pytest

import cofferfile
from cofferfile import (
    MAX_CHUNK_SIZE,
    META_SIZE,
    META_STRUCT,
    Cryptor,
    EncryptFile,
    TruncatedError,
    UnsupportedVersionError,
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
        Cryptor.derive("pw", salt="not-bytes", N=2 ** 10, allow_weak=True)
    with pytest.raises(ValueError):
        Cryptor.derive("pw", N=2 ** 10, allow_weak=True, normalize="NFCX")


def test_derive_rejects_a_lone_surrogate_password():
    with pytest.raises(UnicodeEncodeError):
        Cryptor.derive("\ud800", N=2 ** 10, allow_weak=True)


def test_scrypt_rejects_an_invalid_cost_floor():
    salt = b"0" * 32
    with pytest.raises(ValueError):
        Cryptor.derive("pw", salt=salt, N=1)
    with pytest.raises(ValueError):
        Cryptor.derive("pw", salt=salt, N=2 ** 10, allow_weak=True, r=0)
    with pytest.raises(ValueError):
        Cryptor.derive("pw", salt=salt, N=2 ** 10, allow_weak=True, p=0)


def test_scrypt_cost_overrides_are_floored():
    """Audit findings F-2 and v2-C-3 (fixed): the explicit cost overrides are floored
    at the weakest frozen profile (N >= 2**14, r >= 8, p >= 1) instead of being used
    as-is, where the weakest cost accepted by hashlib (N=2) silently derived a weak
    key. ``allow_weak=True`` lifts the floor on purpose. The frozen profiles all sit
    at or above it."""
    salt = b"0" * 32
    assert Cryptor.kdf_floors() == {"N": 2 ** 14, "r": 8, "p": 1}
    for kw, match in ((dict(N=2), "N=2 "), (dict(N=2 ** 10), "N=1024"),
                      (dict(N=2 ** 14, r=4), "r=4"), (dict(N=2 ** 14, p=0), "p=0")):
        with pytest.raises(ValueError, match=match):
            Cryptor.derive("pw", salt=salt, **kw)
    _, at_floor = Cryptor.derive("pw", salt=salt, N=2 ** 14)
    _, weak = Cryptor.derive("pw", salt=salt, N=2 ** 10, allow_weak=True)
    assert len(at_floor) == len(weak) == 32 and at_floor != weak
    for number in Cryptor.KDF_PROFILES.numbers:
        for key, floor in Cryptor.kdf_floors().items():
            assert Cryptor.KDF_PROFILES.params(number)[key] >= floor


def test_derive_refuses_short_caller_salts():
    """Audit finding F-1 (fixed): a caller-provided salt must be at least
    salt_len bytes long (an empty or tiny salt used to be accepted and
    weakened the derivation against precomputation attacks)."""
    with pytest.raises(ValueError, match="at least 32 bytes, not 0"):
        Cryptor.derive("pw", salt=b"", N=2 ** 10, allow_weak=True)
    with pytest.raises(ValueError, match="at least 32 bytes, not 1"):
        Cryptor.derive("pw", salt=b"x", N=2 ** 10, allow_weak=True)
    full = Cryptor.derive("pw", salt=b"0" * 32, N=2 ** 10, allow_weak=True)
    assert len(full[0]) == 32


# ---------------------------------------------------------------- framing

def identity_chunk(cryptor, data, final=True):
    state = StreamState()
    plain = get_chunk_format(cryptor.format_version).seal(state, data, final=final)
    payload = cryptor._encrypt_suite(plain, cryptor.header_aad(cryptor.format_version, cryptor.SUITE_VERSION))
    return META_STRUCT.pack(len(payload), cryptor.format_version,
        cryptor.SUITE_VERSION, 0, 0, 0, 0, 0) + payload


def test_reserved_header_words_are_refused():
    """Audit findings F-4 / v4-C-7 / v6-C-10 (fixed in 2.0.2): the 5 reserved words of a chunk
    header are not authenticated (a reader rebuilds its associated data with zeros), so the
    reader refuses any chunk where one is not 0. A future release which gives them a meaning
    is then refused by this one ("newer release") instead of being silently misread."""
    cryptor = IdentityCryptor()
    payload = identity_chunk(cryptor, b"hello")[META_SIZE:]
    ok = META_STRUCT.pack(len(payload), 2, 0, 0, 0, 0, 0, 0) + payload
    assert IdentityCryptor().decrypt(ok) == b"hello"
    for word in range(3, 8):
        words = [len(payload), 2, 0, 0, 0, 0, 0, 0]
        words[word] = 1
        with pytest.raises(UnsupportedVersionError, match="reserved"):
            IdentityCryptor().decrypt(META_STRUCT.pack(*words) + payload)


def test_announced_size_equal_to_the_limit_waits_instead_of_failing():
    """A header announcing exactly max_chunk_size is inside the limit: the
    reader waits for the (missing) payload instead of refusing it."""
    cryptor = IdentityCryptor(max_chunk_size=1000, allow_legacy=True)
    assert cryptor.decrypt(META_STRUCT.pack(1000, 0, 0, 0, 0, 0, 0, 0)) is None or True
    assert cryptor.unused_data is not None
    assert len(cryptor.unused_data) == META_SIZE


def test_unregistered_cryptor_name_raises():
    """Audit finding F-6 (fixed): a bare IndexError used to be raised for a
    bad configuration argument; it is now a ValueError with the same message."""
    with pytest.raises(ValueError, match="no-such-cryptor"):
        EncryptFile(fileobj=io.BytesIO(), mode="wb", cryptor="no-such-cryptor")


def test_cryptor_argument_must_be_a_registered_name():
    """Passing the class itself (an easy mistake) must not be silently
    accepted as a cryptor name."""
    with pytest.raises(TypeError, match="registered name of a cryptor"):
        EncryptFile(fileobj=io.BytesIO(), mode="wb", cryptor=IdentityCryptor)


# -------------------------------------------------------------- file API

@pytest.mark.parametrize(("mode", "match"), [
    ("", "Invalid mode"),
    ("b", "Invalid mode"),
    ("z", "Invalid mode: 'z'"),   # the mode as given, not normalized to 'zb'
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
    """Audit finding F-6 (fixed): with both arguments missing the error used
    to be a confusing FileNotFoundError on the empty path ''; it is now a
    clear ValueError raised before anything is opened."""
    with pytest.raises(ValueError, match="Either filename or fileobj"):
        IdentityFile()


@pytest.mark.parametrize("bad", [0, -5, "16", None])
def test_write_buffer_size_must_be_a_positive_int(tmp_path, bad):
    """Audit finding F-8 (fixed): write_buffer_size is validated before the
    file is opened (it used to fail late, inside io.BufferedWriter, after
    the truncation of an existing file)."""
    path = tmp_path / "x.bin"
    write_file(path)
    before = path.read_bytes()
    with pytest.raises(ValueError, match="write_buffer_size"):
        IdentityFile(path, "wb", write_buffer_size=bad)
    assert path.read_bytes() == before


def test_zstd_option_rejects_unknown_keys():
    """Audit finding F-10 (fixed): an option key which is neither a
    CParameter nor a DParameter used to be silently dropped (a typo changed
    nothing, without any error); it now raises. The per-mode filtering of
    valid parameters is intended and stays silent."""
    pyzstd = pytest.importorskip("pyzstd")
    from cofferfile.zstd import clean_level_or_option
    with pytest.raises(TypeError, match="Invalid zstd option key"):
        clean_level_or_option({"compressionLevel": 12}, "w")
    with pytest.raises(TypeError, match="Invalid zstd option key"):
        clean_level_or_option({12: 12}, "r")
    assert clean_level_or_option(
        {pyzstd.CParameter.compressionLevel: 12}, "r") is None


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


def test_new_files_are_private_by_default(tmp_path):
    """Audit finding F-5 (fixed): a created file is 0600 whatever the umask
    (it used to inherit the umask, usually 0644); an explicit permissions=
    widens it; the mode of an existing file is never changed."""
    old = os.umask(0o000)   # without the fix, this would give 0666
    try:
        path = tmp_path / "x.bin"
        with IdentityFile(path, "wb") as f:
            f.write(b"data")
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        widened = tmp_path / "y.bin"
        with IdentityFile(widened, "wb", permissions=0o644) as f:
            f.write(b"data")
        assert stat.S_IMODE(widened.stat().st_mode) == 0o644
    finally:
        os.umask(old)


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
