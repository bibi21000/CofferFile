"""Versioned chunk formats.

A file is a sequence of *chunks*. Each chunk is made of a 32 bytes header
(see ``cofferfile.META_SIZE``) followed by the encrypted payload. The header
carries the **format version** of the chunk: it tells how the *plaintext* of the
chunk must be interpreted once decrypted.

==========  ==============================================================
version     plaintext of a chunk
==========  ==============================================================
0 (legacy)  the data, nothing else. No protection of the sequence.
1           ``<version u8><stream id 16 bytes><counter u64><flags u8>`` +
            data. The header is *inside* the authenticated payload, so it
            can not be modified: it detects removed, duplicated, reordered,
            truncated chunks and chunks coming from another file.
==========  ==============================================================

The header of a chunk is *not* encrypted. For the ciphers with an AEAD
(``Cryptor.AAD_SUITE``) it is authenticated as associated data, so changing
it (for example the format version, to downgrade a chunk to legacy and skip
the checks of the sequence) fails the authentication. Ciphers without
associated data, and files written before ``AAD_SUITE``, keep an
unauthenticated header: only the copy of the version inside the payload
(version 1) protects them.

How to add a version 2: see ``docs/UPGRADING.md`` (section for maintainers).
In short: write a ``ChunkFormat`` subclass, decorate it with
:func:`register_chunk_format`, and change ``CURRENT_FORMAT_VERSION``. Never
modify or remove an existing format: it is needed to read old files.
"""
import os
import struct

from cofferfile.errors import IntegrityError, UnsupportedVersionError

__all__ = [
    "CHUNK_FORMATS",
    "CURRENT_FORMAT_VERSION",
    "FORMAT_LEGACY",
    "ChunkFormat",
    "LegacyChunkFormat",
    "StreamState",
    "V1ChunkFormat",
    "get_chunk_format",
    "register_chunk_format",
]

FORMAT_LEGACY = 0

# The version written by default. The only line to change to switch the
# default format of all the ciphers (the older ones stay readable).
CURRENT_FORMAT_VERSION = 1

CHUNK_FORMATS = {}
"""Registry : format version -> :class:`ChunkFormat` instance."""


def register_chunk_format(cls):
    """Class decorator: register a :class:`ChunkFormat` subclass."""
    if not isinstance(cls.version, int) or cls.version < 0:
        raise ValueError(f"Invalid format version: {cls.version!r}")
    if cls.version in CHUNK_FORMATS:
        raise ValueError(f"Format version {cls.version} is already registered")
    CHUNK_FORMATS[cls.version] = cls()
    return cls


def get_chunk_format(version):
    """Return the registered format for ``version``."""
    try:
        return CHUNK_FORMATS[version]
    except KeyError:
        known = ", ".join(str(v) for v in sorted(CHUNK_FORMATS))
        raise UnsupportedVersionError(
            f"Unsupported chunk format version {version!r} (supported: {known}). "
            "The file was probably written by a newer release.") from None


class StreamState:
    """State of one stream (the chunks written, or read, between 2 end markers).

    One object is used for writing and another one for reading.
    """
    __slots__ = ("counter", "open", "stream_id")

    def __init__(self):
        self.reset()

    def reset(self):
        self.open = False        # a stream was started and is not finished
        self.stream_id = None    # random identifier shared by the chunks of a stream
        self.counter = 0         # number of chunks seen / written in this stream


class ChunkFormat:
    """Interface of a chunk format. Instances are stateless: all the state
    lives in the :class:`StreamState` they receive."""

    version = None

    def seal(self, state, data, final=False):
        """Return the plaintext to encrypt for the chunk holding ``data``.

        ``final`` marks the last chunk of the stream.
        """
        raise NotImplementedError

    def unseal(self, state, plain):
        """Check a decrypted chunk against ``state`` and return its data.

        Must raise :class:`IntegrityError` if the chunk is not the expected one.
        """
        raise NotImplementedError

    def needs_final(self, state, new_file):
        """Whether the writer must emit a last chunk when it is closed.

        ``new_file`` is True when the writer created (or truncated) the file.
        """
        raise NotImplementedError

    def is_final(self, plain):
        """Whether the decrypted chunk ``plain`` ends its stream.

        Stateless: used to check the last chunk of a file before appending to
        it. A format without end marker returns True.
        """
        raise NotImplementedError


@register_chunk_format
class LegacyChunkFormat(ChunkFormat):
    """Version 0: the format written by every release before versions existed.

    Read-only in spirit: it can still be written (``format_version=0``), to
    test compatibility or to produce files for an old reader.
    """

    version = FORMAT_LEGACY

    def seal(self, state, data, final=False):
        state.counter += 1
        return data

    def unseal(self, state, plain):
        if state.open:
            raise IntegrityError(
                "Legacy chunk found inside an authenticated stream: "
                "the file was modified (downgrade attempt)")
        return plain

    def needs_final(self, state, new_file):
        # No end marker in this format. But a new file must not be empty
        # (an empty file can not be told from a truncated one).
        return new_file and state.counter == 0

    def is_final(self, plain):
        return True  # no end marker: nothing to check


@register_chunk_format
class V1ChunkFormat(ChunkFormat):
    """Version 1: chunks numbered inside the authenticated payload."""

    version = 1
    HEADER = struct.Struct("<B16sQB")
    STREAM_ID_SIZE = 16
    FLAG_FINAL = 0x01
    KNOWN_FLAGS = FLAG_FINAL

    def seal(self, state, data, final=False):
        if not state.open:
            state.open = True
            state.stream_id = os.urandom(self.STREAM_ID_SIZE)
            state.counter = 0
        flags = self.FLAG_FINAL if final else 0
        plain = self.HEADER.pack(self.version, state.stream_id, state.counter, flags) + data
        state.counter += 1
        if final:
            state.reset()
        return plain

    def unseal(self, state, plain):
        if len(plain) < self.HEADER.size:
            raise IntegrityError("Chunk too short to hold its header")
        version, stream_id, counter, flags = self.HEADER.unpack_from(plain)
        if version != self.version:
            # The version of the (unauthenticated) chunk header was changed
            raise IntegrityError("Chunk format version does not match the authenticated one")
        if flags & ~self.KNOWN_FLAGS:
            raise UnsupportedVersionError(f"Unknown chunk flags {flags:#x}: file written by a newer release")
        if not state.open:
            if counter != 0:
                raise IntegrityError(
                    f"Stream starts at chunk {counter} instead of 0: chunks were removed")
            state.open = True
            state.stream_id = stream_id
            state.counter = 0
        else:
            if stream_id != state.stream_id:
                raise IntegrityError("Chunk belongs to another stream (chunk spliced from another file?)")
            if counter != state.counter:
                raise IntegrityError(
                    f"Unexpected chunk number {counter} (expected {state.counter}): "
                    "chunks were removed, duplicated or reordered")
        state.counter += 1
        if flags & self.FLAG_FINAL:
            state.reset()
        return plain[self.HEADER.size:]

    def needs_final(self, state, new_file):
        return state.open or new_file

    def is_final(self, plain):
        if len(plain) < self.HEADER.size:
            raise IntegrityError("Chunk too short to hold its header")
        version, _stream_id, _counter, flags = self.HEADER.unpack_from(plain)
        if version != self.version:
            raise IntegrityError("Chunk format version does not match the authenticated one")
        return bool(flags & self.FLAG_FINAL)
