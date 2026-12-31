"""Versioned parameter sets ("profiles") for the password based key derivation.

The key derived from a password depends on the algorithm and on its cost
parameters. The salt and the parameters are **not stored in the encrypted
files**, so a release which silently changed its defaults would make every
key derived with the old defaults impossible to find again.

Rules, to keep every old key reachable:

* a profile is identified by an integer and is **frozen**: its values are
  literals, never computed from a library constant, and never edited;
* strengthening the defaults means *adding* a profile and making it the
  default; the old profiles stay available with ``derive(..., profile=N)``;
* applications should store the profile number next to the salt.

See ``UPGRADING.md``.
"""
from cofferfile.errors import UnsupportedVersionError

__all__ = ["KdfProfiles"]


class KdfProfiles:
    """The profiles of one key derivation function.

    :param profiles: ``{number: {parameter name: value}}``
    :param default: number of the profile used when none is requested
    """

    def __init__(self, profiles, default):
        if default not in profiles:
            raise ValueError(f"Default KDF profile {default!r} is not defined")
        self._profiles = {number: dict(params) for number, params in profiles.items()}
        self.default = default

    @property
    def numbers(self):
        """Sorted tuple of the available profile numbers."""
        return tuple(sorted(self._profiles))

    def params(self, profile=None, **overrides):
        """Return a copy of the parameters of ``profile`` (default if None).

        ``overrides`` replace the profile values, except the ``None`` ones
        (``None`` means "take the value of the profile").
        """
        if profile is None:
            profile = self.default
        if isinstance(profile, bool):
            # True == 1 and False == 0 would silently select profile 1 or 0 (finding v6-C-13)
            raise TypeError(f"A KDF profile is an integer, not a boolean: {profile!r}")
        if isinstance(profile, float) and profile in self._profiles:
            raise TypeError(f"A KDF profile is an integer, not a float: {profile!r}")  # 2.0 == 2
        try:
            params = dict(self._profiles[profile])
        except (KeyError, TypeError):
            raise UnsupportedVersionError(
                f"Unknown KDF profile {profile!r} (available: {list(self.numbers)})") from None
        for name, value in overrides.items():
            if value is not None:
                params[name] = value
        return params
