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
2           version 1, plus the stream number in every chunk and the previous
            stream id in the first one: appended streams can not be reordered.
==========  ==============================================================

The header of a chunk is *not* encrypted. For the ciphers with an AEAD
(``Cryptor.AAD_SUITE``) it is authenticated as associated data, so changing
it (for example the format version, to downgrade a chunk to legacy and skip
the checks of the sequence) fails the authentication. Ciphers without
associated data, and files written before ``AAD_SUITE``, keep an
unauthenticated header: only the copy of the version inside the payload
(version 1) protects them.

How to add a version 2: see ``UPGRADING.md`` (section for maintainers).
In short: write a ``ChunkFormat`` subclass, decorate it with
:func:`register_chunk_format`, and change ``CURRENT_FORMAT_VERSION``. Never
modify or remove an existing format: it is needed to read old files.
"""
import hmac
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
    "V2ChunkFormat",
    "get_chunk_format",
    "register_chunk_format",
]

FORMAT_LEGACY = 0

# The version written by default. The only line to change to switch the
# default format of all the ciphers (the older ones stay readable).
CURRENT_FORMAT_VERSION = 2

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
    __slots__ = ("anchor", "context", "counter", "open", "previous_id", "stream_id", "streams",
        "versions")

    def __init__(self):
        # The chain of the streams of a file: kept from one stream to the next
        self.streams = 0                 # streams ended (formats 1 and 2)
        self.previous_id = bytes(16)     # identifier of the last one (format 2)
        self.versions = set()            # chunk formats seen (reading)
        self.context = None              # digest of the context of the file (format 2)
        self.anchor = None               # (streams, id) the file must hold
        self.reset()

    def reset(self):
        self.open = False        # a stream was started and is not finished
        self.stream_id = None    # random identifier shared by the chunks of a stream
        self.counter = 0         # number of chunks seen / written in this stream


def _refuse_mix(state, version):
    """A format 2 chain covers a whole file: nothing older can be mixed with it."""
    if state.context is not None and version != 2:
        raise IntegrityError(f"A context was given and a format {version} file can not be "
            "bound to one: convert it (cofferf convert --context) or open it without")
    if state.versions and (version == 2) != (2 in state.versions):
        raise IntegrityError("Chunks of format 2 and of an older format in the same file: "
            "the file was modified, or written by concatenating files")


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

    def resume(self, state, plain):
        """Prepare the writer ``state`` to append after the final chunk ``plain``."""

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
        _refuse_mix(state, self.version)
        if state.open:
            raise IntegrityError(
                "Legacy chunk found inside an authenticated stream: "
                "the file was modified (downgrade attempt)")
        state.versions.add(self.version)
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
            state.streams += 1
            state.reset()
        return plain

    def unseal(self, state, plain):
        if len(plain) < self.HEADER.size:
            raise IntegrityError("Chunk too short to hold its header")
        _refuse_mix(state, self.version)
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
        state.versions.add(self.version)
        if flags & self.FLAG_FINAL:
            state.streams += 1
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


@register_chunk_format
class V2ChunkFormat(ChunkFormat):
    """Version 2: version 1, plus the chain of the streams (appended sessions).

    Every chunk holds the number of its stream in the file, and the first chunk of a
    stream holds the identifier of the previous one (zeros for the first). Streams can
    not be removed from the start or the middle, reordered, replayed or taken from
    another file. Removing the *last* streams leaves a valid, older file: only
    something kept outside the file can detect it (``anchor``). The first chunk
    and every other one of a file bound to a context also hold a digest of it.
    """

    version = 2
    HEADER = struct.Struct("<B16sQBQ")
    STREAM_ID_SIZE = 16
    FLAG_FINAL = 0x01
    FLAG_CONTEXT = 0x02  # a digest of the context follows the header
    CONTEXT_SIZE = 16
    KNOWN_FLAGS = FLAG_FINAL | FLAG_CONTEXT

    def seal(self, state, data, final=False):
        if not state.open:
            state.open = True
            state.stream_id = os.urandom(self.STREAM_ID_SIZE)
            state.counter = 0
        link = state.previous_id if state.counter == 0 else b''
        flags = self.FLAG_FINAL if final else 0
        context = state.context or b''
        if context:
            flags |= self.FLAG_CONTEXT
        plain = self.HEADER.pack(self.version, state.stream_id, state.counter, flags,
            state.streams) + context + link + data
        state.counter += 1
        if final:
            state.streams += 1
            state.previous_id = state.stream_id
            state.reset()
        return plain

    def _parse(self, plain):
        if len(plain) < self.HEADER.size:
            raise IntegrityError("Chunk too short to hold its header")
        version, stream_id, counter, flags, stream = self.HEADER.unpack_from(plain)
        if version != self.version:
            raise IntegrityError("Chunk format version does not match the authenticated one")
        if flags & ~self.KNOWN_FLAGS:
            raise UnsupportedVersionError(f"Unknown chunk flags {flags:#x}: file written by a newer release")
        return stream_id, counter, flags, stream

    def _check_context(self, state, plain):
        """Return where the data (or the link) starts, after checking the context."""
        start = self.HEADER.size
        bound = plain[25] & self.FLAG_CONTEXT
        if bound and state.context is None:
            raise IntegrityError("This file is bound to a context: give it (context=...)")
        if not bound and state.context is not None:
            raise IntegrityError("A context was given but this file is not bound to one")
        if bound:
            if not hmac.compare_digest(plain[start:start + self.CONTEXT_SIZE], state.context):
                raise IntegrityError("Wrong context: this is not the expected file")
            start += self.CONTEXT_SIZE
        return start

    def unseal(self, state, plain):
        _refuse_mix(state, self.version)
        stream_id, counter, flags, stream = self._parse(plain)
        start = self._check_context(state, plain)
        if not state.open:
            if counter != 0:
                raise IntegrityError(f"Stream starts at chunk {counter} instead of 0: chunks were removed")
            link = plain[start:start + self.STREAM_ID_SIZE]
            start += self.STREAM_ID_SIZE
            if stream != state.streams or link != state.previous_id:
                raise IntegrityError(f"Unexpected stream number {stream} (expected {state.streams}) "
                    "or wrong link: appended streams were removed, duplicated, reordered or "
                    "taken from another file")
            state.open = True
            state.stream_id = stream_id
            state.counter = 0
        elif stream_id != state.stream_id or stream != state.streams:
            raise IntegrityError("Chunk belongs to another stream (chunk spliced from another file?)")
        elif counter != state.counter:
            raise IntegrityError(f"Unexpected chunk number {counter} (expected {state.counter}): "
                "chunks were removed, duplicated or reordered")
        state.counter += 1
        state.versions.add(self.version)
        if flags & self.FLAG_FINAL:
            if state.anchor and state.anchor[0] == state.streams + 1 and state.anchor[1] != stream_id:
                raise IntegrityError("The file does not match the anchor: it was replaced, "
                    "or sessions were removed and others appended")
            state.streams += 1
            state.previous_id = stream_id
            state.reset()
        return plain[start:]

    def needs_final(self, state, new_file):
        return state.open or new_file

    def resume(self, state, plain):
        stream_id, _counter, _flags, stream = self._parse(plain)
        self._check_context(state, plain)
        if state.anchor:
            count, expected = state.anchor
            if stream + 1 < count or (stream + 1 == count and stream_id != expected):
                raise IntegrityError("The file does not match the anchor: not appending")
        state.streams = stream + 1
        state.previous_id = stream_id

    def is_final(self, plain):
        return bool(self._parse(plain)[2] & self.FLAG_FINAL)
