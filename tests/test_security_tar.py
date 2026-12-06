"""Tar containers : extraction of an untrusted archive must stay in the
destination directory."""
import importlib
import io
import tarfile

import pytest

import cofferfile
from .conftest import CIPHERS, KEY_ARG, make_key

pytest.importorskip("pyzstd")

needs_filters = pytest.mark.skipif(not hasattr(tarfile, "data_filter"),
    reason="tarfile extraction filters not available in this python")


@pytest.fixture(params=sorted(CIPHERS))
def tar_cipher(request):
    name = request.param
    modname, backend = CIPHERS[name]
    pytest.importorskip(backend)
    tarmod = importlib.import_module(f"{modname}.tar")
    return name, tarmod, {KEY_ARG[name]: make_key(name)}


def build_archive(tar_cipher, path, members):
    """members : list of (TarInfo, bytes or None)"""
    _, tarmod, kw = tar_cipher
    with tarmod.open(path, "w", **kw) as t:
        for info, content in members:
            t.addfile(info, io.BytesIO(content) if content is not None else None)


def regular(name, content=b"pwn"):
    info = tarfile.TarInfo(name)
    info.size = len(content)
    return info, content


def symlink(name, target):
    info = tarfile.TarInfo(name)
    info.type = tarfile.SYMTYPE
    info.linkname = target
    return info, None


def extract_all(tar_cipher, path, dest, **kwargs):
    _, tarmod, kw = tar_cipher
    with tarmod.open(path, "r", **kw) as t:
        t.extractall(dest, **kwargs)


def test_roundtrip(tar_cipher, tmp_path):
    path = tmp_path / "ok.tar"
    build_archive(tar_cipher, path, [regular("dir/hello.txt", b"hello")])
    dest = tmp_path / "out"
    dest.mkdir()
    extract_all(tar_cipher, path, dest)
    assert (dest / "dir" / "hello.txt").read_bytes() == b"hello"


@needs_filters
def test_safe_filter_is_the_default(tar_cipher):
    cls = tar_cipher[1].TarFile
    assert cls.extraction_filter is tarfile.data_filter


@needs_filters
def test_safe_filter_is_the_default_of_the_zstd_tar():
    from cofferfile.zstd import ZstdTarFile
    assert ZstdTarFile.extraction_filter is cofferfile.SAFE_EXTRACTION_FILTER


@needs_filters
def test_path_traversal_is_blocked(tar_cipher, tmp_path):
    path = tmp_path / "evil.tar"
    build_archive(tar_cipher, path, [regular("../../escaped.txt")])
    dest = tmp_path / "a" / "b"
    dest.mkdir(parents=True)
    with pytest.raises(tarfile.FilterError):
        extract_all(tar_cipher, path, dest)
    assert not (tmp_path / "escaped.txt").exists()
    assert not (tmp_path / "a" / "escaped.txt").exists()


@needs_filters
def test_absolute_path_stays_in_destination(tar_cipher, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    target = str(outside / "abs.txt")
    path = tmp_path / "evil.tar"
    build_archive(tar_cipher, path, [regular(target)])
    dest = tmp_path / "dest"
    dest.mkdir()
    try:
        extract_all(tar_cipher, path, dest)
    except tarfile.FilterError:
        pass
    assert not (outside / "abs.txt").exists()


@needs_filters
def test_symlink_escape_is_blocked(tar_cipher, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    path = tmp_path / "evil.tar"
    build_archive(tar_cipher, path, [
        symlink("link", str(outside)),
        regular("link/owned.txt"),
    ])
    dest = tmp_path / "dest"
    dest.mkdir()
    with pytest.raises(tarfile.FilterError):
        extract_all(tar_cipher, path, dest)
    assert not (outside / "owned.txt").exists()


@needs_filters
def test_special_files_and_setuid_are_refused_or_cleaned(tar_cipher, tmp_path):
    info, content = regular("suid.sh", b"#!/bin/sh\n")
    info.mode = 0o4755
    dev = tarfile.TarInfo("dev-null")
    dev.type = tarfile.CHRTYPE
    dev.devmajor, dev.devminor = 1, 3
    path = tmp_path / "special.tar"
    build_archive(tar_cipher, path, [(info, content), (dev, None)])
    dest = tmp_path / "dest"
    dest.mkdir()
    with pytest.raises(tarfile.FilterError):
        extract_all(tar_cipher, path, dest)
    suid = dest / "suid.sh"
    if suid.exists():
        assert suid.stat().st_mode & 0o6000 == 0
    assert not (dest / "dev-null").exists()


@needs_filters
def test_trusted_archives_can_opt_out_explicitly(tar_cipher, tmp_path):
    path = tmp_path / "t.tar"
    build_archive(tar_cipher, path, [regular("sub/a.txt", b"a")])
    dest = tmp_path / "dest"
    dest.mkdir()
    extract_all(tar_cipher, path, dest, filter="fully_trusted")
    assert (dest / "sub" / "a.txt").read_bytes() == b"a"


def test_tampered_tar_is_rejected(tar_cipher, tmp_path):
    path = tmp_path / "t.tar"
    build_archive(tar_cipher, path, [regular("a.txt", b"a" * 5000)])
    blob = bytearray(path.read_bytes())
    blob[len(blob) // 2] ^= 0x01
    path.write_bytes(bytes(blob))
    dest = tmp_path / "dest"
    dest.mkdir()
    with pytest.raises(Exception):  # noqa: B017 (backend / zstd specific)
        extract_all(tar_cipher, path, dest)
