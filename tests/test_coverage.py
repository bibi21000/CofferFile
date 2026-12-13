# -*- encoding: utf-8 -*-
"""Additional tests to raise the coverage of cofferfile

"""
import io
import os
import runpy
import sys
import types

import pytest

import cofferfile
from cofferfile import (
    BaseStream, Cryptor, DecryptReader, EncryptFile, META_SIZE,
    _WriteBufferStream, _open_cls, _open_t,
)
from cofferfile.decorator import reify


class KeepBytesIO(io.BytesIO):
    """BytesIO surviving the close() of the encrypted file"""

    def close(self):
        pass


class DummyFile(EncryptFile):
    """EncryptFile using the identity Cryptor"""

    @classmethod
    def cryptor_factory(cls, name=None):
        return Cryptor


class ClsFile(DummyFile):
    """Accepts the extra arguments given by _open_cls"""

    def __init__(self, filename=None, mode=None, fileobj=None,
            chunk_size=cofferfile.CHUNK_SIZE, level_or_option=None,
            zstd_dict=None, cryptor=None, **kwargs):
        super().__init__(filename, mode, fileobj, chunk_size=chunk_size,
            cryptor=cryptor, **kwargs)


def encrypted(data, chunk_size=cofferfile.CHUNK_SIZE):
    """Return data as written by DummyFile"""
    cryptor = Cryptor(chunk_size=chunk_size)
    return cryptor.crypt(data) + cryptor.finish(new_file=not data)


@pytest.fixture
def identity_factory(monkeypatch):
    """Make EncryptFile (used by _open_t) use the identity Cryptor"""
    monkeypatch.setattr(EncryptFile, 'cryptor_factory',
        classmethod(lambda cls, name=None: Cryptor))


# --------------------------------------------------------------------------
# decorator
# --------------------------------------------------------------------------

def test_reify_class_access():
    calls = []

    class Foo:
        @reify
        def bar(cls):
            calls.append(cls)
            return 1

    # reify here is a class-level lazy loader: it calls the wrapped function
    # with the class, and caches the result on the class.
    assert Foo.bar == 1
    assert Foo().bar == 1
    assert calls == [Foo]  # computed once, then cached on the class
    assert Foo.__dict__['bar'] == 1


# --------------------------------------------------------------------------
# text_encoding fallback (python 3.9)
# --------------------------------------------------------------------------

def test_text_encoding_fallback(monkeypatch):
    monkeypatch.delattr(io, 'text_encoding', raising=False)
    ns = runpy.run_path(cofferfile.__file__, run_name='cofferfile_fallback')
    text_encoding = ns['text_encoding']

    assert text_encoding('latin-1') == 'latin-1'

    monkeypatch.setattr(sys, 'flags', types.SimpleNamespace(utf8_mode=1))
    assert text_encoding(None) == 'utf-8'

    monkeypatch.setattr(sys, 'flags', types.SimpleNamespace(utf8_mode=0))
    import locale
    monkeypatch.setattr(locale, 'getlocale', lambda *a, **k: ('en_US', 'UTF-8'))
    assert text_encoding(None) == 'UTF-8'


# --------------------------------------------------------------------------
# Cryptor
# --------------------------------------------------------------------------

def test_cryptor_meta():
    cryptor = Cryptor()
    meta = cryptor.encode_meta(42)
    assert len(meta) == META_SIZE
    # (size, chunk format version, cipher suite version)
    assert cryptor.decode_meta(meta) == (
        42, cofferfile.CURRENT_FORMAT_VERSION, Cryptor.SUITE_VERSION)
    assert cryptor.decode_meta(b'') == (-1, 0, 0)
    assert cryptor.decode_meta(meta[:META_SIZE - 1]) == (-2, 0, 0)
    legacy = Cryptor(format_version=0)
    assert legacy.decode_meta(legacy.encode_meta(42)) == (42, 0, 0)


def test_cryptor_crypt_exact_chunks():
    cryptor = Cryptor(chunk_size=8)
    data = b'a' * 16
    out = cryptor.crypt(data)
    # Each payload carries the authenticated inner header (same size for all)
    size = cryptor.decode_meta(out)[0]
    assert size > 8
    assert len(out) == 2 * (size + META_SIZE)
    assert cryptor.crypt(b'') == b''
    assert cryptor.flush() == b''
    # The stream is complete once the end-of-stream chunk is written
    out += cryptor.finish()
    reader = Cryptor()
    assert reader.decrypt(out) == data
    reader.check_complete()
    # Legacy format : no inner header, no end chunk
    legacy = Cryptor(chunk_size=8, format_version=0)
    out = legacy.crypt(data)
    assert len(out) == 2 * (8 + META_SIZE)
    assert legacy.finish() == b''
    assert Cryptor().decrypt(out) == data


def test_cryptor_decrypt_partial_meta():
    cryptor = Cryptor(chunk_size=8)
    out = cryptor.crypt(b'a' * 8)
    dec = Cryptor()
    # Header incomplete : data is kept for later
    assert dec.decrypt(out[:META_SIZE - 3]) == b''
    assert dec.unused_data == out[:META_SIZE - 3]
    assert dec.decrypt(out[META_SIZE - 3:]) == b'a' * 8


def test_cryptor_decrypt_partial_chunk():
    cryptor = Cryptor(chunk_size=8)
    out = cryptor.crypt(b'b' * 8)
    dec = Cryptor()
    # Header complete but chunk truncated
    assert dec.decrypt(out[:META_SIZE + 3]) == b''
    assert dec.unused_data == out[:META_SIZE + 3]
    assert dec.decrypt(out[META_SIZE + 3:]) == b'b' * 8


def test_cryptor_decrypt_size_and_eof():
    out = Cryptor(chunk_size=16).crypt(b'c' * 16)
    dec = Cryptor()
    assert dec.decrypt(out, 5) == b'c' * 5
    assert dec.unsent_data == b'c' * 11
    assert dec.decrypt(b'', 100) == b'c' * 11
    # Nothing left : end of stream
    assert dec.decrypt(b'') is None
    assert dec.eof is True
    assert dec.needs_input is False


# --------------------------------------------------------------------------
# BaseStream
# --------------------------------------------------------------------------

def test_basestream_checks():
    class Closed(BaseStream):
        pass

    stream = Closed()
    stream.close()
    with pytest.raises(ValueError):
        stream._check_not_closed()

    class Dummy(BaseStream):
        def __init__(self, r, w):
            self._r, self._w = r, w

        def readable(self):
            return self._r

        def writable(self):
            return self._w

    with pytest.raises(io.UnsupportedOperation):
        Dummy(False, True)._check_can_read()
    with pytest.raises(io.UnsupportedOperation):
        Dummy(True, False)._check_can_write()
    Dummy(True, True)._check_can_read()
    Dummy(True, True)._check_can_write()


# --------------------------------------------------------------------------
# DecryptReader
# --------------------------------------------------------------------------

def test_decryptreader_read_all():
    data = b'0123456789' * 100
    reader = DecryptReader(io.BytesIO(encrypted(data, 64)), Cryptor,
        trailing_error=OSError)
    assert reader.read() == data
    assert reader.read() == b''
    assert reader.tell() == len(data)
    reader.close()
    assert reader._decryptor is None


def test_decryptreader_read_zero_and_readinto():
    data = b'abcdef'
    reader = DecryptReader(io.BytesIO(encrypted(data)), Cryptor,
        trailing_error=OSError)
    assert reader.read(0) == b''
    buf = bytearray(4)
    assert reader.readinto(buf) == 4
    assert bytes(buf) == b'abcd'
    assert reader.seekable() is True
    assert reader.readable() is True


def test_decryptreader_truncated_stream():
    reader = DecryptReader(io.BytesIO(b''), Cryptor, trailing_error=OSError)
    with pytest.raises(EOFError):
        reader.read(10)


class _Decryptor:
    """Fake decryptor : reaches a chunk boundary (eof) after each block"""
    instances = []

    def __init__(self, fail=False, **kwargs):
        self.fail = fail
        self.eof = False
        self.needs_input = True
        self.unused_data = None
        self.checked = 0
        _Decryptor.instances.append(self)

    def decrypt(self, data, size=-1):
        if self.fail:
            raise OSError('trailing garbage')
        self.eof = True
        return data

    def check_complete(self):
        self.checked += 1


def test_decryptreader_multiple_streams():
    _Decryptor.instances = []
    reader = DecryptReader(io.BytesIO(b'abcdef'), _Decryptor,
        buffer_size=3, trailing_error=OSError)
    assert reader.read(10) == b'abc'
    # The same decryptor goes on : it holds the state of the stream (which
    # chunk is expected), a new one would forget it
    assert reader.read(10) == b'def'
    assert len(_Decryptor.instances) == 1
    assert reader.read(10) == b''
    # At the real end of the file the last stream must be complete
    assert _Decryptor.instances[0].checked == 1


def test_decryptreader_trailing_error():
    state = {'n': 0}

    def factory(**kwargs):
        state['n'] += 1
        return _Decryptor(fail=state['n'] > 1)

    reader = DecryptReader(io.BytesIO(b'abcdef'), factory,
        buffer_size=3, trailing_error=OSError)
    assert reader.read(10) == b'abc'
    # Trailing data that raises trailing_error is ignored
    state['n'] = 2
    reader._decryptor.fail = True
    assert reader.read(10) == b''
    assert reader._eof is True


def test_decryptreader_seek():
    data = bytes(range(256)) * 40
    reader = DecryptReader(io.BytesIO(encrypted(data, 256)), Cryptor,
        trailing_error=OSError)
    assert reader.seek(100) == 100
    assert reader.read(4) == data[100:104]
    assert reader.seek(10, io.SEEK_CUR) == 114
    assert reader.read(2) == data[114:116]
    # Backward seek rewinds
    assert reader.seek(5) == 5
    assert reader.read(2) == data[5:7]
    # Seek from end needs the size
    assert reader.seek(-10, io.SEEK_END) == len(data) - 10
    assert reader.read() == data[-10:]
    # Size is known now
    assert reader.seek(-20, io.SEEK_END) == len(data) - 20
    # Beyond the end
    assert reader.seek(len(data) + 50) == len(data)
    with pytest.raises(ValueError):
        reader.seek(0, 42)


# --------------------------------------------------------------------------
# _WriteBufferStream
# --------------------------------------------------------------------------

def test_write_buffer_stream():
    fobj = io.BytesIO()
    efile = DummyFile(fileobj=fobj, mode='wb')
    stream = _WriteBufferStream(efile)
    assert stream.seekable() is False
    assert stream.writable() is True
    assert stream.write(b'abc') == 3
    efile.close()


# --------------------------------------------------------------------------
# EncryptFile
# --------------------------------------------------------------------------

def test_encryptfile_repr():
    fobj = io.BytesIO()
    efile = EncryptFile.__new__(EncryptFile)
    efile.myfileobj = fobj
    assert repr(efile).startswith('<EncryptFile ')
    assert 'BytesIO' in repr(efile)


def test_encryptfile_cryptor_factory():
    with pytest.raises(ValueError):
        EncryptFile.cryptor_factory('this-cryptor-does-not-exist')
    entries = EncryptFile.cryptor_factory()
    for entry in entries:
        assert EncryptFile.cryptor_factory(entry.name) is not None
        break


def test_encryptfile_cryptor_factory_py39(monkeypatch):
    fake = types.ModuleType('importlib_metadata')
    monkeypatch.setitem(sys.modules, 'importlib_metadata', fake)
    # Fresh module : the lazy loader is not cached yet
    ns = runpy.run_path(cofferfile.__file__, run_name='cofferfile_py39')

    real = sys.version_info
    sys.version_info = (3, 9, 0)
    try:
        assert ns['EncryptFile']._imp_metadata is fake
    finally:
        sys.version_info = real


def test_encryptfile_invalid_modes():
    with pytest.raises(ValueError):
        DummyFile(fileobj=io.BytesIO(), mode='rt')
    with pytest.raises(ValueError):
        DummyFile(fileobj=io.BytesIO(), mode='rU')
    with pytest.raises(ValueError):
        DummyFile(fileobj=io.BytesIO(), mode='zb')


def test_encryptfile_default_mode_and_name():
    data = b'hello world'

    class Named(io.BytesIO):
        name = 12  # like an fd : not a valid filename

    efile = DummyFile(fileobj=Named(encrypted(data)))
    assert efile.mode == cofferfile.READ
    assert efile.read() == data
    efile.close()


def test_encryptfile_mode_checks():
    fobj = io.BytesIO()
    efile = DummyFile(fileobj=fobj, mode='wb')
    with pytest.raises(io.UnsupportedOperation):
        efile.read()
    with pytest.raises(io.UnsupportedOperation):
        efile.read1()
    with pytest.raises(io.UnsupportedOperation):
        efile.peek(1)
    with pytest.raises(io.UnsupportedOperation):
        efile.rewind()
    with pytest.raises(io.UnsupportedOperation):
        efile.seek(0, io.SEEK_END)
    assert efile.seekable() is False
    efile.close()
    efile.close()  # twice is fine
    with pytest.raises(ValueError):
        efile.flush()
    with pytest.raises(ValueError):
        efile.readline()

    efile = DummyFile(fileobj=io.BytesIO(encrypted(b'abc')), mode='rb')
    with pytest.raises(io.UnsupportedOperation):
        efile.write(b'x')
    efile.close()


def test_encryptfile_read_helpers():
    data = b'line1\nline2\nline3\n' * 50
    efile = DummyFile(fileobj=io.BytesIO(encrypted(data)), mode='rb')
    assert efile.peek(4)[:4] == data[:4]
    assert efile.readline() == b'line1\n'
    assert efile.read1() != b''
    efile.rewind()
    assert efile.read1(5) == data[:5]
    assert len(efile.read1()) > 0
    assert efile.seekable() is True
    assert efile.seek(0) == 0
    assert efile.seek(3, io.SEEK_CUR) == 3
    assert efile.seek(-2, io.SEEK_END) == len(data) - 2
    assert efile.read() == data[-2:]
    efile.close()


def test_encryptfile_fileno(random_path):
    path = os.path.join(random_path, 'fileno.coffer')
    with DummyFile(path, 'wb') as efile:
        assert isinstance(efile.fileno(), int)
        efile.write(b'data')
    with pytest.raises(ValueError):
        efile.fileno()


def test_encryptfile_write_raw_types():
    fobj = io.BytesIO()
    efile = DummyFile(fileobj=fobj, mode='wb')
    assert efile._write_raw(b'abc') == 3
    assert efile._write_raw(bytearray(b'def')) == 3
    assert efile._write_raw(memoryview(b'ghi')) == 3
    assert efile._write_raw(b'') == 0
    assert efile.size == 9
    efile.flush()
    assert Cryptor().decrypt(fobj.getvalue()) == b'abcdefghi'
    efile.close()


def test_encryptfile_write_seek():
    fobj = io.BytesIO()
    efile = DummyFile(fileobj=fobj, mode='wb', chunk_size=16,
        write_buffer_size=16)
    efile.write(b'abc')
    assert efile.tell() == 3
    # Forward seek pads with zeros (more than one buffer)
    efile.seek(100)
    assert efile.tell() == 100
    efile.seek(5, io.SEEK_CUR)
    assert efile.tell() == 105
    with pytest.raises(io.UnsupportedOperation):
        efile.seek(10)
    with pytest.raises(io.UnsupportedOperation):
        efile.seek(0, io.SEEK_END)
    efile.flush()
    assert Cryptor().decrypt(fobj.getvalue()) == b'abc' + b'\0' * 102
    efile.close()


@pytest.mark.xfail(strict=True, reason="seek() in write mode returns a stale "
    "offset : the zero padding is still buffered (tell() flushes, seek() "
    "does not)")
def test_encryptfile_write_seek_return_value():
    efile = DummyFile(fileobj=io.BytesIO(), mode='wb', chunk_size=16,
        write_buffer_size=16)
    efile.write(b'abc')
    assert efile.seek(100) == 100
    efile.close()


# --------------------------------------------------------------------------
# _open_t
# --------------------------------------------------------------------------

@pytest.mark.parametrize('kwargs', [
    {'mode': 'rbt'},
    {'mode': 'rb', 'encoding': 'utf-8'},
    {'mode': 'rb', 'errors': 'strict'},
    {'mode': 'rb', 'newline': '\n'},
])
def test_open_t_invalid_arguments(kwargs):
    with pytest.raises(ValueError):
        _open_t('whatever', **kwargs)


def test_open_t_bad_filename():
    with pytest.raises(TypeError):
        _open_t(12345, 'rb')


def test_open_t_binary(random_path, identity_factory):
    path = os.path.join(random_path, 'bin.coffer')
    data = b'\x00\x01binary' * 100
    with _open_t(path, 'wb') as efile:
        efile.write(data)
    with _open_t(path, 'rb') as efile:
        assert efile.read() == data

    fobj = KeepBytesIO()
    efile = _open_t(fobj, 'wb')
    efile.write(data)
    efile.close()
    fobj.seek(0)
    with _open_t(fobj, 'rb') as efile:
        assert efile.read() == data


def test_open_t_text(random_path, identity_factory):
    path = os.path.join(random_path, 'text.coffer')
    text = 'héllo wörld\nsecond line\n'
    with _open_t(path, 'wt', encoding='utf-8') as efile:
        efile.write(text)
    with _open_t(path, 'rt', encoding='utf-8') as efile:
        assert efile.read() == text

    # Default encoding
    with _open_t(path, 'wt') as efile:
        efile.write('plain ascii')
    with _open_t(path, 'rt') as efile:
        assert efile.read() == 'plain ascii'


# --------------------------------------------------------------------------
# _open_cls
# --------------------------------------------------------------------------

@pytest.mark.parametrize('kwargs', [
    {'mode': 'rbt'},
    {'mode': 'rb', 'encoding': 'utf-8'},
    {'mode': 'rb', 'errors': 'strict'},
    {'mode': 'rb', 'newline': '\n'},
])
def test_open_cls_invalid_arguments(kwargs):
    with pytest.raises(ValueError):
        _open_cls('whatever', coffer_cls=ClsFile, **kwargs)


def test_open_cls_bad_filename():
    with pytest.raises(TypeError):
        _open_cls(12345, 'rb', coffer_cls=ClsFile)


def test_open_cls_binary(random_path):
    path = os.path.join(random_path, 'cls.coffer')
    data = os.urandom(5000)
    with _open_cls(path, 'wb', coffer_cls=ClsFile) as efile:
        efile.write(data)
    with _open_cls(path, 'rb', coffer_cls=ClsFile) as efile:
        assert efile.read() == data

    fobj = KeepBytesIO()
    efile = _open_cls(fobj, 'wb', coffer_cls=ClsFile)
    efile.write(data)
    efile.close()
    fobj.seek(0)
    with _open_cls(fobj, 'rb', coffer_cls=ClsFile) as efile:
        assert efile.read() == data


def test_open_cls_text(random_path):
    path = os.path.join(random_path, 'clstext.coffer')
    text = 'héllo\nwörld\n'
    with _open_cls(path, 'wt', encoding='utf-8', coffer_cls=ClsFile) as efile:
        efile.write(text)
    with _open_cls(path, 'rt', encoding='utf-8', coffer_cls=ClsFile) as efile:
        assert efile.read() == text
    with _open_cls(path, 'rt', coffer_cls=ClsFile) as efile:
        assert efile.read() == text


# --------------------------------------------------------------------------
# decorator : remaining branches
# --------------------------------------------------------------------------

def test_reify_unwraps_classmethod():
    class Foo:
        @reify
        @classmethod
        def bar(cls):
            return cls.__name__

    assert Foo.bar == 'Foo'
    assert Foo().bar == 'Foo'


def test_reify_metadata():
    class Foo:
        @reify
        def bar(cls):
            """Some doc"""
            return 1

    descriptor = Foo.__dict__['bar']
    assert isinstance(descriptor, reify)
    assert descriptor.__name__ == 'bar'
    assert descriptor.__doc__ == 'Some doc'


def test_reify_get_without_objtype():
    class Foo:
        @reify
        def bar(cls):
            return cls

    descriptor = Foo.__dict__['bar']
    # inst is the class itself (python 3.9 classmethod chaining)
    assert descriptor.__get__(Foo) is Foo

    class Baz:
        @reify
        def bar(cls):
            return cls

    descriptor = Baz.__dict__['bar']
    # inst is an instance : the class is deduced from it
    assert descriptor.__get__(Baz()) is Baz


def test_reify_cached_on_subclass_call_once():
    calls = []

    class Foo:
        @reify
        def bar(cls):
            calls.append(cls)
            return len(calls)

    assert Foo.bar == 1
    assert Foo.bar == 1
    assert Foo().bar == 1
    assert len(calls) == 1


# --------------------------------------------------------------------------
# Cryptor lazy loaders and derive
# --------------------------------------------------------------------------

@pytest.fixture
def fresh_cofferfile():
    """A fresh copy of the module : lazy loaders are not cached yet"""
    return runpy.run_path(cofferfile.__file__, run_name='cofferfile_fresh')


def test_cryptor_lazy_loaders(fresh_cofferfile):
    import hashlib
    import secrets
    fresh_cryptor = fresh_cofferfile['Cryptor']
    assert fresh_cryptor._imp_hashlib is hashlib
    assert fresh_cryptor._imp_secrets is secrets


# Only one test uses the default (strong, 256 MiB) cost : the others use the
# frozen profile 1 (16 MiB), so that many parallel workers do not exhaust the
# memory of a CI runner.
LIGHT = dict(profile=1)


def test_cryptor_derive(fresh_cofferfile):
    import hashlib
    fresh_cryptor = fresh_cofferfile['Cryptor']

    # Random salt
    salt, key = fresh_cryptor.derive(b'password', **LIGHT)
    assert len(salt) == 32
    assert len(key) == 32
    assert fresh_cryptor.derive(b'password', **LIGHT)[0] != salt

    # Given salt : deterministic and equal to hashlib.scrypt
    salt = b'0' * 32
    _, key1 = fresh_cryptor.derive(b'password', salt=salt, **LIGHT)
    _, key2 = fresh_cryptor.derive(b'password', salt=salt, **LIGHT)
    assert key1 == key2
    # Profile 1 is the frozen original profile (N=2**14)
    assert key1 == hashlib.scrypt(b'password', salt=salt, n=2 ** 14, r=8,
        p=1, dklen=32, maxmem=0)

    # str passwords are encoded
    ret_salt, key3 = fresh_cryptor.derive('password', salt=salt, **LIGHT)
    assert ret_salt == salt
    assert key3 == key1

    # Parameters are taken into account
    _, key4 = fresh_cryptor.derive(b'password', salt=salt, key_len=16,
        **LIGHT)
    assert len(key4) == 16
    _, key5 = fresh_cryptor.derive(b'other', salt=salt, **LIGHT)
    assert key5 != key1


@pytest.mark.xdist_group('heavy-kdf')
def test_cryptor_derive_default_profile(fresh_cofferfile):
    """The default profile is stronger than profile 1 (N=2**18, 256 MiB)"""
    import hashlib
    fresh_cryptor = fresh_cofferfile['Cryptor']
    salt = b'0' * 32
    _, default = fresh_cryptor.derive(b'password', salt=salt)
    _, legacy = fresh_cryptor.derive(b'password', salt=salt, profile=1)
    assert default != legacy
    assert default == hashlib.scrypt(b'password', salt=salt, n=2 ** 18, r=8,
        p=1, dklen=32, maxmem=2 ** 28 + 2 ** 20)


def test_derive_on_cryptor_class():
    salt, key = Cryptor.derive('pwd', salt=b'1' * 32, N=2 ** 10, allow_weak=True)
    assert salt == b'1' * 32
    assert len(key) == 32


# --------------------------------------------------------------------------
# EncryptFile : custom chunk size and named cryptor
# --------------------------------------------------------------------------

def test_encryptfile_custom_chunk_size_roundtrip():
    chunk_size = 1024
    data = os.urandom(chunk_size * 3 + 17)

    fobj = KeepBytesIO()
    efile = DummyFile(fileobj=fobj, mode='wb', chunk_size=chunk_size)
    assert efile.chunk_size == chunk_size
    efile.write(data)
    efile.close()

    fobj.seek(0)
    with DummyFile(fileobj=fobj, mode='rb', chunk_size=chunk_size) as efile:
        assert efile.read() == data


def test_encryptfile_custom_chunk_size_keeps_explicit_buffer():
    fobj = KeepBytesIO()
    efile = DummyFile(fileobj=fobj, mode='wb', chunk_size=1024,
        write_buffer_size=4096)
    efile.write(b'abc')
    efile.flush()
    assert fobj.getvalue()
    efile.close()


def test_encryptfile_cryptor_factory_named(monkeypatch):
    class FakeEntry:
        name = 'fake'

        def load(self):
            return Cryptor

    class FakeMetadata:
        calls = []

        @classmethod
        def entry_points(cls, **kwargs):
            cls.calls.append(kwargs)
            return [FakeEntry()]

    monkeypatch.setattr(EncryptFile, '_imp_metadata', FakeMetadata)
    assert EncryptFile.cryptor_factory('fake') is Cryptor
    assert FakeMetadata.calls == [
        {'group': 'cofferfile.cryptor', 'name': 'fake'}]


def test_encryptfile_cryptor_factory_ambiguous(monkeypatch):
    class FakeMetadata:
        @staticmethod
        def entry_points(**kwargs):
            return []

    monkeypatch.setattr(EncryptFile, '_imp_metadata', FakeMetadata)
    with pytest.raises(ValueError, match='found 0 matches'):
        EncryptFile.cryptor_factory('missing')


# --------------------------------------------------------------------------
# zstd tools
# --------------------------------------------------------------------------

def test_clean_level_or_option():
    pyzstd = pytest.importorskip('pyzstd')
    from cofferfile.zstd import clean_level_or_option
    CParameter, DParameter = pyzstd.CParameter, pyzstd.DParameter

    assert clean_level_or_option(None) is None
    assert clean_level_or_option(None, 'w') is None

    # Note : CParameter.compressionLevel == DParameter.windowLogMax == 100,
    # they would collide as dict keys
    options = {CParameter.checksumFlag: 1, DParameter.windowLogMax: 20}
    # Reading : only decompression parameters are kept
    assert clean_level_or_option(options, 'r') == {DParameter.windowLogMax: 20}
    assert clean_level_or_option(options, 'rb') == {DParameter.windowLogMax: 20}
    # Writing : only compression parameters are kept
    assert clean_level_or_option(options, 'w') == {CParameter.checksumFlag: 1}
    assert clean_level_or_option(options, 'wb') == {CParameter.checksumFlag: 1}

    # Nothing left after cleaning
    assert clean_level_or_option({CParameter.checksumFlag: 1}, 'r') is None
    assert clean_level_or_option({DParameter.windowLogMax: 20}, 'w') is None
    assert clean_level_or_option({}, 'w') is None


def test_zstdtarfile_roundtrip(tmp_path):
    pyzstd = pytest.importorskip('pyzstd')
    from cofferfile.zstd import ZstdTarFile

    src = tmp_path / 'hello.txt'
    src.write_bytes(b'hello zstd tar' * 100)
    archive = str(tmp_path / 'archive.tar.zst')

    options = {pyzstd.CParameter.checksumFlag: 1,
        pyzstd.DParameter.windowLogMax: 27}
    with ZstdTarFile(archive, 'w', level_or_option=options) as tar:
        tar.add(str(src), arcname='hello.txt')

    with ZstdTarFile(archive, 'r', level_or_option=options) as tar:
        assert tar.getnames() == ['hello.txt']
        assert tar.extractfile('hello.txt').read() == src.read_bytes()

    # Default options
    archive2 = str(tmp_path / 'archive2.tar.zst')
    with ZstdTarFile(archive2, 'w') as tar:
        tar.add(str(src), arcname='hello.txt')
    with ZstdTarFile(archive2) as tar:
        assert tar.getnames() == ['hello.txt']


def test_zstdtarfile_init_failure_closes_zstd_file(tmp_path, monkeypatch):
    pytest.importorskip('pyzstd')
    import tarfile
    from cofferfile import zstd as zstd_mod

    closed = []
    real_close = zstd_mod.ZstdFile.close

    def tracking_close(self):
        closed.append(True)
        return real_close(self)

    monkeypatch.setattr(zstd_mod.ZstdFile, 'close', tracking_close)

    bad = tmp_path / 'bad.tar.zst'
    bad.write_bytes(b'this is not a zstd archive')
    with pytest.raises(Exception):
        zstd_mod.ZstdTarFile(str(bad), 'r')
    assert closed
