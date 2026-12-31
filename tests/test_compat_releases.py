"""Backward compatibility with the files of the published releases.

``fixtures/release_1x`` holds files written by the **published 1.0.x** packages
(chunk format 1, cipher suite 0: the header is not authenticated);
``fixtures/release_2_0`` holds files written by **2.0.0** (chunk format 1, cipher
suite 1: the header is authenticated). Both were made once with
``fixtures/generate_release.py`` and are never regenerated: whatever changes in
the library, they must stay readable (``test_compat_legacy.py`` does the same for
the original release, before 1.0).
"""
import importlib
import shutil

import pytest

import cofferfile
from cofferfile import (
    AuthenticationError,
    UnsupportedVersionError,
    read_format_info,
)

from . import legacy_cases as lc
from .conftest import CIPHERS
from .test_compat_legacy import _expected, _read, _write

#: release directory -> cipher suite its files must use
SUITE = {"release_1x": 0, "release_2_0": 1}
CASES = [(release, *item) for release in SUITE for item in lc.all_fixtures()]
IDS = [f"{r}-{m}-{layer}-{case}" for r, m, layer, case in CASES]


@pytest.fixture(params=CASES, ids=IDS)
def golden(request, tmp_path):
    release, module, layer, case = request.param
    pytest.importorskip(CIPHERS[module][1])
    if layer in ("zstd", "tar"):
        pytest.importorskip("pyzstd")
    src = lc.fixture_path(module, layer, case, release)
    assert src.exists(), f"missing golden file {src.name}"
    work = tmp_path / src.name
    shutil.copy(src, work)   # the committed file is never modified
    return release, module, layer, case, work


def test_the_release_files_say_which_release_wrote_them():
    for release, major in (("release_1x", "1"), ("release_2_0", "2")):
        info = (lc.FIXTURES.parent / release / "RELEASE.txt").read_text()
        assert info.startswith(f"cofferfile {major}."), info


def test_golden_file_is_readable(golden):
    _release, module, layer, case, path = golden
    assert _read(module, layer, path) == _expected(layer, case)


def test_golden_file_has_the_format_and_suite_of_its_release(golden):
    release, _module, _layer, _case, path = golden
    info = read_format_info(path)
    assert info.format_versions == (1,)
    assert info.suite_versions == (SUITE[release],)
    assert not info.has_legacy and not info.is_current  # 3.0 writes format 2


def test_golden_file_passes_the_strict_mode(golden):
    """Format 1 is not legacy: allow_legacy=False reads both releases."""
    _release, module, layer, case, path = golden
    assert _read(module, layer, path, allow_legacy=False) == _expected(layer, case)


def test_rewriting_a_golden_file_gives_suite_1(golden, tmp_path):
    _release, module, layer, case, _path = golden
    new = tmp_path / "rewritten.bin"
    _write(module, layer, new, _expected(layer, case))
    info = read_format_info(new)
    assert info.suite_versions == (1,)
    assert _read(module, layer, new) == _expected(layer, case)


@pytest.mark.parametrize("module", lc.MODULES)
def test_appending_to_a_1x_file_mixes_suites(module, tmp_path):
    """The consequence documented in UPGRADING.md: 2.0 reads the mixed file,
    1.0.x would stop at the first suite 1 chunk."""
    pytest.importorskip(CIPHERS[module][1])
    path = tmp_path / "x.bin"
    shutil.copy(lc.fixture_path(module, "plain", "multi", "release_1x"), path)
    kw = {lc.KEY_ARG[module]: lc.key_for(module)}
    pkg = importlib.import_module(lc.PACKAGE[module])
    with pkg.open(path, "ab", format_version=1, **kw) as f:
        f.write(b"+appended by 2.0")
    with pkg.open(path, "rb", **kw) as f:
        assert f.read() == lc.expected_bytes("plain", "multi") + b"+appended by 2.0"
    info = read_format_info(path)
    assert info.suite_versions == (0, 1)
    assert info.format_versions == (1,)


def _rewrite_words(blob, **words):
    """Overwrite header words (``format`` = word 1, ``suite`` = word 2) of every chunk."""
    index = {"format": 1, "suite": 2}
    blob = bytearray(blob)
    pos = 0
    while pos < len(blob):
        size = int.from_bytes(blob[pos:pos + 4], "little")
        for name, value in words.items():
            at = pos + 4 * index[name]
            blob[at:at + 4] = value.to_bytes(4, "little")
        pos += cofferfile.META_SIZE + size
    return bytes(blob)


@pytest.mark.parametrize("words", [
    {"suite": 0},                    # the suite word only
    {"format": 0},                   # the format word only
    {"format": 0, "suite": 0},       # both: the downgrade of finding v2-C-1
    {"suite": 2},                    # a suite which does not exist
], ids=["suite0", "format0", "both0", "suite2"])
def test_a_golden_suite_1_file_with_a_modified_header_is_refused(words, tmp_path):
    """The frozen bytes of 2.0 are protected for the four ciphers, in permissive mode."""
    for module in lc.MODULES:
        pytest.importorskip(CIPHERS[module][1])
        src = lc.fixture_path(module, "plain", "multi", "release_2_0")
        forged = tmp_path / f"{module}.bin"
        forged.write_bytes(_rewrite_words(src.read_bytes(), **words))
        with pytest.raises((AuthenticationError, UnsupportedVersionError)):
            _read(module, "plain", forged, allow_legacy=True)
