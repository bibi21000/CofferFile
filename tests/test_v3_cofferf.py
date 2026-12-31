"""``cofferf`` on the files written by the releases 0.x, 1.x and 2.0."""
import base64
import importlib
import os
import shutil

import pytest

from cofferfile import read_format_info
from cofferfile.cli import main

from . import legacy_cases as lc
from .test_compat_legacy import _expected, _read

RELEASES = {"release_1x": [], "release_2_0": [], "legacy_v0": ["--allow-legacy"]}


def key_file(tmp_path, module):
    key = lc.key_for(module)
    path = tmp_path / f"{module}.key"
    path.write_bytes(key.encode() if isinstance(key, str) else key)
    return str(path)


def golden(tmp_path, release, module, layer, case):
    pytest.importorskip(lc.PACKAGE[module])
    if release == "legacy_v0":
        source = lc.fixture_path(module, layer, case)
    else:
        source = lc.fixture_path(module, layer, case, release)
    work = tmp_path / source.name
    shutil.copy(source, work)
    return work


@pytest.mark.parametrize("release", sorted(RELEASES))
@pytest.mark.parametrize("module, layer, case", lc.all_fixtures(),
    ids=lambda value: str(value))
def test_every_released_file_converts_and_reads_back(tmp_path, release, module, layer, case):
    path = golden(tmp_path, release, module, layer, case)
    assert main(["convert", "--cipher", module, "--key-file", key_file(tmp_path, module),
        *RELEASES[release], str(path)]) == 0
    assert read_format_info(path).format_versions == (2,)
    assert _read(module, layer, path, allow_legacy=False) == _expected(layer, case)


@pytest.fixture
def one(tmp_path):
    return golden(tmp_path, "release_2_0", "aes", "plain", "multi"), key_file(tmp_path, "aes")


def convert(one, *options):
    path, key = one
    return main(["convert", "--cipher", "aes", "--key-file", key, *options, str(path)])


def test_context_backup_and_output(tmp_path, one):
    path, _key = one
    original = path.read_bytes()
    assert convert(one, "--context", "me", "--backup") == 0
    assert (tmp_path / (path.name + ".bak")).read_bytes() == original
    package = importlib.import_module("aesfile")
    with package.AesFile(path, "rb", aes_key=lc.RAW_KEY, context="me") as f:
        assert f.read() == _expected("plain", "multi")


def test_output_does_not_overwrite(tmp_path, one):
    path, _key = one
    before = path.read_bytes()
    target = tmp_path / "out"
    target.write_bytes(b"keep")
    assert convert(one, "--output", str(target)) == 1
    assert target.read_bytes() == b"keep"
    assert convert(one, "--output", str(target), "--force") == 0
    assert path.read_bytes() == before


@pytest.mark.parametrize("damage", ["wrong key", "truncated", "flipped"])
def test_a_file_which_can_not_be_read_is_left_alone(tmp_path, one, damage, capsys):
    path, key = one
    blob = bytearray(path.read_bytes())
    if damage == "wrong key":
        with open(key, "wb") as handle:
            handle.write(os.urandom(32))
    elif damage == "truncated":
        del blob[-20:]
    else:
        blob[-40] ^= 1
    path.write_bytes(bytes(blob))
    listing = sorted(os.listdir(tmp_path))
    assert convert(one) == 1
    assert path.read_bytes() == bytes(blob)
    assert sorted(os.listdir(tmp_path)) == listing
    assert "not converted" in capsys.readouterr().err


def test_legacy_needs_the_option(tmp_path):
    path = golden(tmp_path, "legacy_v0", "aes", "plain", "multi")
    before = path.read_bytes()
    assert convert((path, key_file(tmp_path, "aes"))) == 1
    assert path.read_bytes() == before


def test_dry_run_info_env_key_and_second_run(one, monkeypatch, capsys):
    path, _key = one
    before = path.read_bytes()
    assert convert(one, "--dry-run") == 0 and path.read_bytes() == before
    monkeypatch.setenv("THE_KEY", base64.b64encode(lc.RAW_KEY).decode())
    assert main(["convert", "--cipher", "aes", "--key-env", "THE_KEY", str(path)]) == 0
    assert convert(one) == 0
    assert main(["info", str(path)]) == 0
    out = capsys.readouterr().out
    assert "already format 2" in out and "formats [2]" in out


@pytest.mark.skipif(os.name != "posix", reason="symbolic links")
def test_a_link_is_refused(tmp_path, one):
    path, key = one
    link = tmp_path / "link"
    os.symlink(path, link)
    before = path.read_bytes()
    assert main(["convert", "--cipher", "aes", "--key-file", key, str(link)]) == 1
    assert link.is_symlink() and path.read_bytes() == before
