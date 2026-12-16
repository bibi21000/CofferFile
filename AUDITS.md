# AUDITS — Security & Robustness audit reports for CofferFile

This file accumulates the security and robustness audits of the CofferFile family
of libraries (CofferFile, AesFile, FernetFile, NaclFile, TinkFile). Reports are
versioned and dated; **the newest report comes first** and older ones are kept
unmodified below it, so that reports from different auditors can be archived and
compared over time.

Each project of the family carries its own reports:
[AesFile](https://github.com/bibi21000/AesFile/blob/main/AUDITS.md) · [FernetFile](https://github.com/bibi21000/FernetFile/blob/main/AUDITS.md) · [NaclFile](https://github.com/bibi21000/NaclFile/blob/main/AUDITS.md) · [TinkFile](https://github.com/bibi21000/TinkFile/blob/main/AUDITS.md).
Findings of the shared engine that also apply to a wrapper are referenced across
reports by the engine's finding IDs (`F-n` for report v1.0, `v2-C-n` for report v2.0).

| Report | Date | Auditor | Agent / version |
|---|---|---|---|
| **v4.0** (below, first) | 2026-12-15 | Google | Gemini 4 Hydrogen |
| v3.0 | 2026-12-12 | OpenAI | GPT-6 (ChatGPT) |
| v2.0 | 2026-12-12 | Claude (Anthropic) | Claude Sonnet 5.5 |
| v1.0 | 2026-12-12 | Vibe Code (Mistral AI) | zai-glm-5-3-flash-vibe-free |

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
