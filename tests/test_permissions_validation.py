"""``permissions`` is validated before anything is opened (audit v5-4).

Until 2.0.1 it was not: ``permissions=-1`` created the file with the mode ``0o7777`` (setuid,
setgid, sticky, read-write-execute for everybody, minus the umask), the set-id bits were
accepted, and a ``str`` failed late.
"""
import os
import stat

import pytest

from cofferfile import Cryptor, EncryptFile

POSIX = pytest.mark.skipif(os.name == "nt", reason="POSIX permission bits")


@pytest.fixture(autouse=True)
def identity_cryptor(monkeypatch):
    monkeypatch.setattr(EncryptFile, "cryptor_factory",
        classmethod(lambda cls, name=None: Cryptor))


def mode_of(path):
    return stat.S_IMODE(os.stat(path).st_mode)


INVALID = [-1, -(2 ** 31), 0o1000, 0o2755, 0o4755, 0o7777, 2 ** 32, 2 ** 70, True, False,
           "600", b"600", 1.5, 0.0, [0o600]]


@pytest.mark.parametrize("permissions", INVALID, ids=repr)
@pytest.mark.parametrize("mode", ["wb", "xb", "ab", "rb"])
def test_invalid_permissions_are_refused_in_every_mode_and_create_nothing(tmp_path, mode, permissions):
    path = tmp_path / "new.enc"
    if mode == "rb":
        path.write_bytes(b"")
    with pytest.raises(ValueError, match="permissions"):
        EncryptFile(str(path), mode, cryptor="plain", permissions=permissions)
    assert path.exists() == (mode == "rb")
    assert [p.name for p in tmp_path.iterdir()] == (["new.enc"] if mode == "rb" else [])


@pytest.mark.parametrize("permissions", INVALID, ids=repr)
def test_invalid_permissions_leave_an_existing_file_and_the_directory_untouched(tmp_path, permissions):
    path = tmp_path / "precious.enc"
    with EncryptFile(str(path), "wb", cryptor="plain") as f:
        f.write(b"precious")
    before = path.read_bytes()
    for options in ({}, {"atomic": True}):
        with pytest.raises(ValueError, match="permissions"):
            EncryptFile(str(path), "wb", cryptor="plain", permissions=permissions, **options)
    with pytest.raises(ValueError, match="permissions"):
        EncryptFile(str(path), "ab", cryptor="plain", permissions=permissions)
    assert path.read_bytes() == before
    assert [p.name for p in tmp_path.iterdir()] == ["precious.enc"]   # no .coffer-*.tmp left


def test_invalid_permissions_are_refused_for_a_file_object_too(tmp_path):
    with open(tmp_path / "f.enc", "wb") as raw, pytest.raises(ValueError, match="permissions"):
        EncryptFile(fileobj=raw, mode="wb", cryptor="plain", permissions=-1)


@POSIX
@pytest.mark.parametrize("permissions", [None, 0, 0o400, 0o600, 0o640, 0o644, 0o666, 0o700, 0o777])
def test_valid_permissions_are_applied_exactly(tmp_path, permissions):
    previous = os.umask(0)
    try:
        path = tmp_path / "ok.enc"
        with EncryptFile(str(path), "wb", cryptor="plain", permissions=permissions) as f:
            f.write(b"x")
        assert mode_of(path) == (0o600 if permissions is None else permissions)
        path.chmod(0o600)
        with EncryptFile(str(path), "rb", cryptor="plain", permissions=permissions) as f:
            assert f.read() == b"x"
    finally:
        os.umask(previous)


@POSIX
def test_the_umask_still_only_removes_bits(tmp_path):
    previous = os.umask(0o077)
    try:
        path = tmp_path / "umask.enc"
        with EncryptFile(str(path), "wb", cryptor="plain", permissions=0o666) as f:
            f.write(b"x")
        assert mode_of(path) == 0o600
    finally:
        os.umask(previous)


@POSIX
def test_atomic_write_applies_the_validated_permissions(tmp_path):
    previous = os.umask(0)
    try:
        path = tmp_path / "atomic.enc"
        with EncryptFile(str(path), "wb", cryptor="plain", atomic=True, permissions=0o640) as f:
            f.write(b"x")
        assert mode_of(path) == 0o640
    finally:
        os.umask(previous)
