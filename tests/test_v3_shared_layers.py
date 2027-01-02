"""The layers the cipher packages now share: zstd, tar, and the base of the ciphers
without associated data."""
import io
import os
import tarfile

import pytest

from cofferfile import (
    AuthenticationError,
    Cryptor,
    EncryptFile,
    HeaderCopyCryptor,
    IntegrityError,
)

pyzstd = pytest.importorskip("pyzstd")
from cofferfile.tar import TarCofferFile, open_tar
from cofferfile.zstd import ZstdCofferFile, open_zstd


class Plain(EncryptFile):
    @classmethod
    def cryptor_factory(cls, name=None):
        return Cryptor


class Zstd(ZstdCofferFile):
    coffer_class = Plain
    _encrypted_attr = "plain_file"


class Tar(TarCofferFile):
    zstd_class = Zstd
    _encrypted_attr = "plain_file"


def add(tar, name, data):
    info = tarfile.TarInfo(name)
    info.size = len(data)
    tar.addfile(info, io.BytesIO(data))


def content(path, **kwargs):
    with open_tar(Tar, path, "r", **kwargs) as tar:
        return {m.name: tar.extractfile(m).read() for m in tar.getmembers()}


@pytest.mark.parametrize("mode, data", [("wb", b"abc\n" * 1000), ("wt", "é\n" * 1000)])
def test_zstd_round_trip_context_and_anchor(tmp_path, mode, data):
    path = tmp_path / "f"
    text = {"encoding": "utf-8"} if "t" in mode else {}
    with open_zstd(Zstd, path, mode, context="c", **text) as f:
        f.write(data)
    if "t" not in mode:
        assert f.anchor is not None
    with open_zstd(Zstd, path, mode.replace("w", "r"), context="c", **text) as f:
        assert f.read() == data
    with pytest.raises(IntegrityError, match="context"), Zstd(path, "rb") as f:
        f.read()
    with Zstd(path, "rb", context="c") as f:
        f.read()
    assert repr(f).startswith("<Zstd ")


@pytest.mark.parametrize("error", [KeyboardInterrupt, MemoryError, OSError])
def test_an_interrupted_zstd_close_keeps_the_previous_file(tmp_path, monkeypatch, error):
    path = tmp_path / "f"
    with Zstd(path, "wb") as f:
        f.write(b"the previous good version")
    before = path.read_bytes()
    f = Zstd(path, "wb", atomic=True)
    f.write(b"new" * 100)

    def interrupted(self):
        raise error

    with monkeypatch.context() as patch:
        patch.setattr(pyzstd.ZstdFile, "close", interrupted)
        with pytest.raises(error):
            f.close()
    assert path.read_bytes() == before
    assert os.listdir(tmp_path) == ["f"]


def test_an_integer_level_is_accepted_in_every_mode(tmp_path):
    with Zstd(tmp_path / "f", "wb", level_or_option=3) as f:
        f.write(b"x")
    with Zstd(tmp_path / "f", "rb", level_or_option=3) as f:
        assert f.read() == b"x"


def test_a_bad_zstd_argument_destroys_nothing(tmp_path):
    path = tmp_path / "f"
    path.write_bytes(b"precious")
    with pytest.raises((TypeError, ValueError)):
        Zstd(path, "wb", level_or_option={"level": 1})
    assert path.read_bytes() == b"precious"


def test_tar_append_rewrites_with_every_member(tmp_path):
    path = tmp_path / "a.tar"
    with Tar(path, "w", context="c") as tar:
        add(tar, "one", b"1")
    with Tar(path, "a", context="c") as tar:
        add(tar, "two", b"2")
        assert tar.getnames() == ["one", "two"]
    assert content(path, context="c") == {"one": b"1", "two": b"2"}
    assert os.listdir(tmp_path) == ["a.tar"]


@pytest.mark.parametrize("mode", ["a", "ab", "a:"])
def test_tar_append_to_a_missing_file_creates_it(tmp_path, mode):
    with Tar(tmp_path / "new", mode) as tar:
        add(tar, "one", b"1")
    assert content(tmp_path / "new") == {"one": b"1"}


def test_tar_append_requires_an_empty_fileobj():
    with pytest.raises(ValueError, match="empty seekable file object"):
        Tar(fileobj=io.BytesIO(b"not empty"), mode="a")


@pytest.mark.skipif(os.name != "posix", reason="symbolic links")
def test_tar_append_through_a_link_requires_opt_in(tmp_path):
    target = tmp_path / "target.tar"
    with Tar(target, "w") as tar:
        add(tar, "one", b"1")
    link = tmp_path / "link.tar"
    os.symlink(target, link)

    with pytest.raises(OSError):
        Tar(link, "a")
    with Tar(link, "a", nofollow=False) as tar:
        add(tar, "two", b"2")
    assert content(target) == {"one": b"1", "two": b"2"}
    assert link.is_symlink()


def test_tar_anchor_repr_and_binary_open(tmp_path):
    path = tmp_path / "archive.tar"
    with Tar(path, "w") as tar:
        add(tar, "one", b"1")
    assert tar.anchor is not None
    assert repr(tar).startswith("<Tar ")
    with pytest.raises(ValueError, match="binary"):
        open_tar(Tar, path, "rt")


@pytest.mark.parametrize("failure", ["context", "with-block", "damaged"])
def test_a_failed_tar_append_leaves_the_archive(tmp_path, failure):
    path = tmp_path / "a.tar"
    with Tar(path, "w", context="c") as tar:
        add(tar, "one", os.urandom(100000))
    if failure == "damaged":
        path.write_bytes(path.read_bytes()[:-10])
    before = path.read_bytes()
    errors = (IntegrityError, KeyError, ValueError, EOFError, tarfile.TarError)
    context = "d" if failure == "context" else "c"
    with pytest.raises(errors), Tar(path, "a", context=context) as tar:
        add(tar, "two", b"2")
        raise KeyError("boom")
    assert path.read_bytes() == before
    assert os.listdir(tmp_path) == ["a.tar"]


@pytest.mark.skipif(os.name != "posix", reason="flock")
def test_two_tar_appenders_can_not_lose_each_other_s_members(tmp_path):
    path = tmp_path / "a.tar"
    with Tar(path, "w") as tar:
        add(tar, "one", b"1")
    with Tar(path, "a") as first:
        with pytest.raises(BlockingIOError):
            Tar(path, "a")
        add(first, "two", b"2")
    with Tar(path, "a") as second:  # released
        add(second, "three", b"3")
    assert sorted(content(path)) == ["one", "three", "two"]


@pytest.mark.parametrize("mode", ["w:gz", "r|", "w|xz"])
def test_compressed_tar_modes_are_refused_without_truncating(tmp_path, mode):
    path = tmp_path / "f"
    path.write_bytes(b"precious")
    with pytest.raises((tarfile.TarError, ValueError)):
        Tar.open(path, mode)
    assert path.read_bytes() == b"precious"


class Xor(HeaderCopyCryptor):
    def auth_errors(self):
        return (KeyError,)

    def _encrypt(self, chunk):
        return bytes(b ^ 0x5A for b in chunk)

    _decrypt = _encrypt


@pytest.mark.parametrize("word, value", [(1, 0), (1, 1), (2, 0), (2, 7)])
def test_header_copy_cryptor_refuses_a_rewritten_header(word, value):
    blob = bytearray(Xor().crypt(b"hello") + Xor().finish())
    assert Xor().decrypt(bytes(blob)) == b"hello"
    blob[4 * word:4 * word + 4] = value.to_bytes(4, "little")
    with pytest.raises(ValueError) as info:
        Xor(allow_legacy=True).decrypt(bytes(blob))
    assert isinstance(info.value, (IntegrityError, AuthenticationError)) or value == 7
