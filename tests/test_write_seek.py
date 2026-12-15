"""Finding v2-C-10: ``seek()`` in write mode returns the new position.

It used to return the number of bytes already flushed through the write buffer (so
``f.seek(10)`` could return 2 while ``tell()`` said 10). The data written was always
correct: the file is padded with zero bytes up to the new position, like ``gzip``.
"""
import io

import pytest

from cofferfile import WRITE_BUFFER_SIZE

from .conftest import KeepBytesIO

DATA = b"ab"


def _writer(cipher):
    buf = KeepBytesIO()
    return buf, cipher.mod.open(buf, "wb", **cipher.key_kw)


def _stream(cipher, buf):
    return cipher.decrypt(buf.getvalue())


@pytest.mark.parametrize("target", [2, 3, 10, WRITE_BUFFER_SIZE - 1, WRITE_BUFFER_SIZE,
                                    WRITE_BUFFER_SIZE + 1, 3 * WRITE_BUFFER_SIZE + 7])
def test_seek_returns_the_new_position_and_pads_with_zeros(cipher, target):
    buf, f = _writer(cipher)
    f.write(DATA)
    assert f.seek(target) == target
    assert f.tell() == target
    f.write(b"Z")
    f.close()
    data = _stream(cipher, buf)
    assert len(data) == target + 1
    assert data[:2] == DATA and data[-1:] == b"Z"
    assert data[2:-1] == bytes(target - 2)


@pytest.mark.parametrize("step", [0, 1, 5, WRITE_BUFFER_SIZE, WRITE_BUFFER_SIZE + 3])
def test_seek_from_the_current_position(cipher, step):
    buf, f = _writer(cipher)
    f.write(DATA)
    assert f.seek(step, io.SEEK_CUR) == 2 + step
    assert f.seek(1, io.SEEK_CUR) == 3 + step          # a second seek starts from the new position
    assert f.tell() == 3 + step
    f.close()
    assert _stream(cipher, buf) == DATA + bytes(step + 1)


def test_seek_to_the_current_position_writes_nothing(cipher):
    buf, f = _writer(cipher)
    f.write(DATA)
    assert f.seek(2) == 2
    assert f.seek(0, io.SEEK_CUR) == 2
    f.close()
    assert _stream(cipher, buf) == DATA


def test_seek_on_a_new_file_starts_from_zero(cipher):
    buf, f = _writer(cipher)
    assert f.seek(7) == 7
    f.close()
    assert _stream(cipher, buf) == bytes(7)


def test_seek_return_value_always_equals_tell(cipher):
    _buf, f = _writer(cipher)
    for target in (1, 4, 4, 100, WRITE_BUFFER_SIZE + 1, WRITE_BUFFER_SIZE + 2):
        f.write(b"x")                       # keep something in the write buffer
        pos = f.tell()
        assert f.seek(target + pos) == target + pos == f.tell()
    f.close()


def test_the_other_seeks_are_still_refused(cipher):
    buf, f = _writer(cipher)
    f.write(DATA * 5)
    with pytest.raises(io.UnsupportedOperation):
        f.seek(3)                           # backwards
    with pytest.raises(io.UnsupportedOperation):
        f.seek(-1, io.SEEK_CUR)
    with pytest.raises(io.UnsupportedOperation):
        f.seek(0, io.SEEK_END)
    assert f.tell() == 10                   # a refused seek changes nothing
    f.close()
    assert _stream(cipher, buf) == DATA * 5


def test_reading_is_unaffected(cipher):
    blob = cipher.encrypt(b"0123456789", chunk_size=4)
    with cipher.mod.open(io.BytesIO(blob), "rb", **cipher.key_kw) as f:
        assert f.seek(4) == 4
        assert f.read(2) == b"45"
        assert f.seek(-3, io.SEEK_END) == 7
        assert f.read() == b"789"
