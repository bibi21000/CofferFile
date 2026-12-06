"""Exceptions raised by cofferfile itself.

Errors raised by the crypto backends (``InvalidToken``, ``CryptoError``,
``TinkError``, ``ValueError`` of pycryptodome) are *not* wrapped: they still
reach the caller unchanged, so existing ``except`` clauses keep working.

The exceptions below also derive from the builtin exception which was raised
before they existed (``ValueError`` or ``EOFError``), for the same reason.
"""

__all__ = [
    "CofferError",
    "IntegrityError",
    "LegacyFormatError",
    "TruncatedError",
    "UnsupportedVersionError",
]


class CofferError(Exception):
    """Base class of the errors raised by cofferfile."""


class IntegrityError(CofferError, ValueError):
    """The sequence of chunks was modified: chunk removed, duplicated, moved
    or coming from another file."""


class TruncatedError(IntegrityError, EOFError):
    """The file ends before its end-of-stream marker (truncated file)."""


class UnsupportedVersionError(CofferError, ValueError):
    """A file, a chunk or a parameter set uses a version this release does not know.

    Usually means the file was written by a newer release of the library.
    """


class LegacyFormatError(CofferError, ValueError):
    """A legacy (version 0) chunk was found while ``allow_legacy=False``."""
