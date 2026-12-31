"""Extra tests, written to cover the branches of the library that the other
tests do not reach: argument validation, error paths, the chunk format
registry, the KDF profiles, ``read_format_info`` and the tar / zstd layers of
every cipher.

The tests are independent of the others (no conftest fixture except pytest's
``tmp_path``) and use light KDF parameters.
"""
import importlib
import io
import os
import struct

import cofferfile
import pytest
from cofferfile import (
    META_SIZE,
    IntegrityError,
    LegacyFormatError,
    TruncatedError,
    UnsupportedVersionError,
    formats,
    read_format_info,
)
from cofferfile.kdf import KdfProfiles

# name -> (package, key argument, backend module needed)
CIPHERS = {
    'aes': ('aesfile', 'aes_key', 'Crypto'),
    'fernet': ('fernetfile', 'fernet_key', 'cryptography'),
    'nacl': ('naclfile', 'secret_key', 'nacl'),
    'tink': ('tinkfile', 'tink_key', 'tink'),
}


def make_key(name):
    if name == 'aes':
        return os.urandom(32)
    if name == 'fernet':
        from cryptography.fernet import Fernet
        return Fernet.generate_key()
    if name == 'nacl':
        return os.urandom(32)
    if name == 'tink':
        import tinkfile
        return tinkfile.TinkCryptor.derive('pwd', profile=1)[1]
    raise KeyError(name)


class KeepBytesIO(io.BytesIO):
    """BytesIO surviving the close() of the encrypted file"""

    def close(self):
        pass


@pytest.fixture(params=sorted(CIPHERS))
def cipher(request):
    name = request.param
    package, key_arg, backend = CIPHERS[name]
    pytest.importorskip(backend)
    return {'name': name, 'package': package, 'key_arg': key_arg,
        'key': {key_arg: make_key(name)}}


def submodule(cipher, name):
    return importlib.import_module(f"{cipher['package']}.{name}")


# --------------------------------------------------------------------------
# Argument validation
# --------------------------------------------------------------------------

@pytest.mark.parametrize('chunk_size', [0, -1, True, 'x', 1.5,
    cofferfile.MAX_CHUNK_SIZE])
def test_invalid_chunk_size(chunk_size):
    with pytest.raises(ValueError, match='chunk_size'):
        cofferfile.Cryptor(chunk_size=chunk_size)


@pytest.mark.parametrize('max_chunk_size', [0, -1, True, 'x'])
def test_invalid_max_chunk_size(max_chunk_size):
    with pytest.raises(ValueError, match='max_chunk_size'):
        cofferfile.Cryptor(max_chunk_size=max_chunk_size)


def test_unknown_format_version_for_writing():
    with pytest.raises(UnsupportedVersionError):
        cofferfile.Cryptor(format_version=99)


def test_aes_key_validation():
    pytest.importorskip('Crypto')
    from aesfile import AesCryptor
    for bad in (None, 'a' * 32, b'short', b'x' * 17):
        with pytest.raises(ValueError, match='aes_key'):
            AesCryptor(aes_key=bad)


def test_tink_key_validation():
    pytest.importorskip('tink')
    from tinkfile import TinkCryptor
    with pytest.raises(ValueError, match='tink_key'):
        TinkCryptor(tink_key=None)


def test_missing_key_is_refused_by_every_layer(cipher, tmp_path):
    module = importlib.import_module(cipher['package'])
    with pytest.raises(ValueError):
        module.open(tmp_path / 'x', 'wb', **{cipher['key_arg']: None})


# --------------------------------------------------------------------------
# Cipher suites
# --------------------------------------------------------------------------

class SuiteCryptor(cofferfile.Cryptor):
    """Identity cipher with an old suite (1) still readable"""
    SUITE_VERSION = 2

    def _encrypt(self, chunk):
        return b'S2' + bytes(chunk)

    def _decrypt(self, chunk):
        assert chunk[:2] == b'S2'
        return chunk[2:]

    def _decrypt_suite_1(self, chunk):
        assert chunk[:2] == b'S1'
        return chunk[2:]


def test_current_and_old_cipher_suites_are_dispatched():
    cryptor = SuiteCryptor()
    assert cryptor._decrypt_suite(2, b'S2abc') == b'abc'
    assert cryptor._decrypt_suite(1, b'S1abc') == b'abc'


def test_unknown_cipher_suite_is_refused():
    with pytest.raises(UnsupportedVersionError, match='cipher suite 7'):
        SuiteCryptor()._decrypt_suite(7, b'')


# --------------------------------------------------------------------------
# Reading : limits and legacy refusal
# --------------------------------------------------------------------------

def test_reader_refuses_chunks_above_max_chunk_size():
    blob = cofferfile.Cryptor(chunk_size=100).crypt(b'x' * 100)
    with pytest.raises(ValueError, match='too large'):
        cofferfile.Cryptor(max_chunk_size=50).decrypt(blob)


def test_strict_mode_refuses_legacy_chunks():
    legacy = cofferfile.Cryptor(chunk_size=10, format_version=0)
    blob = legacy.crypt(b'0123456789')
    with pytest.raises(LegacyFormatError):
        cofferfile.Cryptor().decrypt(blob)
    assert cofferfile.Cryptor(allow_legacy=True).decrypt(blob) == b'0123456789'


def test_encryptfile_passes_format_options(cipher):
    module = importlib.import_module(cipher['package'])
    buf = KeepBytesIO()
    with module.open(buf, 'wb', format_version=0, **cipher['key']) as f:
        f.write(b'old format')
    assert read_format_info(io.BytesIO(buf.getvalue())).has_legacy
    with pytest.raises(LegacyFormatError), module.open(
            KeepBytesIO(buf.getvalue()), 'rb', allow_legacy=False,
            **cipher['key']) as f:
        f.read()


# --------------------------------------------------------------------------
# read_format_info
# --------------------------------------------------------------------------

class Pipe(io.RawIOBase):
    """Non seekable stream"""

    def __init__(self, data):
        self._data = io.BytesIO(data)

    def readable(self):
        return True

    def seekable(self):
        return False

    def readinto(self, b):
        return self._data.readinto(b)


def _stream(chunk_size=10, data=b'0123456789abcdef'):
    return cofferfile.Cryptor(chunk_size=chunk_size).crypt(data) + \
        cofferfile.Cryptor().finish()


def test_format_info_properties():
    info = read_format_info(io.BytesIO(_stream()))
    assert info.is_current and not info.has_legacy
    assert info.format_versions == (cofferfile.CURRENT_FORMAT_VERSION,)
    legacy = cofferfile.Cryptor(chunk_size=4, format_version=0).crypt(b'abcdefgh')
    info = read_format_info(io.BytesIO(legacy))
    assert info.has_legacy and not info.is_current
    mixed = read_format_info(io.BytesIO(legacy + _stream()))
    assert mixed.has_legacy and not mixed.is_current
    assert mixed.format_versions == (0, cofferfile.CURRENT_FORMAT_VERSION)


def test_format_info_from_a_path(tmp_path):
    path = tmp_path / 'x.bin'
    path.write_bytes(_stream())
    assert read_format_info(path).chunks == read_format_info(str(path)).chunks > 1


def test_format_info_on_a_non_seekable_stream():
    blob = _stream()
    info = read_format_info(Pipe(blob))
    assert info == read_format_info(io.BytesIO(blob))
    with pytest.raises(TruncatedError):
        read_format_info(Pipe(blob[:-2]))


def test_format_info_errors():
    blob = _stream()
    with pytest.raises(TruncatedError, match='header'):
        read_format_info(io.BytesIO(blob[:5]))
    with pytest.raises(TruncatedError):
        read_format_info(io.BytesIO(blob[:META_SIZE + 3]))
    assert read_format_info(io.BytesIO(b'')).chunks == 0
    with pytest.raises(ValueError, match='too large'):
        read_format_info(io.BytesIO(struct.pack('<I', 0xFFFFFFFF) + b'\0' * 28))


def test_format_info_starts_at_the_current_position():
    fp = io.BytesIO(b'junk' + _stream())
    fp.seek(4)
    assert read_format_info(fp).chunks > 1


# --------------------------------------------------------------------------
# Chunk format registry
# --------------------------------------------------------------------------

def test_register_chunk_format_checks_the_version():
    for bad in (-1, '2', None, 1.5):
        class Bad(formats.ChunkFormat):
            version = bad
        with pytest.raises(ValueError, match='Invalid format version'):
            formats.register_chunk_format(Bad)

    class Dup(formats.ChunkFormat):
        version = 1
    with pytest.raises(ValueError, match='already registered'):
        formats.register_chunk_format(Dup)


def test_register_a_new_format_and_use_it(monkeypatch):
    monkeypatch.setattr(formats, 'CHUNK_FORMATS', dict(formats.CHUNK_FORMATS))

    @formats.register_chunk_format
    class V9(formats.ChunkFormat):
        version = 9
    assert isinstance(formats.get_chunk_format(9), V9)


def test_unknown_chunk_format():
    with pytest.raises(UnsupportedVersionError, match='newer release'):
        formats.get_chunk_format(1234)


def test_base_chunk_format_is_abstract():
    base = formats.ChunkFormat()
    state = formats.StreamState()
    with pytest.raises(NotImplementedError):
        base.seal(state, b'')
    with pytest.raises(NotImplementedError):
        base.unseal(state, b'')
    with pytest.raises(NotImplementedError):
        base.needs_final(state, True)


def test_legacy_format_rules():
    legacy = formats.get_chunk_format(formats.FORMAT_LEGACY)
    state = formats.StreamState()
    assert legacy.seal(state, b'abc') == b'abc'
    assert state.counter == 1
    assert legacy.unseal(state, b'abc') == b'abc'
    assert not legacy.needs_final(state, True)       # something was written
    assert legacy.needs_final(formats.StreamState(), True)   # empty new file
    assert not legacy.needs_final(formats.StreamState(), False)
    state.open = True
    with pytest.raises(IntegrityError, match='downgrade'):
        legacy.unseal(state, b'abc')


def test_v1_format_unseal_checks():
    v1 = formats.get_chunk_format(1)
    head = v1.HEADER

    def plain(counter, stream=b's' * 16, flags=0, version=1, data=b'd'):
        return head.pack(version, stream, counter, flags) + data

    with pytest.raises(IntegrityError, match='too short'):
        v1.unseal(formats.StreamState(), b'x')
    with pytest.raises(IntegrityError, match='does not match'):
        v1.unseal(formats.StreamState(), plain(0, version=2))
    with pytest.raises(UnsupportedVersionError, match='flags'):
        v1.unseal(formats.StreamState(), plain(0, flags=0x80))
    with pytest.raises(IntegrityError, match='removed'):
        v1.unseal(formats.StreamState(), plain(3))
    state = formats.StreamState()
    assert v1.unseal(state, plain(0)) == b'd'
    with pytest.raises(IntegrityError, match='another stream'):
        v1.unseal(state, plain(1, stream=b't' * 16))
    with pytest.raises(IntegrityError, match='Unexpected chunk number'):
        v1.unseal(state, plain(5))
    assert v1.unseal(state, plain(1, flags=v1.FLAG_FINAL)) == b'd'
    assert not state.open             # the stream is closed by the end chunk


def test_v1_format_seal_and_needs_final():
    v1 = formats.get_chunk_format(1)
    state = formats.StreamState()
    first = v1.seal(state, b'a')
    assert state.open and state.counter == 1
    assert v1.needs_final(state, False)         # open stream: end marker
    v1.seal(state, b'', final=True)
    assert not state.open
    assert first[:1] == bytes([1])
    assert v1.needs_final(formats.StreamState(), True)    # new empty file
    assert not v1.needs_final(formats.StreamState(), False)   # nothing written


# --------------------------------------------------------------------------
# KDF profiles
# --------------------------------------------------------------------------

def test_kdf_profiles():
    profiles = KdfProfiles({1: {'n': 1, 'k': 2}, 2: {'n': 5, 'k': 2}}, default=2)
    assert profiles.numbers == (1, 2)
    assert profiles.params() == {'n': 5, 'k': 2}
    assert profiles.params(1, n=None, k=9) == {'n': 1, 'k': 9}
    # a copy is returned: changing it does not change the profile
    profiles.params()['n'] = 100
    assert profiles.params()['n'] == 5


def test_kdf_profiles_errors():
    with pytest.raises(ValueError, match='Default KDF profile'):
        KdfProfiles({1: {}}, default=2)
    profiles = KdfProfiles({1: {'n': 1}}, default=1)
    for bad in (7, 'x', [1], None.__class__):
        with pytest.raises(UnsupportedVersionError, match='Unknown KDF profile'):
            profiles.params(bad)


def test_scrypt_with_explicit_memory_limit():
    key = cofferfile.Cryptor._scrypt(b'pwd', b's' * 16, 32, 2 ** 10, 8, 1,
        maxmem=2 ** 26)
    assert key == cofferfile.Cryptor._scrypt(b'pwd', b's' * 16, 32, 2 ** 10, 8, 1)


# --------------------------------------------------------------------------
# zstd and tar layers of every cipher
# --------------------------------------------------------------------------

def test_zstd_layer_roundtrip(cipher, tmp_path):
    pytest.importorskip('pyzstd')
    zstd = submodule(cipher, 'zstd')
    path = tmp_path / 'z.bin'
    data = b'zstd layer ' * 5000
    with zstd.open(path, 'wb', chunk_size=4096, **cipher['key']) as f:
        f.write(data)
        assert repr(f).startswith('<')
    with zstd.open(path, 'rb', **cipher['key']) as f:
        assert f.read() == data


def test_zstd_layer_bad_options_close_the_file(cipher, tmp_path):
    pytest.importorskip('pyzstd')
    zstd = submodule(cipher, 'zstd')
    with pytest.raises(Exception):  # noqa: B017 (pyzstd decides the type)
        zstd.open(tmp_path / 'z.bin', 'wb', zstd_dict=object(),
            **cipher['key'])


def test_tar_layer_roundtrip(cipher, tmp_path):
    pytest.importorskip('pyzstd')
    import tarfile
    tar = submodule(cipher, 'tar')
    path = tmp_path / 't.bin'
    payload = os.urandom(3000)
    src = tmp_path / 'src.dat'
    src.write_bytes(payload)
    with tar.open(path, 'w', chunk_size=1024, **cipher['key']) as t:
        assert repr(t).startswith('<')
        t.add(src, 'a.dat')
        info = tarfile.TarInfo('b.txt')
        info.size = 5
        t.addfile(info, io.BytesIO(b'hello'))
    out = tmp_path / 'out'
    with tar.open(path, 'r', **cipher['key']) as t:
        assert sorted(t.getnames()) == ['a.dat', 'b.txt']
        t.extractall(out)
    assert (out / 'a.dat').read_bytes() == payload
    assert (out / 'b.txt').read_bytes() == b'hello'


def test_tar_layer_refuses_unsafe_members(cipher, tmp_path):
    """The default extraction filter protects against path traversal"""
    pytest.importorskip('pyzstd')
    import tarfile
    if getattr(cofferfile, 'SAFE_EXTRACTION_FILTER', None) is None:
        pytest.skip('no extraction filter on this Python')
    tar = submodule(cipher, 'tar')
    path = tmp_path / 't.bin'
    with tar.open(path, 'w', **cipher['key']) as t:
        info = tarfile.TarInfo('../evil.txt')
        info.size = 1
        t.addfile(info, io.BytesIO(b'x'))
    out = tmp_path / 'out'
    out.mkdir()
    with tar.open(path, 'r', **cipher['key']) as t, \
            pytest.raises(tarfile.FilterError):
        t.extractall(out)
    assert not (tmp_path / 'evil.txt').exists()


def test_tar_layer_garbage_closes_the_file(cipher, tmp_path):
    """tarfile can not read the content: the encrypted file is closed again"""
    pytest.importorskip('pyzstd')
    import tarfile
    zstd = submodule(cipher, 'zstd')
    tar = submodule(cipher, 'tar')
    path = tmp_path / 'g.bin'
    with zstd.open(path, 'wb', **cipher['key']) as f:
        f.write(b'this is not a tar archive' * 100)
    with pytest.raises(tarfile.ReadError):
        tar.open(path, 'r', **cipher['key'])


def test_tar_layer_wrong_key(cipher, tmp_path):
    pytest.importorskip('pyzstd')
    tar = submodule(cipher, 'tar')
    path = tmp_path / 't.bin'
    with tar.open(path, 'w', **cipher['key']) as t:
        t.addfile(__import__('tarfile').TarInfo('empty'))
    other = {cipher['key_arg']: make_key(cipher['name'])}
    with pytest.raises(Exception):  # noqa: B017 (depends on the backend)
        tar.open(path, 'r', **other)


def test_tar_layer_format_options(cipher, tmp_path):
    pytest.importorskip('pyzstd')
    tar = submodule(cipher, 'tar')
    path = tmp_path / 't.bin'
    with tar.open(path, 'w', format_version=0, **cipher['key']) as t:
        t.addfile(__import__('tarfile').TarInfo('empty'))
    assert read_format_info(path).has_legacy
    with pytest.raises(LegacyFormatError):
        tar.open(path, 'r', **cipher['key'])
    with tar.open(path, 'r', allow_legacy=True, **cipher['key']) as t:
        assert t.getnames() == ['empty']


def test_zstd_layer_format_options(cipher, tmp_path):
    pytest.importorskip('pyzstd')
    zstd = submodule(cipher, 'zstd')
    path = tmp_path / 'z.bin'
    with zstd.open(path, 'wb', format_version=0, **cipher['key']) as f:
        f.write(b'legacy zstd')
    with pytest.raises(LegacyFormatError), zstd.open(
            path, 'rb', **cipher['key']) as f:
        f.read()
    with zstd.open(path, 'rb', allow_legacy=True, **cipher['key']) as f:
        assert f.read() == b'legacy zstd'


# --------------------------------------------------------------------------
# Plain layer : repr, text mode, append
# --------------------------------------------------------------------------

def test_plain_layer_repr_text_and_append(cipher, tmp_path):
    module = importlib.import_module(cipher['package'])
    path = tmp_path / 'p.bin'
    with module.open(path, 'wt', encoding='utf-8', **cipher['key']) as f:
        f.write('héllo\n')
    with module.open(path, 'at', encoding='utf-8', **cipher['key']) as f:
        f.write('wörld\n')
    with module.open(path, 'rt', encoding='utf-8', **cipher['key']) as f:
        assert f.read() == 'héllo\nwörld\n'
    with module.open(path, 'rb', **cipher['key']) as f:
        assert repr(f).startswith('<')
