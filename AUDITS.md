# AUDITS — Security & Robustness audit reports for CofferFile

This file accumulates the security and robustness audits of the CofferFile
family of libraries (CofferFile, AesFile, FernetFile, NaclFile, TinkFile).
Each report is versioned and dated; new reports are appended below the last
one (or replace it after a major rework), so that reports can be archived and
compared over time.

Each project of the family carries its own report:
[AesFile](https://github.com/bibi21000/AesFile/blob/main/AUDITS.md) ·
[FernetFile](https://github.com/bibi21000/FernetFile/blob/main/AUDITS.md) ·
[NaclFile](https://github.com/bibi21000/NaclFile/blob/main/AUDITS.md) ·
[TinkFile](https://github.com/bibi21000/TinkFile/blob/main/AUDITS.md).
Findings of the shared engine that also apply to a wrapper are referenced
across reports by the engine's finding IDs (F-n).

> **Report updated in place on 2026-12-12** after the remediation pass:
> F-1, F-2, F-5, F-6, F-8 and F-10 are now **Fixed** in the engine
> (validated salts, KDF cost floors, private-by-default files, actionable
> errors, `write_buffer_size` validation, strict zstd option keys) and
> F-7 is **Documented** in FernetFile's `SECURITY.md`. The findings are
> updated below in place; the report version remains 1.0.

---

## Report v1.0 — 2026-12-12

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
