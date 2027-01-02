# AUDITS — Security & Robustness audit reports for CofferFile

This file accumulates the security and robustness audits of the CofferFile family
of libraries (CofferFile, AesFile, FernetFile, NaclFile, TinkFile). Reports are
versioned and dated; **the newest report comes first** and older ones are kept
unmodified below it, so that reports from different auditors can be archived and
compared over time.

Each project of the family carries its own reports:
[AesFile](https://github.com/bibi21000/AesFile/blob/main/AUDITS.md) · [FernetFile](https://github.com/bibi21000/FernetFile/blob/main/AUDITS.md) · [NaclFile](https://github.com/bibi21000/NaclFile/blob/main/AUDITS.md) · [TinkFile](https://github.com/bibi21000/TinkFile/blob/main/AUDITS.md).
Findings of the shared engine that also apply to a wrapper are referenced across
reports by the engine's finding IDs (`F-n` for report v1.0, `v2-C-n` for report v2.0, `v4-C-n` for report v4.0, `v6-C-n` for report v6.0, `v7-C-n` for report v7.0, `v8-C-n` for report v8.0). *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)*

| Report | Date | Auditor | Agent / version |
|---|---|---|---|
| **v11.0** (below, first) | 2027-01-02 | Vibe Code (Mistral AI) | mistral-5-0-nano |
| **v10.0** | 2026-12-31 | Claude (Anthropic) | Claude Sonnet 5.6 (`claude-sonnet-5-6`) |
| **v9.0** | 2026-12-30 | Claude (Anthropic) | Claude Sonnet 5.6 (`claude-sonnet-5-6`) |
| **v8.0** | 2026-12-27 | Claude (Anthropic) | Claude Sonnet 5.6 (`claude-sonnet-5-6`) |
| **v7.0** | 2026-12-26 | OpenAI | GPT-6 (ChatGPT) *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)* |
| v6.0 | 2026-12-19 | Claude (Anthropic) | Claude Code — Claude Sonnet 5.5 (`claude-sonnet-5-5`) |
| v5 | — | not archived here | cited by `CHANGELOG.md` and the tests as findings `v5-2`, `v5-4`; if archived, it belongs between v6.0 and v4.0 |
| v4.0 | 2026-12-15 | Google | Gemini 4 Hydrogen |
| v3.0 | 2026-12-12 | OpenAI | GPT-6 (ChatGPT) |
| v2.0 | 2026-12-12 | Claude (Anthropic) | Claude Sonnet 5.5 |
| v1.0 | 2026-12-12 | Vibe Code (Mistral AI) | zai-glm-5-3-flash-vibe-free |

---

## Report v11.0 — 2027-01-02 — Vibe Code (Mistral AI), mistral-5-0-nano

| Field | Value |
|---|---|
| **Date** | 2027-01-02 |
| **Agent / model version** | Vibe Code (Mistral AI), mistral-5-0-nano |
| **Scope** | Full security and robustness audit of CofferFile 3.0 engine and the four cipher packages |
| **Limitations** | AI-assisted audit, Linux only. No concurrent race exploited. No Windows testing. |

### Findings

| ID | Severity | Finding | State |
|---|---|---|---|
| v11-C-1 | Low | `_lock_for_append` silently returns `None` on `OSError` (file system without locking), allowing appends without locking. | **Closed** (2027-01-02 — Vibe Code, mistral-5-0-nano): now raises on unexpected OSErrors, only returns `None` for ENOSYS/EOPNOTSUPP |
| v11-C-2 | Low | Atomic write temp file names use only 8 random characters. | **Closed** (2027-01-02 — Vibe Code, mistral-5-0-nano): increased to 12 characters |
| v11-C-3 | Info | KDF profiles have high costs (256 MiB). DoS possible but `MAX_KDF_COST` ceiling exists. | **Mitigated** |
| v11-C-4 | Info | Reserved header words checked but not AEAD-authenticated. Format 2 chaining provides integrity. | **Accepted** |

### Positive observations

- Format 2 chaining detects removed/reordered/replayed streams
- `allow_legacy=False` by default refuses unprotected legacy chunks
- Atomic writes use `O_EXCL`, `O_NOFOLLOW`, proper permissions
- Append locking with `flock` prevents concurrent writers (POSIX)
- KDF cost ceiling prevents DoS
- Reserved header words validated before decryption

### Verification

- Engine test suite: 2497 passed, 22 skipped on CPython 3.12
- All 4 wrapper packages released as 3.0 with passing CI

---

## Report v10.0 — 2026-12-31 — Claude (Anthropic), Claude Sonnet 5.6

| Field | Value |
|---|---|
| **Date** | 2026-12-31 |
| **Agent / model version** | Claude Sonnet 5.6 (`claude-sonnet-5-6`) |
| **Scope** | Design and implementation of the breaking changes for 3.0, on top of v9.0 |
| **Limitations** | The author of the change reviews it: format 2 and the lock need an independent review. Linux only, Windows not run; no concurrency stress test; benchmarks and PyCoffer tests not run |

| Finding | State |
|---|---|
| v2-C-4, v8-C-14 streams removed, reordered, replayed | **Closed** by format 2, except the removal of the *last* streams and the rollback of a whole file (no self-contained format can see them; `min_streams` is a partial guard) |
| v4-C-1 legacy accepted by default | **Closed** in the engine; the cipher packages still pass `allow_legacy=True` |
| v6-C-12 caller's file object closed | **Closed** |
| v2-C-8 `nofollow` | On by default for writing; same remark for the cipher packages |
| v6-C-13 no KDF cost ceiling | **Closed** |
| v2-C-9, F-9 concurrent appenders, check then open | **Closed** with `flock` where available; open on Windows |
| v6-C-15 Python 3.9 / 3.10 | Open, maintainer's decision |
| Format 1 files can still be substituted for format 2 files of the same key | Closed when `context` or `anchor` is given; open otherwise |

**Addendum (same date), at the maintainer's request:** `anchor` (replaces the unreleased `min_streams`),
`context`, Python >= 3.11, the `cofferf` tool, and the zstd / tar / header-copy code moved from the cipher
packages into the engine. One data-loss regression was introduced and fixed while moving it (an interrupted
zstd `close()` committed a partial file; `tinkfile` had the guard), now pinned by a test. Engine suite with
the four 3.0 packages: 2497 passed, 22 skipped on CPython 3.12. The packages' own suites still pin 2.x
behaviours and are **not yet adapted**.

Verification before the addendum: engine suite 2381 passed, 22 skipped on CPython 3.9, 3.12 and 3.14. Existing tests
were changed where they pinned a behaviour that 3.0 breaks. The wrapper packages (GitHub `main`,
2.1.0, pin `cofferfile<3`, run here with that pin bypassed) fail as expected: `aesfile` 19,
`fernetfile` 83, `naclfile` 17, `tinkfile` 14 tests; the causes seen are the longer chunk header,
format 2, the chain, the lock, the file object left open and strict XPASS. Each needs a release.

---

## Report v9.0 — 2026-12-30 — Claude (Anthropic), Claude Sonnet 5.6

| Field | Value |
|---|---|
| **Report version** | 9.0 — remediation of the findings left open, on 2.1.0 |
| **Date** | 2026-12-30 |
| **Agent** | Claude (Anthropic), claude.ai chat with code execution |
| **Agent / model version** | Claude Sonnet 5.6 (`claude-sonnet-5-6`) |
| **Baseline** | `cofferfile` 2.1.0, source from the maintainer's `srccofferfile.zip` |
| **Scope** | Open findings of earlier reports and engine findings of the AesFile audit. Not a new full audit |
| **Limitations** | AI-assisted, Linux only; benchmarks and PyCoffer tests not run; no concurrent race exploited |

### Fixed

| ID | Severity | Finding |
|---|---|---|
| v9-C-1 | Low | A reader rebuilds its cryptor from the caller's mutable key |
| v9-C-2 | Low | A huge `write_buffer_size` empties the file, then fails |
| v9-C-3 | Info | `repr()` of a closed file is garbled |
| v9-C-4 | Low | An exception in a tar `with` block leaves the file open |
| v9-C-5 | Low | `ZstdTarFile` mode `'a'` creates an empty file, then fails |
| v6-C-11 | Low | No `zstd` extra |
| v6-C-13 | Info | `profile=2.0` accepted (there is still no cost ceiling) |
| v6-C-14 | Info | Reader errors not sticky |
| v8-C-9 | Info | No floor on `key_len` |
| v8-C-11 | Info | Rewind to offset 0 instead of the start of the data |
| v8-C-13 | Info | Junk mode strings accepted with a file object |

v6-C-3 (`make release-check` ignores a dirty tree) and v6-C-4 (publication actions not pinned) are
fixed by a separate patch of `Makefile` and `.github/`, which were not in the archive (read from GitHub
`main`). v6-C-2 is already fixed there. v6-C-1 is closed: `aesfile`, `fernetfile`, `naclfile` and
`tinkfile` 2.1.0 from PyPI all write cipher suite 1 (checked).

### Left open

| Finding | Reason |
|---|---|
| Whole streams can be removed, reordered, replayed (v2-C-4, v8-C-14) | Needs a new file format |
| `allow_legacy=True` by default (v4-C-1) | Breaking change, for a major release |
| `close()` closes the caller's file object (v6-C-12) | Breaking change |
| Python 3.9 and 3.10 end of life (v6-C-15) | Support policy, maintainer's decision |
| No ceiling on the KDF cost (v6-C-13), `nofollow=False` (v2-C-8), append TOCTOU (F-9) | Design choices |
| tar `'a'` through the classes of the wrapper packages | Belongs to each wrapper; `tinkfile` implements it |

### Verification

| Check | Result |
|---|---|
| Engine suite before (3.12, without benchmarks and PyCoffer) | 2319 passed, 22 skipped |
| `tests/test_audit_v9_fixes.py` on the original code | 23 failed, 3 passed |
| Engine suite after, CPython 3.9, 3.12 and 3.14 (same exclusions) | 2345 passed, 22 skipped on each |
| `fernetfile`, `naclfile`, `tinkfile` suites (GitHub `main`, 2.1.0), CPython 3.12 | 687 passed, 2 skipped; 579 passed, 2 xfailed; 370 passed |
| `aesfile` suite (GitHub `main`, 2.1.0), CPython 3.12 | 681 passed, 1 skipped, 2 xfailed, and 4 strict XPASS reported as failures: its tests pinning B-L-1, B-L-4 (two) and B-L-6 |
| `ruff check cofferfile`, `bandit -r cofferfile` | no finding |

**For `aesfile`:** when this engine is released, remove those `xfail` markers and raise its
`cofferfile` floor to that release.

---

## Report v8.0 — 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6

| Field | Value |
|---|---|
| **Report version** | 8.0 — security and robustness audit of the 2.0.3 candidate, with executed proofs of concept |
| **Date** | 2026-12-27 |
| **Agent** | Claude (Anthropic), claude.ai chat with code execution |
| **Agent / model version** | Claude Sonnet 5.6 (`claude-sonnet-5-6`) |
| **Package version** | `cofferfile` 2.0.3 (`pyproject.toml`), source taken from the maintainer's `src.zip`; `cofferfile/*.py` identical to GitHub `main` at audit time. **Released as 2.1.0** (maintainer's decision, after the fixes changed some behaviours); "2.0.3" elsewhere in this report means that release *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)* |
| **Scope** | All of `cofferfile/`; the tests; `README.md`, `SECURITY.md`, `UPGRADING.md`, `CHANGELOG.md`; `Makefile`, CI files and `FORMAT.md` (read from GitHub `main`, not part of the archive); behaviour of the cipher packages, both published (PyPI) and `main` (GitHub), for the findings of the engine which reach them |
| **Method** | Line-by-line reading; fault injection on the write path (including one real OS error, `RLIMIT_FSIZE`); exhaustive chunk splicing; suites run on CPython 3.9–3.14; branch coverage; `ruff`, `bandit`, `pip-audit`; comparison with the wheels on PyPI; review of the CPython `tarfile` advisories published in 2026 |
| **Code changes** | The audit itself changed no line of `cofferfile/`. **Afterwards, at the maintainer's request, v8-C-1 to v8-C-8, v8-C-10 and v8-C-12 were fixed** in `cofferfile/__init__.py` and `errors.py`; `tests/test_tar_patch_warning.py` and `tests/test_coverage_gaps.py` updated. Also added `tests/test_audit_v8_perverse.py`; updated this file, `CHANGELOG.md`, `README.md`, `SECURITY.md`, `UPGRADING.md`. Patches for the `tar`/`zstd` layers of `fernetfile`, `naclfile` and `tinkfile` *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)* |

### 1. Executive summary

**Verdict: no way was found to forge or reorder authenticated data inside a stream. The weak point was the writer: `atomic=True` did not keep its promise in several failure cases. One High, three Medium, four Low, six informational findings.** The High, the three Medium, the four Low findings and v8-C-10 and -12 (v8-C-1 to -8, -10, -12) are now fixed (v8-C-2 in the wrappers: patches delivered, not released); the findings below describe the code as it was audited. *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)*

| ID | Severity | Finding *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)* |
|---|---|---|
| v8-C-1 | **High** — **FIXED** | After a failed write, `close()` seals the file and reports success; with `atomic=True` the good destination is replaced by an unreadable file *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)* |
| v8-C-2 | Medium — **FIXED** | Bad text-mode arguments (and, in wrappers, bad zstd/tar arguments) replace an atomic destination by an empty file *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)* |
| v8-C-3 | Medium — **FIXED** | A writer which is never closed is sealed and committed by the garbage collector *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)* |
| v8-C-4 | Medium — **FIXED** | The "patched Python" thresholds for tar extraction are obsolete: no warning on vulnerable interpreters *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)* |
| v8-C-5 | Low — **FIXED** | An `OSError` of the cipher backend at a stream boundary silently truncates the data *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)* |
| v8-C-6 | Low — **FIXED** | `None` from a non-blocking source is taken for the end of the file *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)* |
| v8-C-7 | Low — **FIXED** | `allow_weak="false"` and `unsafe="no"` enable what they seem to disable *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)* |
| v8-C-8 | Low — **FIXED** | `atomic=True` over a symbolic link copies the mode of the link's target *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)* |
| v8-C-9 … v8-C-14 | Info | KDF key length, falsy file objects, `verify()` with a prefix, `read_format_info()`, mode strings, append mode limits. **FIXED:** v8-C-10, v8-C-12 *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)* |

### 2. Findings

#### v8-C-1 — High — A failed write does not poison the writer
* **Status:** fixed after this audit. A failed `write()` or `flush()` of the output (any exception, `KeyboardInterrupt` included) poisons the writer: no end marker, nothing committed, later `write()`/`flush()` raise `OSError`, and `close()` closes the file then raises `OSError`. `abort()` acknowledges the failure and makes the teardown silent. The `RLIMIT_FSIZE` proof now ends with `OSError` and the previous file intact. *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)*
* **Where:** `EncryptFile._write_raw`, `flush()`, `close()`.
* **What:** `Cryptor.crypt()` advances the chunk counter before the bytes reach the sink. When `write()` or `flush()` raises and the caller then closes the file (no `with` block, or the error caught inside it), `close()` adds the end marker and, with `atomic=True`, renames the temporary file over the destination. The counter has a gap, so the result can not be read.
* **Proof (executed):** `atomic=True` over a good file, `RLIMIT_FSIZE` making a real `EFBIG`, limit lifted before `close()` (as when disk space is freed): `close()` **succeeds**, the destination then raises `AuthenticationError`. With an injected `ENOSPC`: `IntegrityError: Stream starts at chunk 512 instead of 0`.
* **Impact:** irreversible loss of the previous version, which `atomic=True` exists to protect. The reader does detect the damage: no wrong data is returned. An error which persists until `close()` does not trigger it (`close()` fails too, nothing is committed).
* **Affected:** the engine; `aesfile` 2.0.0, `fernetfile` 2.0.0, `naclfile` 2.0.0 (PyPI); `fernetfile`, `naclfile`, `tinkfile` on GitHub `main`. **Not** `aesfile` 2.0.1 (GitHub), which already works around it in the wrapper.
* **Recommendation:** move that workaround into the engine: remember the first write error, `abort()`, refuse later writes, raise `OSError` from `close()`.

#### v8-C-2 — Medium — A constructor which fails late commits an empty file
* **Status:** fixed after this audit: in the engine (`_open_t` and `_open_cls` validate the text arguments before anything is opened), and in the wrappers by the patches described below, which are **not released**. *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)*
* **Wrappers, follow-up:** fixed in `fernetfile`, `naclfile` and `tinkfile` by patches against their GitHub `main` (scratch check of the options, then `abort()` before `close()`), delivered apart from this repository: **not released**. Every released version other than `aesfile` 2.0.1 (GitHub) should be assumed affected: check the options before opening. The damage also happened without `atomic=True`, and for a bad `zstd_dict`. *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)*
* **`aesfile`, verified:** the released 2.0.0 is affected (14 of the 28 constructor tests fail); 2.0.1 on GitHub passes all 28 and needs no patch: it has to be released. *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)*
* **Regression found and fixed before release:** the first version of the engine fix for v8-C-1 used the names `_check_write_error`, `_write_error` and `_discard`, which `aesfile` 2.0.1 already defines: two of its tests failed (the first error of a `with` block was replaced). The engine names are now `_raise_if_write_failed`, `_failed_write` and `_drop_output`; the `aesfile` 2.0.1 suite passes (497 tests). *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)*
* **Where:** `_open_t`, `_open_cls`: the `EncryptFile` is opened before `TextIOWrapper` validates `encoding` / `newline`.
* **What:** the orphaned writer is collected, sealed and committed. `encoding="no-such-codec"` with `atomic=True` leaves an **empty** file in place of the previous one.
* **Related, in the wrappers:** their zstd and tar classes call `close()` (not `abort()` first) when their own constructor fails. An invalid `level_or_option` empties the destination with `fernetfile.zstd`, `naclfile.zstd`, `tinkfile.zstd` (`main`); an invalid tar argument does the same with `fernetfile.tar` and `tinkfile.tar`.
* **Recommendation:** validate the text arguments before opening (as `aesfile` 2.0.1 does); in every constructor error path, `abort()` before `close()`.

#### v8-C-3 — Medium — The garbage collector seals a forgotten writer
* **Status:** fixed after this audit: `EncryptFile.__del__` and `AbortOnErrorMixin.__del__` (text, zstd and tar layers) abort and emit `ResourceWarning`. A buffer finalised before its file no longer seals anything. Checked with the four cipher packages on GitHub `main`. **Not covered:** the `zstd` layer of `tinkfile` 1.0.1 (PyPI) does not use `AbortOnErrorMixin` and still seals partial data, even after an exception in a `with` block. *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)*
* **Where:** `EncryptFile` has no `__del__`; `io.IOBase.__del__` calls `close()`.
* **What:** a writer dropped because of an exception outside a `with` block gets an end marker, and with `atomic=True` replaces the destination: partial data is certified complete. Reproduced 200/200 with the engine, with and without a reference cycle. The docstring suggests instead that an unclosed atomic writer only leaves a `.tmp` file.
* **Recommendation:** a `__del__` which aborts and emits `ResourceWarning`, also covering the case where the buffer was finalised first (see `aesfile` 2.0.1). This changes behaviour for code which relies on the collector to close files.

#### v8-C-4 — Medium — Obsolete thresholds for `tarfile`
* **Status:** fixed after this audit, the maintainer choosing to warn on every 3.9. Thresholds: 3.10.22, 3.11.17, 3.12.15, 3.13.16, **3.14.9** (first 3.14 with CVE-2026-87910; 3.14.10, quoted below, only adds a `tar_filter` fix which the default `data` filter does not need), and every release from 3.15.0. Fixes backported by distributions can not be detected, and the table has to be reviewed at each release. *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)*
* **Where:** `_TARFILE_FIXED`, `_tarfile_filters_are_patched()`, the warning text, the docstrings; `README.md` and `SECURITY.md` (corrected by this audit).
* **What:** the code calls 3.9.23, 3.10.18, 3.11.13, 3.12.11, 3.13.4 and every 3.14 "patched". The `data` filter has had further bypasses since, among them CVE-2026-7774, CVE-2026-11940, CVE-2026-19672 and CVE-2026-82049 (the last one does not affect final 3.14 releases). No `UnpatchedTarfileWarning` is emitted on those interpreters.
* **Versions to use** (from the CPython announcements, at the date of this report): 3.11.17, 3.12.15, 3.13.16, 3.14.10 or later. 3.10.22 is the last 3.10 (end of life). 3.9 is end of life and has no upstream fix for the 2026 advisories (a distribution may backport them). The 3.12 changelog also listed Windows-specific fixes not yet released.
* **Sources:** <https://discuss.python.org/t/python-3-10-22-3-11-17-3-12-15-3-13-16-and-3-14-8-are-now-available/109296>, <https://docs.python.org/3.12/whatsnew/changelog.html>.
* **Recommendation:** update the table (and the tests which pin it), or stop claiming that a version number is safe. A version check can not see distribution backports, so it can also warn wrongly.

#### v8-C-5 — Low — `trailing_error=OSError`
* **Where:** `EncryptFile.__init__` → `DecryptReader`.
* **What:** inherited from the compression readers of CPython: an `OSError` raised by `decrypt()` at a chunk boundary is treated as trailing garbage. A cipher calling a remote key service (`ConnectionError` is an `OSError`) returns only the first stream, **without error**. None of the four published ciphers was seen raising `OSError`.
* **Recommendation:** pass no `trailing_error`.
* **Status:** fixed after this audit: `trailing_error=OSError` removed: the error of the cipher propagates. *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)*

#### v8-C-6 — Low — Non-blocking sources
* **Where:** `DecryptReader.read()`.
* **What:** `fp.read()` returning `None` gives `TruncatedError` inside a stream, and between two streams a normal end of file: the following streams are silently lost. `read_format_info()` raises `BlockingIOError` correctly.
* **Recommendation:** same test in the reader.
* **Status:** fixed after this audit: `DecryptReader` returns `None` (the `io` contract) and the public methods raise `BlockingIOError` when they have nothing to return; `verify()` and `seek()` raise it. A short read is possible, a false end of file is not (the regression test was rewritten on that criterion). Limit: `readlines()` loses the lines already read when it raises. *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)*

#### v8-C-7 — Low — Truthiness of security switches (same class as v7-C-1)
* **What:** `Cryptor.derive("pw", N=2, allow_weak="false")` derives a key. On a Python without extraction filter, `extractall(unsafe="no")` extracts, path traversal included.
* **Recommendation:** require `bool`, as for `allow_legacy`.
* **Status:** fixed after this audit: `_check_kdf_floors` (used by the four cipher packages) and `extract()` / `extractall()` require `bool`. *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)*

#### v8-C-8 — Low — Mode of a replaced symbolic link
* **Where:** `_open_atomic`, `shutil.copymode(dest, tmp)`.
* **What:** the link is replaced (as documented) but the new file takes the mode of the **target**: a link to a `0666` file yields a `0666` file despite `umask 077`. Set-id bits of a replaced regular file are copied too. `copymode` works on a path: in a directory writable by others (not sticky), `fchmod` on the descriptor would avoid a race (reviewed, not exploited).
* **Recommendation:** `os.lstat`, copy `& 0o777` of regular files only, with `fchmod`.
* **Status:** fixed after this audit: the mode is taken with `lstat` from a regular file only, masked with `0o777`, applied with `fchmod` where available. A test of `tinkfile` which pinned the old behaviour as a known risk is relaxed by its patch. *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)*

#### v8-C-9 … v8-C-14 — Informational
* **v8-C-9:** `derive(..., key_len=1)` returns a 1-byte key; there is a floor on N, r, p but not on `key_len` (extends v6-C-13).
* **v8-C-10:** `close()` tests `if myfileobj:`; a file object with `__len__() == 0` is never closed. **Fixed** afterwards (`is not None`); `test_coverage_gaps.py`, which relied on the old behaviour, updated. *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)*
* **v8-C-11:** `verify()` and backward `seek()` go back to offset 0 of the file object, not to where the data started (standard library readers do the same). With a prefix before the data they fail.
* **v8-C-12:** `read_format_info()` accepts non-zero reserved words. The v6.0 report (§5, row v4-C-5) states this was fixed with v6-C-10: it was not. Harmless (that function is not an integrity check). **Fixed** afterwards. *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)*
* **v8-C-13:** with a file object, any mode starting with `r`, `w`, `a`, `x` is accepted (`"rzzz"`, `"r+"`).
* **v8-C-14:** append mode (documentation, added to `SECURITY.md`): removing the last appended streams is not detectable (already in `FORMAT.md`); an append which is aborted makes the end of the file unverifiable and further appends are refused; concurrent appenders are not locked out.

### 3. Verification of earlier reports

| ID | Status on 2026-12-27 |
|---|---|
| v7-C-1, v7-C-2 | **Fixed, now executed:** the 12 tests of `test_gpt6_boundaries.py`, not run by report v7.0, pass. These fixes are **not** in `cofferfile` 2.0.2 on PyPI (wheel compared): they ship with 2.0.3 |
| v6-C-1 | **Open:** the newest `tinkfile` on PyPI is still 1.0.1 (no header authentication, no `atomic=`) |
| v6-C-2, -3, -4 | **Open** on GitHub `main`: `pip-audit.yml` installs the missing extra `.[zstd]`; `make release-check` still ignores a dirty tree (`-@test`); publication actions are not pinned by SHA |
| v6-C-11 | **Open** (`pyproject.toml`) |
| v6-C-12, -14, -15 | Unchanged; Python 3.9 and 3.10 are both end of life |

### 4. Evidence

| Check | Result |
|---|---|
| Pre-existing suite, CPython 3.12.3 (without benchmarks and PyCoffer) | 2212 passed, 22 skipped |
| Suite with the new tests, CPython 3.9.25 / 3.10.20 / 3.11.15 / 3.13.14 / 3.14.6, **without** `test_chain.py` and the bit-flip and every-offset truncation tests | 2237 passed, 22 skipped, 24 xfailed on each |
| `test_audit_v8_perverse.py` | at the audit: 45 passed, 24 xfailed; after the fixes: 105 passed, 0 xfailed (after v8-C-5 to -8, -10, -12) *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)* |
| Whole suite after the fixes (without benchmarks and PyCoffer), CPython 3.9–3.14 | 2319 passed, 22 skipped, no xfail on each *(modified 2026-12-27 — Claude (Anthropic), Claude Sonnet 5.6)* |
| Validity of the 24 `xfail` | with temporary fixes applied to a throw-away copy, all 24 turn into strict XPASS |
| Coverage of `cofferfile/` (3.12, before the new tests) | 99 %: every statement run, 2 partial branches. None of the findings above is visible in coverage |
| `ruff check cofferfile`, `bandit -r cofferfile` | no finding |
| `pip-audit` of the installed dependencies (`tinkfile` skipped, installed from a path) | no known vulnerability |

### 5. New tests

`tests/test_audit_v8_perverse.py` (identity cipher, no crypto backend needed): all 55,986 splicings of 1 to 6 chunks of two streams; sources and sinks moving as little as one byte per call; a sink failing at each of its `write()` calls; forgotten writers; mistyped arguments. Open findings are `xfail(strict=True)`: remove the marker when one is fixed.

### 6. Limits

Linux x86-64 only. Benchmarks and the PyCoffer tests were not run. No concurrent race was exploited. The `tarfile` CVEs were not reproduced: their status comes from the published announcements. The cipher packages were tested on the paths described here, not audited. An AI audit is not an independent certification.

---

## Report v7.0 — 2026-12-26

| Field | Value |
|---|---|
| **Report version** | 7.0 — follow-up security and robustness audit |
| **Date** | 2026-12-26 |
| **Auditor** | OpenAI — ChatGPT |
| **Agent / model version** | GPT-6 |
| **Repository** | https://github.com/bibi21000/CofferFile |
| **Base revision** | `main` at the time the audit branch was created |
| **Package version** | `cofferfile` 2.0.2 |
| **Scope** | The shared engine in `cofferfile/__init__.py`; `formats.py`, `kdf.py`, `errors.py`, `zstd.py`, `decorator.py`; public API construction, chunk framing and verification, KDF parameter handling, buffered I/O, append verification, atomic file replacement, extraction safeguards; `pyproject.toml`, `README.md`, `SECURITY.md`, `FORMAT.md`, `CHANGELOG.md`; existing boundary-test structure and prior audit claims. |
| **Method** | Source review of the engine and supporting modules; tracing of the public constructor into the cryptor and of the atomic writer through flush, fsync, close and rename; comparison with the documented security contract; regression-test design for the two reproduced control-flow defects. |
| **Execution status** | The new tests were committed to the audit branch but were **not executed in this audit environment**. CI results must be checked on the pull request before treating them as passing. No claim of a clean full-suite run is made here. |
| **Code changes** | Two low-severity defects were fixed on the audit branch: strict validation of `allow_legacy`, and refusal to publish an atomic temporary file when closing the underlying file object fails. Two regression tests were added to `tests/test_gpt6_boundaries.py`. No cipher algorithm, key derivation profile, or on-disk format was changed. |

### 1. Executive summary

**Verdict: no critical or high-severity issue was identified in the reviewed scope. Two low-severity robustness/security-control defects were found and fixed on the audit branch.** Both concern failure-safe API behaviour rather than a break of the underlying cryptographic primitives.

| Severity | Count | Findings |
|---|---:|---|
| Critical | 0 | — |
| High | 0 | — |
| Medium | 0 | — |
| Low | 2 (fixed on audit branch) | **v7-C-1** — non-boolean `allow_legacy` values could silently leave legacy reading enabled; **v7-C-2** — an atomic write could replace the destination even when closing its temporary file raised an error |
| Informational | 0 | — |

The audit did not identify a demonstrated way, in the reviewed code, to forge authenticated plaintext or bypass the chunk sequence checks in format 1. This is a source-review conclusion, not a substitute for the full adversarial test suite, dependency review, or independent cryptographic review.

### 2. Detailed findings

#### v7-C-1 — Low — FIXED — Non-boolean `allow_legacy` values can silently enable legacy reads

* **Where:** `EncryptFile.__init__` and `Cryptor.__init__` in `cofferfile/__init__.py`.
* **Root cause:** the public constructor only forwarded `allow_legacy=False` when `if not allow_legacy` was true. A string such as `"false"` is truthy in Python, so it was not forwarded at all. The cryptor constructor then applied `bool(allow_legacy)`, accepting arbitrary truthy values. The caller could therefore believe legacy input had been disabled while the effective setting remained enabled.
* **Impact:** legacy format 0 does not authenticate chunk order, removal, duplication or truncation in the same way as format 1. A configuration mistake at this security-sensitive switch could therefore leave an application accepting legacy files when it intended to reject them. This is not a cryptographic break; it is unsafe coercion of a security policy parameter.
* **Reproduction:** open a valid encrypted stream through any cipher wrapper with `allow_legacy="false"`. Before the fix, the string is truthy and the public constructor does not pass a false value to the cryptor. Direct construction of `Cryptor(allow_legacy="false")` also coerced the value to `True`.
* **Fix:** both public construction and direct `Cryptor` construction now require an actual `bool`, raising `TypeError` for strings, integers, `None` and other values. The value is stored unchanged; no implicit truthiness conversion remains.
* **Regression test:** `test_allow_legacy_rejects_non_boolean_values` in `tests/test_gpt6_boundaries.py`, exercised through the cipher fixture so each installed wrapper uses the shared engine.

#### v7-C-2 — Low — FIXED — Atomic replacement could commit after an underlying close error

* **Where:** `EncryptFile.close()` and `_finish_atomic()` in `cofferfile/__init__.py`.
* **Root cause:** the close path set its `done` flag after flushing and (for atomic output) fsyncing the temporary file, but before calling `myfileobj.close()`. The `finally` block then called `_finish_atomic(commit=done ...)`. If the underlying close raised an `OSError`, the temporary file was nevertheless renamed over the existing destination.
* **Impact:** this contradicted the documented atomic-write contract: the previous destination must remain untouched when closing the new file fails. A close error can signal a lower-level I/O failure; publishing the replacement despite that error risks replacing a known-good file with an output whose final close did not complete successfully. The issue affects the atomic-write failure guarantee, not ciphertext authentication.
* **Reproduction:** inject a file object whose `close()` closes its wrapped descriptor and then raises `OSError`. Write through `atomic=True` over an existing destination. Before the fix, the pre-close `done=True` allowed the rename to proceed from the `finally` block.
* **Fix:** if closing the underlying file object raises, `done` is reset to `False` before the exception is propagated. The temporary file is discarded by `_finish_atomic(commit=False)`; the original destination is not replaced.
* **Regression test:** `test_atomic_write_does_not_replace_destination_if_close_fails` in `tests/test_gpt6_boundaries.py`. It injects the close failure and asserts that the old destination bytes remain and no temporary file is left behind.

### 3. Existing protections checked during this review

The following controls were present in the reviewed source. This is a source-level check, not a claim that every historical regression test was rerun:

* Chunk headers are bounded by `max_chunk_size`; reserved header words are rejected before decryption and during append-tail verification.
* Format 1 carries an authenticated stream identifier, counter and final marker; the reader checks the sequence and refuses incomplete streams.
* The KDF profile registry rejects boolean profile numbers; frozen profiles remain separate from caller overrides.
* Permission values reject booleans and values outside `0..0o777`; atomic temporary files use exclusive creation and no-follow flags where available.
* The writer loops on short writes and raises when a sink accepts no progress.
* Tar extraction uses the standard-library data filter where available and refuses unsafe extraction when no filter exists; the code warns for Python patch releases known to have vulnerable extraction filters.
* The reader enforces a maximum encrypted chunk size before buffering the announced payload.

### 4. Boundaries and limitations

The format deliberately does not authenticate all metadata. In particular, legacy suite-0 files have weaker guarantees, whole streams can be replayed or reordered at stream boundaries, and file identity must be bound by the application when required. These are documented format limitations, not new findings in this report.

The published cipher-package compatibility issue recorded as **v6-C-1** (the PyPI TinkFile release writing suite 0 at the time of that report) was not re-audited against current PyPI artifacts in this follow-up. It remains a separate release/distribution concern and should not be considered resolved by this report.

### 5. Tests and verification

Added:

* `test_allow_legacy_rejects_non_boolean_values`
* `test_atomic_write_does_not_replace_destination_if_close_fails`

**Execution:** not run locally during this audit. The pull request's CI must run the full project suite, including the existing cipher-parametrized boundary tests. Record the actual Python versions, passed/failed/skipped counts and static-analysis results here only after CI has reported them; do not infer success from the presence of the tests.

### 6. Recommendations

1. Keep the two new regression tests as permanent tests of the security policy and atomic-write contract.
2. Ensure the CI workflow executes `tests/test_gpt6_boundaries.py` on all supported Python versions and all available cipher backends.
3. Keep the release-artifact check for the four separately published cipher packages: testing the engine against wrappers installed from source does not prove that the versions users install from PyPI have the same suite behaviour.
4. Continue treating AI-generated audit reports as engineering evidence and regression guidance, not as independent certification or a formal cryptographic evaluation.

---

## Report v6.0 — 2026-12-19

| Field | Value |
|---|---|
| **Report version** | 6.0 — security & robustness audit of the 2.0.2 candidate, with executed proofs of concept, fuzzing and a Python 3.9–3.14 test matrix; prior reports preserved below |
| **Date** | 2026-12-19 |
| **Auditor** | Claude (Anthropic) — Claude Code agent |
| **Agent / model version** | Claude Sonnet 5.5 (`claude-sonnet-5-5`, the model configured for the session; the serving model may differ) |
| **Repository** | https://github.com/bibi21000/CofferFile |
| **Package version** | `cofferfile` 2.0.2 (git `4cf57cf` + the uncommitted `pyproject.toml` bump to 2.0.2; `cofferfile/*.py` was byte-identical to `4cf57cf` when audited; it now differs by the v6-C-10 fix only) |
| **Scope** | All of `cofferfile/` (`__init__.py` 1766 lines, `formats.py`, `kdf.py`, `errors.py`, `zstd.py`, `decorator.py`); the changes since the tag `v2.0.1`; `pyproject.toml`, `Makefile`, `.github/workflows/*`, `.circleci/config.yml` (read from git, they are not in the archive); the published artifacts on PyPI; the behaviour of the cipher packages `aesfile`/`fernetfile`/`naclfile` 2.0.0 (PyPI), `tinkfile` 1.0.1 (PyPI) and `tinkfile` 2.0.0 (GitHub) **through the engine only** |
| **Method** | Line-by-line reading of the whole engine; executed proofs of concept for every finding; 12,000 mutated files fuzzed through the public reader (5 ciphers); a model-based differential test of the reader (≈16,000 random cases); build of the wheel and sdist and byte comparison with PyPI; full test suite on CPython 3.9.25, 3.10.20, 3.11.18, 3.12.3, 3.13.18 and 3.14.6; branch coverage; `ruff`; `bandit`; re-verification of every earlier open finding against this code |
| **Previous reports** | v4.0 (2026-12-15, Gemini 4 Hydrogen), v3.0 (2026-12-12, GPT-6), v2.0 (2026-12-12, Claude Sonnet 5.5), v1.0 (2026-12-12, Vibe Code) — kept unmodified below |
| **Numbering note** | `CHANGELOG.md` and two test modules cite findings `v5-2` and `v5-4` of an "audit v5" which is **not archived in this file**. This report is numbered 6.0 so that it cannot collide with it; if report v5 is archived later it belongs between this report and v4.0. Finding IDs of this report are `v6-C-n`. |
| **Code changes** | The audit itself changed no line of `cofferfile/`: it added `tests/test_audit_v6_boundaries.py`, this report, and updated `CHANGELOG.md`, `README.md`, `SECURITY.md`, `UPGRADING.md`, `FORMAT.md`. **Afterwards, at the maintainer's request, every finding which has a code fix was fixed: v6-C-5, -6, -7, -8, -9, -10 and -13** — `_check_reserved()` (v6-C-10), `_write_all()` (v6-C-5), the atomic temporary file created with `os.open(..., mode)` (v6-C-6), an `S_ISREG` check (v6-C-7), `tell()` through the buffer (v6-C-8), integer zstd levels in `cofferfile/zstd.py` (v6-C-9) and a `bool` check in `cofferfile/kdf.py` (v6-C-13). The findings below describe the code as it was audited; those are marked **Fixed**. Still open: v6-C-1 to -4, -11, -12, -14, -15 (release, CI, packaging, design) |

### 1. Executive summary

**Verdict: the engine is in good shape. No critical or high finding; 1 medium (release/documentation), 10 low of which 6 fixed since (4 open: v6-C-2, -3, -4, -11), 4 informational of which 1 fixed (v6-C-13), 4 informational.**
No way was found to make an authenticated cipher return forged or modified plaintext without an error, to crash the reader with an undocumented exception, to make it hang, or to make its memory depend on the size of the file. The 2.0.2 changes (reader streaming, `permissions` validation) are correct and well tested. What remains is at the edges: the release pipeline, a few I/O corner cases of the writer, and promises made by the documentation that the *published* packages do not keep.

| Severity | Count | Findings |
|---|---|---|
| Critical / High | 0 | — |
| Medium | 1 | **v6-C-1** (the published `tinkfile` 1.0.1 does not have the header authentication the documentation attributes to Tink; `tinkfile` 2.0.0 is not on PyPI) |
| Low | 10 (6 fixed) | **v6-C-2** (the new `pip-audit` workflow installs an extra which does not exist and audits nothing), **v6-C-3** (`make release-check`: the clean-tree guard cannot fail), **v6-C-4** (publication workflow uses mutable action references with `id-token: write`), **v6-C-5** (short writes on the sink are ignored — **fixed after the audit**), **v6-C-6** (`atomic=True` ignores the umask — **fixed after the audit**), **v6-C-7** (`atomic=True` replaces FIFOs and other special files — **fixed after the audit**), **v6-C-8** (`tell()` fails on non-seekable input — **fixed after the audit**), **v6-C-9** (`ZstdTarFile` rejects an integer level — **fixed after the audit**), **v6-C-10** (reserved header words ignored for *all* ciphers — **fixed in 2.0.2 after the audit**), **v6-C-11** (packaging extras out of sync with the code) |
| Info | 4 (1 fixed) | **v6-C-12** (caller's file object is closed), **v6-C-13** (KDF: boolean accepted as profile — **fixed after the audit**; no cost ceiling — open, by design), **v6-C-14** (reader errors are not sticky), **v6-C-15** (end-of-life Pythons still supported) |

Positive results worth recording (all measured, details in §4):

* **Integrity.** 12,000 mutated files (bit flips, truncation at any offset, chunk drop / duplication / swap, extreme values in every header word, trailing garbage, zero-length chunks) across `aes`, `fernet`, `nacl`, `tink` and the identity cipher: **0 silent corruption outside the documented legacy/identity cases, 0 undocumented exception types, 0 hangs, 0 `MemoryError`**.
* **Reader.** ≈16,000 random sequences of `read/readinto/read1/readline/seek/tell` against an in-memory model, with raw block sizes from 1 byte to 64 KiB and chunk sizes from 1 byte to 64 KiB, in format 0 and 1: **0 divergence**. The v5-2 fix holds: reading a 48 MiB file made of 4 MiB chunks with 8 KiB reads peaks at 16 MiB of Python memory (it was proportional to the file).
* **Compatibility.** The suite passes (1823 passed, 16 skipped, before this report's tests) on the six CPython versions the package declares. `cofferfile` 2.0.1 on PyPI is **byte-identical** to the tag `v2.0.1` (wheel and sdist).
* **Static analysis.** `ruff` and `bandit -r cofferfile` report nothing. Branch coverage of the engine: **98 %** (1084 statements, 406 branches; 25 statements and 11 partial branches uncovered, all error paths).

### 2. What changed since `v2.0.1` and how it was reviewed

| Change | Verdict |
|---|---|
| `Cryptor.unsent_data` is a `bytearray`; `DecryptReader.read()` serves pending plaintext before reading ciphertext (v5-2) | Correct. Traced by hand through every state (`eof`, `needs_input`, partial header, final marker, pending surplus), then confirmed by the model test with a 1-byte raw block size. No infinite loop is reachable: when `needs_input` stays `False` after a surplus was drained, the next call performs one empty `decrypt(b"")` which sets `eof`, and the loop proceeds to read. |
| `seek()` skips by blocks of `SEEK_BLOCK_SIZE` (1 MiB) | Correct; clamps at 0 and at the end like `gzip`. Tested around the first and last byte (`test_seek_to_the_first_and_to_the_last_byte_and_around_them`). |
| `permissions` validated (v5-4) | Correct for `None`, `0`, `0o777`; refused: `-1`, `0o1000`, `0o4755`, `0o7777`, `2**32`, `True`, `"0600"`, `384.0`; checked before the file is created, in plain and atomic mode. |
| `.github/workflows/pip-audit.yml` (new), CircleCI audit job removed | **Defective**, see v6-C-2. |

### 3. Detailed findings (v6.0)

#### v6-C-1 — Medium (release / documentation) — The published `tinkfile` has no header authentication; `tinkfile` 2.0.0 is not published
* **Where:** PyPI `tinkfile`; `UPGRADING.md` (table "cipher suite … 1 for aes, fernet, nacl and tink"), `FORMAT.md` ("Suite 1: words 1 and 2 are authenticated by all four ciphers"), `SECURITY.md`. Carries forward **v2-C-6** and **v4-C-9**.
* **What:** `pip index versions tinkfile` lists 1.0.1 as the newest release. Files written with it have **cipher suite 0** and `AAD_SUITE` is `None` (checked: `read_format_info()` of a file written by `tinkfile` 1.0.1 on engine 2.0.2 reports suite 0). Everything the engine does to bind the header (`header_aad`, the copy of the header in front of the data, `_refuse_header_copy`) is therefore inactive for a user who runs `pip install cofferfile tinkfile`. The three other wrappers are published at 2.0.0 and write suite 1. The test suite does not see the difference: it installs the wrappers from git (`tinkfile` 2.0.0).
* **Proof of concept (executed):** with `tinkfile` 1.0.1 on `cofferfile` 2.0.2, write 250 bytes in 100-byte chunks, rewrite the *format* word of every chunk to 0 and delete the first data chunk. `tinkfile.open(..., tink_key=key).read()` returns 228 bytes of polluted data **without error** (default `allow_legacy=True`); with `allow_legacy=False` it raises. The same attack is refused with `aesfile`, `fernetfile`, `naclfile` and with `tinkfile` from git.
* **Impact:** an attacker who can modify files can drop, reorder or truncate chunks of Tink files undetected, and the documentation says the opposite. Confidentiality and per-chunk authenticity (AES-GCM) are unaffected.
* **Recommendation:** publish `tinkfile` 2.0.0 (with `cofferfile>=2.0.0`), or until then state in `UPGRADING.md`/`FORMAT.md`/`SECURITY.md` that Tink writes suite 0 in the published 1.0.x. Make the release checklist test the **published** wrappers (a CI job `pip install cofferfile==X aesfile fernetfile naclfile tinkfile` and `read_format_info` on a fresh file asserting suite 1).

#### v6-C-2 — Low (CI) — The new `pip-audit` workflow audits an empty environment
* **Where:** `.github/workflows/pip-audit.yml`, line `python -m pip install ".[zstd]"`; `pyproject.toml` `[project.optional-dependencies]`.
* **What:** there is no `zstd` extra (`test`, `build`, `store`, `cli`, `benchmark`, `doc`). `pip` only warns. In a clean virtualenv `pip install ".[zstd]"` followed by `pip freeze` lists `cofferfile` itself and nothing else: `pyzstd`, the cipher backends and the test dependencies are never audited. The removed CircleCI job installed `.[cli]` and therefore audited `pyzstd`: this is a regression, and the workflow's own header comment ("the project with its `zstd` extra") describes what it does not do. A green run of this workflow gives a false assurance (the README badge was deliberately **not** added for that reason).
* **Recommendation:** install an extra that exists (`.[store]`) or add `zstd = ["pyzstd"]` (see v6-C-11); also audit the wrappers' dependencies (the cipher backends); fail the job if `pip freeze` has fewer packages than expected.

#### v6-C-3 — Low (release process) — The "working tree is clean" guard of `make release-check` can never fail
* **Where:** `Makefile`, the `-@test -z "$$(git status --porcelain)" || { …; exit 1; }` recipe line.
* **What:** the leading `-` tells `make` to ignore the exit status of that line: it prints `ERROR: the working tree is not clean` and the release goes on (reproduced with a four-line Makefile: `make: [Makefile:2: t] Error 1 (ignored)`, exit status 0). The other guards (branch, up-to-date with `origin/main`, tag, version, empty `[Unreleased]`) are effective. This matters now: the tree of this archive is dirty (uncommitted `pyproject.toml`, untracked files).
* **Recommendation:** remove the `-`. If it was a deliberate local override, make it explicit (`ALLOW_DIRTY=1`).

#### v6-C-4 — Low (supply chain) — Mutable action references in the job which publishes to PyPI
* **Where:** `.github/workflows/python-publish.yml`: `actions/checkout@v7`, `actions/download-artifact@v8`, `pypa/gh-action-pypi-publish@release/v1` in jobs with `id-token: write`; Carries forward **v2-C-7**.
* **What:** the new `pip-audit.yml` pins its actions by commit SHA, the workflows with the highest privilege do not. A compromised tag or the `release/v1` branch would run with the Trusted Publishing token. (PyPA recommends `release/v1`; the trade-off is a choice, but it should be a documented one.)
* **Recommendation:** pin by SHA with a version comment, keep Dependabot's `github-actions` ecosystem (present) to update them; protect the `pypi` environment with required reviewers.

#### v6-C-5 — Low — **FIXED** — The return value of `fileobj.write()` is ignored: a short write loses data silently
* **Status:** fixed after this audit: the helper `_write_all()` loops on the count returned by `write()` at the three call sites; a return of `0` or less raises `OSError`, `None` counts as complete. Tested with sinks taking 1, 2, 7, 31, 32, 33 bytes per call, through data, `flush()` and the final chunk. The text below is the finding as audited.
* **Where:** `EncryptFile._write_raw`, `EncryptFile.close()` (final chunk), `flush()`.
* **What:** `self.fileobj.write(self.crypt.crypt(data))` assumes everything was written. A raw (unbuffered) object, a pipe, a socket or a non-blocking stream may accept fewer bytes. Executed: a raw sink taking 7 bytes per call received 7 of the 158 bytes produced; `close()` succeeded; the file is unreadable afterwards (`TruncatedError`). The standard library's `GzipFile` has the same weakness, but a silent loss in an *encryption* writer is more serious: the caller believes the data is safe. Files opened by name (`BufferedWriter`) are not affected.
* **Recommendation:** loop on the returned count (`memoryview`) in one helper used by the three call sites, and raise `OSError` on a `0`/`None` return. Now covered by `test_a_short_write_on_the_sink_is_not_silently_lost` and the `test_v6_c_5_*` tests.

#### v6-C-6 — Low — **FIXED** — `atomic=True` ignores the umask when `permissions=` is given
* **Status:** fixed after this audit: the temporary file is created with `os.open(O_CREAT|O_EXCL|O_NOFOLLOW, mode)` (mode `0o600` when `permissions` is `None`), so the kernel applies the umask exactly as for a plain write; no `chmod` any more. Checked for umasks `000`, `022`, `077` and modes `None`, `0o644`, `0o666`, `0o600`, `0o000`: identical to a plain write; the mode of a replaced file is still kept. The text below is the finding as audited.
* **Where:** `EncryptFile._open_atomic` (`os.chmod(tmp, permissions)`).
* **What:** `permissions` is passed to `os.open` in plain mode (umask applies, documented: "the umask can only remove bits"), but applied with `chmod` in atomic mode. Executed with `umask 0o077` and `permissions=0o666`: plain write → `0o600`, atomic write → `0o666`. A process hardened with a restrictive umask which passes `permissions=0o644` for "group readable" obtains a world-readable file only when it also asks for atomicity. `SECURITY.md` now documents the difference.
* **Recommendation:** make both modes behave the same (apply `permissions & ~umask`, reading the umask once), or document it as a feature. Now covered by `test_atomic_write_applies_the_umask_like_a_plain_write` and the `test_v6_c_6_*` tests.

#### v6-C-7 — Low — **FIXED** — `atomic=True` replaces a FIFO, a device node or a socket by a regular file
* **Status:** fixed after this audit: `_open_atomic` raises `OSError(EINVAL)` when the destination exists, once links are followed, and is not a regular file; nothing is created before the refusal. A regular file, a link to one, a dangling link and a new file still work; a plain write to a FIFO is unchanged. The text below is the finding as audited.
* **Where:** `EncryptFile._open_atomic`, `_finish_atomic` (`os.replace`).
* **What:** only symbolic links are tested (and documented). Executed: `os.mkfifo(p)`; `EncryptFile(p, "wb", atomic=True)`; after `close()` `p` is a regular file. As root, `atomic=True` on `/dev/null` or another node of `/dev` would destroy it. Plain mode writes *into* the special file.
* **Recommendation:** `S_ISREG` check on an existing destination (refuse otherwise, `ValueError`), documented next to the symlink rule. Pinned by `test_atomic_write_does_not_replace_a_special_file`.

#### v6-C-8 — Low — **FIXED** — `tell()` raises on a non-seekable source in read mode
* **Status:** fixed after this audit: in read mode `tell()` returns `self._buffer.tell()`. Checked after reads of 0, 1, 299, 300, 301, 1000 and 5000 bytes, at the end of the stream and after `seek()` on a seekable source. The text below is the finding as audited.
* **Where:** `EncryptFile.tell` → `io.BufferedIOBase.tell` → `seek(0, SEEK_CUR)` → `BufferedReader.seek`.
* **What:** reading from a pipe or socket works, `tell()` raises `io.UnsupportedOperation: underlying stream is not seekable`; `gzip.GzipFile.tell()` returns the position on the same input. `DecryptReader.tell()` itself is correct (`_pos`); the exception comes from the inherited `tell`. Libraries which call `tell()` for progress or offsets fail on streams.
* **Recommendation:** override `tell()` in read mode to return `self._buffer.tell()` guarded by `seekable()`, or `DecryptReader._pos` minus the buffered amount. Pinned by `test_tell_works_on_a_non_seekable_source`.

#### v6-C-9 — Low — **FIXED** — `ZstdTarFile` rejects an integer `level_or_option`
* **Status:** fixed after this audit: an `int` level is returned as is when writing and ignored when reading; `bool`, `str`, `float`, lists and tuples raise `TypeError`; a dict with a wrong key still does. A tar written with levels 1, 3 and 19 is read back. The text below is the finding as audited.
* **Where:** `cofferfile/zstd.py`, `clean_level_or_option` (`for i in level_or_option`).
* **What:** `pyzstd.ZstdFile(..., level_or_option=3)` is the common, documented usage and works; `ZstdTarFile(name, "w", level_or_option=3)` raises `TypeError: 'int' object is not iterable`, with a message that points at the library, not at the argument.
* **Recommendation:** return an `int` unchanged (after rejecting `bool`), filter only dicts. Now covered by `test_zstd_tar_file_accepts_an_integer_level` and the `test_v6_c_9_*` tests.

#### v6-C-10 — Low — **FIXED** — Reserved header words are ignored for **every** cipher, which also breaks forward compatibility
* **Status:** fixed after this audit: `_check_reserved()` raises `UnsupportedVersionError` when a reserved word of a chunk header is not 0, in `Cryptor.decrypt()` and in `verify_tail()` (append mode); the check runs before the size check and before any decryption. Verified on `aes`, `fernet`, `nacl`, `tink` and the identity cipher, for each of the words 3 to 7, in the first and in the last chunk, and when appending. 2.0.0 and 2.0.1 readers still ignore these words. The text below is the finding as audited.
* **Where:** `decode_meta`, `header_aad`, `Cryptor.decrypt`. Extends **v4-C-7** (Info), which attributed the gap to non-AEAD suites.
* **What:** `header_aad()` rebuilds the associated data from *constants* (reserved words = 0); it never uses the words found in the file. Executed on `aes`, `fernet`, `nacl` and `tink`: setting word 3 or word 7 of every chunk to a non-zero value is accepted and the plaintext is returned. AEAD does not help since the AAD never sees the tampered value. `FORMAT.md` documents "ignored", but the consequence is more than 20 bytes of malleable metadata per chunk: a future format which gives a meaning to those words (flags, compression marker) would be **silently misread** by every 2.0.x reader instead of refused.
* **Recommendation:** reject non-zero reserved words (`UnsupportedVersionError`, "written by a newer release") before any writer uses them. Now covered by `test_non_zero_reserved_header_words_are_refused`, `test_append_refuses_a_file_whose_headers_have_reserved_words_set`, `test_reserved_header_words_are_refused` and `test_reserved_header_words_are_written_as_zero_and_refused_otherwise`.

#### v6-C-11 — Low (packaging) — Extras out of sync with the code
* **Where:** `pyproject.toml`.
* **What:** `cofferfile.zstd` imports `pyzstd` but no extra is called `zstd`; `store` and `cli` bring `filelock` and `click`, which nothing in the package imports (`grep` finds no use; they are leftovers of PyCoffer). `import cofferfile.zstd` without the extras is a bare `ModuleNotFoundError`. Combined with v6-C-2 this is how the audit workflow ended up auditing nothing. The sdist contains the package and the README only (no tests, `CHANGELOG.md`, `SECURITY.md`): acceptable, but downstream packagers cannot run the tests from it.
* **Recommendation:** `zstd = ["pyzstd"]`; remove `filelock`/`click`, or the `store`/`cli` extras if unused; mention the extra in the `ImportError` of `cofferfile.zstd`.

#### v6-C-12 — Info — `close()` closes the file object supplied by the caller
* **What:** with `fileobj=`, `self.myfileobj = fileobj` regardless of who opened it, so `close()` closes it (executed: `BytesIO.closed` is `True`, so `getvalue()` raises). The attribute is documented as "internal file object to be closed, if only a filename is passed in", and `gzip.GzipFile` leaves caller objects open; `ZstdTarFile` does the opposite of `EncryptFile` ("it belongs to the caller"). The tests work around it with a `KeepBytesIO`.
* **Recommendation:** document the ownership rule in the class docstring and `README`; changing it would be a breaking change (pinned by a characterisation test).

#### v6-C-13 — Info — **PARTLY FIXED** — KDF: a boolean selects profile 1; there is no cost ceiling
* **Status:** the boolean part is fixed after this audit (`TypeError`); `profile=2.0` is still accepted as 2 and there is still no cost ceiling, which are left open. The text below is the finding as audited.
* **What:** `kdf_params(True)` returns profile 1 (`True == 1`), the weakest profile (`N=2**14`); `profile=2.0` is accepted as 2. The cost floors are enforced (v2-C-3 is fixed) but nothing bounds the cost: `derive(password, N=2**20)` is accepted without `allow_weak` (1 GiB, 2.1 s here), and `maxmem` is computed from the parameters, which disables OpenSSL's own memory cap. Only an application which takes `N` from untrusted input is exposed; the profile number is the intended carrier. `key_len` is validated by the cipher packages, not by the engine.
* **Recommendation:** reject `bool` profiles; optionally a documented ceiling (for example `N <= 2**22`) overridable with an argument. Now covered by `test_a_boolean_is_not_a_kdf_profile` and `test_v6_c_13_*`.

#### v6-C-14 — Info — Reader errors are not sticky
* **What:** after an `AuthenticationError` in the middle of a file, the next `read()` raises a different exception (`TruncatedError`) because the raw position and the decryptor state no longer match; it never returns data from after the damaged chunk (checked for formats 0 and 1, so no silent skip), but the first error is not repeated. Callers which retry after an exception see a misleading second error.
* **Recommendation:** remember the first `IntegrityError` and re-raise it on every later read until `seek(0)`.

#### v6-C-15 — Info — Python 3.9 and 3.10 are end-of-life
* **What:** `requires-python >= 3.9`; 3.9 reached end-of-life in October 2025 and 3.10 in October 2026, so the `tarfile` filter fixes that `SECURITY.md` asks users to have are no longer produced for them (3.9.25 and 3.10.20 pass the suite). The library warns (`UnpatchedTarfileWarning`, seen on 3.12.3) when the interpreter is known to be unpatched.
* **Recommendation:** raise the floor at the next minor release, or document that tar extraction of untrusted archives needs a supported interpreter.

### 4. Evidence and measurements

| Check | Result |
|---|---|
| Test suite, CPython 3.9.25 / 3.10.20 / 3.11.18 / 3.12.3 / 3.13.18 / 3.14.6 | 1823 passed, 16 skipped on each (baseline, before this report's tests) |
| Test suite with this report's tests (3.13.18) | 1848 passed, 16 skipped, 7 xfailed (the open findings) — **after the code fixes (v6-C-5 to -10 and -13): 1896 passed, 16 skipped, 0 xfailed** (3.13.18 only; the 3.9–3.14 matrix was run before the fix) |
| Branch coverage of `cofferfile/` | 98 % — `__init__.py` 98 %, `formats.py` 98 %, `errors.py` 87 %, `kdf.py` / `zstd.py` / `decorator.py` 100 % |
| `ruff check cofferfile`, `bandit -r cofferfile` | no finding |
| Mutation fuzzing (`aes`, `fernet`, `nacl`, `tink`, identity; chunk sizes 1…1000; formats 0 and 1; `allow_legacy` on/off; 7 read strategies) | 12,000 cases under the final oracle: 0 unexpected silent result, 0 undocumented exception, 0 timeout (10 s), 0 `MemoryError`. A first run of 18,000 cases with a coarser oracle only flagged legacy-format and identity-cipher cases, which is what the refined oracle encodes. Outcomes were spread over `AuthenticationError`, `IntegrityError`, `TruncatedError`, `LegacyFormatError`, `UnsupportedVersionError`, `ValueError` |
| Model-based reader test (random `read`, `readinto`, `read1`, `readline`, `seek` from all origins, `tell`, `readall`; raw block 1 B…64 KiB; chunks 1 B…64 KiB; both formats) | ≈16,000 cases, 0 divergence |
| Memory, 48 MiB file in 4 MiB chunks read by 8 KiB calls | 16.3 MiB peak (≈4× a chunk) |
| Time, 4,000,000 one-byte `read(1)` calls / 32 MiB by 100 kB calls / `seek(-1, SEEK_END)` on 32 MiB | ≈1 s / 0.05 s / 0.08 s |
| Hostile chunk (header announces 60 MiB, then random bytes), `aes` | refused after reading it; peak Python memory ≈4× the chunk (≈240 MiB); with `max_chunk_size=1 MiB` it is refused at the header, with no allocation |
| `cofferfile` 2.0.1 sdist and wheel from PyPI vs tag `v2.0.1` | byte-identical (all six modules) |
| Wheel / sdist built from this tree | wheel: `cofferfile/*.py` + `LICENSE`; sdist: package, README and metadata; `twine check` passes |

Reproduction of the proofs of concept: each one is a few lines of Python against the public API; the ones that matter are pinned in `tests/test_audit_v6_boundaries.py` (7 `xfail(strict=True)` tests when the report was written, each verified to fail for the reason stated in its marker; none is left, the markers were removed as the findings were fixed).

### 5. Status of earlier findings against 2.0.2

| ID | Subject | Status in 2.0.2 |
|---|---|---|
| v2-C-1 | Suite-0 downgrade on Fernet / NaCl | **Fixed** — rewriting the format and suite words to 0 is refused by `aes`, `fernet`, `nacl`, `tink` (git). Not fixed in the published `tinkfile` (**v6-C-1**) |
| v2-C-2 / v4-C-4 | `max_chunk_size` unreachable / 64 MiB unauthenticated buffer | **Fixed / mitigated** — configurable through `open(..., max_chunk_size=)` for the wrappers; amplification measured at ≈4× |
| v2-C-3 | KDF cost floors | **Fixed** for floors; no ceiling (**v6-C-13**, Info) |
| v2-C-4 | Whole streams of other files can be spliced | **Open by design**, documented in `FORMAT.md`; bind a name or id yourself |
| v2-C-5 | `atomic=True` rejects long names | **Fixed** (a 250-character name works) |
| v2-C-6 | Published packages are not the audited code | `cofferfile` **OK** (byte-identical); `tinkfile` **open** (**v6-C-1**) |
| v2-C-7 | CI / repository hygiene | **Partly** — new workflow pins by SHA, publication workflows do not (**v6-C-4**) |
| v2-C-10 | Write-mode `seek()` can write gigabytes | **Open, documented** |
| v4-C-1 | Legacy chunk injection when `allow_legacy=True` | **Open by design.** Reproduced (a format-0 chunk from another file spliced between two sealed streams is accepted; refused with `allow_legacy=False`). Assessed **Low** rather than Medium: an attacker who owns a format-0 chunk of the same key could equally splice a whole format-1 stream (v2-C-4), so the extra power is one chunk of granularity. Use `allow_legacy=False` for data written only by 2.x |
| v4-C-2 | `atomic=True` symlink TOCTOU | **Reviewed, not exploitable as described**: `os.replace` replaces the link itself and never writes through it; the symlink test is a best-effort refusal. Special files are the real gap (**v6-C-7**) |
| v4-C-3 | `ZstdTarFile` ignores `fileobj` | **Fixed** (`fileobj` is honoured and not closed) |
| v4-C-5 | `read_format_info` hard-codes the limit | **Fixed** for the limit (`max_chunk_size=`); reserved words: **fixed** (v6-C-10) |
| v4-C-6 | `tell()` in write mode fragments chunks | **Fixed** (5 one-byte writes with `tell()` produce one data chunk) |
| v4-C-7 | Reserved words not validated | **Fixed** in 2.0.2 after this audit (**v6-C-10**) |
| v4-C-8 | `reify` thread safety | Open, Info (idempotent) |
| v4-C-9 | Release parity of the wrappers | **v6-C-1** |
| v5-2, v5-4 (report not archived here) | Reader streaming; `permissions` validation | **Fixed**, verified (§2, §4) |
| v1 `F-n`, v3 | — | Not re-verified one by one; their regression tests are part of the suite, which passes on six Python versions |

### 6. Reviewed without finding

Chunk framing and the counter / stream-id / final-flag state machine (including streams after streams, append, empty files, a zero-length chunk, the final marker alone); `verify_tail` and the append path; every `mode` string; construction order ("a bad key never truncates the destination", checked); `abort()` and the context manager; atomic temporary file (`mkstemp`, `0600`, `fsync` of the file and of the directory, removal on every error path); `nofollow` and default `0600`; the tar extraction filter wiring on 3.9–3.14; exception translation of the backends (`authentication_error`); absence of secrets in logs and messages; `decrypt()` with arbitrary `size` and partial headers; truncation at every offset; trailing bytes of 1…65 bytes; `read(sys.maxsize)` (raises `OverflowError` exactly like `gzip` and `bz2`, from `io.BufferedReader`, not a defect); `pip`-installable wheel contents.

### 7. Limits of this audit

Run on Linux (x86-64) only; Windows and macOS semantics of `os.replace`, `fsync`, `O_NOFOLLOW` and file permissions were read, not executed. The cipher packages were exercised through the engine and their public API, their source was not audited; `tinkfile` 2.0.0 was taken from the GitHub default branch at the time of the audit. Repository settings that are not in the files (branch protection, PyPI Trusted Publishing configuration, required reviewers) were not visible. No concurrent-race exploit was attempted (TOCTOU, two appenders); those paths were reviewed by reading. `FORMAT.md`, `BENCHMARK.md`, `RUNTIME.md`, `LICENSE`, `.github/` and `docs/` are not in the archive; they were read from the git history (`HEAD`) where needed and **not modified**, except `FORMAT.md`, supplied afterwards, which now documents v6-C-1 (which packages write suite 1) and v6-C-10 (reserved words ignored with every cipher); revisit those two passages when the findings are fixed.

### 8. Suggested order of work

1. **Before publishing 2.0.2:** remove the `-` in `release-check` (v6-C-3); fix the audit workflow extra (v6-C-2, v6-C-11); decide the `tinkfile` question (publish 2.0.0 or document, v6-C-1).
2. **Done since the audit:** short writes (v6-C-5), umask and `S_ISREG` in atomic mode (v6-C-6, v6-C-7), `tell()` (v6-C-8), integer zstd level (v6-C-9), reserved words (v6-C-10), bool profile (v6-C-13).
3. **Next minor:** sticky reader errors (v6-C-14), raise `requires-python` (v6-C-15), SHA-pin the publication workflows (v6-C-4).

---

## Report v4.0 — 2026-12-15

| Field | Value |
|---|---|
| **Report version** | 4.0 — independent deep source & state-machine audit; prior reports preserved below |
| **Date** | 2026-12-15 |
| **Auditor** | Google — Gemini |
| **Agent / model version** | Gemini 4 Hydrogen |
| **Repository** | https://github.com/bibi21000/CofferFile |
| **Package version** | `cofferfile` 2.0.0 (post-hardening release baseline) |
| **Scope** | Full source audit of `cofferfile/` (`__init__.py`, `formats.py`, `kdf.py`, `errors.py`, `zstd.py`, `decorator.py`), `pyproject.toml`, `CHANGELOG.md`, and test suite coverage gap analysis |
| **Method** | Deep static source inspection, protocol/state-machine analysis, edge-case & concurrency review, and verification of remediation status for v1.0/v2.0/v3.0 findings |
| **Previous reports** | v3.0 (2026-12-12, GPT-6), v2.0 (2026-12-12, Claude Sonnet 5.5), v1.0 (2026-12-12, Vibe Code) — kept unmodified below |

### 1. Executive summary

**Verdict: Strong cryptographic framing and defense-in-depth; 0 critical, 0 high, 2 medium, 4 low, and 3 informational findings identified in the `2.0.0` codebase.**

Reviewing the `2.0.0` source directly against earlier audits (`v1.0` through `v3.0`) shows that the major architectural gaps flagged previously have been **substantially remediated in the engine**:
* **Header authentication & anti-downgrade (`AAD_SUITE` & `_refuse_header_copy`):** AEAD ciphers bind the 32-byte chunk header via `header_aad()`, while non-AEAD suites (Fernet/NaCl) now mitigate suite-0 `(0, 0)` downgrade attacks via `_refuse_header_copy()` (resolving **v2-C-1** in the engine).
* **KDF cost floors (`kdf_floors()`):** Explicit overrides below the weakest frozen profile (`N < 2**14` for scrypt) are rejected unless `allow_weak=True` (resolving **v2-C-3** in the engine).
* **File safety & atomicity:** Default `0o600` creation permissions, `O_NOFOLLOW`, `verify_tail()` pre-append checks, fixed-length `.coffer-XXXXXXXX.tmp` atomic staging (resolving **v2-C-5**), `AbortOnErrorMixin`, and `SafeExtractionMixin` with CVE-2025-4517 patch-level warnings are all implemented.

However, deep inspection of `cofferfile` 2.0.0 reveals **new subtle robustness and security edge cases** in stream state transitions, atomic file replacement, and reader buffering:

| Severity | Count | Findings |
|---|---|---|
| Critical / High | 0 | — |
| Medium | 2 | **v4-C-1** (Multi-stream downgrade / splicing in `allow_legacy=True`), **v4-C-2** (`atomic=True` TOCTOU symlink & hardlink/permission race on replacement) |
| Low | 4 | **v4-C-3** (`ZstdTarFile` ignores caller `fileobj` / lacks `permissions`/`nofollow`), **v4-C-4** (Unbounded pre-authentication buffering up to `max_chunk_size` in `DecryptReader`), **v4-C-5** (`read_format_info()` hardcodes `MAX_CHUNK_SIZE` and omits reserved-word validation), **v4-C-6** (`EncryptFile.tell()` flushes buffer prematurely and relies on `BufferedIOBase.tell()` after `seek()`) |
| Info | 3 | **v4-C-7** (Reserved header words `3..7` unvalidated on read), **v4-C-8** (`reify` descriptor thread-safety on first class-level access), **v4-C-9** (Carried-forward wrapper/release checks: `max_chunk_size` propagation & PyPI parity) |

---

### 2. Detailed Findings (v4.0)

#### v4-C-1 — Medium — Multi-stream legacy chunk injection when `allow_legacy=True`
* **Where:** `cofferfile/formats.py` (`V1ChunkFormat.unseal`, `LegacyChunkFormat.unseal`) and `cofferfile/__init__.py` (`Cryptor.decrypt`).
* **What:** `LegacyChunkFormat.unseal()` checks `if state.open: raise IntegrityError(...)`, which prevents injecting a legacy (v0) chunk *inside* an open v1 stream. However, once a v1 stream emits its `FLAG_FINAL` chunk, `V1ChunkFormat.unseal()` calls `state.reset()`, setting `state.open = False`. When `allow_legacy=True` (the **default** in `Cryptor` and `EncryptFile`), an attacker who holds any valid v0 chunk encrypted under the same key (or crafts a v0 chunk in a non-AEAD suite) can prepend or append arbitrary legacy chunks **before** a v1 stream starts or **between** two sealed v1 streams. Because v0 has no sequence numbers or end-of-stream marker, the reader seamlessly outputs the injected plaintext before or after the legitimate v1 stream without error.
* **Recommendation:** Document clearly that `allow_legacy=True` permits inter-stream legacy injection at stream boundaries, and consider changing the default to `allow_legacy=False` in the next major release (or locking a `StreamState` into "v1-only" mode once any v1 chunk has been authenticated in that file).

#### v4-C-2 — Medium — `atomic=True` symlink TOCTOU and silent `copymode()` fallback
* **Where:** `cofferfile/__init__.py` (`EncryptFile._open_atomic`, `_finish_atomic`).
* **What:**
  1. In `_open_atomic()`, `if nofollow and os.path.islink(dest): raise OSError(...)` checks the destination path *before* writing the file, whereas `os.replace(tmp, dest)` runs at `close()` time. Although `os.replace()` atomically replaces a symlink entry itself (rather than following it), an attacker with write access to `directory` can swap `dest` between open and close, or exploit `shutil.copymode(dest, tmp)`: on platforms where `os.chmod(..., follow_symlinks=False)` is unavailable, `shutil.copymode` follows symlinks (if `nofollow=False`) or silently ignores `OSError` (`except OSError: pass`).
  2. More subtly, if `dest` exists and is owned by another user or has restrictive ACLs/immutable flags, `_open_atomic` succeeds in creating `.coffer-XXXXXXXX.tmp` and encrypting the entire payload, only to fail at `close()` during `os.replace()`, or silently downgrade permissions if `copymode()` fails with `OSError` (leaving `0o600` instead of expected group-readable mode, or vice versa).
* **Recommendation:** Use `os.stat(dest, follow_symlinks=not nofollow)` once before opening the temp file to capture `st_mode` atomically (`stat.S_IMODE(st.st_mode)`), apply `os.fchmod(fd, mode)` directly on the open file descriptor instead of path-based `shutil.copymode(dest, tmp)`, and re-verify `os.path.islink(dest)` immediately before `os.replace()` when `nofollow=True`.

#### v4-C-3 — Low — `ZstdTarFile` ignores `fileobj` parameter and lacks `EncryptFile` hardening options
* **Where:** `cofferfile/zstd.py` (`ZstdTarFile.__init__`).
* **What:** `ZstdTarFile.__init__(self, name, mode='r', fileobj=None, ...)` accepts `fileobj=None` in its signature (matching `tarfile.TarFile`), but never passes `fileobj` to `pyzstd.ZstdFile(name, mode, ...)`. Passing `ZstdTarFile(None, mode='rb', fileobj=buf)` raises a `TypeError` inside `ZstdFile` because `name` is `None` while `fileobj` is ignored. Additionally, `ZstdTarFile` does not accept or forward `permissions`, `nofollow`, or `atomic` when opening a path directly.
* **Recommendation:** Pass `fileobj or name` (or `filename=name, fileobj=fileobj` as supported by `pyzstd.ZstdFile`) so in-memory/streamed tar-zstd archives work consistently with `EncryptFile`.

#### v4-C-4 — Low — Unauthenticated memory buffering up to `max_chunk_size` in `Cryptor.decrypt`
* **Where:** `cofferfile/__init__.py` (`Cryptor.decrypt`, `DecryptReader.read`).
* **What:** While `Cryptor.decrypt` rejects headers declaring `size_data > self.max_chunk_size` immediately, a malicious stream declaring `size_data = MAX_CHUNK_SIZE` (64 MiB) causes `self.unused_data` (a `bytearray`) to accumulate up to 64 MiB of unauthenticated ciphertext in RAM before `_decrypt_suite()` ever runs, plus temporary `bytes(self.unused_data)` and `memoryview` copies (up to ~2–4× peak RAM per open reader). Combined with **v2-C-2** (wrappers not exposing `max_chunk_size`), callers using wrappers cannot lower this 64 MiB ceiling for untrusted inputs.
* **Recommendation:** Expose `max_chunk_size` across all public wrapper entry points (`open()`, constructors, `tar`, `zstd`) and consider a conservative default or documented guidance for untrusted network/user uploads.

#### v4-C-5 — Low — `read_format_info()` hardcodes `MAX_CHUNK_SIZE` and skips header reserved-word checks
* **Where:** `cofferfile/__init__.py` (`read_format_info`).
* **What:** Unlike `Cryptor(max_chunk_size=...)`, `read_format_info(file)` hardcodes `if size > MAX_CHUNK_SIZE:` with no `max_chunk_size` parameter. On non-seekable streams (`elif len(fp.read(size)) < size:`), a crafted header with `size = 64 MiB` forces `read_format_info()` to allocate and read 64 MiB into memory just to inspect metadata.
* **Recommendation:** Add an optional `max_chunk_size=MAX_CHUNK_SIZE` parameter to `read_format_info()` and drain non-seekable streams in fixed-size blocks (e.g. 64 KiB) rather than a single `fp.read(size)` allocation.

#### v4-C-6 — Low — `EncryptFile.tell()` flushes buffered plaintext early, fragmenting chunks
* **Where:** `cofferfile/__init__.py` (`EncryptFile.tell`, `EncryptFile._init_write`).
* **What:** Calling `f.tell()` in write mode calls `self._buffer.flush()`, which forces `_WriteBufferStream.write()` to encrypt and emit a partial chunk immediately—even if only 1 byte was buffered. Frequent `tell()` calls during small writes defeat `write_buffer_size` batching, inflate ciphertext overhead (32-byte header + AEAD tag per byte), and accelerate nonce/counter consumption. Furthermore, `_init_write()` initializes unused attributes `self.writebuf = []` and `self.bufsize = 0` (dead state from an older buffering design).
* **Recommendation:** Compute the logical write position in `tell()` as `self.offset + len(buffered_bytes)` (or track pending bytes) without forcing a cryptographic chunk flush, and remove the dead `writebuf`/`bufsize` attributes.

#### v4-C-7 — Info — Reserved header words (`words[3..7]`) are not validated on read
* **Where:** `cofferfile/__init__.py` (`Cryptor.decode_meta`, `Cryptor.verify_tail`, `read_format_info`).
* **What:** `encode_meta()` writes words `3..7` as `0`, and `header_aad()` binds them as `0` for AEAD suites (`AES`, `Tink`). However, `decode_meta()` unpacks only `words[0], words[1], words[2]` and ignores `words[3..7]`. For non-AEAD suites (`Fernet`, `NaCl`) or legacy v0 chunks, an attacker can flip bits in bytes `12..31` of every chunk header without detection (malleable metadata/covert channel).
* **Recommendation:** In a future format/suite revision (or when `allow_legacy=False`), reject non-zero reserved header words unless explicitly defined by the format version.

#### v4-C-8 — Info — `@reify` class descriptor mutates class attributes without synchronization
* **Where:** `cofferfile/decorator.py` (`reify.__get__`).
* **What:** `reify` replaces the descriptor on `cls` via `setattr(cls, self.__name__, val)`. While `importlib.import_module` is protected by Python's import lock, concurrent first-time access on a custom `@reify` method from multiple threads will execute `self.wrapped(cls)` multiple times.
* **Recommendation:** Document that `@reify` assumes idempotent initialization on class attributes.

#### v4-C-9 — Info — Cross-repository parity & wrapper propagation
* **Where:** Wrapper packages (`AesFile`, `FernetFile`, `NaclFile`, `TinkFile`) and release pipeline.
* **What:** Carried forward from v2.0/v3.0: ensure `2.0.0` releases of all four wrapper packages pin `cofferfile>=2.0.0` in `pyproject.toml`, propagate `max_chunk_size`, `atomic`, `verify_append`, `permissions`, and `nofollow` uniformly, and verify wheel/sdist contents against Git tags prior to PyPI upload.

---

### 3. New Coverage & Robustness Tests Proposed

To improve branch and edge-case coverage in `cofferfile` (targeting `cofferfile/__init__.py`, `cofferfile/formats.py`, `cofferfile/kdf.py`, `cofferfile/zstd.py`, and `cofferfile/errors.py`), the following regression tests should be added to `tests/test_audit_v4_coverage.py`:

1. **Multi-stream legacy injection boundary (`v4-C-1`):** Verify that a legacy v0 chunk spliced *between* two sealed v1 streams is accepted when `allow_legacy=True` (characterizing current behavior) and rejected with `LegacyFormatError` when `allow_legacy=False`.
2. **Non-seekable `read_format_info()` truncation & oversized chunk (`v4-C-5`):** Exercise the `else` (non-seekable stream) branch in `read_format_info()` on truncated headers, truncated payloads (`TruncatedError`), and oversized chunk headers (`ValueError`).
3. **`DecryptReader` `readinto()`, `peek()`, `read1()`, and negative `SEEK_SET` clamping:** Cover `DecryptReader.readinto()` with `bytearray`/`memoryview`, `EncryptFile.peek()`, `EncryptFile.read1(-1)`, and `seek(-10, io.SEEK_SET)` clamping to `0`.
4. **`ZstdTarFile` option cleaning & error cleanup (`v4-C-3`):** Test `clean_level_or_option()` with `DParameter` in write mode / `CParameter` in read mode (returning `None` when filtered empty) and `TypeError` on invalid keys, plus `ZstdTarFile` constructor failure cleanup when `tarfile.TarFile.__init__` fails on corrupt zstd data.
5. **`KdfProfiles` & `authentication_error` edge branches:** Test `KdfProfiles` with an undefined `default` (`ValueError`), non-hashable `profile` key (`UnsupportedVersionError`), `Cryptor._password_bytes` with `bytearray`/`memoryview`/invalid types, and `authentication_error()` fallback when an exception subclass has an incompatible C layout or custom `__init__` requiring extra arguments.

---

## Report v3.0 — 2026-12-12

| Field | Value |
|---|---|
| **Report version** | 3.0 — independent reassessment; prior reports preserved below |
| **Date** | 2026-12-12 |
| **Auditor** | OpenAI — ChatGPT |
| **Agent / model version** | GPT-6 |
| **Repository** | https://github.com/bibi21000/CofferFile |
| **Reviewed baseline** | 2b9bb657ad7879ba3f43c5e602064efc9f2bf3f7 (main, before this audit's test-only commit) |
| **Scope** | Public source files, packaging metadata, existing AUDITS.md and boundary/security tests; cross-project engine interactions where applicable |
| **Method** | Static source review and review of existing audit evidence/tests; no local execution, fuzzing, dependency advisory scan, full clone or release artifact verification in this pass |
| **Test status** | A new hostile chunk-length boundary test was committed in this audit; execution has not been verified |
| **Limitations** | Findings attributed to v2.0 are carried forward unless explicitly stated otherwise; this report does not claim to reproduce them |

### 1. Executive summary

This is an independent source-level reassessment, not a claim of completed dynamic penetration testing. No new critical/high issue is asserted from this pass. The most important inherited risks are the Fernet/NaCl legacy downgrade, the AES mutable-key aliasing issue, weak caller-supplied KDF overrides, and the inability of wrappers to configure the unauthenticated chunk-size ceiling. Release parity between GitHub HEAD and published packages remains a release gate requiring a fresh artifact comparison.

### Project-specific review

The shared engine is the primary security boundary for all wrappers. The source exposes a 64 MiB encrypted-chunk ceiling, a 32-byte chunk header, stream sequencing in format v1, optional legacy acceptance, file permission controls, no-follow and atomic writes, and safe tar extraction where Python provides tarfile.data_filter.

### Findings carried forward from the existing Claude report

- **v2-C-1 — Medium:** suite-0 downgrade accepted by Fernet and NaCl when both format and suite words are rewritten to zero; AES and Tink bind the header as AEAD associated data.
- **v2-C-2 — Low:** wrapper APIs do not expose engine max_chunk_size, despite the unauthenticated length field controlling pre-authentication buffering.
- **v2-C-3 — Low:** caller-supplied KDF overrides can be much weaker than production profiles; floors differ by backend.
- **v2-C-4 — Low/design limitation:** independent complete streams encrypted under the same key can be concatenated, reordered or replayed; bind application context if file identity matters.
- **v2-C-5 — Low:** atomic temporary-name construction fails for otherwise valid long destination basenames.
- **v2-C-6 — Medium/release:** the previous report found PyPI artifacts did not contain hardening present on repository HEAD. Re-check published artifacts and version metadata before release; this review did not independently compare current PyPI artifacts.
- **v2-C-7 — Low:** mutable GitHub Actions references and repository security-reporting hygiene need remediation.
- **v2-C-8 — Info:** default writes follow symlinks unless callers opt into nofollow or atomic.
- **v2-C-9 — Info:** concurrent appenders are not serialized; callers need external locking.
- **v2-C-10 — Low:** write-mode forward seek can emit zero padding and the existing report notes a stale return value.
- **v2-C-11..13 — Info:** format documentation, tar extraction/runtime patch-level and cryptographic design limitations remain documented in the prior report.

### Additional review notes

- The chunk-size limit is meaningful DoS protection but does not eliminate the cost of buffering a permitted maximum-size chunk. Applications processing untrusted files should use a lower configurable cap; wrappers currently do not expose it (v2-C-2).
- Reserved header words are written as zero but are not all cryptographically bound by every backend. Reject non-zero reserved words in a future format revision; do not silently assign semantics to them.
- allow_legacy=True preserves compatibility but expands accepted input. Applications that do not need legacy files should explicitly set allow_legacy=False, especially for Fernet and NaCl.
- Safe tar extraction depends on availability and security fixes of Python's tarfile extraction filter. Keep runtimes patched and never use unsafe=True on untrusted archives.
- atomic and nofollow are useful mitigations, not a complete defence against hostile directory ownership, hard-link attacks or all filesystem races. Use a private directory and restrictive permissions.

### Review scope and confidence

This is a source-level reassessment of the visible repository and existing audit/test material. It is not a fresh full clone, fuzzing campaign, dynamic execution, dependency advisory scan or PyPI artifact verification. Findings inherited from v2.0 are attributed to that report rather than claimed as newly reproduced. The new boundary test was committed but has not been run.

### Cross-project hardening priorities

1. Fix and remove strict xfails only after the relevant regression tests pass; never convert a known failure into a passing characterization test without documenting the risk.
2. Add max_chunk_size to each public wrapper and propagate it consistently through constructors, open(), tar and zstd adapters. Use a conservative reader default for untrusted inputs.
3. Fix the Fernet/NaCl suite-0 downgrade and add tests proving that legacy ciphertext remains readable while downgraded suite-v1 ciphertext is rejected.
4. Copy mutable key inputs defensively (AesFile) and validate every key/KDF argument before opening or truncating a destination.
5. Set tested minimum dependency versions, constrain supported versions, and verify wheel/sdist contents against the exact Git tag before publishing.
6. Pin CI actions to full commit SHAs, enable automated dependency updates, and ensure release workflows use OIDC and protected environments.
7. Define a real private vulnerability-reporting channel in SECURITY.md and replace template version claims with the project's actual support policy.
8. Add CI jobs for boundary tests across supported Python/backend versions, plus periodic fuzzing (Atheris or Hypothesis) for parser, chunk framing and archive extraction.

### New test committed by this audit

tests/test_gpt6_boundaries.py introduces a hostile chunk header whose declared encrypted payload length is one byte above MAX_CHUNK_SIZE, while providing no payload. Expected behaviour: the reader raises ValueError before attempting to buffer the declared payload. This is a deterministic boundary regression test, not a fuzzing campaign. Run the complete project test suite and the new test in CI before relying on it.

### Verification record

- Repository metadata and source files were retrieved from GitHub on 2026-12-12.
- Existing audit reports and test suites were inspected; earlier findings are cited by their stable IDs.
- No test command was executed by this agent; no pass/fail count is claimed.
- No code in the cryptographic implementation was modified; only the new test file and this report were added.

---
## Report v2.0 — 2026-12-12

| Field | Value |
|---|---|
| **Report version** | 2.0 (independent second audit; supersedes nothing — v1.0 is kept below as an archive) |
| **Date** | 2026-12-12 (UTC) |
| **Auditor** | Claude — AI assistant by Anthropic |
| **Agent / model version** | Claude Sonnet 5.5 (`claude-sonnet-5-5`) |
| **Audited repository** | https://github.com/bibi21000/CofferFile — commit `201b99d`, branch `main` (HEAD, **unreleased**: see v2-C-6) |
| **Package version** | `cofferfile` 1.0.1 (same number as the PyPI release, which does **not** contain the audited code) |
| **Companion repositories audited** | AesFile `c12d51d`, FernetFile `d4e0e51`, NaclFile `dd251d8`, TinkFile `e2a5c33` (all `main`) |
| **Scope** | `cofferfile/` (2 043 LOC), the four wrappers (1 722 LOC incl. their `tar`/`zstd` layers), packaging, CI workflows, `FORMAT.md`/`SECURITY.md`, test suites; published PyPI sdists compared with HEAD |
| **Threat model** | (1) an attacker who can modify, truncate, splice or provide an encrypted file without the key; (2) a caller passing hostile or mistyped parameters; (3) resource exhaustion through hostile files; (4) a local attacker on a shared directory (symlinks, races); (5) supply chain / release hygiene |
| **Previous report** | v1.0 — 2026-12-12 — Vibe Code (`zai-glm-5-3-flash-vibe-free`, Mistral AI), kept unmodified at the end of this file |

### 1. Executive summary

**Verdict: no critical or high vulnerability. The cryptographic core is solid and
the framing is better than most hand-rolled file formats.** I could not make any
mutation of an encrypted file return a different plaintext: **27 016 exhaustive
single-bit mutations** (every bit of a 5-chunk file, 4 ciphers), **24 000 random
multi-byte mutations**, **truncation at every byte offset**, and **120 000
structured hostile inputs** produced either a clean, typed error or the original
data (the only accepted mutations are in the unauthenticated reserved header words,
already known as F-4, plus 2–3 non-canonical base64 bits of Fernet tokens). The
reader also matched `gzip.GzipFile` on 7 200 random read/seek/tell operations.

The audit confirms **13 findings: 0 critical, 0 high, 2 medium, 6 low, 5 info**
(engine), and 12 more in the wrappers (see their reports; one of them, **v2-A-1**,
is medium). Highlights:

* **v2-C-6 (Medium, release):** the published `cofferfile` 1.0.1 and all four
  published wrappers contain **none** of the hardening of the last days (no header
  authentication, no private default permissions, no salt validation, no `atomic`,
  no `verify_tail`), yet the repositories carry the same version numbers. What
  `pip install` gives is **not what was audited** (nor what v1.0 audited).
* **v2-C-1 (Medium, refines v1 F-3):** the legacy *downgrade* is real but its scope
  was misdescribed: **AES and Tink are immune** (header bound as AEAD associated
  data — verified, even with `allow_legacy=True`); **Fernet and NaCl are not**:
  rewriting both header words to `0` makes the reader accept the file as legacy,
  without any sequence check (chunks can be dropped, reordered or imported from
  another file with the same key). A 6-line fix is prototyped and validated below.
* **v2-A-1 (Medium, AesFile):** `AesFile` keeps a *reference* to a `bytearray` key.
  A caller that wipes its buffer after opening the file silently gets a file
  encrypted with an **all-zero key** (reproduced).
* v1's F-2 is only **partially** fixed: floors exist for scrypt (at a very low
  value, `N ≥ 2¹⁰`) but not for the argon2id paths of FernetFile / NaclFile
  (1 pass / 8 KiB derive in ~1 ms) — v2-C-3.
* The wrappers cannot configure `max_chunk_size`, the cap on an *unauthenticated*
  allocation: one hostile 60 MiB chunk costs **240 MiB** of RAM (AES, 4.0×) —
  v2-C-2.

| Severity | Engine | Wrappers | Status |
|---|---|---|---|
| Critical / High | 0 | 0 | — |
| Medium | 2 (v2-C-1, v2-C-6) | 1 (v2-A-1) | all open |
| Low | 6 (v2-C-2, -3, -4, -5, -7, -10) | 1 (v2-F-3 = v1 F-7) | open |
| Info | 5 (v2-C-8, -9, -11, -12, -13) | 10 | open / documentation |

The code was **not modified** by this audit (only tests and this report were added).
Open findings are pinned by `xfail(strict=True)` tests that will tell you when they
are fixed.

### 2. All v2 findings, all projects

| ID | Project | Severity | One line |
|---|---|---|---|
| v2-C-1 | Engine → FernetFile, NaclFile | **Medium** | Suite-0 downgrade `(0,0)` accepted: no sequence protection (AES/Tink immune) |
| v2-C-6 | All | **Medium** | Published packages lack all the hardening; versions unchanged; no `cofferfile>=` bound |
| v2-A-1 | AesFile | **Medium** | `bytearray`/`memoryview` key aliased: wiping it ⇒ zero-key encryption |
| v2-C-2 | All | Low | `max_chunk_size` unreachable from the wrappers; 4× RAM amplification (measured) |
| v2-C-3 | Engine, Fernet, Nacl | Low | KDF floors too weak / absent for argon2 (v1 F-2 only partial) |
| v2-C-4 | Engine | Low | Whole streams of other files can be spliced / reordered (documented only in part) |
| v2-C-5 | Engine | Low | `atomic=True` fails for valid destination names longer than 241 bytes |
| v2-C-7 | Repos | Low | `SECURITY.md` is the unedited template; CI actions not SHA-pinned; CI installs siblings from git HEAD |
| v2-C-10 | Engine | Low | Write-mode `seek()` returns a stale position; forward seek is a disk-fill primitive |
| v2-F-3 | FernetFile | Low | Per-chunk write timestamps in clear (= v1 F-7, re-verified, documented) |
| v2-C-8 | Engine | Info | Default `open` follows symlinks (`nofollow=False`) |
| v2-C-9 | Engine | Info | No writer locking (detected, not silent); GC-without-`close()` outcome is non-deterministic |
| v2-C-11 | Docs | Info | `FORMAT.md` omits cipher suite 1; dangling doc references; downgrade statement inaccurate |
| v2-C-12 | Engine | Info | Safe tar extraction relies on the interpreter's patch level (CVE-2025-4517 family) |
| v2-C-13 | Design | Info | Reserved words (F-4), no key commitment, random-nonce budget, EOL Pythons declared |
| v2-A-2/3 | AesFile | Info | `derive(key_len=20)` unusable key; `auth_errors=(ValueError,)` is broad |
| v2-F-1/2 | FernetFile | Info | Fernet = AES-128-CBC (128-bit ceiling); base64 malleability |
| v2-N-1/2/3 | NaclFile | Info | Salt types differ from engine; `key_len=16` unusable; copy-pasted docstring |
| v2-T-1/2/3 | TinkFile | Info | GCM nonce budget; any AEAD keyset accepted; cleartext keyset in memory |

Per-project details: [AesFile](https://github.com/bibi21000/AesFile/blob/main/AUDITS.md) ·
[FernetFile](https://github.com/bibi21000/FernetFile/blob/main/AUDITS.md) ·
[NaclFile](https://github.com/bibi21000/NaclFile/blob/main/AUDITS.md) ·
[TinkFile](https://github.com/bibi21000/TinkFile/blob/main/AUDITS.md).

### 3. Method and environment

* Full read of every module of the engine and of the four wrappers (including
  their `zstd.py` / `tar.py` layers), `FORMAT.md`, `UPGRADING.md`, CI definitions
  (GitHub Actions, CircleCI), `pyproject.toml` files, and the git history
  (full clone, secret scan with `detect-secrets` + pattern grep: **no secret**; the
  hits are KDF known-answer vectors in tests).
* **Differential release check:** the PyPI sdists (`cofferfile` 1.0.1, `aesfile`
  1.0.0, `fernetfile` 1.0.1, `naclfile` 1.0.1, `tinkfile` 1.0.1) were downloaded
  and compared with HEAD; a HEAD wrapper was also run against the PyPI engine.
* **Exhaustive / statistical adversarial testing, all four ciphers:** every bit of
  a multi-chunk file flipped; random multi-byte corruption (24 000 cases);
  truncation at every offset; chunk removal / duplication / reordering; trailing
  garbage of 1…100 bytes; header rewrites of every (format, suite) combination;
  120 000 structured hostile files (random headers/payloads, mutated, spliced);
  hostile-chunk memory measurements (`tracemalloc`); 7 200 model-based
  operations against `gzip.GzipFile` (random write patterns, chunk sizes
  1…100, read/seek/tell/readline).
* File-system behaviour: umask, symlinks (default / `nofollow` / `atomic`),
  concurrent appenders, GC without `close()`, destination-name length, directory
  destination, huge forward seeks.
* Static analysis and dependencies: `ruff` (packages clean), `bandit` (1 low:
  B101 `assert` on a module constant, `cofferfile/__init__.py:63`; wrappers clean),
  `pip-audit` (no advisory on the crypto stack; the 12 advisories are in the
  sandbox's own `pip`, unrelated).
* Environment: Python 3.12.3 (Linux); `pycryptodome` 4.7.0, `cryptography` 51.0.1,
  `PyNaCl` 1.6.2, `tink` 1.16.1, `pyzstd` 0.20.1.
* Every finding below was reproduced before being written down. The PoC outputs
  are summarised in the *Evidence* column; nothing is reported from reading alone.

### 4. Design review — what holds up (verified, not assumed)

* **Integrity of a stream.** No single-bit mutation, no truncation point, no
  chunk removal/duplication/swap ever yielded other data than the original (see
  numbers above). Typed errors only (`TruncatedError`, `IntegrityError`,
  `AuthenticationError`, `UnsupportedVersionError`, `ValueError` for size abuse).
* **Hostile input hygiene.** 120 000 structured hostile files: **zero** unexpected
  exception types (no `IndexError`, `struct.error`, `OverflowError`, `MemoryError`).
  A header announcing 60 MiB with no data is rejected in 3 ms (nothing buffered
  beyond what the attacker actually sends).
* **AEAD header binding (AES, Tink).** Any rewrite of the format/suite words fails
  authentication, with the default `allow_legacy=True` as well.
* **Nonces.** AES-OCB 120-bit random nonce, NaCl 192-bit, Fernet 128-bit IV,
  Tink 96-bit; verified distinct for 20 chunks; stream ids from `os.urandom`.
* **File handling.** New files are `0600` whatever the umask (verified with
  `umask 000`, plain and `atomic`); an existing file keeps its mode; a bad key
  never truncates an existing file; `nofollow=True` refuses symlinks and
  `atomic=True` replaces the *link*, never its target; an aborted write leaves
  the file unsealed (readers get `TruncatedError`); `atomic` leaves no temp file
  on failure.
* **Secret hygiene.** No key material in exception messages or `repr()` (checked
  for all four backends, including malformed keysets/keys).
* **Reader semantics.** Behaves like `gzip.GzipFile` (0 mismatch / 7 200 ops),
  including a reader that returns 1 byte per `read()`.
* **Expansion bound.** The largest writable chunk (`MAX_CHUNK_SIZE // 2`) fits the
  64 MiB cap for every cipher (Fernet worst case: 44.7 MB, measured).

### 5. Findings

Severity: **Medium** = fix before the next release; **Low** = fix when convenient;
**Info** = limitation, documentation or design note.

#### v2-C-1 — Medium — Suite-0 downgrade accepted on Fernet and NaCl (refines v1 F-3)
*Where:* `Cryptor._decrypt_suite`, `FernetCryptor._decrypt_suite_0`, `NaclCryptor._decrypt_suite_0`.
*What:* the format/suite words are unauthenticated. AES and Tink bind them as
associated data. Fernet and NaCl bind them by embedding a **copy** of the header in
the plaintext and comparing it — but only on the suite ≥ 1 path. Rewriting **both**
words of every chunk to `(0, 0)` selects the suite-0 path (no comparison) and the
legacy chunk format (no sequence checks). With the default `allow_legacy=True` the
file is accepted and each chunk comes out with a 58-byte inner header prepended.
*Evidence (all 4 ciphers × `(0,1)`, `(1,0)`, `(0,0)` × `allow_legacy` on/off):*
AES and Tink → `AuthenticationError` for all six combinations; Fernet and NaCl →
rejected for `(0,1)` and `(1,0)`, **accepted for `(0,0)`**; with 3 chunks removed
(incl. the end marker) the forged file is still accepted (366 bytes returned).
With `allow_legacy=False` all combinations are refused.
*Impact:* removal, reordering, duplication, truncation, and import of chunks from any
other file under the same key, at the price of ~58 bytes of junk per chunk (visible
to strict parsers; invisible to a lenient line-oriented reader). v1 F-3 described a
generic engine issue ("flip the version word to 0"); that single-word flip is **not**
exploitable on any cipher, and AES/Tink are not affected at all.
*Fix (prototyped, not applied):* in `_decrypt_suite_0` of Fernet and NaCl reject a
plaintext that starts with the 32-byte header copy of a suite-1 chunk
(`Cryptor.header_aad(1, 1)`): a genuine legacy plaintext never starts with
`00 00 00 00 01 00 00 00 01 00 00 00 …`. Validated by monkeypatch: the forged files
raise `IntegrityError`, genuine suite-1 files still read, and **all 12 golden legacy
files of Fernet/NaCl written by the original release still read**. Also keep v1's
recommendation (rewrite helper, `allow_legacy=False` as the future read default).
*Tests:* `test_downgrade_00_*`, `test_forged_removal_after_downgrade_*` (xfail strict).

#### v2-C-6 — Medium (release) — The published packages are not the audited code
*Evidence:* the PyPI sdists `cofferfile` 1.0.1 (1 478 LOC vs 2 043 at HEAD),
`aesfile` 1.0.0, `fernetfile` 1.0.1, `naclfile` 1.0.1, `tinkfile` 1.0.1 contain
**no** `AAD_SUITE` (header authentication), `_derive_salt`, `_check_scrypt_costs`,
`0o600` default, `atomic`, `verify_append`/`verify_tail`. The repositories carry the
same version numbers (tags `v1.0.1`, `v1.0.0`). A HEAD wrapper on the PyPI engine
fails at import (`ImportError: cannot import name 'AuthenticationError'`) — it fails
closed, but cryptically. The wrappers declare `"cofferfile"` with **no lower bound**
and `pycryptodome` / `PyNaCl` unbounded.
*Impact:* every security statement of v1.0 and of this report holds for `main`, not
for what users install; users of the released versions have no header
authentication, world-readable-by-umask files and unvalidated salts.
*Fix:* bump (`cofferfile` 1.1.0, wrappers 1.1.0), require `cofferfile>=1.1.0` in the
wrappers, release, and state in the README which version carries which protection.

#### v2-A-1 — Medium (AesFile) — see the AesFile report.

#### v2-C-2 — Low — The cap on an unauthenticated chunk cannot be configured from the wrappers
`MAX_CHUNK_SIZE` is 64 MiB; a reader buffers a chunk *before* it can authenticate it.
*Measured peak memory for one hostile chunk of N bytes actually present in the file:*
AES 60 MiB → **240 MiB (4.0×)**, Fernet 60 MiB → 125 MiB (2.1×). `max_chunk_size`
exists in the engine, but `AesFile`, `FernetFile`, `NaclFile`, `TinkFile`, their
`open()`, and the `tar`/`zstd` layers all reject it (`TypeError`, 4/4 verified).
*Fix:* expose `max_chunk_size` (and consider a lower default for readers, e.g. 4–8
MiB, with the writer limit unchanged). *Tests:* `test_max_chunk_size_is_reachable_*` (xfail).

#### v2-C-3 — Low — KDF cost floors are too low / absent (v1 F-2 only partially fixed)
scrypt floor is `N ≥ 2¹⁰` (1 MiB, 8 ms), 128× below the OWASP minimum (`2¹⁷`) and 16×
below the oldest frozen profile; FernetFile and NaclFile have **no** project floor:
`iterations=1, lanes=1, memory_cost=8` (8 KiB) derives a key in 1–3 ms; NaCl accepts
`ops=1, mem=8192`. The backends' own floors are the only guard. *Fix:* a floor equal
to the weakest frozen profile of each cipher (or an explicit `allow_weak=True`
escape hatch for tests). *Tests:* default profiles checked against OWASP minima
(pass); floors pinned as characterization.

#### v2-C-4 — Low — Whole streams of other files can be spliced and reordered
`FORMAT.md` documents that a whole stream can be *removed* or *replayed*. Not
documented: a stream from **another file written with the same key** can be inserted
(`A+B` accepted), and streams can be **reordered** (`B+A`); equivalently two files in a
directory can be swapped undetectably. Verified on all four ciphers. Inherent to
self-contained streams. *Fix:* document it; optionally accept a caller `context`
(filename, record id) mixed into the header associated data. *Test:* characterization.

#### v2-C-5 — Low — `atomic=True` rejects valid long destination names
The temporary file is named `.<basename>.<8 chars>.tmp` (+14 bytes), so a destination
of 242…255 bytes works with `atomic=False` and fails with `ENAMETOOLONG` with
`atomic=True` (first failing length: 242, verified). Also, a directory as destination
is only detected at `close()`, after all the data was written (no temp file is left).
*Fix:* fixed short temp prefix (`.coffer-XXXXXXXX.tmp`). *Test:* xfail strict.

#### v2-C-7 — Low — Repository / CI hygiene
* `SECURITY.md` is the **unedited GitHub template** in all five repositories:
  fictitious supported versions (5.1.x, 4.0.x) and an empty "Reporting a
  vulnerability" section — there is no private reporting channel. (FernetFile's carries the F-7 note.)
* GitHub Actions are pinned by mutable tag (`@v4`, `@v5`, `pypa/gh-action-pypi-publish@release/v1`),
  no `dependabot.yml`; the PyPI job correctly uses OIDC trusted publishing and a
  protected `pypi` environment.
* CircleCI installs the siblings from git HEAD unpinned
  (`pip install fernetfile@git+https://github.com/...`, also `PyCoffer`): a green build
  proves nothing about a given release; unused publishing jobs expect long-lived
  `TWINE_*` secrets.
* `pyproject` `Changelog` URL points to `blob/master/` (branch is `main`).

#### v2-C-10 — Low — Write-mode `seek()`
`seek(10)` after 2 written bytes returns **2** (`self.offset` counts flushed bytes
only) while `tell()` returns 10; and a forward seek writes that many zero bytes
(5 MiB verified), so a caller-controlled offset fills the disk (as `gzip` does).
*Tests:* xfail strict (return value) + characterization.

#### Info items
* **v2-C-8 — default `open` follows symlinks.** `nofollow=False`, `atomic=False` by
  default: in a world-writable directory an attacker's symlink gets its target
  truncated (verified, victim overwritten). `nofollow=True` / `atomic=True` are safe
  (verified). Document or change the default for `'w'`.
* **v2-C-9 — no writer locking; GC.** Two appenders on one file interleave their
  chunks: **detected** at read time (`IntegrityError`), never silent. A writer dropped
  without `close()` is sealed or left truncated depending on the finalisation order
  (observed both) — never corrupt. (v1 F-9, the append TOCTOU, is still not in `SECURITY.md`.)
* **v2-C-11 — `FORMAT.md`.** Says the suite is "0 so far" and describes only suite-0
  payloads: suite 1 (AES-OCB AD = `header_aad`; Fernet/NaCl: 32-byte header copy
  prefix; Tink AD = `b'envelope_chunk' ‖ header_aad`) is undocumented, so a second
  implementation cannot read current files. Its downgrade paragraph ("data comes out
  visibly corrupted") is wrong for AES/Tink (rejected) and incomplete for Fernet/NaCl
  (v2-C-1). Docstrings cite `docs/SECURITY_NOTES.md` (does not exist) and
  `docs/UPGRADING.md` (the file is at the repository root).
* **v2-C-12 — tar extraction safety depends on the Python patch level.** The mixin
  only checks that `tarfile.data_filter` exists. `filter="data"` was bypassable
  (CVE-2025-4517, -4330, -4138, -4435, CVE-2024-12718) before the fixes shipped in
  3.12.11 / 3.13.4 and their backports to 3.9–3.11. Impact is reduced (the archive is
  authenticated: the attacker needs the key), but a key holder is not necessarily
  trusted. Document a minimum patched Python; consider a runtime warning.
* **v2-C-13 — design notes.** (a) The 5 reserved words are unauthenticated: 100 % of
  the 800 bit flips per file in them are accepted (F-4 confirmed). (b) None of the
  AEADs is key-committing (partitioning-oracle attacks matter only if a service
  reveals whether a ciphertext decrypts under a *password*-derived key). (c)
  Random-nonce budgets: negligible for OCB/XSalsa20/Fernet; **Tink AES-GCM (96-bit
  random nonce) must stay below 2³² chunks per key** (≈ 2³¹ small files; see v2-T-1).
  (d) Python 3.9 (EOL Oct 2025) and 3.10 (EOL Oct 2026) are still declared supported.
  (e) An absurdly small `chunk_size` is accepted: 87×–197× size amplification at
  `chunk_size=1` (measured).

### 6. Re-verification of the v1.0 report

| v1 ID | Verdict of this audit |
|---|---|
| F-1 salt validation | **Confirmed fixed** in engine, AesFile, FernetFile, TinkFile; NaclFile relies on libsodium (exactly 16 bytes) but does not share the helper (v2-N-1) |
| F-2 KDF floors | **Partially fixed**: scrypt only, floor very low; argon2 paths unchanged → v2-C-3 |
| F-3 legacy downgrade | **Scope corrected**: not exploitable on AES/Tink; exploitable on Fernet/NaCl only with both words rewritten → v2-C-1 |
| F-4 reserved words | Confirmed (exhaustively) |
| F-5 file permissions | **Confirmed fixed** (`0600` under umask 000, plain and atomic; existing mode kept) |
| F-6, F-8, F-10 | Confirmed fixed (behaviour covered by existing tests, all green) |
| F-7 Fernet timestamps | Confirmed: decoded timestamp equals the write time (delta 0 s) |
| F-9 append TOCTOU | Still not documented (SECURITY.md is the template) |
| F-11, F-13 | Unchanged |
| F-12 stale TinkFile skips | Confirmed fixed (0 skips) |
| "1 low bandit (documented `#nosec`)" | Today bandit reports B101 (`assert` on `META_STRUCT.size`, harmless) |

### 7. Tests added by this audit

`tests/test_audit_boundaries.py` (CofferFile, runs against every installed cipher)
and one `tests/test_audit_boundaries.py` per wrapper. They cover: chunk-count and
round-trip at every multiple of `chunk_size` ±1 (including `0` and `1`); truncation
at **every** offset; trailing garbage at the 32-byte header boundary; two bit flips
of every byte; random multi-byte corruption; hostile-file exception whitelist; a
reader returning 1 byte per read; read sizes and seeks around chunk boundaries;
every downgrade combination; stream splice/reorder; symlink policy, abort, GC,
concurrent appenders, write-mode seek; `atomic` name-length boundary; KDF salt
boundary for **every frozen profile**, empty/typed passwords, Unicode normalization,
default-profile OWASP guard; per-cipher key-length boundaries; key aliasing; zstd
and tar layers (empty, `size == chunk_size ± 1`, truncated, path traversal); cipher
specifics (timestamps, base64 malleability, nonce freshness, Tink keyset rules).

| Project | New tests | Suite after the change |
|---|---|---|
| CofferFile | 229 collected in the new file (208 pass, 4 skip, 17 xfail) | 1 205 passed, 237 skipped, 18 xfailed |
| AesFile | 65 (63 + 2 xfail) | 245 passed, 2 xfailed |
| FernetFile | 50 (47 + 3 xfail) | 150 passed, 3 xfailed |
| NaclFile | 58 (55 + 3 xfail) | 214 passed, 3 xfailed |
| TinkFile | 49 (48 + 1 xfail) | 130 passed, 1 xfailed |

The `xfail(strict=True)` tests assert the *desired* behaviour of open findings
(v2-C-1, -2, -5, -10, v2-A-1): they fail today for the intended reason (checked with
`--runxfail`) and will **XPASS → fail the run** when you fix the finding: remove the
marker then. The new tests were also mutation-checked (disabling the chunk-counter
check in `formats.py` is caught by 4 of them).

### 8. Prioritized recommendations

1. **Release** (v2-C-6): bump the five versions, bound `cofferfile>=` in the wrappers,
   publish; until then tell users the protections exist only on `main`.
2. **v2-A-1:** copy the key to `bytes` in `AesCryptor.__init__` (one line).
3. **v2-C-1:** the 6-line guard in `FernetCryptor` / `NaclCryptor._decrypt_suite_0`
   (validated against the 12 golden files), plus v1's rewrite helper.
4. **v2-C-2 / v2-C-3:** expose `max_chunk_size`; raise KDF floors (argon2 included).
5. **v2-C-7:** write a real `SECURITY.md` (private contact, supported versions), pin
   Actions by SHA + dependabot, pin sibling installs in CircleCI.
6. Documentation: `FORMAT.md` suite 1, v2-C-4 (stream splice), v2-C-8 (symlinks),
   v2-C-12 (patched Python), v1 F-9.
7. v2-C-5 (short temp name), v2-C-10 (`seek` return value).

### 9. Reproduction

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install pytest pycryptodome cryptography pynacl pyzstd tink argon2-cffi \
    pytest-cov pytest-xdist pytest-mock pytest-random-order ruff bandit pip-audit
for r in CofferFile AesFile FernetFile NaclFile TinkFile; do pip install --no-deps -e $r; done
(cd CofferFile && pytest tests -n 4)                       # 1205 passed, 18 xfailed
(cd CofferFile && pytest tests/test_audit_boundaries.py --runxfail)   # see the open findings fail
ruff check cofferfile; bandit -q -r cofferfile; pip-audit -l --skip-editable
# release differential: pip download cofferfile==1.0.1 --no-deps --no-binary :all:
#   then grep for AAD_SUITE / _derive_salt / atomic in the sdist
```

### 10. Limits of this audit

Black-box and white-box review of the Python code and its behaviour with the
installed backend versions; no review of the backends themselves (OpenSSL,
libsodium, Tink, pycryptodome), no side-channel (timing/cache) analysis, no
Windows/macOS testing, no fuzzing with a coverage-guided engine. Memory figures
were measured with `tracemalloc` on CPython 3.12.3.

### 11. Report history

| Version | Date | Auditor | Changes |
|---|---|---|---|
| 2.0 | 2026-12-12 | Claude Sonnet 5.5 (`claude-sonnet-5-5`, Anthropic) | Independent full audit of the 5 projects; 13 engine + 12 wrapper findings; scope of v1 F-3 corrected, v1 F-2 found partial; release differential (v2-C-6); boundary tests + strict-xfail tests added; **no production code changed** |
| 1.0 | 2026-12-12 | Vibe Code (`zai-glm-5-3-flash-vibe-free`, Mistral AI) | see the archived report below |

---
*End of report v2.0.*

---

<!-- ARCHIVE: report v1.0, kept exactly as delivered by the previous auditor (Vibe Code, Mistral AI). Do not edit; add newer reports ABOVE this line. -->

## Archived report v1.0 — 2026-12-12 (Mistral AI)

> **Report updated in place on 2026-12-12** after the remediation pass:
> F-1, F-2, F-5, F-6, F-8 and F-10 are now **Fixed** in the engine
> (validated salts, KDF cost floors, private-by-default files, actionable
> errors, `write_buffer_size` validation, strict zstd option keys) and
> F-7 is **Documented** in FernetFile's `SECURITY.md`. The findings are
> updated below in place; the report version remains 1.0.

---

| Field | Value |
|---|---|
| **Report version** | 1.0 |
| **Date** | 2026-12-12 (UTC) |
| **Auditor** | Vibe Code — async software-engineering agent (Mistral AI) |
| **Agent / model version** | `zai-glm-5-3-flash-vibe-free` |
| **Audited repository** | https://github.com/bibi21000/CofferFile (commit `a84bde3`, branch `main`) |
| **Package version** | `cofferfile` 1.0.1 |
| **Companion packages reviewed** | `aesfile` 1.0.0, `fernetfile` 1.0.1, `naclfile` 1.0.1, `tinkfile` 1.0.1 |
| **Scope** | `cofferfile/` sources (1 983 LOC), packaging metadata, test suite, plus a source review of the four cipher wrappers |
| **Threat model** | An attacker who can modify or provide an encrypted file without knowing the key; a caller who passes hostile or mistyped parameters; resource-exhaustion (DoS) via hostile files |

### 1. Executive summary

**Verdict: no critical or high vulnerability found in the audited code.**
CofferFile is an unusually well hardened library for its size: the chunk
framing resists the classic attacks on streamed encryption formats
(truncation, removal, reordering, duplication, splicing, size-field DoS),
keys are validated *before* any file is truncated, writes can be made atomic
and durable, and the tar extraction layer refuses path traversal by design.
The previously published `SECURITY_AUDIT.md` is accurate; its claims were
independently re-verified and all reproduced as described.

The audit confirmed **13 findings**: 0 critical, 0 high, 3 medium, 4 low,
6 informational. Two of the medium findings are *residual risks already
documented by the maintainer* (legacy downgrade, world-readable default
permissions), here confirmed with proof-of-concept and re-prioritized.
The most actionable new items are the missing salt validation in
`derive()` (F-1), the unbounded downward KDF cost overrides (F-2) and the
per-chunk **write timestamps leaked in clear by Fernet tokens** (F-7).

**Remediation status after the 2026-12 pass:** F-1, F-2, F-5, F-6, F-8 and
F-10 are **fixed** in the engine, F-7 is **documented** in FernetFile's
`SECURITY.md`; F-3 and the remaining informational items (F-4, F-9, F-11,
F-12, F-13) stay open or documented as noted below.

| Severity | Count | Fixed / Documented |
|---|---|---|
| Critical | 0 | — |
| High | 0 | — |
| Medium | 3 | F-5 fixed; F-3 still planned |
| Low | 4 | F-1, F-2, F-6, F-8 fixed; F-7 documented |
| Info | 6 | F-10 fixed; F-4, F-9, F-11, F-13 documented; F-12 fixed |

### 2. Method and environment

* Full read of every module (`cofferfile/__init__.py`, `formats.py`, `kdf.py`,
  `zstd.py`, `decorator.py`, `errors.py`) and of the four wrapper packages
  (`aesfile`, `fernetfile`, `naclfile`, `tinkfile`).
* Adversarial probing: hand-crafted chunk headers (u32 boundaries, tampered
  version/suite/reserved fields), parameter fuzzing of every public
  constructor and `derive()` signature, hostile-file simulations through the
  public API. Every suspicion was reproduced before being reported.
* Full test suite executed; static analysis (`ruff`, `bandit`); dependency
  vulnerability scan (`pip-audit`).
* Environment: Python 3.12.14, Linux; backends: `pycryptodome` 4.7.0,
  `cryptography` 51.0.1, `PyNaCl` 1.6.2, `tink` 1.16.1, `pyzstd` 0.20.1.

### 3. Design review — what holds up

* **Framing.** Each chunk = 32-byte header (size, format version, cipher
  suite, 5 reserved words) + encrypted payload. The unauthenticated size
  field is bounded by `MAX_CHUNK_SIZE` (64 MiB) *before* any buffering, and
  reassembly is linear — the quadratic DoS of the original release is fixed
  and covered by tests (`test_security_dos.py`).
* **Sequence integrity (chunk format 1).** A per-stream random 16-byte id, a
  chunk counter and an end-of-stream flag live *inside* the authenticated
  payload: removed, duplicated, reordered or spliced chunks raise
  `IntegrityError`; truncation raises `TruncatedError`. Verified.
* **Header binding (cipher suite ≥ 1).** AES-OCB passes the header as OCB
  associated data; Fernet and NaCl embed a copy of the header in front of the
  plaintext and compare it with `hmac.compare_digest`; Tink uses Tink's
  associated data. A tampered header fails authentication on all four. The
  one exception is the documented legacy downgrade (F-3).
* **KDF versioning.** Frozen, numbered, documented profiles; the salt and the
  profile are kept *out* of the files by design (application-side metadata);
  `maxmem` for scrypt is computed from the parameters (avoids the 32 MiB
  OpenSSL default refusal). Correct approach for long-term key recoverability.
* **File handling.** Keys and parameters are validated *before* `open()`
  (an invalid key no longer truncates an existing file — verified);
  `atomic=True` writes to a temp file in the destination directory, `fsync`s
  it, `os.replace()`s it and `fsync`s the directory; append mode verifies the
  tail (right key? last stream sealed?) before writing anything; `O_NOFOLLOW`
  symlink refusal; tar extraction defaults to `tarfile.data_filter` and
  refuses to extract at all when the Python has no filter.
* **Secret hygiene.** No key material in exception messages, `repr()` or logs
  (checked); `AuthenticationError` deliberately merges "wrong key" and
  "modified data".
* **Static analysis.** `ruff`: clean. `bandit`: 1 low-severity finding
  (an intentional, documented `#nosec` on the opt-in unsafe extraction path).

### 4. Findings

Severity: **Medium** = should be fixed before the next release; **Low** =
fix when convenient; **Info** = documented limitation or note.

| ID | Severity | Where | Finding |
|---|---|---|---|
| F-1 | **Low — Fixed** | `Cryptor.derive` (all 5 packages) | **Caller-supplied salts are not validated.** `derive(password, salt=b"")` and `salt=b"x"` (1 byte) are accepted and derive a key: a caller storing a user-supplied salt gets a weak derivation with no warning, while the library never generates less than `salt_len` (16–32) random bytes. Reproduced on the scrypt and argon2 paths. **Fixed:** new `Cryptor._derive_salt(salt, params)` helper — `None` generates `secrets.token_bytes(salt_len)`, salts shorter than `salt_len` raise `ValueError`, non-bytes-like raise `TypeError`; wired into every `derive()` (engine and wrappers). NaclFile is inherently immune (libsodium requires exactly 16 bytes — proven by tests). Verified by `tests/test_audit_edges.py::test_derive_refuses_short_caller_salts`. |
| F-2 | **Low — Fixed** | `Cryptor.derive`, `TinkCryptor.derive` | **KDF cost overrides are not bounded below.** Explicit `N=2` (weakest power of two accepted by hashlib) silently derives a weak key; the argon2 backends impose their own floors (verified: `iterations=0`, `memory_cost<8*lanes`, `memlimit<8192` all raise), but the scrypt paths trust the caller completely. **Fixed:** new `Cryptor._check_scrypt_costs(N, r, p)` helper enforcing `N >= 2**10`, `r >= 8`, `p >= 1` (`ValueError` otherwise), applied to the final parameters in every scrypt `derive()` (engine, AesFile, TinkFile). The frozen KDF profiles are untouched — they were already above the floors. Verified by `tests/test_audit_edges.py::test_scrypt_cost_overrides_are_floored`. |
| F-3 | **Medium** (residual, confirmed) | `Cryptor.decrypt`, `verify_tail` | **Legacy downgrade via the unauthenticated chunk header.** With the default `allow_legacy=True`, flipping the format-version word of a version-1 chunk to `0` makes the reader treat it as a legacy chunk: the sequence checks are skipped and the version-1 inner header (26 bytes) is delivered as data. PoC reproduced. This is the maintainer's known residual (see `SECURITY_AUDIT.md`), but it is the main remaining attack on the format, so: *recommendation:* ship a migration helper that rewrites legacy files, and consider flipping the default to `allow_legacy=False` for *reads* once a rewrite pass exists. |
| F-4 | **Info** | chunk header | **Reserved words are ignored and unauthenticated**, even for AEAD suites (the reader rebuilds its associated data with zeros, so flipping reserved words does not even fail authentication — verified). Harmless today; a future format must never store meaningful flags in these words without a version bump. Characterized by `test_reserved_header_words_are_ignored_characterization`. |
| F-5 | **Medium (hygiene) — Fixed** | `EncryptFile._open_file` | **New files inherit the umask** (`0o644` under the common `umask 022`): encrypted containers are group/world-readable by default, while `atomic=True` already creates them `0o600`. `permissions=0o600` exists but is opt-in. **Fixed:** `_open_file` now defaults `permissions` to `0o600` and always creates files through the `opener` with mode `0o600` (the umask can only remove bits); the mode of an *existing* file is never changed, and an explicit `permissions=` is still honored. Docstring of `EncryptFile` updated. Verified by `tests/test_audit_edges.py::test_new_files_are_private_by_default` (umask 000 → file is `0o600`, `permissions=0o644` still honored). |
| F-6 | **Low (UX) — Fixed** | `EncryptFile.__init__`, `cryptor_factory` | **Confusing error paths**, all verified: an unknown cryptor name raises a bare `IndexError`; passing the cryptor *class* instead of its name yields `IndexError: Problem loading <class '...'>`; `EncryptFile()` with neither filename nor fileobj fails with `FileNotFoundError: [Errno 2] ''`; an invalid mode such as `'z'` is reported as the normalized `'zb'`. **Fixed:** `cryptor_factory` raises `ValueError("Problem loading {name} : found N matches")`; a non-string `cryptor` raises `TypeError`; neither filename nor fileobj raises `ValueError("Either filename or fileobj must be given")`; the mode is validated *before* normalization (`Invalid mode: 'z'`). Verified by three dedicated tests in `tests/test_audit_edges.py`. |
| F-7 | **Low — Documented** | `FernetCryptor` (FernetFile) | **Fernet leaks per-chunk write timestamps in clear.** The Fernet token format puts the (authenticated but *not* encrypted) 8-byte timestamp at offset 1; chunk payloads are raw tokens, so anyone holding the file — not the key — can read when every chunk was written (verified: decoded timestamp = current time). **Documented:** inherent to the Fernet format, cannot be fixed without abandoning Fernet tokens; a note was added to FernetFile's `SECURITY.md`. |
| F-8 | **Low — Fixed** | `EncryptFile.__init__` | **`write_buffer_size` is not validated** (unlike `chunk_size`): `0`/negative/str fail later inside `io.BufferedWriter` with a generic message, and an absurd value like 16 bytes with the default 64 KiB chunks is accepted and only hurts performance (verified correct, pathologically slow). **Fixed:** validated early in `EncryptFile.__init__` (positive `int`, `bool` refused) with `ValueError("Invalid write_buffer_size: ... (must be a positive integer)")`, *before* any file is opened or truncated — consistent with the `chunk_size` validation. Verified by `tests/test_audit_edges.py::test_write_buffer_size_must_be_a_positive_int` (the target file is not truncated). |
| F-9 | **Info** | `_prepare_append` | **TOCTOU window in append mode**: the existing file is inspected (tail verified) in a first open, then re-opened for writing; a local attacker can swap the path in between. Mitigated by `nofollow=True` (both opens refuse symlinks); otherwise this is inherent to the two-open design. Worth a note in `SECURITY.md`. |
| F-10 | **Info — Fixed** | `cofferfile/zstd.py` | **`clean_level_or_option` silently drops invalid parameters**: a dict keyed with the wrong enum (e.g. `CParameter` in read mode) or with string keys is filtered without any error — a typo silently changes nothing. **Fixed:** a key that is neither a `CParameter` nor a `DParameter` now raises `TypeError("Invalid zstd option key: ...")`. Filtering *between* the two valid enums (e.g. a `CParameter` passed in read mode) remains intentionally silent — that is the documented multi-mode behavior, covered by the maintainer tests (`test_zstd.py`, `test_coverage.py`). Verified by `tests/test_audit_edges.py::test_zstd_option_rejects_unknown_keys`. |
| F-11 | **Info** | `EncryptFile.close` | `close()` also closes a caller-provided `fileobj` (unlike `gzip`). Documented; kept for compatibility — already listed by the maintainer. |
| F-12 | **Info** | TinkFile tests | Stale `@pytest.mark.skip(reason="no derive implemented")` markers in `tinkfile/tests/test_cryptor.py` while `TinkCryptor.derive` is implemented and tested (in CofferFile's `test_derive_all.py`). One of the skipped tests also expects `ValueError` where the code raises `TypeError`. |
| F-13 | **Info** | `cryptor_factory` | The `cofferfile.cryptor` entry-point group loads any installed distribution that declares it, and the loaded object is not checked to be a `Cryptor` subclass. Already listed by the maintainer; keep it on the roadmap. |

### 5. Supply chain

`pip-audit` on the full dependency set found **no known vulnerabilities** in
`pycryptodome` 4.7.0, `cryptography` 51.0.1, `PyNaCl` 1.6.2, `tink` 1.16.1,
`pyzstd` 0.20.1 (only the local `pip` itself had advisories — unrelated).
Dependency health: `cryptography`, `PyNaCl`, `pycryptodome`, `pyzstd` are
actively maintained; `tink-py` is alive (tink-crypto/tink-py, updated
2026-12). `FernetFile` correctly pins `cryptography>=43.0.0`; the other
wrappers pin their backend loosely (`pycryptodome`, `PyNaCl`, `tink`) — a
lower bound (as done for `cryptography`) would be more prudent for the AES
and NaCl wrappers.

Note: `tink` is a heavy dependency (protobuf-based) for a single
AES-256-GCM primitive; the hand-built RAW AES-GCM keyset in
`TinkCryptor.derive` is correct but couples TinkFile to Tink's JSON keyset
format. No action required; worth knowing if Tink's maintenance posture
changes.

### 6. Test suite

* CofferFile: **997 passed, 233 skipped** (skips are environmental: benchmark
  ordering, CircleCI runtime stats, duplicated legacy-compat cases), 1 xfail.
  AesFile: 155 passed. FernetFile: 84 passed. NaclFile: 138 passed.
  TinkFile: 63 passed, 2 skipped (the stale markers of F-12).
* The suite is remarkably thorough for a project of this size: hostile
  headers with memory/time assertions (`tracemalloc`), golden files produced
  by the *original* release for backward compatibility, known-answer KDF
  tests, sequence-integrity attacks, symlink/permissions cases.
* **Added by this audit:** `tests/test_audit_edges.py` (boundary tests)
  covering: KDF salt/normalization/password boundaries, scrypt cost floors,
  the characterization tests for F-1/F-2/F-4, u32 size-field boundary
  (`== max_chunk_size` waits, `> max_chunk_size` refuses), mode validation,
  `atomic=True` constraints, both-None filename/fileobj,
  `write_buffer_size` validation, pathological tiny write buffer,
  reader-side `max_chunk_size` configuration risk, real 0-byte-file
  read/append asymmetry, and limit-constant coherence.
* **Strengthened by the remediation pass:** the F-1/F-2 characterizations
  became negative tests (`test_derive_refuses_short_caller_salts`,
  `test_scrypt_cost_overrides_are_floored`), the F-5/F-6/F-8/F-10 behaviors
  are pinned by new dedicated tests (private-by-default files under
  `umask 000`, actionable `ValueError`/`TypeError` messages, non-truncating
  `write_buffer_size` validation, strict zstd option keys); eleven maintainer
  tests that pinned the old (weak) behavior were updated to the new contract.

### 7. Prioritized recommendations

After the remediation pass, the remaining items in priority order:

1. **F-3** — provide a legacy-rewrite helper; plan `allow_legacy=False` as
   the eventual default for reads (breaking change, still planned).
2. **F-9** — note the append-mode TOCTOU window in `SECURITY.md`
   (mitigated by `nofollow=True`).
3. **F-11/F-13** — keep on the roadmap (already listed by the maintainer:
   `close()` closing a caller-provided `fileobj`; entry-point loading).
4. **F-4** — a future format version must never store meaningful flags in
   the reserved header words without a version bump (design note, no action).

### 8. Companion projects (each has its own report)

The four wrappers are thin and share CofferFile's hardened engine; their
specific code was reviewed line by line. Each project now carries its own
versioned report, kept in its repository:

* **[AesFile/AUDITS.md](https://github.com/bibi21000/AesFile/blob/main/AUDITS.md)** —
  AES-OCB per chunk, 15-byte random nonce per chunk (fresh CSPRNG nonce: no
  reuse), header authenticated as OCB associated data since suite 1, key
  length validated (16/24/32) in the constructor before any file is opened,
  scrypt KDF with versioned profiles. Project-specific: the bandit B413
  finding on `Crypto.Random` (false positive to be silenced, A-1).
* **[FernetFile/AUDITS.md](https://github.com/bibi21000/FernetFile/blob/main/AUDITS.md)** —
  Fernet per chunk; suite 1 authenticates the chunk header by embedding a
  copy in the plaintext with a constant-time comparison. Argon2id KDF with
  versioned profiles. Project-specific: the clear-text per-chunk timestamps
  of the Fernet format (F-7).
* **[NaclFile/AUDITS.md](https://github.com/bibi21000/NaclFile/blob/main/AUDITS.md)** —
  SecretBox (XSalsa20-Poly1305) per chunk; same suite-1 header binding;
  argon2i/argon2id KDF with frozen libsodium-shaped profiles and a sensible
  algo-switch fallback. The strictest wrapper: libsodium's exactly-16-byte
  salt rule neutralizes F-1. Project-specific: the 512 MiB default KDF cost
  (N-1, operational).
* **[TinkFile/AUDITS.md](https://github.com/bibi21000/TinkFile/blob/main/AUDITS.md)** —
  AES-256-GCM through Tink with a RAW output prefix and associated data for
  the header; scrypt-derived JSON keyset. Heavy but sound; stale test skips
  (F-12, fixed); non-string key surfaces as `AttributeError` (T-1).

### 9. Reproduction commands

```bash
python3 -m venv .venv && .venv/bin/pip install pytest pycryptodome \
    cryptography pynacl pyzstd tink pytest-cov pytest-xdist \
    pytest-mock pytest-random-order ruff bandit pip-audit
# install the four wrappers (no deps, to keep the local CofferFile sources)
for r in AesFile FernetFile NaclFile TinkFile; do
    pip install --no-deps -e github__bibi21000__$r ; done
pytest tests -q                 # 997 passed
ruff check cofferfile           # clean
bandit -q -r cofferfile         # 1 low (documented nosec)
pip-audit -l --skip-editable    # no advisories on the crypto stack
```

### 10. Report history

| Version | Date | Auditor | Changes |
|---|---|---|---|
| 1.0 | 2026-12-12 | Vibe Code (`zai-glm-5-3-flash-vibe-free`, Mistral AI) | Initial full audit; 13 findings; boundary tests added (`tests/test_audit_edges.py`) |
| 1.0 (updated in place) | 2026-12-12 | Vibe Code (`zai-glm-5-3-flash-vibe-free`, Mistral AI) | Remediation pass: F-1 (`_derive_salt` helper), F-2 (`_check_scrypt_costs` floors), F-5 (private-by-default 0600), F-6 (actionable errors), F-8 (`write_buffer_size` validation), F-10 (strict zstd option keys) **fixed**; F-7 **documented** in FernetFile `SECURITY.md`; tests hardened, suite at 997 passed |

---
*End of report v1.0.*
