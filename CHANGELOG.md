# Change Log

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](http://keepachangelog.com/)
and this project adheres to [Semantic Versioning](http://semver.org/).

## [Unreleased]


## [3.0.1] - 2027/01/02

 - Publish coffer-tests on pypi


## [3.0.0] - 2027/01/01

Major release: see [UPGRADING.md](UPGRADING.md#upgrading-from-210-to-30). The cipher suites and the key
derivation profiles do not change.

### Breaking

- Chunk format 2 is written: appended sessions are chained and can no longer be removed from the start or the
  middle, reordered, replayed or spliced. 2.x can not read it. Format 1 stays readable.
- Appending: the file must be readable and in the same format family; an appender locks it (POSIX).
- `allow_legacy` defaults to `False`.
- `close()` no longer closes a file object given by the caller.
- `nofollow` defaults to `True` when writing (`False` for reading and with `atomic=True`).
- `derive()` refuses a cost above `KdfProfiles.MAX_KDF_COST`.

### Added

- `anchor` argument and property, `context` argument, `streams` property.
- `cofferf` command: `info`, and `convert` from 1.x / 2.x (and legacy) files to format 2.
- `cofferfile.zstd.ZstdCofferFile`, `cofferfile.tar.TarCofferFile` (with `'a'` by rewriting),
  `cofferfile.HeaderCopyCryptor`: the code the cipher packages duplicated.

### Removed

- Python 3.9 and 3.10, and the `importlib_metadata` dependency.

### Fixed

- A reader keeps a copy of a `bytearray` / `memoryview` argument: wiping the key after opening no longer
  breaks a later rewind, `seek()` or `verify()` (audit v9-C-1).
- A huge `write_buffer_size` fails before the file is opened, it no longer empties it (v9-C-2).
- `repr()` of a closed `EncryptFile` (v9-C-3).
- An exception in the `with` block of a `tarfile.TarFile` built on `AbortOnErrorMixin` closes the encrypted
  file and removes the atomic temporary file (v9-C-4).
- `ZstdTarFile` in `'a'` mode is refused before an empty file is created (v9-C-5).
- A rewind goes back to where the data starts in the file object, not to offset 0 (v8-C-11).

### Changed

- After an error of the cipher or of the chunk sequence, every later read raises `IntegrityError` until
  a rewind (v6-C-14).
- `derive()` refuses `key_len` below 16 unless `allow_weak=True` (v8-C-9).
- A `mode` with unknown or repeated characters, or two of `r`, `w`, `a`, `x`, raises `ValueError` with a
  file object too (v8-C-13).
- A float equal to a KDF profile number (`2.0`) raises `TypeError` (v6-C-13).

### Added

- `cofferfile.MIN_KEY_LEN`; `zstd` extra (`pip install cofferfile[zstd]`), named by the error raised when
  `pyzstd` is missing (v6-C-11).

### Tests

- `tests/test_audit_v9_fixes.py`.

- `cofferfile-tests` holds golden files of the format 2.
- `cofferfile-tests` also checks limits, `cofferf convert` and the derived keys.
- New development package `cofferfile-tests`: the contract and backward compatibility tests shared by the
  cipher packages, with the golden files, now including those of 2.1.0.
- Fixed: in text mode, a `close()` whose flush failed or was interrupted sealed the partial data
  (and, with `atomic=True`, replaced the previous file). The file is now aborted.

### Security

- **v11-C-1 fixed**: `_lock_for_append` now raises on unexpected `OSError` instead of silently
  returning `None`. Only `ENOSYS`/`EOPNOTSUPP` (file system without locking) returns `None`.
  This closes a silent lock bypass that could allow concurrent appenders on file systems
  where locking fails for unexpected reasons.
- **v11-C-2 fixed**: Atomic write temporary file names now use 12 random characters instead
  of 8, increasing the entropy of the name space.
- Added 21 perverse boundary tests in `tests/test_perverse_v11.py` covering header attacks,
  stream manipulation, KDF cost limits, and format info edge cases.
- Added security audit report v11.0 to `AUDITS.md`.


## [2.1.0] - 2026/12/27

No change of the file format, of the cipher suites or of the key derivation profiles. A minor version and
not a patch: some behaviours change, see **Changed** and [UPGRADING.md](UPGRADING.md#upgrading-from-202-to-210).

### Fixed

- **`allow_legacy` must be a `bool`** (audit v7-C-1). A value such as `"false"` was truthy and left the
  reading of legacy files enabled. `EncryptFile` and `Cryptor` now raise `TypeError` for anything which is not
  `True` or `False` (`0`, `1` and `None` included).
- **`atomic=True` no longer replaces the destination when closing the temporary file fails** (audit v7-C-2).
- **A failed write no longer produces a sealed, unreadable file** (audit v8-C-1). After a `write()` or
  `flush()` whose output failed, `close()` added the end-of-stream marker and reported success; with
  `atomic=True` the previous version was destroyed. The writer now refuses later writes, is not sealed nor
  committed, and `close()` raises `OSError` (unless `abort()` was called).
- **Invalid `encoding`, `errors` or `newline` types are refused before the file is opened** (audit v8-C-2):
  with `atomic=True` the destination was replaced by an empty file.
- **`UnpatchedTarfileWarning` covers the 2026 `tarfile` bypasses** (audit v8-C-4): it is now emitted before
  Python 3.10.22, 3.11.17, 3.12.15, 3.13.16 and 3.14.9, and on **every Python 3.9**, which has no upstream fix.
- **An `OSError` raised by a cipher no longer ends a read silently** (audit v8-C-5).
- **A non-blocking source with no data yet is no longer taken for the end of the file** (audit v8-C-6): reads
  return what they have, or raise `BlockingIOError`; `verify()` and `seek()` raise it too.
- **`allow_weak=` and `unsafe=` must be `True` or `False`** (audit v8-C-7): `TypeError` otherwise.
- **`atomic=True` over a symbolic link no longer copies the mode of its target**, and set-id and sticky bits
  of a replaced file are no longer copied (audit v8-C-8).
- **A file object which is false** (`__len__() == 0`, `__bool__()`) **is closed like any other** (audit v8-C-10).
- **`read_format_info()` refuses non-zero reserved words**, as the reader does (audit v8-C-12).
- **A writer which is never closed is no longer sealed** by the garbage collector (audit v8-C-3): it is
  aborted and a `ResourceWarning` is emitted.

### Changed

- **Always close a writer** (`with` or `close()`). Code which relied on the garbage collector to close it now
  gets a truncated file, or no file at all with `atomic=True`.

### Tests

- `tests/test_gpt6_boundaries.py` (audit v7.0) and `tests/test_audit_v8_perverse.py` (audit v8.0): boundary
  and fault-injection tests. Open findings are `xfail(strict=True)`.

### Documentation

- Audit reports v7.0 and v8.0 in `AUDITS.md`.
- **Corrected the Python versions needed to extract an untrusted tar archive** (audit v8-C-4): the versions
  given until now are vulnerable to bypasses published in 2026.
- `SECURITY.md`: known issues of the writer, limits of the append mode.

### Known issues (not fixed in this release, see `AUDITS.md` and `SECURITY.md`)

- With `aesfile` 2.0.0 and the released versions of `fernetfile`, `naclfile` and `tinkfile`, a bad zstd or tar option can still
  empty an existing file (v8-C-2): the fix belongs to those packages. The `zstd` layer of `tinkfile` 1.0.1 still seals partial data.

## [2.0.2] - 2026/12/19

No change of the file format, of the cipher suites or of the key derivation profiles: files and keys
written by 2.0.0 and 2.0.1 are read as before, and the files written by 2.0.2 are read by 2.0.0 and 2.0.1.

### Fixed

- **The reader decrypted faster than it was read** (audit v5-2). `DecryptReader.read(size)` pulled a block of
  ciphertext at every call, even when plaintext was already decrypted and waiting. With a `size` smaller than a
  block (the 8 KiB of `io.BufferedReader`, `io.TextIOWrapper`, `readline()`...) the plaintext piled up to the size
  of the file (memory proportional to the file instead of to a chunk) and the surplus, a `bytes` sliced again at
  each call, made the time quadratic for big chunks. The plaintext which is waiting is now delivered before more
  ciphertext is read, and kept in a `bytearray` (consuming its beginning is O(1)).
- `seek()` in read mode (and the first `seek()` from the end, which reads the whole file to learn its size) skips
  by blocks of 1 MiB (`SEEK_BLOCK_SIZE`) instead of 8 KiB.
- **`permissions` is validated** (audit v5-4), before anything is opened or truncated, in every mode and with
  `atomic=True`. `permissions=-1` used to create the file with the mode `0o7777`, the set-id and sticky bits were
  accepted, and a `str` failed late. Anything but `None` or an `int` from `0` to `0o777` (a `bool` included) raises
  `ValueError`.

- **The reserved header words (3 to 7) are refused when they are not 0** (audit v6-C-10). They were ignored
  with every cipher (no cipher authenticates them), so about 20 bytes per chunk were malleable, and a future
  release giving them a meaning would have been silently misread. `Cryptor.decrypt()` and `verify_tail()`
  (append mode) now raise `UnsupportedVersionError`. No release ever wrote anything but 0 there, so no existing
  file is affected. `decode_meta()` is unchanged.

- **A short write on the output is no longer lost** (audit v6-C-5). `fileobj.write()` of a raw object (pipe,
  socket, `io.RawIOBase`, non-blocking stream) may accept fewer bytes than given; the engine ignored the count and
  dropped the rest silently. Data, `flush()` and the end-of-stream chunk now loop until everything is written; a
  `write()` which takes nothing (`0` or a negative number) raises `OSError` instead of looping for ever, and one
  which returns `None` is taken as having written everything.
- **`atomic=True` applies the umask like a plain write** (audit v6-C-6). With `permissions=0o666` and `umask 077`
  a plain write created `0o600` but an atomic write `0o666` (the temporary file was `chmod`ed). The temporary file is
  now created directly with the requested mode (`0o600` by default), so the kernel applies the umask, and is never
  widened afterwards. Its name is still `.coffer-XXXXXXXX.tmp`, drawn with `secrets`; a name already taken is
  retried. A replaced file still keeps its own permission bits when `permissions` is not given.

- **`atomic=True` no longer replaces a FIFO, a device or a socket** (audit v6-C-7). Only symbolic links were
  considered: a FIFO was unlinked and replaced by a regular file. The destination, when it exists, must now be a
  regular file (a link to one is fine, as before), otherwise `OSError(EINVAL)` is raised when the file is opened,
  before anything is created. Without `atomic`, writing to a FIFO is unchanged.
- **`tell()` works on a non-seekable source in read mode** (audit v6-C-8): a pipe or a socket raised
  `io.UnsupportedOperation` (`gzip.GzipFile.tell()` works). It returns the number of bytes read so far.
- **`ZstdTarFile` accepts an integer `level_or_option`** (audit v6-C-9), as `pyzstd.ZstdFile` does:
  `ZstdTarFile(name, "w", level_or_option=3)` raised `TypeError`. When reading, an integer is ignored (as the
  compression options of a dict already were); a `bool`, a `str`, a `float`... raises `TypeError`.
- **A boolean is refused as a KDF profile** (audit v6-C-13): `profile=True` selected profile 1, the weakest one,
  because `True == 1`. `KdfProfiles.params()` (so `kdf_params()` and `derive()`) raises `TypeError`.

### Changed

- `Cryptor.unsent_data` (the plaintext already decrypted and not yet delivered) is a `bytearray`, it was a `bytes`.
  It only matters to code which reads this attribute of a decryptor: `Cryptor.decrypt()` still returns `bytes`.
- New constant `cofferfile.SEEK_BLOCK_SIZE` (1 MiB).

### Documentation

- FORMAT.md: the bytes are unchanged; it now says which cipher packages write suite 1 (the published `tinkfile` 1.0.1 still
  writes suite 0) and that the reserved header words are refused when not 0 (2.0.2 and later).
- UPGRADING.md has an *Upgrading from 2.0.0 or 2.0.1 to 2.0.2* section; SECURITY.md documents the validation of
  `permissions`, the memory a reader needs and the audit reports; README.md links to AUDITS.md.
- AUDITS.md: report v6.0 (2026-12-19, Claude Sonnet 5.5), in first position. `tests/test_audit_v6_boundaries.py`
  adds its boundary tests; the findings which are still open are pinned by `xfail(strict=True)` tests.

### Development

- The audit of the dependencies (`pip-audit`) moved from CircleCI to a GitHub Actions workflow
  (`.github/workflows/pip-audit.yml`: Python 3.9 to 3.14, every push, pull request and week, actions pinned by
  commit SHA).
- New tests: `tests/test_read_streaming.py` and `tests/test_permissions_validation.py`.


## [2.0.1] - 2026/12/17

### Changed

- Update publish to pypi process


## [2.0.0] - 2026/12/16

### Added

- Cipher suite 1: the header of every chunk (format and suite words) is authenticated by aes, fernet, nacl and tink. See FORMAT.md.
- New options of `open()` and of the constructors: `atomic` (writes a `.coffer-XXXXXXXX.tmp` file in the destination directory, renamed when the file is closed; a destination which is a directory raises `IsADirectoryError` when the file is opened), `verify_append` (default `True`), `permissions` and `nofollow`.
- `AuthenticationError`, `UnsafeExtractionError`, `authentication_error()`, `SafeExtractionMixin` and `AbortOnErrorMixin`.
- Golden files written by the published 1.0.x and by 2.0 (`tests/fixtures/release_1x`, `release_2_0`), and their tests.
- `Cryptor.kdf_floors()`, `derive(allow_weak=...)` and `derive(normalize=...)` (Unicode normalization form applied to a `str` password before it is encoded; off by default, so no key changes); `UnpatchedTarfileWarning`, emitted when the tar classes extract on a Python whose extraction filters are bypassable (finding v2-C-12: before 3.9.23, 3.10.18, 3.11.13, 3.12.11 and 3.13.4).
- `SECURITY.md` (supported versions, private reporting of vulnerabilities, what is and is not protected).

### Changed

- **Files written by 2.0 can not be read by 1.0.x** (`UnsupportedVersionError: Unsupported cipher suite 1`): cipher suite 1 is written by default. 2.0 reads every file written by 1.0.x and by the original release. Appending with 2.0 to a 1.0.x file makes it unreadable by 1.0.x. Upgrade the readers first: look at UPGRADING.md.
- New files are created with mode 0600 whatever the umask (use `permissions=` for another mode). Existing files are never touched.
- `derive()` validates its inputs: a salt must be bytes-like and at least `salt_len` bytes, an empty password is refused (`ValueError`), and explicit cost overrides are floored (see below). Keys derived with the default or the frozen profiles are unchanged.
- A wrong key or modified data raises `AuthenticationError`, which is also an instance of the error of the crypto backend (existing `except` clauses still work).
- An exception leaving the `with` block of a writer aborts the file: a reader reports it as truncated (`TruncatedError`) instead of accepting a partial file.
- An unknown cryptor name raises `ValueError` (was `IndexError`), a cryptor given as a class `TypeError`, no filename and no fileobj `ValueError`; `write_buffer_size` is validated before the file is opened.
- Invalid zstd option keys raise `TypeError` (they were silently dropped).
- The `tar` classes of AesFile, FernetFile and TinkFile honour `chunk_size` (it was replaced by the default; NaclFile already did).
- Explicit KDF cost overrides of `derive()` below the weakest frozen profile of the cipher are refused (finding v2-C-3): scrypt `N >= 2**14`, argon2id `memory_cost >= 64 MiB`, NaCl `ops >= 3` and `mem >= 256 MiB`. `allow_weak=True` accepts them and gives the same key. The profiles are untouched.
- `EncryptFile.cryptor_factory()` raises `TypeError` for an entry point which is not a subclass of `Cryptor` (finding F-13).

### Fixed

- `seek()` in write mode returned a stale position: after `f.seek(10)` it returned the number of bytes already flushed, while `tell()` said 10 (finding v2-C-10). It returns the new position. The data written was always correct.

### Documentation

- FORMAT.md rewritten (suite 1, layout of every cipher; the layout of NaCl was wrong), UPGRADING.md has a 1.0.x to 2.0 section; the dangling references to `docs/` are removed.


## [1.0.1] - 2026/12/07

### Changed

- pypi duplicate


## [1.0.0] - 2026/12/06

### Added

- Add support for python 3.13 and 3.14

### Changed

- Use new file format (Can break your old crypted files. Look at UPGRADING.md and test it)


## [0.0.8] - 2025/03/08

### Added

### Changed

 - Use scrypt in derivation function (experimental)

### Removed


## [0.0.8] - 2025/02/24

### Added

 - Add benchmark for Tink

### Changed

### Removed


## [0.0.7] - 2025/02/20

### Changed

 - Update key derivation function (experimental)


## [0.0.6] - 2025/02/20

### Added

 - Add key derivation function (experimental)


## [0.0.5] - 2025/02/20

### Changed

- Lazy loader for entrypoints
- Move AES to a separate package


## [0.0.2] - 2025/02/15

### Added

- Add function to clean pystd options

### Changed

### Removed


## [0.0.2] - 2025/02/13

### Added

- Add DummyFile test helper
- Add new targets in benchmarks.

### Changed

- Fix bug in decrypting small files with big meta
- Allow change of container class


## [0.0.1] - 2025/02/11

### Added

- Initial release
- Splitted from FernetFile
