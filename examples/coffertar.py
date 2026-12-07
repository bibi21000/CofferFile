#!/usr/bin/env python3
"""coffertar - a tiny ``tar`` look-alike that encrypts its archives.

This is an **example** showing how to use ``naclfile`` (encryption with
libsodium's XSalsa20-Poly1305 SecretBox) together with its zstd and tar layers:

    tar data  ->  zstd compression  ->  chunked authenticated encryption  ->  file

``naclfile.tar.open()`` returns a regular ``tarfile.TarFile``, so everything you
know about the standard library applies (``add``, ``extract``, ``getmembers``,
...). The only differences are the ``secret_key`` argument and the fact that the
file on disk is compressed *and* encrypted.

Usage (the first argument may be written without the dash, like GNU tar)::

    coffertar.py -c -f backup.tar.nacl docs/ notes.txt     # create
    coffertar.py czf backup.tar.nacl docs/                  # same, tar style
    coffertar.py -t -f backup.tar.nacl                      # list
    coffertar.py -tv -f backup.tar.nacl                     # list, long format
    coffertar.py -x -f backup.tar.nacl                      # extract everything
    coffertar.py -x -f backup.tar.nacl -C /tmp/out docs/a   # extract a member
    coffertar.py -x -f backup.tar.nacl --strip-components 1 # drop first dir
    coffertar.py -c -f b.tar.nacl --exclude '*.pyc' src/    # exclude patterns
    coffertar.py -r -f backup.tar.nacl new_file.txt         # append
    coffertar.py -u -f backup.tar.nacl docs/                # add if newer

Supported: ``-c`` ``-x`` ``-t`` ``-r`` ``-u``, ``-f``, ``-v``, ``-C``,
``--exclude``, ``--strip-components``. Compression is always zstd (``-z`` is
accepted and ignored so that ``czf`` / ``xzf`` habits keep working).

About ``-r`` and ``-u``
-----------------------
A real ``tar -r`` overwrites the end-of-archive marker and writes after it.
That is impossible here: the tar data is compressed and encrypted, and an
authenticated stream must never be modified in place. So ``-r`` / ``-u``
**rewrite the archive**: the old one is read (and fully verified), its members
are copied to a temporary file next to it, the new files are added, and the
temporary file atomically replaces the original. If anything fails (wrong key,
corrupted archive, disk full, Ctrl-C) the original is left untouched.

The price is that the whole archive is processed each time: appending one
small file to a 10 GB archive rewrites 10 GB, and needs that much free disk
space. For many small additions, group them in a single ``-r`` call.

``-u`` adds a file only if it is not in the archive yet, or if it is more
recent than the last archived copy (like ``tar -u``). Unlike ``-r`` it creates
the archive when it does not exist. As with tar, a name can then appear
several times in the archive; extraction applies them in order, so the last
one wins.

The key
-------
The 32 bytes secret key is read from ``~/.coffertarkey``. If the file does not
exist it is **created** with random bytes (permissions 0600) and the user is
told about it. **Back this file up**: without it, the archives can not be
decrypted, and nobody (including the author of this script) can recover them.
"""
import argparse
import fnmatch
import os
import shutil
import stat
import sys
import time

import nacl.utils
import naclfile.tar
from cofferfile import IntegrityError, TruncatedError
from nacl.exceptions import CryptoError
from nacl.secret import SecretBox

# Where the secret key lives. Change it, or add an option, to use another one.
KEY_PATH = os.path.expanduser('~/.coffertarkey')


# --------------------------------------------------------------------------
# Key management
# --------------------------------------------------------------------------

def load_or_create_key(path=KEY_PATH):
    """Return the secret key stored in ``path``, creating it if needed.

    A new key is 32 random bytes (the size of a SecretBox key) generated with
    the operating system's CSPRNG. The file is created atomically with
    ``O_EXCL`` and mode 0600, so another user can not read it and an existing
    key can never be overwritten by mistake.

    The user is informed on stderr when a key is created, because losing it
    means losing every archive.
    """
    try:
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        pass   # the normal case: the key already exists
    else:
        with os.fdopen(fd, 'wb') as key_file:
            key_file.write(nacl.utils.random(SecretBox.KEY_SIZE))
        print(f"coffertar: no key found, a new one was created in {path}\n"
              f"coffertar: BACK IT UP: without it your archives can not be "
              f"decrypted.", file=sys.stderr)

    # Refuse a key readable by others: it is a secret like an SSH private key
    mode = stat.S_IMODE(os.stat(path).st_mode)
    if mode & 0o077:
        raise SystemExit(f"coffertar: {path} is accessible by other users "
                         f"(mode {mode:04o}); run: chmod 600 {path}")

    with open(path, 'rb') as key_file:
        key = key_file.read()
    if len(key) != SecretBox.KEY_SIZE:
        raise SystemExit(f"coffertar: {path} must hold exactly "
                         f"{SecretBox.KEY_SIZE} bytes (found {len(key)})")
    return key


# --------------------------------------------------------------------------
# The operations
# --------------------------------------------------------------------------

def _excluded(name, exclude):
    """True if ``name`` matches one of the ``--exclude`` patterns."""
    base = os.path.basename(name)
    return any(fnmatch.fnmatch(base, pat) or fnmatch.fnmatch(name, pat)
               for pat in exclude)


def _make_filter(exclude, verbose):
    """Build the ``filter`` callback given to ``TarFile.add()``.

    It is called for every file found; returning None skips the file (and,
    for a directory, everything below it).
    """
    def tar_filter(info):
        if _excluded(info.name, exclude):
            return None
        if verbose:
            print(info.name)
        return info
    return tar_filter


def _add_newer(tar, path, exclude, verbose, newest):
    """Add ``path`` and, for a directory, its content, but only the entries
    that are new or more recent than the archived copy (``tar -u``).

    ``TarFile.add()`` can not be used for this: a filter that skips an
    unchanged directory also skips every file below it, including the ones
    that changed. So the tree is walked here.
    """
    info = tar.gettarinfo(path)
    if info is None or _excluded(info.name, exclude):
        return   # unsupported file type (socket, ...) or excluded
    if info.name not in newest or int(info.mtime) > newest[info.name]:
        if verbose:
            print(info.name)
        if info.isreg():
            with open(path, 'rb') as fileobj:
                tar.addfile(info, fileobj)
        else:
            tar.addfile(info)
    if info.isdir():
        for entry in sorted(os.listdir(path)):
            _add_newer(tar, os.path.join(path, entry), exclude, verbose, newest)


def create(archive, key, paths, exclude=(), verbose=False):
    """``tar -c``: add ``paths`` (files or directories) to a new archive."""
    if not paths:
        raise SystemExit("coffertar: refusing to create an empty archive")
    tar_filter = _make_filter(exclude, verbose)

    # Mode 'w' creates (or truncates) the archive. Everything written through
    # the TarFile is compressed with zstd, then encrypted chunk by chunk.
    with naclfile.tar.open(archive, 'w', secret_key=key) as tar:
        for path in paths:
            tar.add(path, filter=tar_filter)   # recursive for directories


def append(archive, key, paths, exclude=(), verbose=False, update=False):
    """``tar -r`` (or ``-u`` when ``update``): add files to an existing archive.

    The archive is rewritten (see the module docstring for why): old members
    are copied to ``<archive>.tmp-<pid>``, new files are added, then the
    temporary file replaces the original with ``os.replace`` (atomic on POSIX).
    """
    if not paths:
        raise SystemExit("coffertar: nothing to add")
    exists = os.path.exists(archive)
    if not exists and not update:
        raise SystemExit(f"coffertar: {archive}: no such archive "
                         f"(use -c to create it, or -u)")

    tmp = f"{archive}.tmp-{os.getpid()}"
    newest = {}   # name -> mtime of its most recent archived copy
    try:
        with naclfile.tar.open(tmp, 'w', secret_key=key) as new:
            if exists:
                with naclfile.tar.open(archive, 'r', secret_key=key) as old:
                    for member in old:
                        newest[member.name] = max(
                            newest.get(member.name, 0), int(member.mtime))
                        # Regular files carry data, which is streamed from
                        # the old archive to the new one (never fully in
                        # memory). Directories, links, ... have none.
                        data = old.extractfile(member) if member.isreg() else None
                        new.addfile(member, data)
                    # tar stops at its end marker. Read on to the real end of
                    # the encrypted file, so that a truncated archive is
                    # detected *before* it is replaced.
                    old.fileobj.read()
            tar_filter = _make_filter(exclude, verbose)
            for path in paths:
                if update:
                    _add_newer(new, path, exclude, verbose, newest)
                else:
                    new.add(path, filter=tar_filter)
        if exists:
            shutil.copymode(archive, tmp)   # keep the permissions
        os.replace(tmp, archive)
    except BaseException:
        # Whatever happened, the original archive is intact: drop the temp file
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def listing(archive, key, names=(), verbose=False):
    """``tar -t``: print the content of an archive."""
    with naclfile.tar.open(archive, 'r', secret_key=key) as tar:
        for member in tar:
            if not _selected(member.name, names):
                continue
            if not verbose:
                print(member.name)
                continue
            # Same layout as `tar -tv`: perms owner/group size date name
            kind = _kind(member)
            when = time.strftime('%Y-%m-%d %H:%M', time.localtime(member.mtime))
            owner = f"{member.uname or member.uid}/{member.gname or member.gid}"
            line = (f"{kind}{stat.filemode(member.mode)[1:]} {owner} "
                    f"{member.size:>10} {when} {member.name}")
            if member.issym():
                line += f" -> {member.linkname}"
            print(line)


def extract(archive, key, names=(), directory='.', strip=0, verbose=False):
    """``tar -x``: extract the whole archive, or only ``names``."""
    os.makedirs(directory, exist_ok=True)
    with naclfile.tar.open(archive, 'r', secret_key=key) as tar:
        for member in tar:
            if not _selected(member.name, names):
                continue
            if strip:
                parts = member.name.split('/')
                if len(parts) <= strip:
                    continue            # nothing left once stripped
                member.name = '/'.join(parts[strip:])
            if verbose:
                print(member.name)
            # naclfile.tar installs a safe default "extraction filter": no
            # absolute path, no '..', no link pointing outside `directory`.
            # A malicious archive can not write elsewhere.
            tar.extract(member, path=directory)


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------

def _kind(member):
    """One letter for the type of a member (for the long listing)."""
    return 'd' if member.isdir() else 'l' if member.issym() else '-'


def _selected(name, names):
    """True if ``name`` is requested: no names given = everything, otherwise
    the name itself or anything below a requested directory (like tar)."""
    if not names:
        return True
    return any(name == n.rstrip('/') or name.startswith(n.rstrip('/') + '/')
               for n in names)


def _expand_old_style(argv):
    """Accept ``coffertar czf archive dir`` (no dash), like GNU tar."""
    if argv and not argv[0].startswith('-') and argv[0].isalpha():
        return ['-' + argv[0]] + argv[1:]
    return argv


def parse_args(argv):
    """Build the command line, tar style."""
    parser = argparse.ArgumentParser(
        prog='coffertar',
        description='tar-like tool: zstd compression + NaCl encryption. '
                    f'The key is read from {KEY_PATH} (created if missing).')
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument('-c', '--create', action='store_true',
        help='create a new archive')
    action.add_argument('-x', '--extract', '--get', action='store_true',
        help='extract files from an archive')
    action.add_argument('-t', '--list', action='store_true',
        help='list the content of an archive')
    action.add_argument('-r', '--append', action='store_true',
        help='append files to an archive (rewrites it)')
    action.add_argument('-u', '--update', action='store_true',
        help='append files that are new or newer (rewrites the archive)')
    parser.add_argument('-f', '--file', required=True, metavar='ARCHIVE',
        help='the archive')
    parser.add_argument('-v', '--verbose', action='store_true',
        help='list processed files (long format with -t)')
    parser.add_argument('-C', '--directory', default='.', metavar='DIR',
        help='extract into DIR (-x), or change to DIR before adding (-c -r -u)')
    parser.add_argument('--exclude', action='append', default=[],
        metavar='PATTERN', help='skip files matching PATTERN (-c)')
    parser.add_argument('--strip-components', type=int, default=0, metavar='N',
        help='remove N leading path elements on extraction (-x)')
    parser.add_argument('-z', '--zstd', action='store_true',
        help='accepted for tar compatibility (always zstd)')
    parser.add_argument('names', nargs='*', metavar='FILE',
        help='files to add (-c) or to select (-x, -t)')
    return parser.parse_args(_expand_old_style(argv))


def main(argv=None):
    """Entry point. Returns the exit code (0 = success)."""
    args = parse_args(sys.argv[1:] if argv is None else argv)
    key = load_or_create_key()
    try:
        if args.create or args.append or args.update:
            # tar -C DIR: the files are looked up (and named) from DIR.
            # The archive path is made absolute first, it is not below DIR.
            archive = os.path.abspath(args.file)
            os.chdir(args.directory)
            if args.create:
                create(archive, key, args.names, args.exclude, args.verbose)
            else:
                append(archive, key, args.names, args.exclude, args.verbose,
                    update=args.update)
        elif args.list:
            listing(args.file, key, args.names, args.verbose)
        else:
            extract(args.file, key, args.names, args.directory,
                    args.strip_components, args.verbose)
    except CryptoError:
        print("coffertar: wrong key, or the archive was modified", file=sys.stderr)
        return 2
    except TruncatedError:
        print("coffertar: the archive is truncated (incomplete file)", file=sys.stderr)
        return 2
    except IntegrityError as exc:
        print(f"coffertar: corrupted archive: {exc}", file=sys.stderr)
        return 2
    except OSError as exc:
        print(f"coffertar: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
