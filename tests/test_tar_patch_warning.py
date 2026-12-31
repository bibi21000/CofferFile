"""Finding v2-C-12: having a ``tarfile`` extraction filter is not enough, the filters
are bypassable before 3.11.17, 3.12.15, 3.13.16 and 3.14.9, and on every 3.9 and 3.10
(audit v8-C-4). Extracting on such a Python warns (``UnpatchedTarfileWarning``)."""
import importlib
import io
import tarfile
import warnings

import pytest

import cofferfile
from cofferfile import UnpatchedTarfileWarning, _tarfile_filters_are_patched


@pytest.mark.parametrize("version, patched", [
    ((3, 8, 20), False), ((3, 9, 23), False), ((3, 9, 99), False),
    ((3, 10, 22), False),  # 3.10 is not supported any more
    ((3, 11, 16), False), ((3, 11, 17), True),
    ((3, 12, 14), False), ((3, 12, 15), True),
    ((3, 13, 15), False), ((3, 13, 16), True),
    ((3, 14, 8), False), ((3, 14, 9), True),
    ((3, 15, 0), True), ((3, 16, 0), True),
])
def test_the_first_patched_release_of_every_python(version, patched):
    assert _tarfile_filters_are_patched(version) is patched


def _archive(cipher):
    tarmod = importlib.import_module(cipher.mod.__name__ + ".tar")
    buf = io.BytesIO()
    buf.close = lambda: None
    with tarmod.open(buf, "w", **cipher.key_kw) as tf:
        info = tarfile.TarInfo("a.txt")
        info.size = 3
        tf.addfile(info, io.BytesIO(b"abc"))
    return tarmod, buf.getvalue()


def _extract(cipher, tmp_path, call):
    tarmod, blob = _archive(cipher)
    with tarmod.open(io.BytesIO(blob), "r", **cipher.key_kw) as tf:
        if call == "extractall":
            tf.extractall(tmp_path)
        else:
            tf.extract("a.txt", tmp_path)
    assert (tmp_path / "a.txt").read_bytes() == b"abc"


@pytest.mark.parametrize("call", ["extract", "extractall"])
def test_an_unpatched_python_warns(cipher, tmp_path, monkeypatch, call):
    if cofferfile.SAFE_EXTRACTION_FILTER is None:
        pytest.skip("no extraction filter: UnsafeExtractionError instead")
    monkeypatch.setattr(cofferfile, "_tarfile_filters_are_patched", lambda version=None: False)
    with pytest.warns(UnpatchedTarfileWarning, match="CVE-2025-4517"):
        _extract(cipher, tmp_path, call)


@pytest.mark.parametrize("call", ["extract", "extractall"])
def test_a_patched_python_does_not_warn(cipher, tmp_path, monkeypatch, call):
    if cofferfile.SAFE_EXTRACTION_FILTER is None:
        pytest.skip("no extraction filter: UnsafeExtractionError instead")
    monkeypatch.setattr(cofferfile, "_tarfile_filters_are_patched", lambda version=None: True)
    with warnings.catch_warnings():
        warnings.simplefilter("error", UnpatchedTarfileWarning)
        _extract(cipher, tmp_path, call)


def test_the_warning_can_be_silenced_on_purpose(cipher, tmp_path, monkeypatch):
    if cofferfile.SAFE_EXTRACTION_FILTER is None:
        pytest.skip("no extraction filter: UnsafeExtractionError instead")
    monkeypatch.setattr(cofferfile, "_tarfile_filters_are_patched", lambda version=None: False)
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        warnings.simplefilter("ignore", UnpatchedTarfileWarning)
        _extract(cipher, tmp_path, "extractall")


def test_the_warning_is_a_runtime_warning():
    assert issubclass(UnpatchedTarfileWarning, RuntimeWarning)
