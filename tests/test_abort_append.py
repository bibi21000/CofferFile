"""An interrupted write must not look complete, and appending must not bury damage.

- an exception leaving a ``with`` block (or ``abort()``) closes the file WITHOUT
  its end-of-stream marker: a reader raises TruncatedError ;
- ``atomic=True`` leaves the previous version untouched on failure ;
- ``'ab'`` checks the existing file (key, sealed last stream) before writing.
"""
import os
import pathlib

import pytest

from cofferfile import EncryptFile, TruncatedError, _open_t

from .conftest import KeepBytesIO

DATA = b"".join(b"%06d-line\n" % i for i in range(400))   # several 1 KiB chunks


def _open(cipher, target, mode, chunk_size=1024, **extra):
    return _open_t(target, mode, chunk_size=chunk_size, cryptor=cipher.name,
        **cipher.key_kw, **extra)


def _raw(path):
    with open(path, "rb") as fp:
        return fp.read()


def _read(cipher, path):
    with cipher.mod.open(path, "rb", **cipher.key_kw) as f:
        return f.read()


# ------------------------------------------------------------------ abort

def test_exception_in_with_does_not_seal(cipher):
    buf = KeepBytesIO()
    with pytest.raises(RuntimeError), _open(cipher, buf, "wb") as f:
        f.write(DATA)
        raise RuntimeError("application crashed")
    with pytest.raises(TruncatedError):
        cipher.decrypt(buf.getvalue())


def test_clean_exit_still_seals(cipher):
    assert cipher.decrypt(cipher.encrypt(DATA)) == DATA


def test_exception_in_with_text_mode(cipher):
    buf = KeepBytesIO()
    with pytest.raises(RuntimeError):  # noqa: SIM117
        with _open(cipher, buf, "wt", encoding="utf-8") as f:
            f.write(DATA.decode())
            raise RuntimeError("boom")
    with pytest.raises(TruncatedError):
        cipher.decrypt(buf.getvalue())


def test_explicit_abort(cipher):
    buf = KeepBytesIO()
    f = _open(cipher, buf, "wb")
    f.write(DATA)
    f.abort()
    f.close()
    with pytest.raises(TruncatedError):
        cipher.decrypt(buf.getvalue())


def test_abort_is_a_noop_when_reading(cipher):
    blob = cipher.encrypt(DATA)
    with cipher.mod.open(KeepBytesIO(blob), "rb", **cipher.key_kw) as f:
        f.abort()
        assert f.read() == DATA


def test_abort_in_with_keeps_unrelated_close_calls_sealed(cipher):
    """close() inside an unrelated ``except`` block must still seal the file."""
    buf = KeepBytesIO()
    f = _open(cipher, buf, "wb")
    f.write(DATA)
    try:
        raise ValueError("handled elsewhere")
    except ValueError:
        f.close()
    assert cipher.decrypt(buf.getvalue()) == DATA


# ----------------------------------------------------------------- atomic

def test_atomic_success_replaces(cipher, tmp_path):
    path = str(tmp_path / "a.bin")
    with _open(cipher, path, "wb") as f:
        f.write(b"old")
    with _open(cipher, path, "wb", atomic=True) as f:
        f.write(DATA)
    assert _read(cipher, path) == DATA
    assert os.listdir(tmp_path) == ["a.bin"]


def test_atomic_failure_keeps_previous_version(cipher, tmp_path):
    path = str(tmp_path / "a.bin")
    with _open(cipher, path, "wb") as f:
        f.write(b"precious")
    with pytest.raises(RuntimeError), _open(cipher, path, "wb", atomic=True) as f:
        f.write(DATA)
        raise RuntimeError("crash")
    assert _read(cipher, path) == b"precious"
    assert os.listdir(tmp_path) == ["a.bin"], "temporary file left behind"


def test_atomic_new_file_failure_leaves_nothing(cipher, tmp_path):
    path = str(tmp_path / "new.bin")
    with pytest.raises(RuntimeError), _open(cipher, path, "wb", atomic=True) as f:
        f.write(DATA)
        raise RuntimeError("crash")
    assert os.listdir(tmp_path) == []


def test_atomic_keeps_permissions(cipher, tmp_path):
    path = str(tmp_path / "a.bin")
    with _open(cipher, path, "wb") as f:
        f.write(b"x")
    os.chmod(path, 0o640)
    with _open(cipher, path, "wb", atomic=True) as f:
        f.write(b"y")
    if os.name == "posix":
        assert os.stat(path).st_mode & 0o777 == 0o640


@pytest.mark.parametrize("mode", ["ab", "xb", "rb"])
def test_atomic_only_for_write_mode(cipher, tmp_path, mode):
    with pytest.raises(ValueError):
        _open(cipher, str(tmp_path / "a.bin"), mode, atomic=True)


def test_atomic_needs_a_filename(cipher):
    with pytest.raises(ValueError):
        _open(cipher, KeepBytesIO(), "wb", atomic=True)


# ----------------------------------------------------------------- append

def test_append_to_sealed_file(cipher, tmp_path):
    path = str(tmp_path / "a.bin")
    with _open(cipher, path, "wb") as f:
        f.write(b"one-")
    with _open(cipher, path, "ab") as f:
        f.write(b"two")
    assert _read(cipher, path) == b"one-two"


def test_append_with_wrong_key_is_refused_and_file_untouched(cipher, tmp_path):
    from .conftest import KEY_ARG, make_key
    path = str(tmp_path / "a.bin")
    with _open(cipher, path, "wb") as f:
        f.write(b"one")
    before = _raw(path)
    other = {KEY_ARG[cipher.name]: make_key(cipher.name)}
    with pytest.raises(Exception) as exc:  # backend specific (CryptoError, InvalidToken...)  # noqa: SIM117
        with _open_t(path, "ab", cryptor=cipher.name, **other) as f:
            f.write(b"two")
    assert not isinstance(exc.value, TruncatedError)
    assert _raw(path) == before


def test_append_to_unsealed_file_is_refused(cipher, tmp_path):
    path = str(tmp_path / "a.bin")
    with pytest.raises(RuntimeError), _open(cipher, path, "wb") as f:
        f.write(DATA)
        raise RuntimeError("crash")
    before = _raw(path)
    with pytest.raises(TruncatedError), _open(cipher, path, "ab") as f:
        f.write(b"more")
    assert _raw(path) == before


def test_append_to_file_cut_inside_a_chunk_is_refused(cipher, tmp_path):
    path = str(tmp_path / "a.bin")
    with open(path, "wb") as fp:
        fp.write(cipher.encrypt(DATA)[:-7])
    with pytest.raises(TruncatedError):
        _open(cipher, path, "ab")


def test_verify_append_false_restores_old_behaviour(cipher, tmp_path):
    path = str(tmp_path / "a.bin")
    with pytest.raises(RuntimeError), _open(cipher, path, "wb", format_version=1) as f:
        f.write(DATA)
        raise RuntimeError("crash")
    with _open(cipher, path, "ab", verify_append=False, format_version=1) as f:
        f.write(b"more")      # accepted, as before (format 1)
    with pytest.raises(ValueError, match="format 2"):
        _open(cipher, path, "ab", verify_append=False)


@pytest.mark.parametrize("existing", [False, True])
def test_append_to_missing_or_empty_file_without_write_stays_readable(cipher, tmp_path, existing):
    path = str(tmp_path / "a.bin")
    if existing:
        pathlib.Path(path).write_bytes(b"")
    with _open(cipher, path, "ab"):
        pass
    assert _read(cipher, path) == b""


def test_append_to_missing_file_then_write(cipher, tmp_path):
    path = str(tmp_path / "a.bin")
    with _open(cipher, path, "ab") as f:
        f.write(b"hello")
    assert _read(cipher, path) == b"hello"


def test_append_on_file_object(cipher):
    buf = KeepBytesIO(cipher.encrypt(b"one-"))
    with _open(cipher, buf, "ab") as f:
        f.write(b"two")
    assert cipher.decrypt(buf.getvalue()) == b"one-two"


def test_append_on_file_object_unsealed_is_refused(cipher):
    buf = KeepBytesIO()
    with pytest.raises(RuntimeError), _open(cipher, buf, "wb") as f:
        f.write(DATA)
        raise RuntimeError("crash")
    with pytest.raises(TruncatedError):
        _open(cipher, KeepBytesIO(buf.getvalue()), "ab")


def test_append_skips_check_on_unreadable_file_object(cipher, tmp_path):
    """An object that can not be read back can not be checked: old behaviour."""
    path = str(tmp_path / "a.bin")
    with _open(cipher, path, "wb", format_version=1) as f:
        f.write(b"one")
    with open(path, "ab") as raw:            # opened write-only  # noqa: SIM117
        with _open_t(raw, "ab", cryptor=cipher.name,
                format_version=1, **cipher.key_kw) as f:
            f.write(b"two")
    assert _read(cipher, path) == b"onetwo"


def test_verify_tail_counts_chunks(cipher):
    from .conftest import split_chunks
    blob = cipher.encrypt(DATA, chunk_size=1024)
    cryptor = EncryptFile.cryptor_factory(cipher.name)(chunk_size=1024, **cipher.key_kw)
    assert cryptor.verify_tail(KeepBytesIO(blob)) == len(split_chunks(blob))
    assert cryptor.verify_tail(KeepBytesIO(b"")) == 0
