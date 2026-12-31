"""Tools for zstd

"""
__author__ = 'bibi21000 aka Sébastien GALLET'
__email__ = 'bibi21000@gmail.com'

import io
import tarfile

try:
    from pyzstd import CParameter, DParameter, ZstdFile
except ModuleNotFoundError as exc:
    raise ModuleNotFoundError("cofferfile.zstd needs pyzstd: pip install cofferfile[zstd]",
        name=exc.name) from exc

from cofferfile import (
    CHUNK_SIZE,
    FILE_OPTIONS,
    AbortOnErrorMixin,
    SafeExtractionMixin,
    _open_cls,
)


class ZstdTarFile(SafeExtractionMixin, tarfile.TarFile):
    # Safe extract()/extractall() (see cofferfile.SafeExtractionMixin)

    def __init__(self, name, mode='r', fileobj=None, level_or_option=None, zstd_dict=None, **kwargs):

        # Like tarfile.TarFile: a file object, when given, is what is read or written
        # (it is not closed by close(), it belongs to the caller), ``name`` is
        # only used when there is none.
        if mode.startswith('a'):
            # tarfile reads an archive to append to it, a zstd stream opened for appending
            # can not be read: refuse before a missing file is created (finding v9-C-5)
            raise io.UnsupportedOperation(f"Invalid mode: {mode!r} (a zstd tar archive can not "
                "be appended to)")
        self.zstd_file = ZstdFile(fileobj if fileobj is not None else name, mode,
                                  level_or_option=clean_level_or_option(level_or_option, mode),
                                  zstd_dict=zstd_dict)
        try:
            super().__init__(fileobj=self.zstd_file, mode=mode.replace('b', ''), **kwargs)
        except Exception:
            self.zstd_file.close()
            raise

    def close(self):
        try:
            super().close()
        finally:
            self.zstd_file.close()


def clean_level_or_option(level_or_option, mode='r'):
    if level_or_option is None:
        return
    if isinstance(level_or_option, int) and not isinstance(level_or_option, bool):
        # A compression level, which pyzstd accepts when compressing (finding v6-C-9).
        # It means nothing when reading: dropped like the compression options are.
        return None if 'r' in mode else level_or_option
    if not isinstance(level_or_option, dict):
        raise TypeError("level_or_option must be None, an int level or a dict of "
                        f"pyzstd.CParameter / DParameter, not {level_or_option!r}")
    ret = {}
    if 'r' in mode:
        wanted = DParameter
    else:
        wanted = CParameter
    for i in level_or_option:
        if not isinstance(i, (CParameter, DParameter)):
            # A typo (a string key, an int...) used to be silently dropped:
            # the option changed nothing and the user never knew.
            raise TypeError(f"Invalid zstd option key: {i!r} "
                f"(must be a pyzstd.{wanted.__name__} for mode {mode!r})")
        if isinstance(i, wanted):
            ret[i] = level_or_option[i]
    if len(ret) == 0:
        return
    return ret


class ZstdCofferFile(AbortOnErrorMixin, ZstdFile):
    """Zstd compression inside an encrypted file. The cipher packages subclass it::

        class FernetFile(ZstdCofferFile):
            coffer_class = fernetfile.FernetFile   # the EncryptFile of the cipher
            _encrypted_attr = 'fernet_file'        # its attribute

    Keyword arguments of the encrypted file (:data:`cofferfile.FILE_OPTIONS` and the
    ``key_args`` of ``coffer_class``) go to it, the others to ``pyzstd.ZstdFile``.
    """

    coffer_class = None
    _encrypted_attr = 'coffer_file'

    def __init__(self, filename=None, mode='r', fileobj=None, chunk_size=CHUNK_SIZE,
            level_or_option=None, zstd_dict=None, **kwargs):
        kwargs.pop('cryptor', None)
        names = FILE_OPTIONS | set(self.coffer_class.key_args)
        file_args = {name: kwargs.pop(name) for name in list(kwargs) if name in names}
        level_or_option = clean_level_or_option(level_or_option, mode=mode)
        if not mode.startswith('r'):
            # Opening truncates the file: try the zstd arguments on a scratch
            # buffer first, so that a bad one destroys nothing
            ZstdFile(io.BytesIO(), mode=mode, zstd_dict=zstd_dict,
                level_or_option=level_or_option, **kwargs).close()
        inner = self.coffer_class(filename, mode, fileobj=fileobj, chunk_size=chunk_size,
            **file_args)
        setattr(self, self._encrypted_attr, inner)
        try:
            super().__init__(inner, mode=mode, zstd_dict=zstd_dict,
                level_or_option=level_or_option, **kwargs)
        except BaseException:
            # Never seal or commit a half built file. Not for a plain append:
            # aborting it would leave the existing file without its end marker
            if file_args.get('atomic') or not mode.startswith('a'):
                inner.abort()
            inner.close()
            raise

    @property
    def anchor(self):
        """:attr:`cofferfile.EncryptFile.anchor` of the encrypted file."""
        return getattr(self, self._encrypted_attr).anchor

    def __repr__(self):
        inner = getattr(self, self._encrypted_attr, None)
        return f'<{type(self).__name__} {inner!r} {hex(id(self))}>'

    def close(self):
        inner = getattr(self, self._encrypted_attr, None)
        try:
            super().close()
        except BaseException:
            # What zstd had not flushed is lost: never seal or commit the rest
            if inner is not None:
                inner.abort()
            raise
        finally:
            if inner is not None:
                inner.close()


def open_zstd(coffer_cls, filename, mode="rb", encoding=None, errors=None, newline=None,
        **kwargs):
    """``open()`` of a :class:`ZstdCofferFile` subclass, binary or text."""
    return _open_cls(filename, mode=mode, encoding=encoding, errors=errors, newline=newline,
        coffer_cls=coffer_cls, **kwargs)
