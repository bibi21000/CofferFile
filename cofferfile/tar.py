"""Tar archives, compressed with zstd, inside an encrypted file.

The cipher packages subclass :class:`TarCofferFile`::

    class TarFile(TarCofferFile):
        zstd_class = fernetfile.zstd.FernetFile
        _encrypted_attr = 'fernet_file'
"""
import contextlib
import errno
import io
import os
import tarfile

from cofferfile import (
    CHUNK_SIZE,
    FILE_OPTIONS,
    AbortOnErrorMixin,
    SafeExtractionMixin,
    _lock_for_append,
    _open_cls,
    _unlock,
)

__all__ = ['TarCofferFile', 'open_tar']


class TarCofferFile(AbortOnErrorMixin, SafeExtractionMixin, tarfile.TarFile):
    """A safely extracting ``TarFile`` (see :class:`cofferfile.SafeExtractionMixin`)
    in a zstd compressed and encrypted file.

    Modes ``'r'``, ``'w'``, ``'x'`` and ``'a'``. An encrypted stream can not be read
    and written at once, so ``'a'`` writes a **new** archive with the old members and
    the new ones, which atomically replaces the old one when it is closed: it needs a
    filename (or an empty file object) and room for a second copy. The archive is
    locked meanwhile (POSIX).
    """

    zstd_class = None
    _encrypted_attr = 'coffer_file'
    _append_lock = None

    def __init__(self, name=None, mode='r', fileobj=None, chunk_size=CHUNK_SIZE,
            level_or_option=None, zstd_dict=None, **kwargs):
        kwargs.pop('cryptor', None)
        names = FILE_OPTIONS | set(self.zstd_class.coffer_class.key_args)
        file_args = {key: kwargs.pop(key) for key in list(kwargs) if key in names}
        file_args.update(chunk_size=chunk_size, zstd_dict=zstd_dict)
        appending = mode in ('a', 'ab', 'a:')
        previous = None
        if appending:
            mode = 'w'
        if mode.startswith(('w', 'x')):
            # Opening truncates the file: try the tarfile arguments on a scratch
            # buffer first, so that a bad one destroys nothing
            tarfile.TarFile(fileobj=io.BytesIO(), mode=mode.replace('b', ''), **kwargs).close()
        try:
            if appending:
                name, previous = self._prepare_tar_append(name, fileobj, file_args)
                if previous is not None:
                    read_args = {key: kwargs[key] for key in
                        ('tarinfo', 'encoding', 'errors', 'ignore_zeros') if key in kwargs}
                    reading = {key: value for key, value in file_args.items()
                        if key not in ('atomic', 'permissions', 'verify_append',
                            'format_version', 'anchor')}
                    # Read before anything is created: a wrong key stops here
                    previous = type(self)(previous, 'r', anchor=file_args.pop('anchor', None),
                        **reading, **read_args)
                    kwargs.setdefault('pax_headers', previous.pax_headers)
                file_args.pop('anchor', None)
            self._open_archive(name, mode, fileobj, level_or_option, file_args, kwargs)
            if previous is not None:
                self._copy_members(previous)
        except BaseException:
            self._release_append_lock()
            raise
        finally:
            if isinstance(previous, TarCofferFile):
                previous.close()
        if appending:
            self.mode = 'a'
            self._loaded = True  # getmembers() lists what was copied and added

    def _open_archive(self, name, mode, fileobj, level_or_option, file_args, tar_args):
        inner = self.zstd_class(name, mode, fileobj=fileobj, level_or_option=level_or_option,
            **file_args)
        setattr(self, self._encrypted_attr, inner)
        try:
            super().__init__(fileobj=inner, mode=mode.replace('b', ''), **tar_args)
        except BaseException:
            # Never seal or commit a half built file
            inner.abort()
            inner.close()
            raise

    @property
    def _inner(self):
        return getattr(self, self._encrypted_attr, None)

    def _prepare_tar_append(self, name, fileobj, file_args):
        """Return ``(path to write, archive to copy or None)`` and lock the archive."""
        if fileobj is not None:
            if not (fileobj.seekable() and fileobj.seek(0, io.SEEK_END) == 0):
                raise ValueError("mode 'a' needs a filename, or an empty seekable file object")
            return name, None
        path = os.fsdecode(name)
        if os.path.islink(path):
            if file_args.get('nofollow') is not False:
                raise OSError(errno.ELOOP, os.strerror(errno.ELOOP), path)
            path = os.path.realpath(path)  # write through the link, do not replace it
        file_args['atomic'] = True
        try:
            size = os.stat(path).st_size
        except FileNotFoundError:
            return path, None
        file_args.pop('permissions', None)  # the mode of an existing file is kept
        with open_binary(path) as handle:
            self._append_lock = _lock_for_append(handle)
            # Another appender may have replaced the file while we were opening it
            if self._append_lock is not None \
                    and os.fstat(self._append_lock).st_ino != os.stat(path).st_ino:
                raise BlockingIOError(errno.EWOULDBLOCK, "The archive was just replaced")
        return path, path if size else None

    def _release_append_lock(self):
        lock, self._append_lock = self._append_lock, None
        _unlock(lock)

    def _copy_members(self, previous):
        """Copy an archive into the one being written. Any error discards it."""
        try:
            for member in previous:
                data = None
                if member.isreg() or member.type not in tarfile.SUPPORTED_TYPES:
                    data = previous.extractfile(member)
                if member.issparse():  # its data is read expanded: store it as such
                    member.type, member.sparse = tarfile.REGTYPE, None
                    member.pax_headers = {k: v for k, v in member.pax_headers.items()
                        if not k.startswith('GNU.sparse.')}
                self.addfile(member, data)
            # Read to the end: this checks the end-of-stream marker, and nothing
            # but padding may be left behind (it would be silently lost)
            while block := previous._inner.read(1024 * 1024):
                if block.count(0) != len(block):
                    raise tarfile.ReadError("data after the end of the archive: not appending")
        except BaseException:
            self.abort()
            self._inner.close()
            raise

    def add(self, name, arcname=None, recursive=True, *, filter=None):
        """Like :meth:`tarfile.TarFile.add`, never adding the temporary file of an
        atomic write (the directory being added may hold the archive)."""
        coffer = getattr(self._inner, self._encrypted_attr, None)
        tmp = getattr(coffer, '_atomic_tmp', None)
        if tmp is not None and os.path.basename(name) == os.path.basename(tmp) \
                and os.path.samefile(name, tmp):
            return
        super().add(name, arcname, recursive, filter=filter)

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self._release_append_lock()

    def close(self):
        try:
            super().close()
        except BaseException:
            self.abort()
            raise
        finally:
            try:
                if self._inner is not None:
                    with contextlib.suppress(ValueError) if self._inner.closed \
                            else contextlib.nullcontext():
                        self._inner.close()
            finally:
                self._release_append_lock()

    @property
    def anchor(self):
        """:attr:`cofferfile.EncryptFile.anchor` of the encrypted file."""
        return self._inner.anchor

    def __repr__(self):
        return f'<{type(self).__name__} {self._inner!r} {hex(id(self))}>'

    @classmethod
    def open(cls, name=None, mode="r", *args, **kwargs):
        # The stream modes make tarfile open (and truncate) the path itself
        if "|" in mode:
            cls._refuse_compression()
        return super().open(name, mode, *args, **kwargs)

    @classmethod
    def _refuse_compression(cls, *args, **kwargs):
        # tarfile's compressed openers truncate the path before failing
        raise tarfile.CompressionError("the archive is already compressed with zstd: "
            "stream and compressed tar modes are not supported")

    gzopen = bz2open = xzopen = zstopen = _refuse_compression


def open_binary(path):
    return io.open(path, 'rb')  # noqa: UP020 (TarFile.open shadows the builtin in the class)


def open_tar(coffer_cls, filename, mode="rb", **kwargs):
    """``open()`` of a :class:`TarCofferFile` subclass. A tar archive is binary."""
    if 't' in mode:
        raise ValueError(f"A tar archive is binary, not {mode!r}")
    return _open_cls(filename, mode=mode, coffer_cls=coffer_cls, **kwargs)
