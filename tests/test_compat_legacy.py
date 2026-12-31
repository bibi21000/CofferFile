"""Backward compatibility, for every module and every layer (plain / zstd / tar).

The golden files in ``fixtures/legacy_v0`` were written by the original release
(see ``legacy_cases.py``). Whatever changes in the library, they must stay
readable, and rewriting them must give the current format.
"""
import importlib
import io
import shutil
import tarfile

import pytest

import cofferfile
from . import legacy_cases as lc
from cofferfile import LegacyFormatError, read_format_info
from .conftest import CIPHERS

CASES = list(lc.all_fixtures())
IDS = [f"{m}-{layer}-{case}" for m, layer, case in CASES]


@pytest.fixture(params=CASES, ids=IDS)
def golden(request, tmp_path):
    module, layer, case = request.param
    pytest.importorskip(CIPHERS[module][1])
    if layer in ("zstd", "tar"):
        pytest.importorskip("pyzstd")
    src = lc.fixture_path(module, layer, case)
    assert src.exists(), f"missing golden file {src.name}"
    work = tmp_path / src.name
    shutil.copy(src, work)   # the committed file is never modified
    return module, layer, case, work


def _opener(module, layer):
    pkg = lc.PACKAGE[module]
    mod = importlib.import_module(pkg if layer == "plain" else f"{pkg}.{layer}")
    return mod.open


def _read(module, layer, path, **options):
    """Plaintext of a plain / zstd file, or {name: content} of a tar."""
    kw = {lc.KEY_ARG[module]: lc.key_for(module), **options}
    if layer == "tar":
        out = {}
        with _opener(module, layer)(path, "r", **kw) as t:
            for member in t.getmembers():
                out[member.name] = t.extractfile(member).read()
        return out
    with _opener(module, layer)(path, "rb", **kw) as f:
        return f.read()


def _expected(layer, case):
    if layer == "tar":
        return lc.CASES["tar"][case]["members"]
    return lc.expected_bytes(layer, case)


def _write(module, layer, path, content, **options):
    kw = {lc.KEY_ARG[module]: lc.key_for(module), "chunk_size": 1024, **options}
    if layer == "tar":
        with _opener(module, layer)(path, "w", **kw) as t:
            for name, data in content.items():
                info = tarfile.TarInfo(name)
                info.size = len(data)
                t.addfile(info, io.BytesIO(data))
    else:
        with _opener(module, layer)(path, "wb", **kw) as f:
            f.write(content)


def test_legacy_file_is_still_readable(golden):
    module, layer, case, path = golden
    assert _read(module, layer, path, allow_legacy=True) == _expected(layer, case)


def test_legacy_file_is_reported_as_legacy(golden):
    _, _, _, path = golden
    info = read_format_info(path)
    assert info.format_versions == (cofferfile.formats.FORMAT_LEGACY,)
    assert info.has_legacy and not info.is_current
    assert info.suite_versions == (0,)
    assert info.chunks >= 1


def test_legacy_file_can_be_refused(golden):
    """Since 3.0 it is, without any option."""
    module, layer, _, path = golden
    with pytest.raises(LegacyFormatError):
        _read(module, layer, path)


def test_rewriting_gives_the_current_format(golden, tmp_path):
    module, layer, case, path = golden
    content = _read(module, layer, path, allow_legacy=True)
    new = tmp_path / "rewritten.bin"
    _write(module, layer, new, content)
    info = read_format_info(new)
    assert info.is_current and not info.has_legacy
    assert _read(module, layer, new) == _expected(layer, case)
    # and it passes the strict mode, which the legacy file did not
    assert _read(module, layer, new, allow_legacy=False) == _expected(layer, case)


def test_current_files_can_not_be_read_as_legacy_by_a_downgrade(golden, tmp_path):
    """Flipping the version word of a current chunk to 0 must not give back the
    data. With an AEAD cipher (tink, aes) the header is associated data, so the
    authentication fails; otherwise the authenticated header is part of the
    payload, and with allow_legacy=False it is refused."""
    module, layer, case, path = golden
    if layer != "plain":
        pytest.skip("same container for every layer: covered by the plain files")
    new = tmp_path / "current.bin"
    _write(module, layer, new, _expected(layer, case))
    blob = bytearray(new.read_bytes())
    pos = 0
    while pos < len(blob):  # downgrade every chunk header
        size = int.from_bytes(blob[pos:pos + 4], "little")
        blob[pos + 4:pos + 8] = (0).to_bytes(4, "little")
        pos += cofferfile.META_SIZE + size
    new.write_bytes(bytes(blob))
    if module in ("tink", "aes", "fernet", "nacl"):
        # refused as legacy when allow_legacy=False, and in permissive mode the
        # header is authenticated: the downgrade fails instead of skipping the checks
        with pytest.raises(LegacyFormatError):
            _read(module, layer, new, allow_legacy=False)
        with pytest.raises((cofferfile.AuthenticationError, cofferfile.IntegrityError)):
            _read(module, layer, new, allow_legacy=True)
        return
    with pytest.raises(LegacyFormatError):
        _read(module, layer, new, allow_legacy=False)
    # permissive mode: not an error, but the data is visibly corrupted
    assert _read(module, layer, new, allow_legacy=True) != _expected(layer, case)


@pytest.mark.parametrize("module", lc.MODULES)
def test_appending_to_a_legacy_file_mixes_formats(module, tmp_path):
    pytest.importorskip(CIPHERS[module][1])
    path = tmp_path / "legacy.bin"
    shutil.copy(lc.fixture_path(module, "plain", "multi"), path)
    kw = {lc.KEY_ARG[module]: lc.key_for(module)}
    pkg = importlib.import_module(lc.PACKAGE[module])
    with pkg.open(path, "ab", format_version=1, allow_legacy=True, **kw) as f:
        f.write(b"+appended with the current format")
    with pkg.open(path, "rb", allow_legacy=True, **kw) as f:
        assert f.read() == lc.expected_bytes("plain", "multi") + b"+appended with the current format"
    assert read_format_info(path).format_versions == (0, 1)
    with pytest.raises(LegacyFormatError):
        with pkg.open(path, "rb", **kw) as f:
            f.read()


@pytest.mark.parametrize("module", lc.MODULES)
def test_legacy_format_can_still_be_written_on_request(module, tmp_path):
    """format_version=0 writes what the original release wrote (to feed an
    old reader): no end marker, header word 1 is 0."""
    pytest.importorskip(CIPHERS[module][1])
    kw = {lc.KEY_ARG[module]: lc.key_for(module)}
    pkg = importlib.import_module(lc.PACKAGE[module])
    path = tmp_path / "v0.bin"
    data = lc.binary_payload(5000)
    with pkg.open(path, "wb", format_version=0, chunk_size=1024, **kw) as f:
        f.write(data)
    info = read_format_info(path)
    assert info.format_versions == (0,)
    assert info.chunks == 5          # 5000 bytes / 1024, no extra end chunk
    with pkg.open(path, "rb", allow_legacy=True, **kw) as f:
        assert f.read() == data


@pytest.mark.parametrize("module", lc.MODULES)
def test_empty_file_written_by_the_original_release_is_still_refused(module, tmp_path):
    """The original release wrote a 0 byte file for an empty content: it stays
    an error (it can not be told from a file truncated to nothing)."""
    pytest.importorskip(CIPHERS[module][1])
    path = tmp_path / "empty.bin"
    path.write_bytes(b"")
    pkg = importlib.import_module(lc.PACKAGE[module])
    with pytest.raises(EOFError):
        with pkg.open(path, "rb", **{lc.KEY_ARG[module]: lc.key_for(module)}) as f:
            f.read()
