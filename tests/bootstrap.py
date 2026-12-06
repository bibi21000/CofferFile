"""Make the sources importable and declare the cryptor entry points.

Shared by ``conftest.py`` and by ``fixtures/generate_legacy.py`` (which must
run against the *original* sources: ``COFFER_SRC=/path/to/old/src``).
"""
import atexit
import importlib
import importlib.metadata
impo"""Make the sources importable and declare the cryptor entry points.

Shared by ``conftest.py`` and by ``fixtures/generate_legacy.py`` (which must
run against the *original* sources: ``COFFER_SRC=/path/to/old/src``).
"""
import atexit
import importlib
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(os.environ.get("COFFER_SRC", ROOT / "src")).resolve()
if SRC.is_dir() and str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

# The cryptors are found through the entry points of the 'cofferfile.cryptor'
# group, declared by the packaging. When the packages are not installed (tests
# run from the sources), we declare the missing ones in a throw-away dist-info.
ENTRY_POINTS = {
    "aes": "aesfile:AesCryptor",
    "fernet": "fernetfile:FernetCryptor",
    "nacl": "naclfile:NaclCryptor",
    "tink": "tinkfile:TinkCryptor",
}


def _metadata():
    """Same module as the library: entry_points(group=...) needs Python 3.10,
    the ``importlib_metadata`` backport is used before."""
    if sys.version_info < (3, 10):
        return importlib.import_module("importlib_metadata")
    return importlib.import_module("importlib.metadata")


def _declare_missing_entry_points():
    missing = {}
    for name, target in ENTRY_POINTS.items():
        found = _metadata().entry_points(group="cofferfile.cryptor", name=name)
        if len(found) == 0:
            missing[name] = target
    if not missing:
        return
    tmp = tempfile.mkdtemp(prefix="cofferfile-entry-points-")
    atexit.register(shutil.rmtree, tmp, ignore_errors=True)
    dist = Path(tmp) / "cofferfile_tests-0.0.dist-info"
    dist.mkdir()
    (dist / "METADATA").write_text("Metadata-Version: 2.1\nName: cofferfile-tests\nVersion: 0.0\n")
    lines = ["[cofferfile.cryptor]"] + [f"{k} = {v}" for k, v in missing.items()]
    (dist / "entry_points.txt").write_text("\n".join(lines) + "\n")
    sys.path.append(tmp)
    importlib.invalidate_caches()


_declare_missing_entry_points()rt os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = Path(os.environ.get("COFFER_SRC", ROOT / "src")).resolve()
if SRC.is_dir() and str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

# The cryptors are found through the entry points of the 'cofferfile.cryptor'
# group, declared by the packaging. When the packages are not installed (tests
# run from the sources), we declare the missing ones in a throw-away dist-info.
ENTRY_POINTS = {
    "aes": "aesfile:AesCryptor",
    "fernet": "fernetfile:FernetCryptor",
    "nacl": "naclfile:NaclCryptor",
    "tink": "tinkfile:TinkCryptor",
}


def _declare_missing_entry_points():
    missing = {}
    for name, target in ENTRY_POINTS.items():
        found = importlib.metadata.entry_points(group="cofferfile.cryptor", name=name)
        if len(found) == 0:
            missing[name] = target
    if not missing:
        return
    tmp = tempfile.mkdtemp(prefix="cofferfile-entry-points-")
    atexit.register(shutil.rmtree, tmp, ignore_errors=True)
    dist = Path(tmp) / "cofferfile_tests-0.0.dist-info"
    dist.mkdir()
    (dist / "METADATA").write_text("Metadata-Version: 2.1\nName: cofferfile-tests\nVersion: 0.0\n")
    lines = ["[cofferfile.cryptor]"] + [f"{k} = {v}" for k, v in missing.items()]
    (dist / "entry_points.txt").write_text("\n".join(lines) + "\n")
    sys.path.append(tmp)
    importlib.invalidate_caches()


_declare_missing_entry_points()

