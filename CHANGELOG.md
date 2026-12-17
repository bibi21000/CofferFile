# Change Log

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](http://keepachangelog.com/)
and this project adheres to [Semantic Versioning](http://semver.org/).

## [Unreleased]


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
