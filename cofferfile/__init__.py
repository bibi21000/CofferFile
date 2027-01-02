"""

.. include:: ../README.md
   :start-line: 1

"""
__author__ = 'bibi21000 aka Sébastien GALLET'
__email__ = 'bibi21000@gmail.com'

import builtins
import contextlib
import errno
import hashlib
import hmac
import io
import logging
import os
import re
import secrets
import stat
import struct
import sys
import tarfile
import unicodedata
import warnings

try:
    import fcntl
except ImportError:  # Windows
    fcntl = None
from typing import NamedTuple

from cofferfile.decorator import reify
from cofferfile.errors import (
    AuthenticationError,
    CofferError,
    IntegrityError,
    LegacyFormatError,
    TruncatedError,
    UnpatchedTarfileWarning,
    UnsafeExtractionError,
    UnsupportedVersionError,
    authentication_error,
)
from cofferfile.formats import (
    CURRENT_FORMAT_VERSION,
    FORMAT_LEGACY,
    StreamState,
    get_chunk_format,
)
from cofferfile.kdf import KdfProfiles

__all__ = [
    "AbortOnErrorMixin",
    "AuthenticationError",
    "CofferError",
    "Cryptor",
    "EncryptFile",
    "FormatInfo",
    "HeaderCopyCryptor",
    "IntegrityError",
    "KdfProfiles",
    "LegacyFormatError",
    "SafeExtractionMixin",
    "TruncatedError",
    "UnpatchedTarfileWarning",
    "UnsafeExtractionError",
    "UnsupportedVersionError",
    "_open_cls",
    "_open_t",
    "read_format_info",
]

READ = 'rb'
WRITE = 'wb'
APPEND = 'ab'
EXCLUSIVE = 'xb'

# Changing these constants will break current format !!!
# Header of a chunk : 8 little endian unsigned 32 bits words
#   0 : size of the encrypted payload
#   1 : chunk format version (0 : legacy, see cofferfile.formats)
#   2 : cipher suite version (see Cryptor.SUITE_VERSION)
#   3-7 : reserved, written as 0, REFUSED when not 0 (a later release may give them a meaning)
META_CHUNK = 4
META_RESERV = 7
META_SIZE = META_RESERV * META_CHUNK + META_CHUNK
META_STRUCT = struct.Struct('<8I')
META_RESERVED_OFFSET = 3 * META_CHUNK  # first byte of the reserved words


def _check_reserved(meta):
    """Refuse a chunk header whose reserved words (3 to 7) are not 0.

    The reserved words are not authenticated by any cipher, so nothing else would notice a change;
    and a release which gives them a meaning must not be silently misread by this one.
    """
    if any(meta[META_RESERVED_OFFSET:META_SIZE]):
        raise UnsupportedVersionError(
            "Chunk header with non-zero reserved words: written by a newer release, or corrupted")
# Import-time check of two constants of this module, not the check of an input
assert META_STRUCT.size == META_SIZE  # nosec B101

# These one are default for class instanciation
BUFFER_SIZE = 1024 * 64
SEEK_BLOCK_SIZE = 1024 * 1024
"""Size of the blocks read and dropped by :meth:`DecryptReader.seek` to reach a position."""
CHUNK_SIZE = BUFFER_SIZE - META_SIZE
WRITE_BUFFER_SIZE = 5 * BUFFER_SIZE

# Upper bound for the size of an *encrypted* chunk accepted when reading.
# The size is read from the (unauthenticated) chunk header : without a limit,
# a crafted file announcing a 4 GiB chunk forces the reader to buffer the whole
# file in memory before failing. 64 MiB is far above any sane chunk_size
# (default : 64 KiB). Writers are limited to half of it, to leave room for the
# expansion of the cipher (Fernet encodes in base64 : +33%).
MAX_CHUNK_SIZE = 64 * 1024 * 1024

# Shortest key derive() returns without allow_weak=True (128 bits)
MIN_KEY_LEN = 16

# Default filter for tar extraction : refuses absolute paths, path traversal,
# links pointing outside the destination, device files, and clears setuid bits.
# Python >= 3.14 does it by default, but not the previous versions.
# Use extract(..., filter='fully_trusted') for an archive you trust.
SAFE_EXTRACTION_FILTER = getattr(tarfile, 'data_filter', None)


#: First patch release of each Python with every fix of ``filter="data"`` known at
#: 2026-12-27 (up to CVE-2026-82049 and CVE-2026-87910). To be reviewed
#: at each release: a new advisory makes these numbers obsolete.
_TARFILE_FIXED = {(3, 11): 17, (3, 12): 15, (3, 13): 16, (3, 14): 9}


def _tarfile_filters_are_patched(version=None):
    """False for a Python whose ``filter="data"`` is known to be bypassable."""
    version = version or sys.version_info
    fixed = _TARFILE_FIXED.get((version[0], version[1]))
    if fixed is None:
        return tuple(version[:2]) >= (3, 15)    # 3.15.0 has the fixes
    return version[2] >= fixed


def _warn_unpatched_tarfile():
    if not _tarfile_filters_are_patched():
        warnings.warn(
            "This Python's tarfile extraction filters can be bypassed by a crafted archive "
            "(CVE-2025-4517, CVE-2026-82049 and others): upgrade to 3.11.17, "
            "3.12.15, 3.13.16, 3.14.9 or later before extracting an archive you do not "
            "fully trust (fixes backported by a distribution can not be detected).",
            UnpatchedTarfileWarning, stacklevel=3)


def _make_safe_extraction_mixin(safe_filter):
    """Build the mixin for the ``tarfile.TarFile`` subclasses.

    With a filter (python >= 3.9.17, 3.10.12, 3.11.4, 3.12): it is the default
    of ``extract()`` and ``extractall()``. Without: those methods **refuse to
    run** (:class:`UnsafeExtractionError`) instead of silently extracting a
    hostile archive anywhere, unless ``unsafe=True`` is given for an archive
    you trust.

    Having a filter is not enough: ``filter="data"`` was bypassable before Python
    3.10.22, 3.11.17, 3.12.15, 3.13.16 and 3.14.9, and Python 3.9 has no upstream
    fix. There, extracting emits an :class:`UnpatchedTarfileWarning`.
    Run a patched Python for an archive you do not fully trust.
    """
    if safe_filter is not None:
        class SafeExtractionMixin:
            __doc__ = _make_safe_extraction_mixin.__doc__
            extraction_filter = staticmethod(safe_filter)

            def extract(self, *args, **kwargs):
                _warn_unpatched_tarfile()
                return super().extract(*args, **kwargs)

            def extractall(self, *args, **kwargs):
                _warn_unpatched_tarfile()
                # ``parent`` rather than ``super().extractall()`` on the line which
                # silences bandit: bandit checks every call of a line, so with
                # ``super()`` inline it warns that the suppression is useless for it.
                parent = super()
                # The filter (``extraction_filter`` above) is applied by tarfile
                # to every member: this is the safe path.
                return parent.extractall(*args, **kwargs)  # nosec B202
        return SafeExtractionMixin

    def check_bool(unsafe):
        if not isinstance(unsafe, bool):
            raise TypeError(f"unsafe must be True or False, not {unsafe!r}")

    def refuse(unsafe):
        if not unsafe:
            raise UnsafeExtractionError(
                "This python has no tarfile extraction filter: extracting an archive "
                "could write outside the destination. Upgrade python (>= 3.9.17, "
                "3.10.12, 3.11.4 or 3.12), or pass unsafe=True for an archive you trust.")

    class SafeExtractionMixin:
        __doc__ = _make_safe_extraction_mixin.__doc__

        def extract(self, member, path="", set_attrs=True, *, numeric_owner=False, unsafe=False):
            check_bool(unsafe)
            refuse(unsafe or getattr(self, '_extracting_unsafe', False))
            _warn_unpatched_tarfile()
            return super().extract(member, path, set_attrs, numeric_owner=numeric_owner)

        def extractall(self, path=".", members=None, *, numeric_owner=False, unsafe=False):
            check_bool(unsafe)
            refuse(unsafe)
            self._extracting_unsafe = True  # extractall() calls extract()
            try:
                # Only reached with unsafe=True: the caller vouches for the archive
                parent = super()  # not inline, see above
                return parent.extractall(path, members, numeric_owner=numeric_owner)  # nosec B202
            finally:
                self._extracting_unsafe = False
    return SafeExtractionMixin


SafeExtractionMixin = _make_safe_extraction_mixin(SAFE_EXTRACTION_FILTER)

log = logging.getLogger('cofferfile')

text_encoding = io.text_encoding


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


def _write_all(fileobj, data):
    """Write the whole of ``data``: ``write()`` of a raw object (pipe, socket,
    ``io.RawIOBase``) may take fewer bytes than given (finding v6-C-5).

    A ``write()`` returning ``None`` (a file-like object which does not say) is
    taken as having written everything. One which takes nothing raises, instead
    of looping for ever."""
    view = memoryview(data)
    total = view.nbytes
    done = 0
    while done < total:
        taken = fileobj.write(view[done:] if done else view)
        if taken is None or taken >= total - done:
            return
        if taken <= 0:
            raise OSError(errno.EIO, f"The output accepted no data (write() returned {taken!r})")
        done += taken


_ATOMIC_ALPHABET = "abcdefghijklmnopqrstuvwxyz0123456789"


def _context_digest(context):
    """What format 2 stores of the context a file is bound to."""
    if context is None:
        return None
    if isinstance(context, str):
        context = context.encode('utf-8')
    if not isinstance(context, (bytes, bytearray, memoryview)) or not bytes(context):
        raise ValueError("context must be a non empty str or bytes")
    return hashlib.sha256(b'cofferfile context\x00' + bytes(context)).digest()[:16]


def _parse_anchor(anchor):
    """``"<streams>:<hex id of the last one>"`` as given by the ``anchor`` property."""
    if anchor is None:
        return None
    match = re.fullmatch(r'([1-9][0-9]{0,18}):([0-9a-f]{32})', anchor) \
        if isinstance(anchor, str) else None
    if match is None:
        raise ValueError(f"Invalid anchor: {anchor!r}")
    return int(match.group(1)), bytes.fromhex(match.group(2))


def _format_anchor(streams, stream_id):
    return f"{streams}:{stream_id.hex()}" if streams else None


def _lock_for_append(fileobj):
    """Take an exclusive advisory lock on the regular file behind ``fileobj``. Return
    a descriptor of our own holding it (the caller may close its file first), None when there is nothing to lock (memory object, pipe, Windows)."""
    if fcntl is None:
        return None
    try:
        fd = fileobj.fileno()
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            return None
    except (AttributeError, OSError, ValueError, TypeError):
        return None
    fd = os.dup(fd)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        os.close(fd)
        raise BlockingIOError(errno.EWOULDBLOCK,
            "Another writer is appending to this file") from None
    except OSError as exc:
        os.close(fd)
        # Only silently skip when the file system genuinely does not support
        # locking (ENOSYS, EOPNOTSUPP, ENOTSUP). Other OSErrors are unexpected
        # and must be surfaced (finding v11-C-1).
        if exc.errno in (errno.ENOSYS, errno.EOPNOTSUPP, getattr(errno, "ENOTSUP", errno.EOPNOTSUPP)):
            return None
        raise
    return fd


def _unlock(fd):
    if fd is not None:
        with contextlib.suppress(OSError):
            fcntl.flock(fd, fcntl.LOCK_UN)
        with contextlib.suppress(OSError):
            os.close(fd)


def _check_permissions(permissions):
    """``permissions`` is ``None`` or an ``int`` from 0 to ``0o777``: ValueError otherwise.

    ``-1`` used to create a file with the mode ``0o7777``, and the set-id and sticky bits were
    accepted. Checked before anything is opened, whatever the mode is.
    """
    if permissions is None:
        return
    if isinstance(permissions, bool) or not isinstance(permissions, int) \
            or not 0 <= permissions <= 0o777:
        raise ValueError(f"Invalid permissions: {permissions!r} "
            "(expected None or an int between 0 and 0o777)")


class DecryptReader(io.BufferedIOBase):
    """Adapts the decryptor API to a RawIOBase reader API"""

    def __init__(self, fp, decrypt_factory, buffer_size=BUFFER_SIZE,
            trailing_error=(), **decrypt_args):

        self._fp = fp
        self.buffer_size = buffer_size
        self._eof = False
        self._pos = 0  # Current offset in decrypted stream
        self.blocked = False  # the last read() got None from a non-blocking source
        self._failure = None  # why the decryptor failed: its state can not be trusted
        self._streams = 0  # most streams read to their end, kept through rewinds
        self._last_id = bytes(16)  # and the identifier of the last of them
        # Where the data starts in the source: a rewind goes back there (v8-C-11)
        try:
            self._start = fp.tell()
        except (AttributeError, OSError, ValueError):
            self._start = 0  # a pipe, a socket: not seekable anyway

        # Set to size of decrypted stream once it is known, for SEEK_END
        self._size = -1

        # Save the decryptor factory and arguments.
        # If the file contains multiple compressed streams, each
        # stream will need a separate decryptor object. A new decryptor
        # object is also needed when implementing a backwards seek().
        self._decrypt_factory = decrypt_factory
        self._decryptor = self._decrypt_factory(**decrypt_args)
        # For the next rewinds, keep a copy of the mutable arguments: a key the caller
        # wipes after opening (finding v9-C-1). Copied *after* the first call, so that a
        # cipher which refuses a bytearray still refuses it
        self._decrypt_args = {name: bytes(value)
            if isinstance(value, (bytearray, memoryview)) else value
            for name, value in decrypt_args.items()}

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
            if data is None:
                return None
            # ~ if self._old_data == data:
                # ~ log.warning('duplicate')
            # ~ self._old_data = data
            # ~ log.debug('readinto : %s, byte_view size %s mark %s' %
                # ~ (len(data), len(byte_view), self._marks))
            # ~ log.debug('readinto : %s' %(byte_view))
            byte_view[:len(data)] = data
        return len(data)

    def read(self, size=-1):
        """Read. ``None``: no data *yet* from a non-blocking source."""
        self.blocked = False
        if self._failure is not None:
            raise IntegrityError("The file can not be read further after an error: "
                f"{self._failure}")
        if size < 0:
            return self.readall()
        if not size or self._eof:
            return b""
        if getattr(self._decryptor, "unsent_data", None):
            # Plaintext is already decrypted and waiting: deliver it before reading more
            # ciphertext. Reading a block at every call, whatever the size asked, made the
            # reader decrypt faster than it was read when ``size`` is smaller than the block
            # (the default 8 KiB of io.BufferedReader is): the plaintext piled up to the size
            # of the file.
            data = self._decrypt(b"", size)
            self._pos += len(data)
            return data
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
                if rawblock is None:
                    self.blocked = True
                    return None
                if not rawblock:
                    break
                try:
                    data = self._decrypt(rawblock, size)
                    self._marks += 1
                except self._trailing_error:
                    # Trailing data isn't a valid stream; ignore it.
                    self._marks = 0
                    break
            else:
                # ~ log.debug('here %s'%size)
                if self._decryptor.needs_input:
                    rawblock = self._fp.read(self.buffer_size)
                    if rawblock is None:
                        self.blocked = True
                        return None
                    if not rawblock:
                        raise TruncatedError("Encrypted file ended in the middle of a chunk")
                else:
                    rawblock = b""
                # ~ log.debug('rawblock %s'%len(rawblock))
                data = self._decrypt(rawblock, size)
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

    def end(self):
        """``(streams read to their end, identifier of the last one)``, the furthest."""
        state = self._decryptor._rstate
        if state.streams > self._streams:
            return state.streams, state.previous_id
        return self._streams, self._last_id

    def _decrypt(self, data, size):
        """Call the decryptor and remember its failure: what it had decrypted in this
        call is lost, reading on would skip it."""
        try:
            return self._decryptor.decrypt(data, size)
        except self._trailing_error:
            raise
        except BaseException as exc:
            self._failure = str(exc) or type(exc).__name__
            raise

    def readall(self):
        """Read all"""
        chunks = []
        # sys.maxsize means the max length of output buffer is unlimited,
        # so that the whole input buffer can be decrypted within one
        # .decrypt() call.
        while data := self.read(sys.maxsize):
            chunks.append(data)

        if self.blocked and not chunks:
            return None
        return b"".join(chunks)

    def _raise_if_blocked(self):
        """For the calls which have no way to say "not yet": they must not take
        it for the end of the file."""
        if self.blocked:
            raise BlockingIOError(errno.EAGAIN, "No data available yet on a non-blocking source")

    # Rewind the file to the beginning of the data stream.
    def rewind(self):
        """Rewind"""
        self._fp.seek(self._start)
        self._streams, self._last_id = self.end()
        self.blocked = False
        self._failure = None
        self._eof = False
        self._pos = 0
        self._decryptor = self._decrypt_factory(**self._decrypt_args)

    def seek(self, offset, whence=io.SEEK_SET):
        """Seek.

        Like ``gzip``, ``bz2`` and ``lzma`` readers, a position before the
        start of the stream is clamped to 0 (it is not an error).
        """
        # Recalculate offset as an absolute file position.
        if whence == io.SEEK_SET:
            pass
        elif whence == io.SEEK_CUR:
            offset = self._pos + offset
        elif whence == io.SEEK_END:
            # Seeking relative to EOF - we need to know the file's size.
            if self._size < 0:
                while self.read(SEEK_BLOCK_SIZE):
                    pass
                self._raise_if_blocked()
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
            data = self.read(min(SEEK_BLOCK_SIZE, offset))
            self._raise_if_blocked()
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

    Three independent versions are involved (see ``UPGRADING.md``):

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

    AAD_SUITE = None
    """First cipher suite whose chunks **authenticate their own header**.

    The header of a chunk (format version, cipher suite) is not inside the
    encrypted payload, so without this anybody can rewrite it, for example
    to turn a version 1 chunk into a legacy (version 0) one and bypass the
    checks of the sequence. A cipher with an AEAD (AES-GCM, ChaCha20-Poly1305,
    Tink...) sets this to the suite number from which it implements
    :meth:`_encrypt_aad` and :meth:`_decrypt_aad`: the header is then passed as
    *associated data* (see :meth:`header_aad`) and a modified header makes the
    authentication fail (:class:`AuthenticationError`). ``None`` (default): the
    cipher has no associated data (Fernet...) and its header stays unauthenticated."""

    KDF_PROFILES = KdfProfiles({
        # Frozen: never edit a profile, add a new one.
        1: {'key_len': 32, 'N': 2 ** 14, 'r': 8, 'p': 1, 'salt_len': 32},
        2: {'key_len': 32, 'N': 2 ** 18, 'r': 8, 'p': 1, 'salt_len': 32},
    }, default=2)
    """Versioned parameters of :meth:`derive`."""

    MAX_KDF_COST = 2 ** 31
    """Highest ``128 * N * r * p`` accepted: about 1 GiB of memory with p=2."""

    def __init__(self, chunk_size=CHUNK_SIZE, max_chunk_size=MAX_CHUNK_SIZE,
            format_version=None, allow_legacy=False, context=None, anchor=None):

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
        if not isinstance(allow_legacy, bool):
            raise TypeError(f"Invalid allow_legacy: {allow_legacy!r} (must be a bool)")
        self.allow_legacy = allow_legacy
        self._wstate = StreamState()   # stream being written
        self._rstate = StreamState()   # stream being read
        digest = _context_digest(context)
        if digest is not None and self.format_version != 2 and format_version is not None:
            raise ValueError("A context needs format_version 2")
        self._wstate.context = self._rstate.context = digest
        self._wstate.anchor = self._rstate.anchor = _parse_anchor(anchor)
        self._marks = 0
        self.eof = False
        self.needs_input = True
        # Bytes of an incomplete chunk (bytearray) and the total number of bytes
        # (header included) needed to complete it.
        self.unused_data = None
        self._need = 0
        # Plaintext already decrypted and not delivered yet (the caller asked for less than a
        # chunk holds). A bytearray: consuming its beginning is O(1), unlike slicing bytes.
        self.unsent_data = bytearray()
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
        params = cls.KDF_PROFILES.params(profile, **overrides)
        # A cost read from an untrusted place could exhaust the memory or the CPU
        N, r, p = (params.get(name) for name in ('N', 'r', 'p'))
        if all(isinstance(v, int) for v in (N, r, p)) and 128 * N * r * p > cls.MAX_KDF_COST:
            raise ValueError(f"KDF cost too high: 128*N*r*p = {128 * N * r * p} bytes (maximum "
                f"{cls.MAX_KDF_COST}; raise MAX_KDF_COST in a subclass on purpose)")
        return params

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
            maxmem=0, *, profile=None, normalize=None, allow_weak=False):
        """Derive a key from password (experimental)

        The parameters come from the KDF profile (``profile=None``: the
        default, i.e. the strongest). Explicit ``key_len``, ``N``, ``r``, ``p``
        override the profile, and are refused below the weakest frozen profile
        (see :meth:`kdf_floors`) unless ``allow_weak=True``. Returns ``(salt, key)``.

        An empty password is refused. ``normalize`` (``'NFC'``, ``'NFKC'``,
        ``'NFD'`` or ``'NFKD'``) applies a Unicode normalization to a ``str``
        password: without it, the same text typed on two systems (``é`` as one
        or two code points) gives two different keys. It is off by default
        (it would change the key of existing files): keep it with the salt and
        the profile.
        """
        cls._check_kdf_floors(allow_weak, N=N, r=r, p=p)
        params = cls.kdf_params(profile, key_len=key_len, N=N, r=r, p=p, normalize=normalize)
        if not allow_weak and params['key_len'] < MIN_KEY_LEN:
            raise ValueError(f"Invalid key_len: {params['key_len']!r} (must be >= {MIN_KEY_LEN}; "
                "pass allow_weak=True to accept a shorter key on purpose)")
        salt = cls._derive_salt(salt, params)
        password = cls._password_bytes(password, params.get('normalize'))
        return salt, cls._scrypt(password, salt, params['key_len'],
            params['N'], params['r'], params['p'], maxmem)

    @classmethod
    def _derive_salt(cls, salt, params):
        """Generate or validate the caller-supplied salt of ``derive``.

        A random salt of ``params['salt_len']`` bytes is generated when
        ``salt`` is None. A caller-supplied salt must be bytes-like and at
        least ``params['salt_len']`` bytes long (an empty or too-short salt
        would silently weaken the derivation)."""
        if salt is None:
            return cls._imp_secrets.token_bytes(params['salt_len'])
        if isinstance(salt, str):
            raise TypeError("salt must be bytes, not str (encode it explicitly)")
        if isinstance(salt, (bytearray, memoryview)):
            salt = bytes(salt)
        if not isinstance(salt, bytes):
            raise TypeError(f"salt must be bytes, not {type(salt).__name__}")
        if len(salt) < params['salt_len']:
            raise ValueError("salt must be at least "
                f"{params['salt_len']} bytes, not {len(salt)}")
        return salt

    KDF_FLOOR_KEYS = ('N', 'r', 'p')
    """Cost parameters of :meth:`derive` which have a floor (see :meth:`kdf_floors`)."""

    @classmethod
    def kdf_floors(cls):
        """Weakest value of every floored cost parameter among the frozen profiles.

        An explicit override of :meth:`derive` below this floor is refused (unless
        ``allow_weak=True``): a cost lower than the weakest profile the project
        ever shipped has no reason to exist outside of tests.
        """
        profiles = [cls.KDF_PROFILES.params(number) for number in cls.KDF_PROFILES.numbers]
        return {key: min(params[key] for params in profiles if key in params)
                for key in cls.KDF_FLOOR_KEYS}

    @classmethod
    def _check_kdf_floors(cls, allow_weak=False, **overrides):
        """Refuse explicit cost overrides below the floors (finding v2-C-3).

        The profiles are trusted (frozen literals): only what the caller passes is
        checked. ``None`` means "take the value of the profile". ``allow_weak=True``
        accepts anything the backend accepts (tests, benchmarks).
        """
        if not isinstance(allow_weak, bool):
            raise TypeError(f"allow_weak must be True or False, not {allow_weak!r}")
        if allow_weak:
            return
        floors = cls.kdf_floors()
        for name, value in overrides.items():
            if value is not None and name in floors and value < floors[name]:
                raise ValueError(
                    f"Invalid KDF cost: {name}={value} (must be >= {floors[name]}, the weakest "
                    "frozen profile; pass allow_weak=True to accept a weaker one on purpose)")

    @staticmethod
    def _password_bytes(password, normalize=None):
        """The password as bytes for a KDF: refuses an empty one, applies the
        Unicode normalization form ``normalize`` to a ``str`` (utf-8)."""
        if isinstance(password, str):
            if normalize:
                password = unicodedata.normalize(normalize, password)
            password = password.encode('utf-8')
        elif isinstance(password, (bytearray, memoryview)):
            password = bytes(password)
        elif not isinstance(password, bytes):
            raise TypeError(f"password must be str or bytes, not {type(password).__name__}")
        if not password:
            raise ValueError("Empty password")
        return password

    # ------------------------------------------------------------ encryption

    def auth_errors(self):
        """Tuple of the exceptions the backend raises when a chunk fails
        authentication (``InvalidToken``, ``CryptoError``...). They are
        re-raised as :class:`AuthenticationError`, which is also an instance
        of the original exception. Override in each cipher; nothing is wrapped
        by default."""
        return ()

    def _encrypt(self, chunk):
        return chunk

    def _decrypt(self, chunk):
        return chunk

    @staticmethod
    def header_aad(format_version, suite):
        """The associated data which binds a chunk to its header.

        It is the header of the chunk (see :meth:`encode_meta`) with the size
        set to 0: the size is not needed (a wrong size cuts the payload at the
        wrong place, which fails the authentication), and it is not known
        before the payload is encrypted. The format version and the cipher
        suite are the fields an attacker wants to change.
        """
        return META_STRUCT.pack(0, format_version, suite, 0, 0, 0, 0, 0)

    def _binds_header(self, suite):
        """Whether chunks of cipher suite ``suite`` authenticate their header."""
        return self.AAD_SUITE is not None and suite >= self.AAD_SUITE

    def _refuse_header_copy(self, plain):
        """Return ``plain``, unless it starts with the copy of a chunk header.

        For the ciphers without associated data (Fernet, NaCl), the suites
        which bind the header (``AAD_SUITE`` and later) put a *copy* of it in
        front of the data. The suite-0 path does not know that copy, so an
        attacker who rewrites the format and suite words of a chunk to 0 would
        get it accepted as a legacy chunk (no check of the sequence, and
        :meth:`header_aad` left in front of the data). A genuine suite-0
        plaintext never looks like that: a chunk of format 1 starts with the
        byte 1, and a chunk of format 0 is the user's data, which would have to
        begin with a 32 bytes header with a zero size, a suite >= ``AAD_SUITE``
        and five zero words.

        Raise :class:`AuthenticationError` (the header was modified) in that
        case. Ciphers with associated data (``AES``, ``Tink``) do not need it:
        the authentication fails by itself.
        """
        if self.AAD_SUITE is None or len(plain) < META_SIZE:
            return plain
        size, _format_version, suite, *reserved = META_STRUCT.unpack_from(plain)
        if size == 0 and suite >= self.AAD_SUITE and not any(reserved):
            raise AuthenticationError(
                "Authentication failed: the header of a chunk was modified "
                "(cipher suite rewritten to 0: downgrade attempt)")
        return plain

    def _encrypt_aad(self, chunk, aad):
        """Encrypt ``chunk`` with ``aad`` as associated data (AEAD ciphers)."""
        raise NotImplementedError(f"{type(self).__name__} has no associated data support")

    def _decrypt_aad(self, chunk, aad):
        """Decrypt ``chunk`` authenticated with ``aad`` (AEAD ciphers)."""
        raise NotImplementedError(f"{type(self).__name__} has no associated data support")

    def _encrypt_suite(self, chunk, aad=None):
        """Encrypt with the current suite (``SUITE_VERSION``).

        ``aad`` is the header of the chunk (:meth:`header_aad`): used by the
        ciphers which authenticate it (``AAD_SUITE``), ignored by the others.
        """
        if aad is not None and self._binds_header(self.SUITE_VERSION):
            return self._encrypt_aad(chunk, aad)
        return self._encrypt(chunk)

    def _decrypt_suite(self, suite, chunk, aad=None):
        """Decrypt a chunk written with cipher suite ``suite``.

        The current suite uses :meth:`_decrypt` (or :meth:`_decrypt_aad` when
        it authenticates its header); an older one is delegated to
        ``_decrypt_suite_<n>`` if the cipher defines it. ``aad`` is the header
        of the chunk as the reader found it (:meth:`header_aad`).
        """
        if suite == self.SUITE_VERSION:
            if aad is not None and self._binds_header(suite):
                decrypt = lambda c: self._decrypt_aad(c, aad)
            else:
                decrypt = self._decrypt
        else:
            decrypt = getattr(self, f"_decrypt_suite_{suite}", None)
            if decrypt is None:
                raise UnsupportedVersionError(
                    f"Unsupported cipher suite {suite} for {type(self).__name__} "
                    f"(current: {self.SUITE_VERSION}). The file was probably written by a newer release.")
        try:
            return decrypt(chunk)
        except CofferError:
            raise
        except self.auth_errors() as exc:
            raise authentication_error(exc) from exc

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
            enc = self._encrypt_suite(chunk_format.seal(self._wstate, chunk),
                self.header_aad(self.format_version, self.SUITE_VERSION))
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
        enc = self._encrypt_suite(chunk_format.seal(self._wstate, b'', final=True),
            self.header_aad(self.format_version, self.SUITE_VERSION))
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
        if self._rstate.anchor:
            count = self._rstate.anchor[0]
            if 2 not in self._rstate.versions or self._rstate.streams < count:
                raise TruncatedError(f"The file does not reach its anchor ({count} stream(s)): "
                    "sessions were removed, or it was replaced")

    @property
    def streams(self):
        """Number of streams (write sessions) read to their end so far."""
        return self._rstate.streams

    def verify_tail(self, fp, size=None):
        """Check that the file ``fp`` can be safely appended to.

        ``fp`` must be readable and seekable. The headers of all the chunks
        are walked (cheap : the payloads are skipped) then the **last chunk is
        decrypted**, which proves that

        - the key is the right one (``CryptoError``, ``InvalidToken``... of the
          backend otherwise),
        - the file does not end inside a chunk (:class:`TruncatedError`),
        - its last stream was sealed with an end-of-stream marker
          (:class:`TruncatedError` otherwise: the previous writer was
          interrupted, appending would bury the damage in the middle of the file).

        The whole sequence is *not* verified (that would mean reading the
        file): the chunks before the last one are only checked when read.
        Returns the number of chunks (0 for an empty file).
        """
        if size is None:
            size = fp.seek(0, io.SEEK_END)
        pos, last, chunks = 0, None, 0
        while pos < size:
            fp.seek(pos)
            head = fp.read(META_SIZE)
            if len(head) < META_SIZE:
                raise TruncatedError("File ends inside a chunk header: cannot append")
            length, format_version, suite = META_STRUCT.unpack(head)[:3]
            _check_reserved(head)
            if length > self.max_chunk_size:
                raise ValueError(f"Encrypted chunk too large ({length} bytes, "
                    f"maximum is {self.max_chunk_size}) : not a coffer file ?")
            end = pos + META_SIZE + length
            if end > size:
                raise TruncatedError("File ends inside a chunk: cannot append")
            last = (pos, length, format_version, suite)
            chunks += 1
            pos = end
        if last is None:
            return 0
        pos, length, format_version, suite = last
        if format_version == FORMAT_LEGACY and not self.allow_legacy:
            raise LegacyFormatError(
                "Legacy (version 0) chunk refused: it has no protection against "
                "removed or reordered chunks. Rewrite the file, or use allow_legacy=True.")
        chunk_format = get_chunk_format(format_version)
        fp.seek(pos + META_SIZE)
        payload = fp.read(length)
        if len(payload) < length:
            raise TruncatedError("File ends inside a chunk: cannot append")
        plain = self._decrypt_suite(suite, payload, self.header_aad(format_version, suite))
        if not chunk_format.is_final(plain):
            raise TruncatedError("The file does not end with an end-of-stream marker "
                "(interrupted write ?): appending would corrupt it. "
                "Use verify_append=False to append anyway.")
        if (format_version == 2) != (self.format_version == 2):
            raise UnsupportedVersionError(
                f"Cannot append format {self.format_version} chunks to a format {format_version} "
                "file: rewrite the file, or pass the format_version of the file")
        chunk_format.resume(self._wstate, plain)
        return chunks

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
                    _check_reserved(view[beg:beg + META_SIZE])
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
                    plain = self._decrypt_suite(suite, bytes(view[beg + META_SIZE:end]),
                        self.header_aad(format_version, suite))
                    parts.append(chunk_format.unseal(self._rstate, plain))
                    beg = end
            finally:
                view.release()
        pending = self.unsent_data
        for part in parts:
            pending += part
        if self.eof is True and len(pending) > 0:
            self.eof = False
        if self.eof is True and len(pending) == 0:
            self.needs_input = False
            return None
        if size > 0 and len(pending) > size:
            # Deliver the beginning, keep the rest without copying it (``ret[size:]`` made
            # the cost of a read proportional to what was left: quadratic for a big chunk
            # read by small blocks).
            with memoryview(pending) as view:
                ret = bytes(view[:size])
            del pending[:size]
        else:
            ret = bytes(pending)
            pending.clear()
        return ret


class HeaderCopyCryptor(Cryptor):
    """Base of the ciphers without associated data (Fernet, NaCl SecretBox).

    Suite 1 puts a copy of the chunk header in front of the data, where the
    authentication of the cipher covers it. A subclass gives ``_encrypt``,
    ``_decrypt`` and ``auth_errors``.
    """

    SUITE_VERSION = 1
    AAD_SUITE = 1

    def _decrypt_suite_0(self, chunk):
        # A suite 1 chunk relabelled 0 would show the copy of its header: refuse it
        return self._refuse_header_copy(self._decrypt(chunk))

    def _encrypt_aad(self, chunk, aad):
        return self._encrypt(aad + chunk)

    def _decrypt_aad(self, chunk, aad):
        plain = self._decrypt(chunk)
        if not hmac.compare_digest(plain[:len(aad)], aad):
            raise AuthenticationError("Header does not match the authenticated one")
        return plain[len(aad):]


class AbortOnErrorMixin:
    """For the wrappers (text, zstd, tar...) around an :class:`EncryptFile`.

    When an exception leaves the ``with`` block, the encrypted file is
    *aborted*: it is closed **without its end-of-stream marker**, so a reader
    reports it as truncated (:class:`TruncatedError`) instead of accepting a
    partial write as a complete file. Set ``_encrypted_attr`` to the name of the
    attribute holding the wrapped file; put the mixin first in the bases::

        class MyFile(AbortOnErrorMixin, pyzstd.ZstdFile):
            _encrypted_attr = 'nacl_file'
    """

    _encrypted_attr = None

    def abort(self):
        """Abandon the file being written: it will not be sealed."""
        inner = getattr(self, self._encrypted_attr, None) if self._encrypted_attr else None
        abort = getattr(inner, 'abort', None)
        if abort is not None:
            abort()

    def __exit__(self, exc_type, exc_value, traceback):
        if exc_type is not None:
            self.abort()
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            # On error tarfile.TarFile.__exit__ does not call close(), and leaves open
            # the file object it was given: close the encrypted file (finding v9-C-4)
            if exc_type is not None and isinstance(self, tarfile.TarFile):
                inner = getattr(self, self._encrypted_attr, None) if self._encrypted_attr else None
                if inner is not None:
                    with contextlib.suppress(Exception):  # keep the first error
                        inner.close()

    def __del__(self):
        # Dropped without close(): abort first, or the close() done by the garbage
        # collector would seal (and, with atomic=True, commit) partial data
        writing = False
        try:
            if not self.closed:
                writable = getattr(self, 'writable', None)  # tarfile.TarFile has none
                writing = writable() if writable else self.mode != 'r'
                self.abort()
        except (AttributeError, ValueError):
            pass  # half built, or detached
        try:
            if writing:
                warnings.warn(f"Unclosed {type(self).__name__} writer: aborted, the file is "
                    "incomplete", ResourceWarning, source=self)
        finally:
            parent = getattr(super(), '__del__', None)  # tarfile.TarFile has none
            if parent is not None:
                parent()


class _TextFile(AbortOnErrorMixin, io.TextIOWrapper):
    """Text mode: the encrypted file is ``self.buffer``."""

    _encrypted_attr = 'buffer'

    def close(self):
        """Flush and close. If the flush fails or is interrupted, the file is
        aborted: ``TextIOWrapper.close()`` closes the buffer anyway, which would
        seal (and, with ``atomic=True``, commit) partial data."""
        try:
            if not self.closed:
                self.flush()
        except BaseException:
            self.abort()
            raise
        finally:
            super().close()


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


# Keyword arguments of EncryptFile (and of its cryptor) which the zstd and tar layers
# hand to the encrypted file
FILE_OPTIONS = frozenset({'write_buffer_size', 'format_version', 'allow_legacy', 'context',
    'anchor', 'atomic', 'verify_append', 'permissions', 'nofollow', 'max_chunk_size'})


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

    #: Keyword arguments holding the key, for the subclasses of the cipher packages:
    #: the zstd and tar layers hand them to the encrypted file
    key_args = ()

    def __init__(self, filename=None, mode=None, fileobj=None,
            chunk_size=CHUNK_SIZE, write_buffer_size=WRITE_BUFFER_SIZE,
            cryptor=None, format_version=None, allow_legacy=False,
            atomic=False, verify_append=True, permissions=None, nofollow=None,
            **cryptor_args):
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

        A file is *sealed* by an end-of-stream marker written when it is
        closed. If an exception leaves the ``with`` block (or :meth:`abort` is
        called) the file is closed **without** the marker: a reader then
        raises :class:`TruncatedError`, instead of taking a partial write for a
        complete file. The same applies to a writer which is garbage collected
        without having been closed (``ResourceWarning``), and to one whose
        ``write()`` or ``flush()`` failed: it refuses later writes and ``close()``
        raises ``OSError``.

        ``atomic=True`` (filename and ``'w'`` mode only) writes to a temporary
        file in the same directory, ``fsync`` it, and replaces the destination
        only when the file is closed successfully: a crash or an aborted write
        leaves the previous version untouched. The final file keeps the
        permissions of the one it replaces (``0600`` for a new file).

        It *replaces the file* instead of rewriting it, which is not the same as
        a plain write: other **hard links** to the old file keep the old data, a
        **symbolic link** is replaced by a regular file (its target is not
        written), the **owner and group** become those of the process, and ACLs
        and extended attributes are not copied. It needs the right to create files
        in the directory, and an error of the final rename is raised by
        ``close()``, the previous version being kept. Always close the file (or use
        ``with``): a ``.coffer-XXXXXXXX.tmp`` file is left behind when the process
        is killed. See ``SECURITY.md``, *Atomic writes*.

        In ``'a'`` mode and ``verify_append=True`` (default), the existing
        file is checked **before** anything is written (see
        :meth:`Cryptor.verify_tail`): a wrong key or a file whose last stream
        was never sealed raises instead of silently producing a file which can
        not be read. A missing or empty file is treated as a new one. The check
        needs a readable and seekable file object, it is skipped otherwise.

        ``permissions`` (for example ``0o644``, an ``int`` from 0 to ``0o777``:
        ``ValueError`` otherwise, set-id and sticky bits included) sets the mode of a file this
        call creates; without it a created file is **private** (``0o600``),
        whatever the umask is (the umask can only remove permission bits).
        The mode of an existing file is never changed. With
        ``nofollow=True`` a ``filename`` that is a symbolic link is refused
        (``OSError``) instead of followed, so nothing is written through it
        (POSIX only: ignored where ``os.O_NOFOLLOW`` does not exist).

        **Streaming and integrity.** The data is returned as it is decrypted,
        chunk by chunk; the end-of-stream marker, which proves that nothing was
        cut, is only checked at the end. Do not act on what you read (extract,
        parse, execute, delete the source...) until the end was reached without
        error, or call :meth:`verify` first.
        """
        if cryptor is not None and not isinstance(cryptor, str):
            raise TypeError(f"Invalid cryptor: {cryptor!r} "
                "(must be the registered name of a cryptor, as a str)")
        _check_permissions(permissions)
        if not isinstance(allow_legacy, bool):
            raise TypeError(f"Invalid allow_legacy: {allow_legacy!r} (must be a bool)")
        # Keep the object safe for close() / __del__ if the constructor fails
        self.fileobj = None
        self._lock = None
        self._aborted = False
        self._abort_requested = False  # abort() was called: close() stays silent
        self._failed_write = None  # a failed write: the file can not be completed
        self._drop_output = False  # closing a failed writer: drop what is buffered
        self._atomic_tmp = None
        self._atomic_dest = None
        self.chunk_size = chunk_size
        # Validate before anything is opened (and truncated): unlike
        # chunk_size, write_buffer_size used to fail late, inside
        # io.BufferedWriter, with a generic message.
        if isinstance(write_buffer_size, bool) or not isinstance(write_buffer_size, int) \
                or write_buffer_size <= 0:
            raise ValueError(f"Invalid write_buffer_size: {write_buffer_size!r} "
                "(must be a positive integer)")
        if self.chunk_size != CHUNK_SIZE and write_buffer_size == WRITE_BUFFER_SIZE:
            write_buffer_size = 5 * (self.chunk_size + META_SIZE)
        if mode is not None:
            if not isinstance(mode, str) or not mode or mode[0] not in 'rwax' \
                    or set(mode[1:]) - set('rwaxbt+U') or len(set(mode)) != len(mode):
                # Validate before normalizing, so the reported mode is the
                # one the caller gave ('z', not the normalized 'zb').
                raise ValueError(f"Invalid mode: {mode!r}")
            if 't' in mode or 'U' in mode:
                raise ValueError(f"Invalid mode: {mode!r}")
            if 'b' not in mode:
                mode += 'b'
        if filename is None:
            filename = getattr(fileobj, 'name', '')
            if not isinstance(filename, (str, bytes)):
                filename = ''
        else:
            filename = os.fspath(filename)
        if mode is not None and mode.startswith(('w', 'x')) and cryptor_args.get('anchor') is not None:
            raise ValueError("anchor is for reading and appending, not for a new file")
        if fileobj is None and not filename:
            raise ValueError("Either filename or fileobj must be given")
        # For a filename io.open() refuses two of r, w, a, x: nothing does for a file object
        if fileobj is not None and mode is not None and len(set(mode) & set('rwax')) > 1:
            raise ValueError(f"Invalid mode: {mode!r}")

        cryptor_cls = self.cryptor_factory(cryptor)
        if not callable(cryptor_cls):
            # cryptor_factory(None) returns all the registered cryptors
            names = sorted({getattr(ep, 'name', str(ep)) for ep in cryptor_cls})
            raise ValueError(f"cryptor is required (registered: {', '.join(names) or 'none'})")  # noqa: TRY004
        if format_version is not None:
            cryptor_args['format_version'] = format_version
        cryptor_args['allow_legacy'] = allow_legacy

        if mode is None:
            mode = 'rb' if fileobj is None else getattr(fileobj, 'mode', 'rb')
        if not isinstance(mode, str) or not mode.startswith(('r', 'w', 'a', 'x')):
            raise ValueError(f"Invalid mode: {mode!r}")
        if nofollow is None:
            # Writing through a symbolic link is refused. Reading is not concerned, nor
            # is atomic=True, which replaces the link and never writes through it
            nofollow = not mode.startswith('r') and not atomic
        if atomic and (not mode.startswith('w') or fileobj is not None):
            raise ValueError("atomic=True needs a filename and the 'w' mode")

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

        # Allocated before anything is opened: a huge write_buffer_size raises
        # (MemoryError, OverflowError) without truncating the file (finding v9-C-2)
        if self.mode == WRITE:
            self._buffer = io.BufferedWriter(_WriteBufferStream(self),
                                             buffer_size=self._buffer_size)

        opened_here = fileobj is None
        if opened_here:
            if atomic:
                fileobj = self._open_atomic(filename, permissions, nofollow)
            else:
                fileobj = self._open_file(filename, mode, permissions, nofollow)
        try:
            if self.mode == READ:
                raw = DecryptReader(fileobj,
                    cryptor_cls, **cryptor_args)
                self._buffer = io.BufferedReader(raw)
            elif mode.startswith('a'):
                # Locked first: two appenders would both continue the same stream and
                # make the file unreadable. Then checked, before anything is written
                self._lock = _lock_for_append(fileobj)
                self._new_file = self._prepare_append(filename,
                    None if opened_here else fileobj, verify_append, nofollow)
        except BaseException:
            # Do not leak the file descriptor we opened
            _unlock(self._lock)
            self._lock = None
            if opened_here:
                fileobj.close()
            self._finish_atomic(commit=False)
            raise

        self._closefp = opened_here  # a file object of the caller is never closed
        self.myfileobj = fileobj
        self.fileobj = fileobj
        # ~ log.debug("Init CofferFile")

    # ~ @property
    # ~ def mtime(self):
        # ~ """Last modification time read from stream, or None"""
        # ~ return self._buffer.raw._last_mtime

    def __repr__(self):
        if self.myfileobj is None:
            return f'<{type(self).__name__} [closed] {hex(id(self))}>'
        s = repr(self.myfileobj)
        return f'<{type(self).__name__} ' + s[1:-1] + ' ' + hex(id(self)) + '>'

    @reify
    def _imp_metadata(cls):
        """Lazy loader for metadata"""
        import importlib
        return importlib.import_module('importlib.metadata')

    @classmethod
    def cryptor_factory(self, name=None):
        """Get cryptor from name.

        Raise :class:`ValueError` if no entry point (or more than one) has this
        name, and :class:`TypeError` if the one found is not a subclass of
        :class:`Cryptor`. This only checks the *type* of what is loaded: installing
        a distribution which registers a cryptor is installing code you trust.
        """
        if name is None:
            return self._imp_metadata.entry_points(group='cofferfile.cryptor')
        else:
            crpt = self._imp_metadata.entry_points(group='cofferfile.cryptor', name=name)
            if len(crpt) != 1:
                # A bad configuration argument: ValueError, not IndexError.
                raise ValueError(f"Problem loading {name} : found {len(crpt)} matches")
            entry_point = next(iter(crpt))
            cryptor = entry_point.load()
            # Any installed distribution can declare an entry point in this group: do
            # not call whatever it points to (finding F-13). It must be a Cryptor class.
            if not (isinstance(cryptor, type) and issubclass(cryptor, Cryptor)):
                raise TypeError(
                    f"Invalid cryptor {name!r}: entry point {entry_point.value!r} "
                    "is not a subclass of cofferfile.Cryptor")
            return cryptor

    def _init_write(self, filename):
        self.name = filename
        self.size = 0
        self.offset = 0  # Bytes already encrypted and written (flushed): seek()
        self._written = 0  # Bytes accepted by write(), flushed or still buffered: tell()

    def tell(self):
        """Return the current file position.

        In write mode it is the number of bytes written so far. It does **not**
        flush the write buffer: a flush emits a (possibly tiny) chunk, so a caller
        which asks for the position after every small write (``tarfile`` and
        friends do) would turn each write into a chunk of its own, with its
        32 bytes header and its authentication tag.
        """
        self._check_not_closed()
        if self.mode == WRITE:
            return self._written
        # Not ``super().tell()``, which is ``seek(0, 1)`` and so needs a seekable
        # source: the position is known, it is what was read (finding v6-C-8).
        return self._buffer.tell()

    def write(self, data):
        """Write a byte string to the file.

        Returns the number of uncompressed bytes written, which is
        always the length of data in bytes. Note that due to buffering,
        the file on disk may not reflect the data written until close()
        is called.
        """
        self._check_can_write()
        self._raise_if_write_failed()
        written = self._buffer.write(data)
        self._written += written
        return written

    def _raise_if_write_failed(self):
        """Raise if a write failed, unless the writer was :meth:`abort` was called: the writer is
        then abandoned, and what is still written to it is dropped."""
        if self._failed_write is not None and not self._abort_requested:
            raise OSError(errno.EIO, "A previous write failed: the file is incomplete "
                "and can not be completed") from self._failed_write

    def _fail(self, exc):
        """Remember a failed write. The chunk counter may be ahead of what reached
        the output: sealing the file would make it unreadable."""
        if self._failed_write is None:
            self._failed_write = exc
        self._aborted = True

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

        if self._drop_output:
            return length
        self._raise_if_write_failed()
        if self._failed_write is not None:
            return length  # failed, then aborted: dropped

        if length > 0:
            try:
                _write_all(self.fileobj, self.crypt.crypt(data))
            except BaseException as exc:
                self._fail(exc)
                raise
            self.size += length
            self.offset += length

        return length

    def read(self, size=-1):
        """Read up to size uncompressed bytes from the file.

        If size is negative or omitted, read until EOF is reached.
        Returns b'' if the file is already at EOF.
        """
        self._check_can_read()
        return self._from_source(self._buffer.read, size)

    def _from_source(self, method, size):
        """Call a method of the buffered reader. It returns nothing both at the end
        of the file and when a non-blocking source has no data yet: tell them apart."""
        raw = self._buffer.raw
        raw.blocked = False
        data = method(size)
        if not data and size != 0:
            raw._raise_if_blocked()
        return data

    def read1(self, size=-1):
        """Read up to size uncompressed bytes, while trying to avoid
        making multiple reads from the underlying stream. Reads up to a
        buffer's worth of data if size is negative.

        Returns b'' if the file is at EOF.
        """
        self._check_can_read()
        if size < 0:
            size = io.DEFAULT_BUFFER_SIZE
        return self._from_source(self._buffer.read1, size)

    def peek(self, n):
        """Return buffered data without advancing the file position.

        Always returns at least one byte of data, unless at EOF.
        The exact number of bytes returned is unspecified.
        """
        self._check_can_read()
        return self._from_source(self._buffer.peek, n)

    @property
    def closed(self):
        """True if this file is closed."""
        return self.fileobj is None

    def close(self):
        """Flush and close the file.

        May be called more than once without error. Once the file is
        closed, any other operation on it will raise a ValueError.

        If a ``write()`` or ``flush()`` had failed, the file is closed without its
        end-of-stream marker (and not committed with ``atomic=True``), then
        ``OSError`` is raised, unless :meth:`abort` was called.
        """
        fileobj = self.fileobj
        if fileobj is None:
            return
        if self.mode == WRITE:
            if self._buffer.closed:
                # Closed behind our back (the garbage collector can finalise it
                # first): what it held can not be relied on
                self._aborted = True
            if self._failed_write is not None:
                self._drop_output = True
        done = False
        try:
            if self.mode == WRITE:
                if not self._buffer.closed:
                    self._buffer.flush()
                if not self._aborted:
                    # End-of-stream marker (and content of a new empty file)
                    tail = self.crypt.finish(new_file=self._new_file)
                    if tail:
                        _write_all(fileobj, tail)
                    if self._atomic_tmp is not None:
                        # Durable before the rename
                        fileobj.flush()
                        os.fsync(fileobj.fileno())
            elif self.mode == READ:
                self._buffer.close()
            done = True
        except BaseException as exc:
            if self.mode == WRITE:
                self._fail(exc)
                self._drop_output = True  # nothing more can be written
            raise
        finally:
            self.fileobj = None
            myfileobj = self.myfileobj
            try:
                if myfileobj is not None:
                    self.myfileobj = None
                    try:
                        if self._closefp:
                            myfileobj.close()
                        elif self.mode == WRITE and done and not self._aborted:
                            # The caller's file object stays open, what we wrote must
                            # be out of its buffer (and on failure, we have raised)
                            flush = getattr(myfileobj, 'flush', None)
                            if flush is not None and not getattr(myfileobj, 'closed', False):
                                flush()
                    except BaseException:
                        # A close error means the output was not successfully
                        # closed: never publish an atomic temporary file.
                        done = False
                        raise
            finally:
                _unlock(self._lock)
                self._lock = None
                self._finish_atomic(commit=done and not self._aborted)
        # Only reached when closing itself worked: report the earlier failure
        if self.mode == WRITE:
            self._raise_if_write_failed()

    def abort(self):
        """Abandon the file being written.

        :meth:`close` will not write the end-of-stream marker (the data
        already written is kept, unless ``atomic=True``: the temporary file is
        then discarded and the destination is left untouched). A reader
        reports the file as truncated. Called automatically when an exception
        leaves a ``with`` block. Does nothing when reading.
        """
        if getattr(self, 'mode', None) == WRITE:
            self._aborted = True
            self._abort_requested = True

    def __del__(self):
        # A writer dropped without close() may hold partial data: never seal it
        try:
            if getattr(self, 'mode', None) == WRITE and getattr(self, 'fileobj', None) is not None:
                # Abort first: the warning may be turned into an error
                self.abort()
                warnings.warn(f"Unclosed writer {self.name!r}: aborted, the file is incomplete",
                    ResourceWarning, source=self)
        finally:
            super().__del__()

    def __exit__(self, exc_type, exc_value, traceback):
        if exc_type is not None:
            self.abort()
        return super().__exit__(exc_type, exc_value, traceback)

    @staticmethod
    def _open_file(filename, mode, permissions=None, nofollow=False):
        """``open()`` with the ``permissions`` of a created file and, with
        ``nofollow``, a refusal of symbolic links.

        A created file is private (0600) by default: the umask can only
        remove permission bits, so it never makes the file readable by
        group or others. Pass ``permissions`` explicitly to widen it, and
        note that the mode of an existing file is never changed."""
        if permissions is None:
            permissions = 0o600
        extra = getattr(os, 'O_NOFOLLOW', 0) if nofollow else 0

        def opener(path, flags):
            return os.open(path, flags | extra, permissions)
        return builtins.open(filename, mode, opener=opener)

    @property
    def streams(self):
        """Reading: number of streams (write sessions) read to their end. After
        :meth:`verify` it is that of the whole file: keep it outside the file and pass it
        back as ``anchor`` (see :attr:`anchor`) to detect the removal of sessions."""
        if self.mode != READ:
            raise io.UnsupportedOperation("streams needs a file open for reading")
        self._check_not_closed()
        return self._buffer.raw.end()[0]

    @property
    def anchor(self):
        """What to keep outside the file to recognise it later (``anchor=``): the number
        of sessions and the identifier of the last one. Reading: of what was read, the
        whole file after :meth:`verify`. Writing: of the file, once closed. ``None`` for
        formats 0 and 1."""
        if self.mode == READ:
            self._check_not_closed()
            streams, last_id = self._buffer.raw.end()
            if last_id == bytes(16):  # formats 0 and 1 do not chain their streams
                return None
            return _format_anchor(streams, last_id)
        if self.crypt.format_version != 2 or self._aborted or self.fileobj is not None:
            return None
        return _format_anchor(self.crypt._wstate.streams, self.crypt._wstate.previous_id)

    def verify(self):
        """Read and authenticate the whole file, discarding the data.

        Raises on a modified, truncated or reordered file (see the
        exceptions of :mod:`cofferfile.errors`). Needs a seekable file open
        for reading: the position goes back to the start. Memory use is
        constant. Returns the size of the decrypted content.
        """
        if self.mode != READ:
            raise io.UnsupportedOperation("verify() needs a file open for reading")
        if not self.seekable():
            raise io.UnsupportedOperation("verify() needs a seekable file")
        self._buffer.seek(0)
        total = 0
        while True:
            data = self._from_source(self._buffer.read, 1024 * 1024)
            if not data:
                break
            total += len(data)
        self._buffer.seek(0)
        return total

    def _prepare_append(self, filename, fileobj, verify, nofollow=False):
        """Inspect what ``'a'`` mode appends to, and continue its chain of streams.
        Return True if it is a new file (empty). Format 2 needs the inspection:
        :class:`ValueError` when it can not be done."""
        inspected = None
        if fileobj is None:
            st = os.stat(filename)  # the file is already open: it exists
            if stat.S_ISREG(st.st_mode):
                try:
                    fp = self._open_file(filename, 'rb', None, nofollow)
                except PermissionError:
                    pass  # write-only file: can not be checked
                else:
                    with fp:
                        inspected = self._inspect_tail(fp, verify)
                if inspected is None and st.st_size == 0:
                    inspected = True
        else:
            try:
                size = fileobj.seek(0, io.SEEK_END) if fileobj.seekable() else None
                readable = fileobj.readable()
            except (AttributeError, OSError, ValueError):
                size, readable = None, False
            if size == 0:
                inspected = True
            elif size is not None and readable:
                try:
                    inspected = self._inspect_tail(fileobj, verify)
                finally:
                    fileobj.seek(0, io.SEEK_END)
        if self.crypt.format_version == 2 and (inspected is None or (not inspected and not verify)):
            raise ValueError("Appending needs the end of the existing file to be read and checked "
                "(format 2): give a readable, seekable regular file and keep verify_append=True, "
                "or write a format_version=1 file")
        return bool(inspected)

    def _inspect_tail(self, fp, verify):
        size = fp.seek(0, io.SEEK_END)
        if size == 0:
            return True
        if verify:
            self.crypt.verify_tail(fp, size)
        return False

    def _open_atomic(self, filename, permissions=None, nofollow=False):
        """Open the temporary file written instead of ``filename``."""
        dest = os.fsdecode(filename)
        if nofollow and os.path.islink(dest):
            raise OSError(errno.ELOOP, os.strerror(errno.ELOOP), dest)
        if os.path.isdir(dest):
            # Same error as without atomic, at once: not after all the data was written
            raise IsADirectoryError(errno.EISDIR, os.strerror(errno.EISDIR), dest)
        try:
            dest_mode = os.stat(dest).st_mode
        except OSError:
            dest_mode = None  # new file (or a dangling link, which is replaced)
        if dest_mode is not None and not stat.S_ISREG(dest_mode):
            # A FIFO, a device or a socket would be unlinked and replaced by a regular
            # file, which is not an atomic write of it (finding v6-C-7)
            raise OSError(errno.EINVAL,
                          "atomic=True can only replace a regular file or create one", dest)
        directory = os.path.dirname(os.path.abspath(dest))
        # A short, fixed name: it must not embed the destination's name, which may
        # already be as long as the file system allows (finding v2-C-5).
        #
        # Created like a plain file: with the mode asked for (0600 by default) to which
        # the kernel applies the umask, never widened afterwards (finding v6-C-6).
        flags = (os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_BINARY', 0)
                 | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_CLOEXEC', 0))
        mode = 0o600 if permissions is None else permissions
        for _ in range(100):
            name = ''.join(secrets.choice(_ATOMIC_ALPHABET) for _ in range(12))
            tmp = os.path.join(directory, '.coffer-' + name + '.tmp')
            try:
                fd = os.open(tmp, flags, mode)
                break
            except FileExistsError:
                continue
        else:
            raise FileExistsError(errno.EEXIST, "No free temporary file name", directory)
        try:
            fileobj = os.fdopen(fd, 'wb')
        except BaseException:
            os.close(fd)
            os.unlink(tmp)
            raise
        if permissions is None:
            try:
                self._copy_permissions(dest, tmp, fd)
            except OSError:
                pass  # new file: stays private (0600)
        self._atomic_tmp, self._atomic_dest = tmp, dest
        return fileobj

    @staticmethod
    def _copy_permissions(dest, tmp, fd):
        """Give ``tmp`` the permission bits of the regular file it replaces. A link
        is not followed (its target is not replaced) and the set-id and sticky bits
        are not copied."""
        replaced = os.lstat(dest)
        if not stat.S_ISREG(replaced.st_mode):
            return
        mode = stat.S_IMODE(replaced.st_mode) & 0o777
        if hasattr(os, 'fchmod'):
            os.fchmod(fd, mode)     # the descriptor: the path can not be swapped
        else:
            os.chmod(tmp, mode)     # Windows before python 3.13

    def _finish_atomic(self, commit):
        """Replace the destination by the temporary file, or discard it."""
        tmp, dest = self._atomic_tmp, self._atomic_dest
        self._atomic_tmp = None
        if tmp is None:
            return
        try:
            if commit:
                os.replace(tmp, dest)
                self._fsync_dir(os.path.dirname(os.path.abspath(dest)))
        finally:
            try:
                os.unlink(tmp)
            except OSError:
                pass  # renamed (normal case) or already gone

    @staticmethod
    def _fsync_dir(path):
        """Make the rename durable (best effort: not possible on Windows)."""
        try:
            fd = os.open(path, os.O_RDONLY)
        except OSError:
            return
        try:
            os.fsync(fd)
        except OSError:
            pass
        finally:
            os.close(fd)

    def flush(self):
        """Flush buffers to disk."""
        self._check_not_closed()
        if self.mode == WRITE:
            self._raise_if_write_failed()
            self._buffer.flush()
            if self._failed_write is not None:
                return  # failed, then aborted
            try:
                # Ensure the compressor's buffer is flushed
                _write_all(self.fileobj, self.crypt.flush())
                self.fileobj.flush()
            except BaseException as exc:
                self._fail(exc)
                raise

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
        this operation may be extremely slow. In write mode a forward seek
        **writes** zero bytes up to the new position, like ``gzip``:
        ``seek(2 ** 40)`` produces a file of that size (encrypted), so never
        pass it an offset you do not control.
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
            # The last of the padding is still in the write buffer: flush it, so
            # that self.offset, which is returned, is the new position (what
            # tell() says) and not the number of bytes flushed before (v2-C-10).
            self._buffer.flush()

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
        return self._from_source(self._buffer.readline, size)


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


def _read_exactly(fp, size, block=65536, keep=True):
    """Read ``size`` bytes of ``fp``, or fewer if it ends first.

    ``fp.read(n)`` of a raw (unbuffered) stream, a socket or a pipe may return
    fewer than ``n`` bytes without being at the end: only an empty result is the
    end. With ``keep=False`` the bytes are dropped as they come, by blocks, so
    skipping a big chunk does not allocate it. Return the data (``b""`` if
    ``keep=False``) and the number of bytes read.
    """
    parts, count = [], 0
    while count < size:
        data = fp.read(min(size - count, block) if not keep else size - count)
        if data is None:
            raise BlockingIOError("The stream has no data available (non-blocking)")
        if not data:
            break
        count += len(data)
        if keep:
            parts.append(bytes(data))
    return b"".join(parts), count


def read_format_info(file, max_chunk_size=MAX_CHUNK_SIZE):
    """Tell which format versions a file uses, **without the key**.

    Only the chunk headers are read (and skipped over the payloads), so it is
    cheap on big files. It is *not* an integrity check: the headers are not
    authenticated. Use it to find the files to rewrite after an upgrade.

    :param file: a filename or a binary file object opened for reading.
    :param max_chunk_size: biggest encrypted chunk accepted, like the argument of
        :class:`Cryptor`. A chunk header which declares more raises ``ValueError``.
    :raises TruncatedError: the file ends inside a chunk.
    """
    if isinstance(max_chunk_size, bool) or not isinstance(max_chunk_size, int) or max_chunk_size <= 0:
        raise ValueError(f"Invalid max_chunk_size: {max_chunk_size!r} (must be a positive integer)")
    opened = None
    if isinstance(file, (str, bytes, os.PathLike)):
        fp = opened = builtins.open(file, 'rb') # noqa SIM115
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
            head, count = _read_exactly(fp, META_SIZE)
            if not count:
                break
            if count < META_SIZE:
                raise TruncatedError("File ends inside a chunk header")
            size, format_version, suite = META_STRUCT.unpack(head)[:3]
            if size > max_chunk_size:
                raise ValueError(f"Encrypted chunk too large ({size} bytes): not a coffer file?")
            _check_reserved(head)
            if seekable:
                if fp.tell() + size > end:
                    raise TruncatedError("File ends inside a chunk")
                fp.seek(size, io.SEEK_CUR)
            elif _read_exactly(fp, size, keep=False)[1] < size:
                raise TruncatedError("File ends inside a chunk")
            chunks += 1
            formats.add(format_version)
            suites.add(suite)
        return FormatInfo(chunks, tuple(sorted(formats)), tuple(sorted(suites)))
    finally:
        if opened is not None:
            opened.close()


def _check_text_args(encoding, errors, newline):
    """Refuse invalid text arguments *before* a file is opened, truncated or, with
    ``atomic=True``, replaced."""
    io.TextIOWrapper(io.BytesIO(), encoding, errors, newline).close()


def _wrap_text(binary_file, encoding, errors, newline):
    try:
        return _TextFile(binary_file, encoding, errors, newline)
    except BaseException:
        abort = getattr(binary_file, 'abort', None)
        if abort is not None:
            abort()
        binary_file.close()
        raise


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

    if "t" in mode:
        encoding = text_encoding(encoding)
        _check_text_args(encoding, errors, newline)

    frnt_mode = mode.replace("t", "")
    if isinstance(filename, (str, bytes, os.PathLike)):
        binary_file = EncryptFile(filename, mode=frnt_mode, chunk_size=chunk_size, cryptor=cryptor, **cryptor_args)
    elif hasattr(filename, "read") or hasattr(filename, "write"):
        binary_file = EncryptFile(None, mode=frnt_mode, fileobj=filename, chunk_size=chunk_size, cryptor=cryptor, **cryptor_args)
    else:
        raise TypeError("filename must be a str or bytes object, or a file")

    if "t" in mode:
        return _wrap_text(binary_file, encoding, errors, newline)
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

    if "t" in mode:
        encoding = text_encoding(encoding)
        _check_text_args(encoding, errors, newline)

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
        return _wrap_text(binary_file, encoding, errors, newline)
    else:
        return binary_file
