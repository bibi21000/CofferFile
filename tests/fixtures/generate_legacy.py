"""Write the legacy (format version 0) golden files.

MUST be run against the ORIGINAL sources (the release before format versions)::

    COFFER_SRC=/path/to/original/src python tests/fixtures/generate_legacy.py

It refuses to run on a release which writes a newer format. The generated
files are committed: do not regenerate them, they are the proof that files
written by the original release stay readable.
"""
import importlib
import io
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TESTS))

import bootstrap  # noqa: E402,F401
import legacy_cases as lc  # noqa: E402

import cofferfile  # noqa: E402

if hasattr(cofferfile, "CURRENT_FORMAT_VERSION"):
    sys.exit("This release writes a versioned format: run with COFFER_SRC=<original sources>")


def write(module, layer, case):
    pkg = importlib.import_module(lc.PACKAGE[module])
    kw = {lc.KEY_ARG[module]: lc.key_for(module)}
    spec = lc.CASES[layer][case]
    path = lc.fixture_path(module, layer, case)
    if spec["chunk_size"]:
        kw["chunk_size"] = spec["chunk_size"]
    if layer == "plain":
        first, *others = spec["parts"]
        with pkg.open(path, "wb", **kw) as f:
            f.write(first)
        for part in others:
            with pkg.open(path, "ab", **kw) as f:
                f.write(part)
    elif layer == "zstd":
        zstd = importlib.import_module(lc.PACKAGE[module] + ".zstd")
        with zstd.open(path, "wb", **kw) as f:
            f.write(b"".join(spec["parts"]))
    elif layer == "tar":
        import tarfile
        tarmod = importlib.import_module(lc.PACKAGE[module] + ".tar")
        with tarmod.open(path, "w", **kw) as t:
            for name, content in spec["members"].items():
                info = tarfile.TarInfo(name)
                info.size = len(content)
                info.mtime = 0
                t.addfile(info, io.BytesIO(content))


lc.FIXTURES.mkdir(parents=True, exist_ok=True)
for item in lc.all_fixtures():
    write(*item)
    print("written", lc.fixture_path(*item).name)
