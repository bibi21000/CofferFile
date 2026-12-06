"""

.. include:: ../README.md
   :start-line: 1

"""
__author__ = 'bibi21000 aka Sébastien GALLET'
__email__ = 'bibi21000@gmail.com'

import builtins
import io
import logging
import os
import struct
import sys
import tarfile
from typing import NamedTuple

from cofferfile.decorator import reify
from cofferfile.errors import (
    CofferError,
    IntegrityError,
    LegacyFormatError,
    TruncatedError,
    UnsupportedVersionError,
)
from cofferfile.formats import (
    CURRENT_FORMAT_VERSION,
    FORMAT_LEGACY,
    StreamState,
    get_chunk_format,
)
from cofferfile.kdf import KdfProfiles

__all__ = ["CofferError", "Cryptor", "EncryptFile", "FormatInfo", "IntegrityError",
    "KdfProfiles", "LegacyFormatError", "TruncatedError", "UnsupportedVersionError",
    "_open_cls", "_open_t", "read_format_info"]

READ = 'rb'
WRITE = 'wb'
APPEND = 'ab'
EXCLUSIVE = 'xb'

# Changing these constants will break current format !!!
# Header of a chunk : 8 little endian unsigned 32 bits words
#   0 : size of the encrypted payload
#   1 : chunk format version (0 : legacy, see cofferfile.formats)
#   2 : cipher suite version (see Cryptor.SUITE_VERSION)
#   3-7 : reserved, written as 0
META_CHUNK = 4
META_RESERV = 7
META_SIZE = META_RESERV * META_CHUNK + META_CHUNK
META_STRUCT = struct.Struct('<8I')
assert META_STRUCT.size == META_SIZE

# These one are default for class instanciation
BUFFER_SIZE = 1024 * 64
CHUNK_SIZE = BUFFER_SIZE - META_SIZE
WRITE_BUFFER_SIZE = 5 * BUFFER_SIZE

# Upper bound for the size of an *encrypted* chunk accepted when reading.
# The size is read from the (unauthenticated) chunk header : without a limit,
# a crafted file announcing a 4 GiB chunk forces the reader to buffer the whole
# file in memory before failing. 64 MiB is far above any sane chunk_size
# (default : 64 KiB). Writers are limited to half of it, to leave room for the
# expansion of the cipher (Fernet encodes in base64 : +33%).
MAX_CHUNK_SIZE = 64 * 1024 * 1024

# Default filter for tar extraction : refuses absolute paths, path traversal,
# links pointing outside the destination, device files, and clears setuid bits.
# Python >= 3.14 does it by default, but not the previous versions.
# Use extract(..., filter='fully_trusted') for an archive you trust.
SAFE_EXTRACTION_FILTER = getattr(tarfile, 'data_filter', None)

log = logging.getLogger('cofferfile')

if hasattr(io, "text_encoding"):
    text_encoding = io.text_encoding
else:
    # For python 3.9
    def text_encoding(encoding) -> str:
        if encoding is not None:
            return encoding
        if sys.flags.utf8_mode:
            return "utf-8"
        import locale
        _, encoding=locale.getlocale()
        return encoding

class BaseStream(io.BufferedIOBase):
    """Mode-checking helper functions."""

    def _check_not_closed(self):
        if self.closed:
            raise ValueError("I/O operation on closed file")

    def _check_can_read(self):
        if not self.readable():
            raise io.UnsupportedOperation("File not open for reading")

    def _check_can_write(self):
        if not self.writable():
            raise io.UnsupportedOperation("File not open for writing")

    # ~ def _check_can_seek(self):
        # ~ if not self.readable():
            # ~ raise io.UnsupportedOperation("Seeking is only supported "
              # ~ "on files open for reading")
        # ~ if not self.seekable():
            # ~ raise io.UnsupportedOperation("The underlying file object "
              # ~ "does not support seeking")


class DecryptReader(io.BufferedIOBase):
    """Adapts the decryptor API to a RawIOBase reader API"""

    def __init__(self, fp, decrypt_factory, buffer_size=BUFFER_SIZE,
            trailing_error=(), **decrypt_args):

        self._fp = fp
        self.buffer_size = buffer_size
        self._eof = False
        self._pos = 0  # Current offset in decrypted stream

        # Set to size of decrypted stream once it is known, for SEEK_END
        self._size = -1

        # Save the decryptor factory and arguments.
        # If the file contains multiple compressed streams, each
        # stream will need a separate decryptor object. A new decryptor
        # object is also needed when implementing a backwards seek().
        self._decrypt_factory = decrypt_factory
        self._decrypt_args = decrypt_args
        self._decryptor = self._decrypt_factory(**self._decrypt_args)

        # Exception class to catch from decryptor signifying invalid
        # trailing data to ignore
        self._trailing_error = trailing_error
        self._marks = 0
        # ~ self._old_data = None

    def close(self):
        """Close reader"""
        self._decryptor = None
        return super().close()

    def seekable(self):
        """Is reader seekable"""
        return self._fp.seekable()

    def readable(self):
        """Is reader readable"""
        return self._fp.readable()

    def readinto(self, b):
        """Get readinto"""
        # ~ print(type(b))
        with memoryview(b) as view, view.cast("B") as byte_view:
            data = self.read(len(byte_view))
            # ~ if self._old_data == data:
                # ~ log.warning('duplicate')
            # ~ self._old_data = data
            # ~ log.debug('readinto : %s, byte_view size %s mark %s' %
                # ~ (len(data), len(byte_view), self._marks))
            # ~ log.debug('readinto : %s' %(byte_view))
            byte_view[:len(data)] = data
        return len(data)

    def read(self, size=-1):
        """Read"""
        if size < 0:
            return self.readall()
        if not size or self._eof:
            return b""
        data = None  # Default if EOF is encountered
        # Depending on the input data, our call to the decryptor may not
        # return any data. In this case, try again after reading another block.
        while True:
            if self._decryptor.eof:
                # The data received so far ended on a chunk boundary : there may
                # be more. The same decryptor is kept, it holds the state of the
                # stream (a new one would forget which chunk is expected).
                rawblock = (self._decryptor.unused_data or
                    self._fp.read(self.buffer_size))
                if not rawblock:
                    break
                try:
                    data = self._decryptor.decrypt(rawblock, size)
                    self._marks += 1
                except self._trailing_error:
                    # Trailing data isn't a valid stream; ignore it.
                    self._marks = 0
                    break
            else:
                # ~ log.debug('here %s'%size)
                if self._decryptor.needs_input:
                    rawblock = self._fp.read(self.buffer_size)
                    if not rawblock:
                        raise TruncatedError("Encrypted file ended in the middle of a chunk")
                else:
                    rawblock = b""
                # ~ log.debug('rawblock %s'%len(rawblock))
                data = self._decryptor.decrypt(rawblock, size)
                self._marks += 1
            # ~ log.debug("read : data %s, len data %s, unused_data %s, unsent_data %s" %
            # ~ (type(data), len(data) if data is not None else 0, len(self._decryptor.unused_data) if self._decryptor.unused_data is not None else 0, len(self._decryptor.unsent_data)))
            if data:
                break
        if not data:
            # End of the file : the last stream must be complete
            self._decryptor.check_complete()
            self._eof = True
            self._size = self._pos
            return b""
        self._pos += len(data)
        # ~ log.debug("read : data %s, len data %s" % (type(data), len(data)))
        return data

    def readall(self):
        """Read all"""
        chunks = []
        # sys.maxsize means the max length of output buffer is unlimited,
        # so that the whole input buffer can be decrypted within one
        # .decrypt() call.
        while data := self.read(sys.maxsize):
            chunks.append(data)

        return b"".join(chunks)

    # Rewind the file to the beginning of the data stream.
    def rewind(self):
        """Rewind"""
        self._fp.seek(0)
        self._eof = False
        self._pos = 0
        self._decryptor = self._decrypt_factory(**self._decrypt_args)

    def seek(self, offset, whence=io.SEEK_SET):
        """Seek"""
        # Recalculate offset as an absolute file position.
        if whence == io.SEEK_SET:
            pass
        elif whence == io.SEEK_CUR:
            offset = self._pos + offset
        elif whence == io.SEEK_END:
            # Seeking relative to EOF - we need to know the file's size.
            if self._size < 0:
                while self.read(io.DEFAULT_BUFFER_SIZE):
                    pass
            offset = self._size + offset
        else:
            raise ValueError(f"Invalid value for whence: {whence}")

        # Make it so that offset is the number of bytes to skip forward.
        if offset < self._pos:
            self.rewind()
        else:
            offset -= self._pos

        # Read and discard data until we reach the desired position.
        while offset > 0:
            data = self.read(min(io.DEFAULT_BUFFER_SIZE, offset))
            if not data:
                break
            offset -= len(data)

        return self._pos

    def tell(self):
        """Return the current file position."""
        return self._pos


class Cryptor:
    """Base class of the ciphers: framing, versions, integrity of the sequence.

    The base class is the identity cipher (it does not encrypt): subclasses
    implement :meth:`_encrypt` and :meth:`_decrypt` for one chunk.

    Three independent versions are involved (see ``docs/UPGRADING.md``):

    - the **chunk format version** (``format_version``): how the plaintext of a
      chunk is organised (sequence integrity). See ``cofferfile.formats``.
    - the **cipher suite version** (``SUITE_VERSION``): which algorithm and
      parameters encrypt the chunk. Stored in each chunk header.
    - the **KDF profile** (``KDF_PROFILES``): how a password becomes a key.
      Not stored in the files (the application keeps it with the salt).

    :param chunk_size: size of the plaintext chunks (writing).
    :param max_chunk_size: biggest encrypted chunk accepted (reading).
    :param format_version: chunk format to write; default ``CURRENT_FORMAT_VERSION``.
    :param allow_legacy: when False, refuse to read legacy (version 0) chunks.
    """

    SUITE_VERSION = 0
    """Cipher suite written in the chunk headers. Bump it (and keep the old
    implementation as ``_decrypt_suite_<n>``) when the algorithm changes."""

    KDF_PROFILES = KdfProfiles({
        # Frozen: never edit a profile, add a new one.
        1: {'key_len': 32, 'N': 2 ** 14, 'r': 8, 'p': 1, 'salt_len': 32},
        2: {'key_len': 32, 'N': 2 ** 18, 'r': 8, 'p': 1, 'salt_len': 32},
    }, default=2)
    """Versioned parameters of :meth:`derive`."""

    def __init__(self, chunk_size=CHUNK_SIZE, max_chunk_size=MAX_CHUNK_SIZE,
            format_version=None, allow_legacy=True):

        # A null or negative chunk_size would silently write nothing at all
        if isinstance(chunk_size, bool) or not isinstance(chunk_size, int) or chunk_size <= 0:
            raise ValueError(f"Invalid chunk_size: {chunk_size!r} (must be a positive integer)")
        # Writers are limited by the format (MAX_CHUNK_SIZE), whatever limit a
        # reader is configured with : a file we write must be readable.
        if chunk_size > MAX_CHUNK_SIZE // 2:
            raise ValueError(f"Invalid chunk_size: {chunk_size!r} "
                f"(maximum is {MAX_CHUNK_SIZE // 2})")
        if isinstance(max_chunk_size, bool) or not isinstance(max_chunk_size, int) or max_chunk_size <= 0:
            raise ValueError(f"Invalid max_chunk_size: {max_chunk_size!r} (must be a positive integer)")
        if format_version is None:
            format_version = CURRENT_FORMAT_VERSION
        get_chunk_format(format_version)  # UnsupportedVersionError if unknown
        self.chunk_size = chunk_size
        self.max_chunk_size = max_chunk_size
        self.format_version = format_version
        self.allow_legacy = bool(allow_legacy)
        self._wstate = StreamState()   # stream being written
        self._rstate = StreamState()   # stream being read
        self._marks = 0
        self.eof = False
        self.needs_input = True
        # Bytes of an incomplete chunk (bytearray) and the total number of bytes
        # (header included) needed to complete it.
        self.unused_data = None
        self._need = 0
        self.unsent_data = b''
        self.pos = 0
        log.debug("Cryptor initialized")

    @reify
    def _imp_hashlib(cls):
        """Lazy loader for hashlib"""
        import importlib
        return importlib.import_module('hashlib')

    @reify
    def _imp_secrets(cls):
        """Lazy loader for secrets
        """
        import importlib
        return importlib.import_module('secrets')

    # ------------------------------------------------------ key derivation

    @classmethod
    def kdf_params(cls, profile=None, **overrides):
        """Return the parameters of a KDF profile (the default one if None).

        Store the profile number with the salt: it is the only way to derive
        again the key after the defaults are strengthened.
        """
        return cls.KDF_PROFILES.params(profile, **overrides)

    @classmethod
    def _scrypt(cls, password, salt, key_len, N, r, p, maxmem=0):
        """scrypt from hashlib. With ``maxmem=0`` the memory limit is computed
        from the parameters: the default of OpenSSL (32 MiB) refuses N >= 2**15."""
        if not maxmem:
            maxmem = 128 * r * (N + p + 2) + 1024 * 1024
        return cls._imp_hashlib.scrypt(password, salt=salt, n=N, r=r, p=p,
            dklen=key_len, maxmem=maxmem)

    @classmethod
    def derive(cls, password, salt=None, key_len=None, N=None, r=None, p=None,
            maxmem=0, *, profile=None):
        """Derive a key from password (experimental)

        The parameters come from the KDF profile (``profile=None``: the
        default, i.e. the strongest). Explicit ``key_len``, ``N``, ``r``, ``p``
        override the profile. Returns ``(salt, key)``.
        """
        params = cls.kdf_params(profile, key_len=key_len, N=N, r=r, p=p)
        if salt is None:
            salt = cls._imp_secrets.token_bytes(params['salt_len'])
        if isinstance(password, str):
            password = password.encode()
        return salt, cls._scrypt(password, salt, params['key_len'],
            params['N'], params['r'], params['p'], maxmem)

    # ------------------------------------------------------------ encryption

    def _encrypt(self, chunk):
        return chunk

    def _decrypt(self, chunk):
        return chunk

    def _encrypt_suite(self, chunk):
        """Encrypt with the current suite (``SUITE_VERSION``)."""
        return self._encrypt(chunk)

    def _decrypt_suite(self, suite, chunk):
        """Decrypt a chunk written with cipher suite ``suite``.

        The current suite uses :meth:`_decrypt`; an older one is delegated to
        ``_decrypt_suite_<n>`` if the cipher defines it.
        """
        if suite == self.SUITE_VERSION:
            return self._decrypt(chunk)
        legacy = getattr(self, f"_decrypt_suite_{suite}", None)
        if legacy is None:
            raise UnsupportedVersionError(
                f"Unsupported cipher suite {suite} for {type(self).__name__} "
                f"(current: {self.SUITE_VERSION}). The file was probably written by a newer release.")
        return legacy(chunk)

    # --------------------------------------------------------------- framing

    def encode_meta(self, chunk_size):
        """Always return 32 (META_SIZE) bytes string: the header of a chunk
        (size, chunk format version, cipher suite version, 5 reserved words).
        """
        return META_STRUCT.pack(chunk_size, self.format_version, self.SUITE_VERSION,
            0, 0, 0, 0, 0)

    def decode_meta(self, data):
        """Decode the header of a chunk.

        Return ``(size, format_version, suite_version)``, where ``size`` is the
        length of the encrypted payload, -1 if there is no data to decode, and
        -2 if there is not enough data.
        """
        meta = data[:META_SIZE]
        if len(meta) == 0:
            return -1, 0, 0
        if len(meta) < META_SIZE:
            return -2, 0, 0
        words = META_STRUCT.unpack(meta)
        return words[0], words[1], words[2]

    def crypt(self, data):
        """Crypt data"""
        # A list + join : "ret += ..." copies the whole result each time (quadratic)
        chunk_format = get_chunk_format(self.format_version)
        parts = []
        beg = 0
        while True:
            chunk = data[beg:beg + self.chunk_size]
            if len(chunk) == 0:
                break
            enc = self._encrypt_suite(chunk_format.seal(self._wstate, chunk))
            self._marks += 1
            parts.append(self.encode_meta(len(enc)))
            parts.append(enc)
            if len(chunk) < self.chunk_size:
                break
            beg += self.chunk_size

        # ~ log.debug("CofferEncryptor.compress : len ret %s, chunk size %s, marks %s" %
            # ~ (len(ret), self.chunk_size, self._marks))
        return b''.join(parts)

    def finish(self, new_file=False):
        """Return the bytes closing the stream (the end-of-stream chunk).

        Called once, when the file is closed. Without it, a reader can not tell
        a complete file from one truncated at a chunk boundary.
        ``new_file`` is True if the file was created (or truncated).
        """
        chunk_format = get_chunk_format(self.format_version)
        if not chunk_format.needs_final(self._wstate, new_file):
            return b''
        enc = self._encrypt_suite(chunk_format.seal(self._wstate, b'', final=True))
        self._marks += 1
        return self.encode_meta(len(enc)) + enc

    def flush(self):
        """Flush"""
        return b''

    def check_complete(self):
        """Raise :class:`TruncatedError` if the data read ends inside a stream.

        Called by the reader when the end of the file is reached.
        """
        if self._rstate.open:
            raise TruncatedError("End of file reached before the end-of-stream marker: "
                "the file is truncated or chunks were removed")

    def decrypt(self, data, size=-1):
        """Decrypt data"""
        beg = 0
        parts = []
        # ~ len_data = len(data)
        self.eof = False
        self.needs_input = True
        # ~ log.debug("len data %s dat %s, size %s" % (len(data), data[:15], size))
        parse = True
        if self.unused_data is not None:
            # An incomplete chunk is waiting : just append the new bytes
            # (amortized O(1)) until it is complete. Concatenating
            # "unused_data + data" at each call is quadratic : a chunk header
            # announcing a huge size could burn the CPU of the reader.
            self.unused_data.extend(data)
            if len(self.unused_data) < self._need:
                parse = False
            else:
                data = bytes(self.unused_data)
                self.unused_data = None
        if parse:
            view = memoryview(data)
            try:
                while True:
                    size_data, format_version, suite = self.decode_meta(view[beg:])
                    if size_data == -1:
                        # ~ log.debug('len %s'%len(size_struct))
                        self.needs_input = False
                        self.eof = True
                        break
                    if size_data == -2:
                        self.unused_data = bytearray(view[beg:])
                        self._need = META_SIZE
                        break
                    # The header is not authenticated : never trust it blindly
                    if size_data > self.max_chunk_size:
                        raise ValueError(f"Encrypted chunk too large ({size_data} bytes, "
                            f"maximum is {self.max_chunk_size}) : corrupted or malicious file")
                    if format_version == FORMAT_LEGACY and not self.allow_legacy:
                        raise LegacyFormatError(
                            "Legacy (version 0) chunk refused: it has no protection against "
                            "removed or reordered chunks. Rewrite the file, or use allow_legacy=True.")
                    chunk_format = get_chunk_format(format_version)
                    end = beg + META_SIZE + size_data
                    if end > len(data):
                        self.unused_data = bytearray(view[beg:])
                        self._need = META_SIZE + size_data
                        break
                    plain = self._decrypt_suite(suite, bytes(view[beg + META_SIZE:end]))
                    parts.append(chunk_format.unseal(self._rstate, plain))
                    beg = end
            finally:
                view.release()
        ret = self.unsent_data + b"".join(parts)
        if self.eof is True and len(ret) > 0:
            self.eof = False
        if self.eof is True and len(ret) == 0:
            self.needs_input = False
            return None
        if size > 0 and len(ret) > size:
            self.unsent_data = ret[size:]
            ret = ret[:size]
        else:
            self.unsent_data = b''
        return ret


class _WriteBufferStream(io.RawIOBase):
    """Minimal object to pass WriteBuffer flushes into CofferFile"""
    def __init__(self, fernet_file):

        self.fernet_file = fernet_file

    def write(self, data):
        """Write data"""
        return self.fernet_file._write_raw(data)

    def seekable(self):
        """Is seekable"""
        return False

    def writable(self):
        """Is writable"""
        return True


class EncryptFile(BaseStream):
    """The CofferFile class simulates most of the methods of a file object with
    the exception of the truncate() method.

    This class only supports opening files in binary mode.

    `cofferfile.decorator`
    `cofferfile.aes`

    """

    myfileobj = None
    """Overridden with internal file object to be closed, if only a filename
    is passed in"""

    def __init__(self, filename=None, mode=None, fileobj=None,
            chunk_size=CHUNK_SIZE, write_buffer_size=WRITE_BUFFER_SIZE,
            cryptor=None, format_version=None, allow_legacy=True, **cryptor_args):
        """Constructor for the CofferFile class.

        At least one of fileobj and filename must be given a
        non-trivial value.

        The new class instance is based on fileobj, which can be a regular
        file, an io.BytesIO object, or any other object which simulates a file.
        It defaults to None, in which case filename is opened to provide
        a file object.

        When fileobj is not None, the filename argument is only used to be
        included in the gzip file header, which may include the original
        filename of the uncompressed file.  It defaults to the filename of
        fileobj, if discernible; otherwise, it defaults to the empty string,
        and in this case the original filename is not included in the header.

        The mode argument can be any of 'r', 'rb', 'a', 'ab', 'w', 'wb', 'x', or
        'xb' depending on whether the file will be read or written.  The default
        is the mode of fileobj if discernible; otherwise, the default is 'rb'.
        A mode of 'r' is equivalent to one of 'rb', and similarly for 'w' and
        'wb', 'a' and 'ab', and 'x' and 'xb'.

        The fernet_key argument is the Coffer key used to crypt/decrypt data.

        Encryption is done by chunks to reduce memory footprint. The default
        chunk_size is 64KB.

        The files written use the format ``format_version`` (default: the
        current one, ``cofferfile.formats.CURRENT_FORMAT_VERSION``). Files of
        every older version can be read, unless ``allow_legacy`` is False: it
        then refuses the legacy (version 0) files, which have no protection of
        the sequence of chunks.
        """
        # Keep the object safe for close() / __del__ if the constructor fails
        self.fileobj = None
        self.chunk_size = chunk_size
        if self.chunk_size != CHUNK_SIZE and write_buffer_size == WRITE_BUFFER_SIZE:
            write_buffer_size = 5 * (self.chunk_size + META_SIZE)
        if mode and ('t' in mode or 'U' in mode):
            raise ValueError(f"Invalid mode: {mode!r}")
        if mode and 'b' not in mode:
            mode += 'b'
        if filename is None:
            filename = getattr(fileobj, 'name', '')
            if not isinstance(filename, (str, bytes)):
                filename = ''
        else:
            filename = os.fspath(filename)

        cryptor_cls = self.cryptor_factory(cryptor)
        if format_version is not None:
            cryptor_args['format_version'] = format_version
        if not allow_legacy:
            cryptor_args['allow_legacy'] = False

        if mode is None:
            mode = 'rb' if fileobj is None else getattr(fileobj, 'mode', 'rb')
        if not isinstance(mode, str) or not mode.startswith(('r', 'w', 'a', 'x')):
            raise ValueError(f"Invalid mode: {mode!r}")

        if mode.startswith('r'):
            self.mode = READ
        else:
            self.mode = WRITE
            # In 'w' and 'x' modes the file starts empty in this session
            self._new_file = mode.startswith(('w', 'x'))
            self._init_write(filename)
            # Check the key and the parameters BEFORE opening the file :
            # open(..., 'wb') truncates an existing file, and we must not
            # destroy data because of an invalid key.
            self.crypt = cryptor_cls(chunk_size=self.chunk_size, **cryptor_args)
            self._buffer_size = write_buffer_size

        opened_here = fileobj is None
        if opened_here:
            fileobj = builtins.open(filename, mode) # noqa SIM115
        try:
            if self.mode == READ:
                raw = DecryptReader(fileobj,
                    cryptor_cls, trailing_error=OSError, **cryptor_args)
                self._buffer = io.BufferedReader(raw)
            else:
                self._buffer = io.BufferedWriter(_WriteBufferStream(self),
                                                 buffer_size=self._buffer_size)
        except BaseException:
            # Do not leak the file descriptor we opened
            if opened_here:
                fileobj.close()
            raise

        self.myfileobj = fileobj
        self.fileobj = fileobj
        # ~ log.debug("Init CofferFile")

    # ~ @property
    # ~ def mtime(self):
        # ~ """Last modification time read from stream, or None"""
        # ~ return self._buffer.raw._last_mtime

    def __repr__(self):
        s = repr(self.myfileobj)
        return '<EncryptFile ' + s[1:-1] + ' ' + hex(id(self)) + '>'

    @reify
    def _imp_metadata(cls):
        """Lazy loader for metadata"""
        import importlib
        if sys.version_info < (3, 10):
            return importlib.import_module('importlib_metadata')
        else:
            return importlib.import_module('importlib.metadata')

    @classmethod
    def cryptor_factory(self, name=None):
        """Get cryptor from name"""
        if name is None:
            return self._imp_metadata.entry_points(group='cofferfile.cryptor')
        else:
            crpt = self._imp_metadata.entry_points(group='cofferfile.cryptor', name=name)
            if len(crpt) != 1:
                raise IndexError(f"Problem loading {name} : found {len(crpt)} matches")
            return next(iter(crpt)).load()
            # ~ return tuple(crpt)[0].load()

    def _init_write(self, filename):
        self.name = filename
        self.size = 0
        self.writebuf = []
        self.bufsize = 0
        self.offset = 0  # Current file offset for seek(), tell(), etc

    def tell(self):
        """Return the current file position."""
        self._check_not_closed()
        self._buffer.flush()
        return super().tell()

    def write(self, data):
        """Write a byte string to the file.

        Returns the number of uncompressed bytes written, which is
        always the length of data in bytes. Note that due to buffering,
        the file on disk may not reflect the data written until close()
        is called.
        """
        self._check_can_write()
        return self._buffer.write(data)

    def _write_raw(self, data):
        # Called by our self._buffer underlying WriteBufferStream.
        if isinstance(data, (bytes, bytearray)):
            length = len(data)
        else:
            # ~ print(type(data))
            # accept any data that supports the buffer protocol
            data = memoryview(data)
            length = data.nbytes
            data = data.tobytes()

        if length > 0:
            self.fileobj.write(self.crypt.crypt(data))
            self.size += length
            self.offset += length

        return length

    def read(self, size=-1):
        """Read up to size uncompressed bytes from the file.

        If size is negative or omitted, read until EOF is reached.
        Returns b'' if the file is already at EOF.
        """
        self._check_can_read()
        return self._buffer.read(size)

    def read1(self, size=-1):
        """Read up to size uncompressed bytes, while trying to avoid
        making multiple reads from the underlying stream. Reads up to a
        buffer's worth of data if size is negative.

        Returns b'' if the file is at EOF.
        """
        self._check_can_read()
        if size < 0:
            size = io.DEFAULT_BUFFER_SIZE
        return self._buffer.read1(size)

    def peek(self, n):
        """Return buffered data without advancing the file position.

        Always returns at least one byte of data, unless at EOF.
        The exact number of bytes returned is unspecified.
        """
        self._check_can_read()
        return self._buffer.peek(n)

    @property
    def closed(self):
        """True if this file is closed."""
        return self.fileobj is None

    def close(self):
        """Flush and close the file.

        May be called more than once without error. Once the file is
        closed, any other operation on it will raise a ValueError.
        """
        fileobj = self.fileobj
        if fileobj is None or self._buffer.closed:
            return
        try:
            if self.mode == WRITE:
                self._buffer.flush()
                # End-of-stream marker (and content of a new empty file)
                tail = self.crypt.finish(new_file=self._new_file)
                if tail:
                    fileobj.write(tail)
            elif self.mode == READ:
                self._buffer.close()
        finally:
            self.fileobj = None
            myfileobj = self.myfileobj
            if myfileobj:
                self.myfileobj = None
                myfileobj.close()

    def flush(self):
        """Flush buffers to disk."""
        self._check_not_closed()
        if self.mode == WRITE:
            self._buffer.flush()
            # Ensure the compressor's buffer is flushed
            self.fileobj.write(self.crypt.flush())
            self.fileobj.flush()

    def fileno(self):
        """Invoke the underlying file object's fileno() method.

        This will raise AttributeError if the underlying file object
        doesn't support fileno().
        """
        self._check_not_closed()
        return self.fileobj.fileno()

    def rewind(self):
        '''Return the uncompressed stream file position indicator to the
        beginning of the file
        '''
        if self.mode != READ:
            raise io.UnsupportedOperation("Can't rewind in write mode")
        self._buffer.seek(0)

    def readable(self):
        """Return whether the file was opened for reading."""
        self._check_not_closed()
        return self.mode == READ

    def writable(self):
        """Return whether the file was opened for writing."""
        self._check_not_closed()
        return self.mode == WRITE

    def seekable(self):
        """Return whether the file supports seeking. (experimental)"""
        return self.readable() and self._buffer.seekable()

    def seek(self, offset, whence=io.SEEK_SET):
        """Change the file position. (experimental)

        The new position is specified by offset, relative to the
        position indicated by whence. Values for whence are:

            0: start of stream (default); offset must not be negative
            1: current stream position
            2: end of stream; offset must not be positive

        Returns the new file position.

        Note that seeking is emulated, so depending on the parameters,
        this operation may be extremely slow.
        """
        # ~ self._check_can_seek()
        if self.mode == WRITE:
            self._check_not_closed()
            # Flush buffer to ensure validity of self.offset
            self._buffer.flush()
            if whence != io.SEEK_SET:
                if whence == io.SEEK_CUR:
                    offset = self.offset + offset
                else:
                    raise io.UnsupportedOperation('Seek from end not supported')
            if offset < self.offset:
                raise io.UnsupportedOperation('Negative seek in write mode not supported')
            count = offset - self.offset
            chunk = b'\0' * self._buffer_size
            for i in range(count // self._buffer_size):
                self.write(chunk)
            self.write(b'\0' * (count % self._buffer_size))

        elif self.mode == READ:
            self._check_not_closed()
            return self._buffer.seek(offset, whence)

        return self.offset

    def readline(self, size=-1):
        """Read a line of uncompressed bytes from the file.

        The terminating newline (if present) is retained. If size is
        non-negative, no more than size bytes will be read (in which
        case the line may be incomplete). Returns b'' if already at EOF.
        """
        self._check_not_closed()
        return self._buffer.readline(size)


class FormatInfo(NamedTuple):
    """What :func:`read_format_info` found in a file."""

    chunks: int
    """Number of chunks."""
    format_versions: tuple
    """Sorted chunk format versions present (0 is the legacy format)."""
    suite_versions: tuple
    """Sorted cipher suite versions present."""

    @property
    def has_legacy(self):
        """True if the file contains legacy (version 0) chunks: rewrite it to
        get the protection of the current format."""
        return FORMAT_LEGACY in self.format_versions

    @property
    def is_current(self):
        """True if the file only uses the current chunk format."""
        return self.format_versions == (CURRENT_FORMAT_VERSION,)


def read_format_info(file):
    """Tell which format versions a file uses, **without the key**.

    Only the chunk headers are read (and skipped over the payloads), so it is
    cheap on big files. It is *not* an integrity check: the headers are not
    authenticated. Use it to find the files to rewrite after an upgrade.

    :param file: a filename or a binary file object opened for reading.
    :raises TruncatedError: the file ends inside a chunk.
    """
    opened = None
    if isinstance(file, (str, bytes, os.PathLike)):
        fp = opened = builtins.open(file, 'rb') # noqua SIM115
    else:
        fp = file
    try:
        seekable = fp.seekable()
        if seekable:
            start = fp.tell()
            end = fp.seek(0, io.SEEK_END)
            fp.seek(start)
        chunks, formats, suites = 0, set(), set()
        while True:
            head = fp.read(META_SIZE)
            if not head:
                break
            if len(head) < META_SIZE:
                raise TruncatedError("File ends inside a chunk header")
            size, format_version, suite = META_STRUCT.unpack(head)[:3]
            if size > MAX_CHUNK_SIZE:
                raise ValueError(f"Encrypted chunk too large ({size} bytes): not a coffer file?")
            if seekable:
                if fp.tell() + size > end:
                    raise TruncatedError("File ends inside a chunk")
                fp.seek(size, io.SEEK_CUR)
            elif len(fp.read(size)) < size:
                raise TruncatedError("File ends inside a chunk")
            chunks += 1
            formats.add(format_version)
            suites.add(suite)
        return FormatInfo(chunks, tuple(sorted(formats)), tuple(sorted(suites)))
    finally:
        if opened is not None:
            opened.close()


def _open_t(filename, mode="rb",
         encoding=None, errors=None, newline=None,
         chunk_size=CHUNK_SIZE,
         cryptor=None, **cryptor_args):
    """Open a Fernet file in binary or text mode.

    The filename argument can be an actual filename (a str or bytes object), or
    an existing file object to read from or write to.

    The mode argument can be "r", "rb", "w", "wb", "x", "xb", "a" or "ab" for
    binary mode, or "rt", "wt", "xt" or "at" for text mode. The default mode is
    "rb".

    For binary mode, this function is equivalent to the FernetFile constructor:
    FernetFile(filename, mode, fernet_key). In this case, the encoding, errors
    and newline arguments must not be provided.

    For text mode, a FernetFile object is created, and wrapped in an
    io.TextIOWrapper instance with the specified encoding, error handling
    behavior, and line ending(s).

    Encryption is done by chunks to reduce memory footprint. The default
    chunk_size is 64KB.
    """
    if "t" in mode:
        if "b" in mode:
            raise ValueError(f"Invalid mode: {mode!r}")
    else:
        if encoding is not None:
            raise ValueError("Argument 'encoding' not supported in binary mode")
        if errors is not None:
            raise ValueError("Argument 'errors' not supported in binary mode")
        if newline is not None:
            raise ValueError("Argument 'newline' not supported in binary mode")

    frnt_mode = mode.replace("t", "")
    if isinstance(filename, (str, bytes, os.PathLike)):
        binary_file = EncryptFile(filename, mode=frnt_mode, chunk_size=chunk_size, cryptor=cryptor, **cryptor_args)
    elif hasattr(filename, "read") or hasattr(filename, "write"):
        binary_file = EncryptFile(None, mode=frnt_mode, fileobj=filename, chunk_size=chunk_size, cryptor=cryptor, **cryptor_args)
    else:
        raise TypeError("filename must be a str or bytes object, or a file")

    if "t" in mode:
        encoding = text_encoding(encoding)
        return io.TextIOWrapper(binary_file, encoding, errors, newline)
    else:
        return binary_file


def _open_cls(filename, mode="r",
         encoding=None, errors=None, newline=None,
         chunk_size=CHUNK_SIZE,
         coffer_cls = None,
         level_or_option=None, zstd_dict=None,
         cryptor=None, **cryptor_args):
    """Open a Coffer file in binary or text mode.

    The filename argument can be an actual filename (a str or bytes object), or
    an existing file object to read from or write to.

    The mode argument can be "r", "rb", "w", "wb", "x", "xb", "a" or "ab" for
    binary mode. The default mode is "rb".

    For binary mode, this function is equivalent to the CofferFile constructor:
    CofferFile(filename, mode, cryptor=cryptor, **cryptor_args).

    Encryption is done by chunks to reduce memory footprint. The default
    chunk_size is 64KB.
    """
    if "t" in mode:
        if "b" in mode:
            raise ValueError(f"Invalid mode: {mode!r}")
    else:
        if encoding is not None:
            raise ValueError("Argument 'encoding' not supported in binary mode")
        if errors is not None:
            raise ValueError("Argument 'errors' not supported in binary mode")
        if newline is not None:
            raise ValueError("Argument 'newline' not supported in binary mode")

    frnt_mode = mode.replace("t", "")
    if isinstance(filename, (str, bytes, os.PathLike)):
        binary_file = coffer_cls(filename, mode=frnt_mode, fileobj=None, chunk_size=chunk_size,
            level_or_option=level_or_option, zstd_dict=zstd_dict,
            cryptor=cryptor, **cryptor_args)
    elif hasattr(filename, "read") or hasattr(filename, "write"):
        binary_file = coffer_cls(None, mode=frnt_mode, fileobj=filename, chunk_size=chunk_size,
            level_or_option=level_or_option, zstd_dict=zstd_dict,
            cryptor=cryptor, **cryptor_args)
    else:
        raise TypeError("filename must be a str or bytes object, or a file")

    if "t" in mode:
        encoding = text_encoding(encoding)
        return io.TextIOWrapper(binary_file, encoding, errors, newline)
    else:
        return binary_file
