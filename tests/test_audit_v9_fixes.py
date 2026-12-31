"""Regression tests of audit v9.0 (2026-12-30).

They use the identity cipher: no crypto backend is needed.
"""
import io
import os
import tarfile

import pytest

from cofferfile import (
    META_SIZE,
    AbortOnErrorMixin,
    Cryptor,
    EncryptFile,
    IntegrityError,
    SafeExtractionMixin,
    UnsupportedVersionError,
)

KEY = b"k" * 16


class KeyedCryptor(Cryptor):
    """Identity cipher which "authenticates" a key."""

    def __init__(self, key=None, **kwargs):
        super().__init__(**kwargs)
        self.key = key  # deliberately not copied

    def _decrypt(self, chunk):
        if self.key is not None and self.key != KEY:
            raise ValueError("bad key")
        return chunk


class KeyedFile(EncryptFile):

    @classmethod
    def cryptor_factory(cls, name=None):
        return KeyedCryptor


class Keep(io.BytesIO):
    def close(self):
        pass


def seal(data, chunk_size=1000):
    out = Keep()
    with KeyedFile(fileobj=out, mode="wb", chunk_size=chunk_size) as f:
        f.write(data)
    return out.getvalue()


BIG = 4 * max(io.DEFAULT_BUFFER_SIZE, 64 * 1024)  # a seek(0) from there rewinds


@pytest.mark.parametrize("wrap", [bytearray, lambda key: memoryview(bytearray(key))],
    ids=["bytearray", "memoryview"])
def test_v9_c_1_rewind_after_the_key_was_wiped(wrap):
    data, key = os.urandom(2 * BIG), wrap(KEY)
    with KeyedFile(fileobj=io.BytesIO(seal(data)), mode="rb", key=key) as f:
        assert f.read(BIG) == data[:BIG]
        key[:] = bytes(16)
        f.seek(0)
        assert f.read(BIG) == data[:BIG]
        assert f.verify() == len(data)


@pytest.mark.parametrize("size", [2 ** 62, 2 ** 64])
@pytest.mark.parametrize("mode", ["wb", "ab", "xb"])
def test_v9_c_2_huge_write_buffer_destroys_and_creates_nothing(tmp_path, mode, size):
    path = tmp_path / "f"
    if mode != "xb":
        path.write_bytes(seal(b"precious"))
    before = path.read_bytes() if path.exists() else None
    with pytest.raises((MemoryError, OverflowError, ValueError)):
        KeyedFile(path, mode, write_buffer_size=size)
    assert (path.read_bytes() if path.exists() else None) == before


def test_v6_c_14_a_reader_error_is_sticky_until_a_rewind():
    blob = bytearray(seal(os.urandom(100), chunk_size=10))
    second = META_SIZE + int.from_bytes(blob[:4], "little")
    blob[second + 4] = 9  # unknown format version in the second chunk
    with KeyedFile(fileobj=io.BytesIO(bytes(blob)), mode="rb") as f:
        with pytest.raises(UnsupportedVersionError):
            f.read()
        for read in (f.read, f.readline, lambda: f.read(1)):
            with pytest.raises(IntegrityError, match="after an error"):
                read()


def test_v8_c_11_rewind_goes_back_to_where_the_data_starts():
    data = os.urandom(2 * BIG)
    source = io.BytesIO(b"PREFIX" + seal(data))
    source.seek(6)
    with KeyedFile(fileobj=source, mode="rb") as f:
        assert f.read(BIG) == data[:BIG]
        f.seek(0)
        assert f.read(BIG) == data[:BIG]
        assert f.verify() == len(data)


@pytest.mark.parametrize("mode", ["rzzz", "rr", "wbb", "r-", "rw", "wa"])
def test_v8_c_13_junk_mode_with_a_file_object(mode):
    with pytest.raises(ValueError, match="Invalid mode"):
        KeyedFile(fileobj=io.BytesIO(), mode=mode)


@pytest.mark.parametrize("key_len", [0, 1, 15])
def test_v8_c_9_short_keys_need_allow_weak(key_len):
    with pytest.raises(ValueError, match="key_len"):
        Cryptor.derive("password", key_len=key_len, profile=1)


def test_v8_c_9_boundary():
    assert len(Cryptor.derive("password", key_len=16, profile=1)[1]) == 16
    assert len(Cryptor.derive("password", key_len=1, profile=1, allow_weak=True)[1]) == 1


def test_v9_c_3_repr_of_a_closed_file():
    f = KeyedFile(fileobj=io.BytesIO(), mode="wb")
    f.close()
    assert repr(f).startswith("<KeyedFile [closed] 0x")


class Tar(AbortOnErrorMixin, SafeExtractionMixin, tarfile.TarFile):
    _encrypted_attr = "coffer"

    def __init__(self, name):
        self.coffer = KeyedFile(name, "wb", atomic=True)
        super().__init__(fileobj=self.coffer, mode="w")


@pytest.mark.parametrize("exc", [KeyError, KeyboardInterrupt])
def test_v9_c_4_tar_with_block_closes_the_file_on_error(tmp_path, exc):
    with pytest.raises(exc), Tar(tmp_path / "a.tar") as tf:
        raise exc("boom")
    assert tf.coffer.closed
    assert os.listdir(tmp_path) == []


@pytest.mark.parametrize("mode", ["a", "ab", "a:"])
def test_v9_c_5_zstd_tar_append_is_refused_before_anything_is_created(tmp_path, mode):
    zstd = pytest.importorskip("cofferfile.zstd")
    with pytest.raises(io.UnsupportedOperation, match="appended"):
        zstd.ZstdTarFile(str(tmp_path / "a.tar"), mode)
    assert os.listdir(tmp_path) == []
