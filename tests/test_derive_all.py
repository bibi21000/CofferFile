# -*- encoding: utf-8 -*-
"""Key derivation round trip for every cryptor : password + salt -> key -> file"""
import pytest

from fernetfile import FernetCryptor
import fernetfile
from aesfile import AesCryptor
import aesfile
from tinkfile import TinkCryptor
import tinkfile

CASES = [
    (FernetCryptor, fernetfile, 'fernet_key'),
    (AesCryptor, aesfile, 'aes_key'),
    (TinkCryptor, tinkfile, 'tink_key'),
]
# NaCl is not in the list : its default parameters take ~6s and 512 MiB
# Light, frozen profile : the default costs (256 MiB or more per call) would
# exhaust the memory of a CI runner with many parallel workers.
LIGHT = dict(profile=1)


@pytest.mark.parametrize("cls,mod,kw", CASES)
def test_derive_deterministic(cls, mod, kw):
    salt, key1 = cls.derive('test', **LIGHT)
    salt2, key2 = cls.derive('test', salt=salt, **LIGHT)
    assert salt2 == salt and key1 == key2
    _, key3 = cls.derive('other', salt=salt, **LIGHT)
    assert key3 != key1
    _, key4 = cls.derive('test', **LIGHT)  # new random salt
    assert key4 != key1


@pytest.mark.parametrize("cls,mod,kw", CASES)
def test_derive_file_roundtrip(cls, mod, kw, tmp_path):
    """The salt is NOT stored in the file : the caller must keep it."""
    path = str(tmp_path / 'data.coffer')
    data = b'secret data' * 10000
    salt, key = cls.derive('test', **LIGHT)
    with mod.open(path, 'wb', **{kw: key}) as f:
        f.write(data)
    _, key_again = cls.derive('test', salt=salt, **LIGHT)
    with mod.open(path, 'rb', **{kw: key_again}) as f:
        assert f.read() == data
    _, bad_key = cls.derive('wrong', salt=salt, **LIGHT)
    with pytest.raises(Exception):
        with mod.open(path, 'rb', **{kw: bad_key}) as f:
            f.read()


@pytest.mark.xdist_group('heavy-kdf')
@pytest.mark.parametrize("cls,mod,kw", CASES)
def test_derive_default_is_deterministic(cls, mod, kw):
    """One call per cipher with the (strong) default profile"""
    salt, key1 = cls.derive('test')
    _, key2 = cls.derive('test', salt=salt)
    assert key1 == key2
