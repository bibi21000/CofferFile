# ruff: noqa: SIM117, SIM115, C408
"""Fixes 4 to 8 of the audit: verify(), AuthenticationError, safe tar extraction,
permissions / nofollow, small robustness points."""
import io
import os
import tarfile
import unicodedata

import pytest

import cofferfile
from cofferfile import (
    AuthenticationError,
    EncryptFile,
    IntegrityError,
    UnsafeExtractionError,
    _make_safe_extraction_mixin,
    _open_t,
)

from .conftest import KEY_ARG, KeepBytesIO, make_key

DATA = b"".join(b"%06d-line\n" % i for i in range(400))


def _open(cipher, target, mode, chunk_size=1024, **extra):
    return _open_t(target, mode, chunk_size=chunk_size, cryptor=cipher.name,
        **cipher.key_kw, **extra)


def _flip(blob, offset):
    bad = bytearray(blob)
    bad[offset] ^= 1
    return bytes(bad)


# ------------------------------------------------- 4 : verify()

def test_verify_returns_size_and_rewinds(cipher):
    blob = cipher.encrypt(DATA, chunk_size=1024)
    with cipher.mod.open(KeepBytesIO(blob), "rb", **cipher.key_kw) as f:
        f.read(10)
        assert f.verify() == len(DATA)
        assert f.tell() == 0
        assert f.read() == DATA


def test_verify_detects_truncation(cipher):
    blob = cipher.encrypt(DATA, chunk_size=1024)
    cut = blob[:len(blob) // 2]
    with cipher.mod.open(KeepBytesIO(cut), "rb", **cipher.key_kw) as f:
        with pytest.raises(IntegrityError):
            f.verify()


def test_verify_detects_modification(cipher):
    blob = cipher.encrypt(DATA, chunk_size=1024)
    with cipher.mod.open(KeepBytesIO(_flip(blob, 100)), "rb", **cipher.key_kw) as f:
        with pytest.raises(AuthenticationError):
            f.verify()


def test_verify_needs_read_mode_and_seekable(cipher):
    with cipher.mod.open(KeepBytesIO(), "wb", **cipher.key_kw) as f:
        with pytest.raises(io.UnsupportedOperation):
            f.verify()
    blob = cipher.encrypt(b"abc")

    class Pipe(io.RawIOBase):
        def __init__(self, data):
            self._b = io.BytesIO(data)

        def readable(self):
            return True

        def seekable(self):
            return False

        def readinto(self, buf):
            return self._b.readinto(buf)

    with cipher.mod.open(io.BufferedReader(Pipe(blob)), "rb", **cipher.key_kw) as f:
        with pytest.raises(io.UnsupportedOperation):
            f.verify()


# ------------------------------------------------- 6 : AuthenticationError

def test_tampered_chunk_raises_authentication_error(cipher):
    blob = cipher.encrypt(DATA, chunk_size=1024)
    with pytest.raises(AuthenticationError) as exc:
        cipher.decrypt(_flip(blob, 100))
    err = exc.value
    assert isinstance(err, IntegrityError)
    assert err.__cause__ is not None, "the backend error is chained"
    assert isinstance(err, type(err.__cause__)), "old `except BackendError` clauses still work"
    assert str(err)


def test_wrong_key_raises_authentication_error(cipher):
    blob = cipher.encrypt(DATA)
    other = {KEY_ARG[cipher.name]: make_key(cipher.name)}
    with pytest.raises(AuthenticationError):
        with _open_t(KeepBytesIO(blob), "rb", cryptor=cipher.name, **other) as f:
            f.read()


def test_authentication_error_wrapper_is_robust():
    from cofferfile.errors import authentication_error

    class Weird(Exception):
        def __init__(self, a, b):
            super().__init__(a, b)

    err = authentication_error(Weird("x", "y"))
    assert isinstance(err, AuthenticationError)
    assert isinstance(authentication_error(ValueError("MAC check failed")), AuthenticationError)
    assert isinstance(authentication_error(KeyError()), KeyError)
    assert authentication_error(OSError()).args  # incompatible layouts fall back


def test_cryptor_without_auth_errors_does_not_wrap():
    class Boom(cofferfile.Cryptor):
        def _decrypt(self, chunk):
            raise KeyError("backend")

    with pytest.raises(KeyError) as exc:
        Boom()._decrypt_suite(Boom.SUITE_VERSION, b"x")
    assert not isinstance(exc.value, AuthenticationError)


# ------------------------------------------------- 5 : tar extraction fails closed

def _tar_bytes():
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as t:
        info = tarfile.TarInfo("../escape.txt")
        info.size = 3
        t.addfile(info, io.BytesIO(b"pwn"))
    return raw.getvalue()


def test_mixin_with_filter_is_the_default_filter():
    if cofferfile.SAFE_EXTRACTION_FILTER is None:
        pytest.skip("no filter on this python")
    mixin = _make_safe_extraction_mixin(cofferfile.SAFE_EXTRACTION_FILTER)
    assert mixin.extraction_filter is cofferfile.SAFE_EXTRACTION_FILTER


@pytest.fixture
def old_python_tar():
    """A TarFile as on a python without extraction filters (< 3.9.17...)."""
    class OldTar(_make_safe_extraction_mixin(None), tarfile.TarFile):
        pass
    return OldTar


def test_without_filter_extract_is_refused(old_python_tar, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    with old_python_tar(fileobj=io.BytesIO(_tar_bytes())) as t:
        with pytest.raises(UnsafeExtractionError):
            t.extractall(out)
        with pytest.raises(UnsafeExtractionError):
            t.extract(t.getmembers()[0], out)
    assert not (tmp_path / "escape.txt").exists()
    assert os.listdir(out) == []


def test_without_filter_unsafe_is_an_explicit_opt_in(old_python_tar, tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    raw = io.BytesIO()
    with tarfile.open(fileobj=raw, mode="w") as t:
        info = tarfile.TarInfo("ok.txt")
        info.size = 2
        t.addfile(info, io.BytesIO(b"ok"))
    with old_python_tar(fileobj=io.BytesIO(raw.getvalue())) as t:
        t.extractall(out, unsafe=True)
    assert (out / "ok.txt").read_bytes() == b"ok"
    with old_python_tar(fileobj=io.BytesIO(raw.getvalue())) as t:
        t.extract("ok.txt", out / "x", unsafe=True)
        with pytest.raises(UnsafeExtractionError):   # the opt-in is not sticky
            t.extractall(out)
    assert isinstance(UnsafeExtractionError("x"), RuntimeError)


# ------------------------------------------------- 7 : permissions / nofollow

posix = pytest.mark.skipif(os.name != "posix", reason="POSIX permissions")


@posix
def test_permissions_of_a_created_file(cipher, tmp_path):
    path = str(tmp_path / "a.bin")
    with _open(cipher, path, "wb", permissions=0o600) as f:
        f.write(b"x")
    assert os.stat(path).st_mode & 0o777 == 0o600


@posix
def test_permissions_atomic_and_append(cipher, tmp_path):
    path = str(tmp_path / "a.bin")
    with _open(cipher, path, "wb", atomic=True, permissions=0o640) as f:
        f.write(b"x")
    assert os.stat(path).st_mode & 0o777 == 0o640
    new = str(tmp_path / "new.bin")
    with _open(cipher, new, "ab", permissions=0o600) as f:
        f.write(b"x")
    assert os.stat(new).st_mode & 0o777 == 0o600


@posix
@pytest.mark.parametrize("extra", [{}, {"atomic": True}])
def test_nofollow_refuses_symlink_on_write(cipher, tmp_path, extra):
    target = tmp_path / "target.txt"
    target.write_text("precious")
    link = tmp_path / "lnk.bin"
    os.symlink(target, link)
    with pytest.raises(OSError):
        _open(cipher, str(link), "wb", nofollow=True, **extra)
    assert target.read_text() == "precious"
    assert os.path.islink(link)


@posix
def test_nofollow_refuses_symlink_on_append_and_read(cipher, tmp_path):
    real = str(tmp_path / "real.bin")
    with _open(cipher, real, "wb") as f:
        f.write(b"x")
    link = str(tmp_path / "lnk.bin")
    os.symlink(real, link)
    before = open(real, "rb").read()
    with pytest.raises(OSError):
        _open(cipher, link, "ab", nofollow=True)
    with pytest.raises(OSError):
        _open(cipher, link, "rb", nofollow=True)
    assert open(real, "rb").read() == before
    with _open(cipher, real, "rb", nofollow=True) as f:   # a regular file is fine
        assert f.read() == b"x"


def test_default_still_follows_symlinks(cipher, tmp_path):
    """Since 3.0 writing through a link is refused unless nofollow=False."""
    if os.name != "posix":
        pytest.skip("symlinks")
    real = str(tmp_path / "real.bin")
    link = str(tmp_path / "lnk.bin")
    os.symlink(real, link)
    with pytest.raises(OSError):
        _open(cipher, link, "wb")
    assert not os.path.exists(real)
    with _open(cipher, link, "wb", nofollow=False) as f:
        f.write(b"x")
    assert os.path.exists(real)


# ------------------------------------------------- 8 : small robustness points

def test_no_cryptor_gives_a_clear_error():
    with pytest.raises(ValueError, match="cryptor is required"):
        EncryptFile(fileobj=KeepBytesIO(), mode="wb")
    with pytest.raises(ValueError, match="registered"):
        EncryptFile(fileobj=KeepBytesIO(b""), mode="rb")


def test_negative_seek_is_clamped_like_gzip(cipher):
    blob = cipher.encrypt(b"hello world")
    with cipher.mod.open(KeepBytesIO(blob), "rb", **cipher.key_kw) as f:
        f.read(5)
        assert f.seek(-3) == 0
        assert f.read() == b"hello world"


CHEAP = {  # light parameters: the defaults cost hundreds of MiB
    "aes": dict(N=2 ** 10, allow_weak=True),
    "tink": dict(N=2 ** 10, allow_weak=True),
    "fernet": dict(iterations=1, lanes=1, memory_cost=64, allow_weak=True),
    "nacl": dict(ops=1, mem=8192, algo="argon2id", allow_weak=True),
}


@pytest.fixture
def kdf(cipher):
    cls = EncryptFile.cryptor_factory(cipher.name)
    cheap = CHEAP[cipher.name]

    def derive(password, **kw):
        return cls.derive(password, salt=b"S" * 16, **cheap, **kw)[1]
    return derive


@pytest.mark.parametrize("empty", ["", b"", bytearray()])
def test_derive_refuses_an_empty_password(kdf, empty):
    with pytest.raises(ValueError, match="Empty password"):
        kdf(empty)


def test_derive_refuses_other_types(kdf):
    with pytest.raises(TypeError):
        kdf(12345)


def test_derive_normalization_is_opt_in(kdf):
    nfc = unicodedata.normalize("NFC", "caf\u00e9")
    nfd = unicodedata.normalize("NFD", "caf\u00e9")
    assert nfc != nfd
    assert kdf(nfc) != kdf(nfd), "default: unchanged, no normalization (existing keys stay valid)"
    assert kdf(nfc, normalize="NFC") == kdf(nfd, normalize="NFC")
    assert kdf(nfc, normalize="NFC") == kdf(nfc), "NFC text is not altered by NFC"
    with pytest.raises(ValueError):
        kdf(nfc, normalize="nope")


def test_derive_bytes_and_str_agree(kdf):
    assert kdf("password") == kdf(b"password") == kdf(bytearray(b"password"))
    assert kdf("password", normalize="NFKC") == kdf("password")
