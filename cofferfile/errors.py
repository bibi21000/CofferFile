"""Exceptions raised by cofferfile itself.

A chunk which fails authentication (wrong key, modified data) raises
:class:`AuthenticationError`. It is *also* an instance of the error of the
crypto backend (``InvalidToken``, ``CryptoError``, ``TinkError``, ``ValueError``
of pycryptodome), so existing ``except`` clauses keep working, and the
original exception is its ``__cause__``.

The exceptions below also derive from the builtin exception which was raised
before they existed (``ValueError`` or ``EOFError``), for the same reason.
"""

__all__ = [
    "AuthenticationError",
    "CofferError",
    "IntegrityError",
    "LegacyFormatError",
    "TruncatedError",
    "UnsafeExtractionError",
    "UnsupportedVersionError",
    "authentication_error",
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


class AuthenticationError(IntegrityError):
    """A chunk failed authentication: the key is wrong or the data was modified.

    The two can not be told apart. Raised in place of the error of the crypto
    backend, of which it is also an instance (see the module documentation).
    """


class UnsafeExtractionError(CofferError, RuntimeError):
    """Extraction of a tar archive refused: this Python has no tarfile
    extraction filter, so a hostile archive could write outside the destination."""


class UnpatchedTarfileWarning(RuntimeWarning):
    """The tarfile extraction filters of this Python are known to be bypassable.

    ``filter="data"`` let a crafted archive write outside the destination
    (CVE-2025-4517, CVE-2026-82049 and others) before Python 3.10.22, 3.11.17,
    3.12.15, 3.13.16 and 3.14.9; Python 3.9 has no upstream fix and always
    warns, even if your distribution backported one. Run a patched Python to extract an archive you do not
    fully trust; ``warnings.simplefilter("ignore", UnpatchedTarfileWarning)``
    silences the warning when the archives are yours."""


_AUTH_CLASSES = {}
_AUTH_MESSAGE = "Authentication failed: wrong key or modified data"


def authentication_error(exc):
    """Return the :class:`AuthenticationError` to raise instead of ``exc``.

    It is also an instance of ``type(exc)``, when Python can build such a class.
    """
    base = type(exc)
    if issubclass(AuthenticationError, base):
        cls = AuthenticationError
    else:
        cls = _AUTH_CLASSES.get(base)
        if cls is None:
            try:
                cls = type(f"Authentication{base.__name__}", (AuthenticationError, base),
                    {"__module__": __name__})
            except TypeError:  # incompatible layouts
                cls = AuthenticationError
            _AUTH_CLASSES[base] = cls
    try:
        return cls(*(exc.args or (_AUTH_MESSAGE,)))
    except Exception:  # noqa: BLE001 - any constructor of any backend
        return AuthenticationError(_AUTH_MESSAGE)
