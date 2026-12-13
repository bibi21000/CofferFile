"""Finding v2-C-2: the cap on an unauthenticated chunk is reachable from every
public entry point of every cipher (``open()``, the class, and the ``zstd`` and ``tar``
layers), and a chunk announcing more than the cap is refused before it is buffered.
"""
import importlib
import io
import os
import tarfile

import pytest

from cofferfile import MAX_CHUNK_SIZE

from .conftest import KeepBytesIO

DATA = os.urandom(300_000)       # incompressible: the chunks stay big after zstd
CS = 200_000


def _write(cipher, layer):
    buf = KeepBytesIO()
    pkg = importlib.import_module(cipher.mod.__name__ + ("" if layer == "plain" else "." + layer))
    if layer == "tar":
        with pkg.open(buf, "w", chunk_size=CS, **cipher.key_kw) as tf:
            info = tarfile.TarInfo("a.bin")
            info.size = len(DATA)
            tf.addfile(info, io.BytesIO(DATA))
    else:
        with pkg.open(buf, "wb", chunk_size=CS, **cipher.key_kw) as f:
            f.write(DATA)
    return pkg, buf.getvalue()


def _read(cipher, layer, pkg, blob, **options):
    if layer == "tar":
        with pkg.open(io.BytesIO(blob), "r", **cipher.key_kw, **options) as tf:
            return tf.extractfile("a.bin").read()
    with pkg.open(io.BytesIO(blob), "rb", **cipher.key_kw, **options) as f:
        return f.read()


@pytest.mark.parametrize("layer", ["plain", "zstd", "tar"])
def test_a_low_cap_refuses_big_chunks_in_every_layer(cipher, layer):
    pkg, blob = _write(cipher, layer)
    assert _read(cipher, layer, pkg, blob) == DATA                       # default cap
    assert _read(cipher, layer, pkg, blob, max_chunk_size=MAX_CHUNK_SIZE) == DATA
    with pytest.raises(ValueError, match="too large"):
        _read(cipher, layer, pkg, blob, max_chunk_size=1000)


@pytest.mark.parametrize("layer", ["plain", "zstd", "tar"])
def test_a_big_enough_cap_reads_the_file(cipher, layer):
    pkg, blob = _write(cipher, layer)
    assert _read(cipher, layer, pkg, blob, max_chunk_size=1024 * 1024) == DATA


def test_the_class_accepts_it_too(cipher):
    cls = getattr(cipher.mod, {"aes": "AesFile", "fernet": "FernetFile",
                               "nacl": "NaclFile", "tink": "TinkFile"}[cipher.name])
    _pkg, blob = _write(cipher, "plain")
    with cls(fileobj=io.BytesIO(blob), mode="rb", max_chunk_size=1000, **cipher.key_kw) as f, \
            pytest.raises(ValueError, match="too large"):
        f.read()


@pytest.mark.parametrize("bad", [0, -1, 1.5, "1", True])
def test_an_invalid_cap_is_refused(cipher, bad):
    pkg, blob = _write(cipher, "plain")
    with pytest.raises(ValueError, match="max_chunk_size"):
        pkg.open(io.BytesIO(blob), "rb", max_chunk_size=bad, **cipher.key_kw)
