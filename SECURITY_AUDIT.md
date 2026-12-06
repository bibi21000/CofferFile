# Security audit

Scope: `cofferfile`, `aesfile`, `fernetfile`, `naclfile`, `tinkfile` (sources
only). Method: full read, then reproduction of every suspicion with a script
before fixing it. Threat model: an attacker who can **modify or provide** an
encrypted file without knowing the key, or influence the parameters of a call.
Tested with Python 3.13.

## Fixed

| Severity | Problem (reproduced) | Fix | Tests |
|----------|----------------------|-----|-------|
| High | `open(path, "wb", invalid_key)` **truncated the existing file** (opened before the key was checked). | Key and parameters validated before the file is opened. | `test_security_files.py` |
| High | **Chunks were not authenticated as a sequence**: truncation at a chunk boundary, removal, reordering, duplication and splicing from another file were undetected (all four ciphers). | Chunk format 1: stream id, counter and end-of-stream flag inside the authenticated payload. Old files stay readable. See [FORMAT.md](FORMAT.md). | `test_sequence_integrity.py` |
| High | **DoS when reading**: the unauthenticated size field could announce 4 GiB; the reader buffered and recopied it at every read (quadratic: 80 MiB took 22 s). | `MAX_CHUNK_SIZE` limit (64 MiB, immediate `ValueError`) and linear reassembly. | `test_security_dos.py` |
| Medium | Weak password derivation: scrypt N=2^14 (tink), Argon2id 1 pass (fernet), inconsistent defaults between ciphers. | Versioned, frozen KDF profiles; stronger default; old keys reachable with `profile=`. See [UPGRADING.md](UPGRADING.md). | `test_kdf.py` |
| Medium | `chunk_size=0` or negative: nothing written, no error (silent data loss). | `chunk_size` validated. | `test_security_dos.py` |
| Medium | AES key length checked only at the first chunk (after the file was opened). | Checked in `AesCryptor.__init__`; the key is never echoed. | `test_security_files.py` |
| Medium | Writing empty content produced a 0 byte file that could not be read back. | An end-of-stream chunk is always written. A real 0 byte file stays an error. | `test_security_integrity.py` |
| Low | A failing constructor leaked the file (`ResourceWarning`) and left a half-built object (`__del__` raised). | File closed on failure; the caller's file object is never closed. | `test_security_files.py` |
| Low | Untrusted tar extraction: the default filter depends on the Python version (permissive before 3.14 in most versions). | `extraction_filter = tarfile.data_filter` on all `TarFile` classes. | `test_security_tar.py` |
| Perf | `crypt()` concatenated results (quadratic: 64 MiB written at once took 10 s, 0.2 s now). | `list` + `join`. | - |

Backward compatibility is checked by `test_compat_legacy.py`, against golden
files written by the **original release** (every module, plain / zstd / tar),
and by known-answer tests of the keys derived by the original release.

## Remaining limits and suggestions

* Whole streams can be removed or replayed in a file built with the append mode
  (each stream is valid alone). See [FORMAT.md](FORMAT.md#version-1-current).
* The chunk header is unauthenticated, so a reader which accepts legacy chunks
  can be downgraded. Use `allow_legacy=False` once files are rewritten.
* A release without format versions reads a format 1 file **without error but
  with polluted data**: upgrade the readers before the writers
  ([UPGRADING.md](UPGRADING.md#deployment-order-readers-first)).
* Decryption errors of the backends are not unified (`InvalidToken`,
  `CryptoError`, `TinkError`, `ValueError`). A common exception would simplify
  callers; left as is to avoid breaking existing `except` clauses.
* `EncryptFile.close()` also closes the file object given by the caller
  (unlike `gzip`).
* New files get the permissions of the `umask`; `0o600` would be more prudent.
* The decompression of untrusted zstd/tar content is not bounded (decompression
  bomb): bound it in the caller.
* The `cofferfile.cryptor` entry points load any installed package which
  declares them; check that the loaded class is a `Cryptor` subclass.
* The archive contained `__pycache__/*.pyc`: exclude them from the packaging.
