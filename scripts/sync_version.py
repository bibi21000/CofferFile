#!/usr/bin/env python3
"""Synchronize cofferfile-tests/pyproject.toml with the version of cofferfile.

Two values of cofferfile-tests follow the version of cofferfile (pyproject.toml):

* ``project.version``
* the pinned dependency ``cofferfile==X.Y.Z``

Usage::

    python3 scripts/sync_version.py          # update the file
    python3 scripts/sync_version.py --check  # change nothing, exit 1 if out of sync
"""
import argparse
import re
import sys
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "pyproject.toml"
TARGET = ROOT / "cofferfile-tests" / "pyproject.toml"

VERSION_RE = re.compile(r"""^(version\s*=\s*(["']))[^"']*(\2)""", re.MULTILINE)
PIN_RE = re.compile(r"""(["']cofferfile(?:\[[^\]]*\])?\s*==\s*)[^"',;\s]+""")


def sync(text, version):
    """Return text with the version and the pin set to version."""
    text, nb_version = VERSION_RE.subn(
        lambda m: f"{m[1]}{version}{m[3]}", text, count=1)
    text, nb_pin = PIN_RE.subn(lambda m: f"{m[1]}{version}", text)
    if not nb_version:
        raise ValueError("no 'version = ...' line found")
    if not nb_pin:
        raise ValueError("no 'cofferfile==...' dependency found")
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true",
                        help="only check, do not modify the file")
    args = parser.parse_args()

    version = tomllib.loads(SOURCE.read_text(encoding="utf-8"))["project"]["version"]
    # newline="" keeps the line endings of the file as they are
    with TARGET.open(encoding="utf-8", newline="") as stream:
        current = stream.read()
    try:
        updated = sync(current, version)
    except ValueError as error:
        sys.exit(f"ERROR: {TARGET.relative_to(ROOT)}: {error}")

    name = TARGET.relative_to(ROOT)
    if updated == current:
        print(f"{name} is already in sync ({version})")
        return
    if args.check:
        sys.exit(f"ERROR: {name} is not in sync with {version} (run 'make sync-version')")
    with TARGET.open("w", encoding="utf-8", newline="") as stream:
        stream.write(updated)
    print(f"{name} updated to {version}")


if __name__ == "__main__":
    main()
