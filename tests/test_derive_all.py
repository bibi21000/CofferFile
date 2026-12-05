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
# NaCl is not in the list : its default (SENSITIVE) parameters take ~6s


@pytest.mark.parametrize("cls,mod,kw", CASES)
def test_derive_deterministic(cls, mod, kw):
    salt, key1 = cls.derive('test')
    salt2, key2 = cls.derive('test', salt=salt)
    assert salt2 == salt and key1 == key2
    _, key3 = cls.derive('other', salt=salt)
    assert key3 != key1
    _, key4 = cls.derive('test')  # new random salt
    assert key4 != key1


@pytest.mark.parametrize("cls,mod,kw", CASES)
def test_derive_file_roundtrip(cls, mod, kw, tmp_path):
    """The salt is NOT stored in the file : the caller must keep it."""
    path = str(tmp_path / 'data.coffer')
    data = b'secret data' * 10000
    salt, key = cls.derive('test')
    with mod.open(path, 'wb', **{kw: key}) as f:
        f.write(data)
    _, key_again = cls.derive('test', salt=salt)
    with mod.open(path, 'rb', **{kw: key_again}) as f:
        assert f.read() == data
    _, bad_key = cls.derive('wrong', salt=salt)
    with pytest.raises(Exception):
        with mod.open(path, 'rb', **{kw: bad_key}) as f:
            f.read()
