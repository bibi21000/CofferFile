"""``cofferf``: inspect encrypted files and convert those of 1.x and 2.x to format 2.

The cipher is that of an installed package (``aesfile``, ``fernetfile``...). A key is
read from a file or an environment variable, never from the command line, where other
users of the machine could see it.
"""
import argparse
import base64
import os
import shutil
import sys

from cofferfile import CofferError, EncryptFile, read_format_info

# cipher name -> (keyword argument of its key, how the key is stored)
CIPHERS = {
    'aes': ('aes_key', 'raw'),
    'fernet': ('fernet_key', 'line'),
    'nacl': ('secret_key', 'raw'),
    'tink': ('tink_key', 'text'),
}


class CliError(Exception):
    pass


def load_key(args):
    name, kind = CIPHERS[args.cipher]
    if args.key_file:
        with open(args.key_file, 'rb') as handle:
            data = handle.read()
    else:
        value = os.environ.get(args.key_env)
        if value is None:
            raise CliError(f"environment variable {args.key_env} is not set")
        data = value.encode()
    encoding = args.key_encoding or ('base64' if args.key_env and kind == 'raw' else None)
    if encoding == 'hex':
        data = bytes.fromhex(data.decode('ascii').strip())
    elif encoding == 'base64':
        data = base64.b64decode(data.strip(), validate=True)
    elif kind == 'line':
        data = data.strip()
    if kind == 'text':
        data = data.decode('utf-8').strip()
    return {name: data}


def describe(path):
    with open(path, 'rb') as handle:
        return read_format_info(handle)


def info(args):
    status = 0
    for path in args.files:
        try:
            found = describe(path)
            print(f"{path}: formats {list(found.format_versions)}, suites "
                f"{list(found.suite_versions)}, {found.chunks} chunk(s)")
        except (OSError, ValueError, EOFError) as exc:
            print(f"{path}: {exc}", file=sys.stderr)
            status = 1
    return status


def convert_one(path, args, key):
    """Rewrite ``path`` in format 2. The result replaces it (or goes to ``--output``)
    only once the whole source has been read and authenticated."""
    if os.path.islink(path):
        raise CliError("a symbolic link: give the file itself")
    if not os.path.isfile(path):
        raise CliError("not a regular file")
    found = describe(path)
    if found.chunks == 0:
        raise CliError("empty file")
    if tuple(found.format_versions) == (2,):
        print(f"{path}: already format 2, left alone")
        return
    if found.has_legacy and not args.allow_legacy:
        raise CliError("legacy (before 1.0) chunks: nothing protects their order or their "
            "number. Check where the file comes from, then add --allow-legacy")
    target = args.output or path
    if args.output and os.path.exists(target) and not args.force:
        raise CliError(f"{target} exists (--force to replace it)")

    with EncryptFile(path, 'rb', cryptor=args.cipher, allow_legacy=args.allow_legacy,
            **key) as source:
        if args.dry_run:
            size = source.verify()
            print(f"{path}: readable, {size} bytes, would be converted")
            return
        if args.backup:
            backup = path + '.bak'
            # 'x': never overwrite an earlier backup, mode 0600 until copied
            descriptor = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(descriptor, 'wb') as out, open(path, 'rb') as original:
                shutil.copyfileobj(original, out)
        # atomic: an error while reading (wrong key, damaged file) leaves the target alone
        with EncryptFile(target, 'wb', cryptor=args.cipher, atomic=True,
                context=args.context, **key) as output:
            shutil.copyfileobj(source, output, 1024 * 1024)
    print(f"{target}: converted, anchor {output.anchor}")


def convert(args):
    if args.output and len(args.files) != 1:
        raise CliError("--output needs exactly one file")
    key = load_key(args)
    status = 0
    for path in args.files:
        try:
            convert_one(path, args, key)
        except (CliError, CofferError, OSError, ValueError, EOFError) as exc:
            print(f"{path}: not converted: {exc}", file=sys.stderr)
            status = 1
    return status


def parser():
    top = argparse.ArgumentParser(prog='cofferf', description=__doc__.split('\n')[0])
    commands = top.add_subparsers(dest='command', required=True)
    sub = commands.add_parser('info', help="show formats and suites (no key needed)")
    sub.add_argument('files', nargs='+')
    sub.set_defaults(run=info)

    sub = commands.add_parser('convert', help="convert 1.x and 2.x files to format 2")
    sub.add_argument('files', nargs='+')
    sub.add_argument('--cipher', required=True, choices=sorted(CIPHERS))
    source = sub.add_mutually_exclusive_group(required=True)
    source.add_argument('--key-file', help="file holding the key")
    source.add_argument('--key-env', help="environment variable holding the key")
    sub.add_argument('--key-encoding', choices=('hex', 'base64'),
        help="encoding of the key (default for --key-env with aes and nacl: base64)")
    sub.add_argument('--context', help="bind the converted files to this context")
    sub.add_argument('--allow-legacy', action='store_true',
        help="also convert files from before 1.0")
    sub.add_argument('--output', help="write there instead of replacing the file")
    sub.add_argument('--force', action='store_true', help="let --output replace a file")
    sub.add_argument('--backup', action='store_true', help="keep the original as FILE.bak")
    sub.add_argument('--dry-run', action='store_true', help="only check the files can be read")
    sub.set_defaults(run=convert)
    return top


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        return args.run(args)
    except (CliError, OSError, ValueError) as exc:
        print(f"cofferf: {exc}", file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
