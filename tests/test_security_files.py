"""File handling : never destroy data or leak a descriptor because of a bad
argument."""
import gc
import io
import warnings

import pytest

from .conftest import KeepBytesIO

BAD_KEYS = [None, b"short"]


@pytest.mark.parametrize("bad_key", BAD_KEYS)
def test_invalid_key_does_not_truncate_existing_file_on_write(cipher, tmp_path, bad_key):
    """open(path, 'wb') used to truncate the file *before* checking the key."""
    path = tmp_path / "precious.bin"
    path.write_bytes(b"IMPORTANT DATA" * 100)
    with pytest.raises(Exception):  # noqa: B017 (type depends on the backend)
        cipher.mod.open(path, "wb", **{cipher.key_arg: bad_key})
    assert path.read_bytes() == b"IMPORTANT DATA" * 100


def test_invalid_key_does_not_touch_existing_file_on_append(cipher, tmp_path):
    path = tmp_path / "precious.bin"
    path.write_bytes(b"IMPORTANT DATA")
    with pytest.raises(Exception):  # noqa: B017
        cipher.mod.open(path, "ab", **{cipher.key_arg: None})
    assert path.read_bytes() == b"IMPORTANT DATA"


def test_invalid_key_does_not_create_a_file(cipher, tmp_path):
    for mode in ("wb", "xb", "ab"):
        path = tmp_path / f"new-{mode}.bin"
        with pytest.raises(Exception):  # noqa: B017
            cipher.mod.open(path, mode, **{cipher.key_arg: None})
        assert not path.exists()


def test_invalid_chunk_size_does_not_truncate_existing_file(cipher, tmp_path):
    path = tmp_path / "precious.bin"
    path.write_bytes(b"IMPORTANT DATA")
    with pytest.raises(ValueError):
        cipher.mod.open(path, "wb", chunk_size=0, **cipher.key_kw)
    assert path.read_bytes() == b"IMPORTANT DATA"


@pytest.mark.parametrize("mode", ["zb", "rtb", "rU", "", "t"])
def test_invalid_mode_is_rejected_without_side_effect(cipher, tmp_path, mode):
    path = tmp_path / "m.bin"
    with pytest.raises(ValueError):
        cipher.mod.open(path, mode, **cipher.key_kw)
    assert not path.exists()


def test_exclusive_mode_refuses_to_overwrite(cipher, tmp_path):
    path = tmp_path / "x.bin"
    path.write_bytes(b"keep me")
    with pytest.raises(FileExistsError):
        cipher.mod.open(path, "xb", **cipher.key_kw)
    assert path.read_bytes() == b"keep me"


def test_failed_open_for_reading_does_not_leak_the_file(cipher, tmp_path):
    """A file opened by the constructor must be closed if the constructor fails."""
    path = tmp_path / "r.bin"
    path.write_bytes(cipher.encrypt(b"data"))
    gc.collect()
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        for _ in range(3):
            with pytest.raises(Exception):  # noqa: B017
                cipher.mod.open(path, "rb", **{cipher.key_arg: None})
        gc.collect()
    leaks = [w for w in caught if issubclass(w.category, ResourceWarning)]
    assert not leaks, [str(w.message) for w in leaks]


def test_failed_constructor_does_not_close_the_callers_file(cipher):
    buf = io.BytesIO()
    with pytest.raises(Exception):  # noqa: B017
        cipher.mod.open(buf, "wb", **{cipher.key_arg: None})
    assert not buf.closed
    buf = io.BytesIO(b"x")
    with pytest.raises(Exception):  # noqa: B017
        cipher.mod.open(buf, "rb", **{cipher.key_arg: None})
    assert not buf.closed


def test_failed_constructor_leaves_no_noise_on_garbage_collection(cipher, capsys):
    """__del__ of a half-built object used to raise AttributeError (ignored)."""
    with pytest.raises(Exception):  # noqa: B017
        cipher.mod.open(KeepBytesIO(), "wb", **{cipher.key_arg: None})
    gc.collect()
    assert "Exception ignored" not in capsys.readouterr().err


def test_close_is_idempotent_and_operations_after_close_fail(cipher):
    buf = KeepBytesIO()
    f = cipher.mod.open(buf, "wb", **cipher.key_kw)
    f.write(b"abc")
    f.close()
    f.close()
    assert f.closed
    with pytest.raises(ValueError):
        f.write(b"more")


def test_mode_enforcement(cipher):
    blob = cipher.encrypt(b"data")
    with cipher.mod.open(KeepBytesIO(blob), "rb", **cipher.key_kw) as f:
        with pytest.raises(io.UnsupportedOperation):
            f.write(b"x")
    with cipher.mod.open(KeepBytesIO(), "wb", **cipher.key_kw) as f:
        with pytest.raises(io.UnsupportedOperation):
            f.read()
