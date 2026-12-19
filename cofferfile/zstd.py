"""Tools for zstd

"""
__author__ = 'bibi21000 aka Sébastien GALLET'
__email__ = 'bibi21000@gmail.com'

import tarfile

from pyzstd import CParameter, DParameter, ZstdFile

from cofferfile import SafeExtractionMixin


class ZstdTarFile(SafeExtractionMixin, tarfile.TarFile):
    # Safe extract()/extractall() (see cofferfile.SafeExtractionMixin)

    def __init__(self, name, mode='r', fileobj=None, level_or_option=None, zstd_dict=None, **kwargs):

        # Like tarfile.TarFile: a file object, when given, is what is read or written
        # (it is not closed by close(), it belongs to the caller), ``name`` is
        # only used when there is none.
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
