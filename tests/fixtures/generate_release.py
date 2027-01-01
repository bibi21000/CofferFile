"""Write the golden files of a published release (1.0.x or 2.0.x).

Run it with the **released packages installed** (``pip install cofferfile==1.0.1
aesfile==1.0.0 fernetfile==1.0.1 naclfile==1.0.1 tinkfile==1.0.1 pyzstd``, in a
clean virtual environment)::

    python tests/fixtures/generate_release.py release_1x

and, for 2.0 (from the 2.0.0 release)::

    python tests/fixtures/generate_release.py release_2_0

It refuses to run when the installed ``cofferfile`` has not the major version
of the directory (``release_1x``: 1, ``release_2_0``: 2), and when the directory
already holds golden files. The generated files are committed: do not regenerate them, they are the
proof that the files written by that release stay readable. The cases and the
test keys are those of ``legacy_cases.py`` (test keys only, not secrets).
"""
import importlib
import importlib.metadata
import io
import sys
import tarfile
from pathlib import Path

TESTS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(TESTS))

import legacy_cases as lc

VERSIONS = {"release_1x": "1.", "release_2_0": "2.0.", "release_2_1": "2.1.", "release_3_0": "3.0."}
if len(sys.argv) != 2 or sys.argv[1] not in VERSIONS:
    sys.exit(__doc__)
release = sys.argv[1]
prefix = VERSIONS[release]

installed = importlib.metadata.version("cofferfile")
if not installed.startswith(prefix):
    sys.exit(f"cofferfile {installed} is installed: {release} needs a {prefix}x release")

OUT = lc.FIXTURES.parent / release


def write(module, layer, case):
    pkg = importlib.import_module(lc.PACKAGE[module])
    kw = {lc.KEY_ARG[module]: lc.key_for(module)}
    spec = lc.CASES[layer][case]
    path = lc.fixture_path(module, layer, case, release)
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
        tarmod = importlib.import_module(lc.PACKAGE[module] + ".tar")
        with tarmod.open(path, "w", **kw) as t:
            for name, content in spec["members"].items():
                info = tarfile.TarInfo(name)
                info.size = len(content)
                info.mtime = 0
                t.addfile(info, io.BytesIO(content))


if any(OUT.glob("*.bin")):
    sys.exit(f"{OUT} already holds golden files: they are never regenerated")
OUT.mkdir(parents=True, exist_ok=True)
for item in lc.all_fixtures():
    write(*item)
    print("written", lc.fixture_path(*item, release).name)
if release >= "release_3":
    for module in lc.MODULES:
        pkg = importlib.import_module(lc.PACKAGE[module])
        with pkg.open(OUT / f"{module}_context.bin", "wb", context=lc.CONTEXT,
                **{lc.KEY_ARG[module]: lc.key_for(module)}) as f:
            f.write(lc.CONTEXT_DATA)
versions = {m: importlib.metadata.version(lc.PACKAGE[m]) for m in lc.MODULES}
(OUT / "RELEASE.txt").write_text(
    f"cofferfile {installed}\n" + "".join(f"{lc.PACKAGE[m]} {v}\n" for m, v in versions.items()))
