"""Shared fixtures for the test-suite.

Run with ``pytest tests``. Nothing needs to be installed except the crypto
backends you want to test (a cipher whose backend is missing is skipped) :

- aes    : pycryptodome
- fernet : cryptography
- nacl   : pynacl
- tink   : tink
- tar / zstd tests : pyzstd

To test another copy of the sources : ``COFFER_SRC=/path/to/src pytest tests``
"""

import importlib
import io
import os
import struct
from types import SimpleNamespace

from . import bootstrap  # noqa: F401  (declares sys.path and entry points)
import pytest

import cofferfile  # noqa: E402
from cofferfile import EncryptFile, Cryptor

# name -> (python module to import, backend module required)
CIPHERS = {
    "aes": ("aesfile", "Crypto"),
    "fernet": ("fernetfile", "cryptography"),
    "nacl": ("naclfile", "nacl"),
    "tink": ("tinkfile", "tink"),
}
KEY_ARG = {"aes": "aes_key", "fernet": "fernet_key", "nacl": "secret_key", "tink": "tink_key"}

# ~ @pytest.fixture
class DummyFile(EncryptFile):

    @classmethod
    def cryptor_factory(self, name=None):
        """"""
        return Cryptor

    def __repr__(self):
        """"""
        s = repr(self.myfileobj)
        return '<DummyFile ' + s[1:-1] + ' ' + hex(id(self)) + '>'


@pytest.fixture
def random_path():
    """Create and return temporary directory"""
    import tempfile
    tmpdir = tempfile.TemporaryDirectory()
    yield tmpdir.name
    tmpdir.cleanup()

@pytest.fixture
def random_name():
    """Return a random string that can be used as filename"""
    import random
    import string
    return ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))

class KeepBytesIO(io.BytesIO):
    """BytesIO which survives the close() of the encrypted file (which closes
    the file object it is given) so that the result can be read afterwards."""

    def close(self):
        pass


def make_key(name):
    if name == "aes":
        return os.urandom(32)
    if name == "fernet":
        from cryptography.fernet import Fernet
        return Fernet.generate_key()
    if name == "nacl":
        import nacl.utils
        return nacl.utils.random(32)
    if name == "tink":
        import tinkfile
        # small scrypt cost : this is a test key, not a password
        return tinkfile.TinkCryptor.derive("test-password", N=2 ** 10, allow_weak=True)[1]
    raise KeyError(name)


def split_chunks(blob):
    """Split an encrypted stream into its chunks (header + payload)."""
    chunks, pos = [], 0
    while pos < len(blob):
        size = struct.unpack("<I", blob[pos:pos + 4])[0]
        end = pos + cofferfile.META_SIZE + size
        chunks.append(blob[pos:end])
        pos = end
    assert pos == len(blob)
    return chunks


@pytest.fixture(params=sorted(CIPHERS))
def cipher(request):
    name = request.param
    modname, backend = CIPHERS[name]
    pytest.importorskip(backend)
    mod = importlib.import_module(modname)
    key_kw = {KEY_ARG[name]: make_key(name)}

    def encrypt(data, chunk_size=1024, **extra):
        buf = KeepBytesIO()
        with mod.open(buf, "wb", chunk_size=chunk_size, **key_kw, **extra) as f:
            f.write(data)
        return buf.getvalue()

    def decrypt(blob, **extra):
        kw = {**key_kw, **extra}
        with mod.open(KeepBytesIO(blob), "rb", **kw) as f:
            return f.read()

    return SimpleNamespace(name=name, mod=mod, key_kw=key_kw, key_arg=KEY_ARG[name],
        encrypt=encrypt, decrypt=decrypt)


@pytest.fixture
def sample_data():
    # ~12 KB of non-repeating, compressible text : several chunks of 1 KiB
    return b"".join(b"%06d-line-of-test-data\n" % i for i in range(500))
