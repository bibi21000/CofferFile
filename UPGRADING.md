# Upgrading, and evolving the formats

Two audiences:

1. [Application developers](#for-application-developers) who use the library and
   upgrade it.
2. [Maintainers](#for-maintainers) who change the format, a cipher or the key
   derivation, and must keep every old file and key usable.

Three independent things are versioned:

| what                    | where stored            | written by default | read          |
|-------------------------|-------------------------|--------------------|---------------|
| chunk format (integrity of the sequence) | header word 1 of every chunk | `CURRENT_FORMAT_VERSION` (1) | all versions |
| cipher suite (algorithm, nonce layout, header authentication...) | header word 2 of every chunk | `Cryptor.SUITE_VERSION` (1 for aes, fernet, nacl and tink) | all versions |
| key derivation profile  | **nowhere** - your application keeps it | strongest profile | all profiles, `derive(profile=n)` |

---

## For application developers

### What changed

* **Files written now use chunk format 1**: the order of the chunks, their
  number and the end of the file are authenticated. Truncated, reordered,
  duplicated or spliced files raise `IntegrityError` / `TruncatedError`
  instead of being read silently.
* **The header of every chunk is now authenticated** (cipher suite 1, aes,
  fernet, nacl and tink). The header (32 bytes) holds the chunk format version
  and the cipher suite, and used to be readable *and writable* by anybody: a
  chunk of a format 1 file could be relabelled as legacy (format 0), which
  skips every check of the sequence, so chunks could then be removed or
  reordered without error. Now a modified header fails the authentication and
  raises `AuthenticationError`. See [How the header is authenticated](#how-the-header-is-authenticated).
* **Every file written by an older release is still readable**, without any
  change in your code. When you write a file again it uses the new format.
* **`derive()` is stronger by default**, so the same password and salt now give
  a different key. The old keys stay reachable with `profile=`.

### Deployment order: readers first

A release **without** format versions reads a format 1 file *without error*, but
returns polluted data (26 extra bytes per chunk). A release **with** format
versions but without cipher suite 1 refuses the new files with
`UnsupportedVersionError` ("newer release"). So:

1. upgrade every program which **reads** the files;
2. then upgrade the programs which **write** them.

If you can not control the order, keep writing the old format meanwhile:
`open(path, "wb", format_version=0, ...)`, and remove it when every reader is
upgraded. `format_version=0` files have no protection against truncation. To also write
the previous cipher suite, there is no option: upgrade the readers first.

Files written with suite 1 are a little bigger with fernet and nacl (32 bytes per
chunk, the copy of the header, see below); aes and tink have no overhead.

### Keys derived from a password

The salt and the cost parameters are not in the encrypted file. Before the
upgrade, your code probably did:

```python
salt, key = aesfile.AesCryptor.derive(password)        # old default
```

and kept `salt` somewhere. After the upgrade the same call uses the newest
profile and returns **another key**: the old files would not open. Pass the
profile explicitly with the old data, and store it with the salt:

| cipher | profile of the previous release | newest (default) |
|--------|---------------------------------|------------------|
| aes    | 2 (AES-256, scrypt N=2^17). 1 = the very first releases (AES-128, N=2^14) | 3 (N=2^18, 256 MiB) |
| fernet | 1 (Argon2id, 1 pass, 64 MiB)    | 2 (3 passes, 256 MiB) |
| nacl   | 2 (argon2id MODERATE). 1 = the first releases (argon2i) | 3 (argon2id, 8 passes, 512 MiB) |
| tink   | 1 (scrypt N=2^14)               | 2 (N=2^18, 256 MiB) |

```python
# Opening old data
salt = load_salt_from_somewhere()
_, key = aesfile.AesCryptor.derive(password, salt, profile=2)
with aesfile.open(path, "rb", aes_key=key) as f:
    data = f.read()

# Migrating: derive a new key with a new salt, rewrite the file (see below),
# and store the profile with the salt.
salt, new_key = aesfile.AesCryptor.derive(password)          # newest profile
profile = aesfile.AesCryptor.KDF_PROFILES.default
save(salt=salt, profile=profile)
```

`Cryptor.kdf_params(profile)` returns the parameters of a profile, and
`Cryptor.KDF_PROFILES.numbers` lists them. The newest profiles use more memory
(up to 512 MiB for nacl): lower the cost with explicit arguments only if you
must, and then keep the arguments with the salt.

Calls with explicit arguments (`derive(pw, salt, key_len=16, N=2**14)`) give the
same results as before.

### Finding and rewriting the old files

```python
import cofferfile

info = cofferfile.read_format_info(path)      # no key needed, reads headers only
info.format_versions    # e.g. (0,), (1,) or (0, 1) for a legacy file appended to
info.has_legacy         # True: rewrite it
info.is_current         # True: nothing to do
```

Rewrite, streaming (the plaintext is never entirely in memory), with the same
or a new key:

```python
import os, shutil
import aesfile

def rewrite(path, old_key, new_key=None, chunk=1 << 20):
    tmp = path + ".new"
    with aesfile.open(path, "rb", aes_key=old_key) as src, \
         aesfile.open(tmp, "wb", aes_key=new_key or old_key) as dst:
        shutil.copyfileobj(src, dst, chunk)
    os.replace(tmp, path)          # atomic: the old file stays valid until the end
```

The same works with `aesfile.zstd`, `aesfile.tar` (extract and re-add the members),
`fernetfile`, `naclfile`, `tinkfile`.

### How the header is authenticated

| cipher | how | cost |
|--------|-----|------|
| aes (OCB) | the header is the *associated data* of the cipher | none |
| tink (AES-GCM) | the header is added to the associated data (`b"envelope_chunk" + header`) | none |
| fernet | no associated data: a copy of the header is put at the start of the encrypted data, where the HMAC covers it, and the reader compares it with the header found next to the chunk | 32 bytes per chunk |
| nacl (SecretBox) | same as fernet (Poly1305 covers the copy) | 32 bytes per chunk |

The size word of the header is not part of it (it is not known before the data
is encrypted, and a wrong size cuts the chunk at the wrong place, which fails
the authentication anyway).

Files written by the previous releases (suite 0) are still read, but their header
**stays unauthenticated**: for them, the copy of the format version inside the
data (format 1) is the only protection. **Rewrite them** (see above) to get the
protection. A file deliberately written with `format_version=0` is
authenticated too, but has no protection of the sequence.

### Strict mode

Once all your files are rewritten, refuse the legacy format:

```python
aesfile.open(path, "rb", aes_key=key, allow_legacy=False)   # LegacyFormatError on a v0 chunk
```

With suite 1 files, a chunk relabelled as legacy is already refused
(`AuthenticationError`) whatever `allow_legacy` is. The strict mode is still
needed to refuse the files of the previous releases (their header is not
authenticated, see the downgrade attack described in [FORMAT.md](FORMAT.md)) and
the files written on purpose with `format_version=0`.

### New exceptions

All derive from `cofferfile.CofferError`, and also from the builtin exception
raised before (so existing `except ValueError` / `except EOFError` still work):

| exception | also a | raised when |
|-----------|--------|-------------|
| `IntegrityError` | `ValueError` | chunks removed, duplicated, reordered, spliced |
| `TruncatedError` | `IntegrityError`, `EOFError` | the file ends before the end-of-stream chunk |
| `UnsupportedVersionError` | `ValueError` | file written by a **newer** release (unknown format, suite, flags, KDF profile) |
| `LegacyFormatError` | `ValueError` | legacy chunk with `allow_legacy=False` |
| `AuthenticationError` | `IntegrityError`, and the error of the crypto backend | a chunk fails authentication: wrong key, modified data or modified header (the two can not be told apart) |
| `UnsafeExtractionError` | `RuntimeError` | `extract()` / `extractall()` of a tar on a Python without extraction filter (see below) |

The errors of the crypto backends (`InvalidToken`, `CryptoError`, `TinkError`,
`ValueError` of pycryptodome) are wrapped in `AuthenticationError`, which is
**also an instance of the original error** (and its `__cause__`), so an existing
`except InvalidToken` still works.

### Other behaviour changes in this release

* `open(path, "wb", ...)` validates the key and `chunk_size` **before** opening
  (and truncating) the file; `AesCryptor` checks the key length at once.
* `chunk_size` must be a positive integer, at most 32 MiB.
* Encrypted chunks larger than 64 MiB are refused when reading
  (`Cryptor(max_chunk_size=...)` to change the limit of a reader).
* Writing no data now produces a readable file (one end-of-stream chunk).
* `extractall()` of the tar classes uses `tarfile.data_filter` by default; for an
  archive you trust, `extractall(path, filter="fully_trusted")`. On a Python
  without extraction filter (before 3.9.17, 3.10.12, 3.11.4), `extract()` and
  `extractall()` raise `UnsafeExtractionError` unless you pass `unsafe=True`
  for an archive you trust.
* New options of every `open()` and constructor: `atomic=True` (write to a
  temporary file, renamed when closed), `verify_append` (default `True`: check
  the key and the end of the file before appending), `permissions` (mode of the
  created file, for example `0o600`) and `nofollow=True` (refuse a symbolic link).
* An exception leaving a `with` block of a writer aborts the file (no
  end-of-stream chunk), so a reader reports it as truncated instead of
  accepting a partial file.
* The `tar` classes of every cipher now honour `chunk_size` (it was replaced by
  the default).
* `TinkCryptor.derive()` accepts `normalize` and refuses an empty password, like
  the other ciphers.

### Hardening from the security audit of 2026-12

The full report lives in [AUDITS.md](AUDITS.md). None of the changes below
touches the file format or the frozen KDF profiles: old files and old keys
stay readable.

1. **New files default to mode 0600** (finding F-5 — **implemented**). A new
   file used to inherit the process umask, which is usually 0644: encrypted
   data readable by group and others. The default mode of a created file is
   now `0o600`, whatever the umask; pass `permissions=` explicitly if your use
   case really needs group/other access. Existing files are never touched.
2. **`derive()` validates its inputs** (findings F-1 and F-2 —
   **implemented**). A caller-supplied salt must be bytes-like and at least
   `salt_len` bytes long (an empty or too-short salt used to be accepted), and
   the scrypt cost overrides are floored (`N >= 2**10`, `r >= 8`, `p >= 1`):
   `N=2` used to silently derive a weak key. The frozen profiles all sit above
   the floor; the known-answer tests of `tests/test_kdf.py` keep every profile
   stable.
3. **Cleaner error paths** (findings F-6 and F-8 — **implemented**). An
   unknown cryptor name now raises `ValueError` (was a bare `IndexError`), a
   cryptor passed as a class raises `TypeError`, a call with neither filename
   nor fileobj raises `ValueError` (was `FileNotFoundError: ''`), an invalid
   mode is reported as given (`'z'`, not the normalized `'zb'`), and
   `write_buffer_size` is validated **before** the file is opened (it used to
   fail late, after the truncation). Update code which caught `IndexError` or
   `FileNotFoundError` for these cases.
4. **Invalid zstd option keys raise** (finding F-10 — **implemented**). An
   option key which is neither a `CParameter` nor a `DParameter` used to be
   silently dropped (a typo changed nothing); it now raises `TypeError`. The
   per-mode filtering of valid parameters (e.g. `CParameter` in read mode) is
   unchanged and intended.
5. **`allow_legacy=False` will become the default** (finding F-3, the only
   medium-severity attack found — **still planned**). While the default is
   `True`, a file written by a previous release (suite 0, unauthenticated
   header) can be used for a downgrade attack. Before the flip, rewrite your
   legacy files (recipe in
   [Finding and rewriting the old files](#finding-and-rewriting-the-old-files))
   and use [strict mode](#strict-mode); after the flip, pass
   `allow_legacy=True` explicitly where old files must stay readable. Watch
   the release notes: this is the one change which can make a not-yet-rewritten
   file refuse to open.

---

## For maintainers

The golden rule: **never edit or remove something that can already be in a
file or in a key**. Add a new version, make it the default, keep the old one
working, and add the tests below. The tests are made to fail when the rule is
broken.

### Add a chunk format (e.g. version 2)

1. In `cofferfile/formats.py`, write a `ChunkFormat` subclass (`version = 2`) with
   `seal`, `unseal`, `needs_final` and register it:

   ```python
   @register_chunk_format
   class V2ChunkFormat(ChunkFormat):
       version = 2
       ...
   ```

   `seal` returns the plaintext to encrypt, `unseal` checks a decrypted chunk
   against the `StreamState` and returns the data (raise `IntegrityError` on
   anything unexpected, `UnsupportedVersionError` for what only a newer release
   understands). Authenticated information goes **inside** the plaintext: the
   32 bytes header is only authenticated by the ciphers of suite 1 (see
   [How the header is authenticated](#how-the-header-is-authenticated)), and
   a format must not rely on it: keep a copy of the version in the plaintext.
2. Set `CURRENT_FORMAT_VERSION = 2`. That is the only change needed to write
   the new format everywhere; the readers dispatch on the version of each chunk.
3. Do **not** touch `LegacyChunkFormat` and `V1ChunkFormat`. They are needed to
   read old files (tests `test_format_1_layout_is_frozen`, `test_compat_legacy.py`).
4. Tests: add a `format_version=2` scenario to `tests/test_versioning.py`, add
   the new cases to `tests/test_sequence_integrity.py`, and keep
   `tests/test_compat_legacy.py` green. Add **golden files of the new format**
   to `tests/fixtures/` (see below), so that format 2 is itself protected when
   format 3 arrives.
5. Document it in `docs/FORMAT.md`, and in the table at the top of this file.
6. **Deployment note**: a release without format 2 reads a format 2 file with
   `UnsupportedVersionError`, *unless* it predates the versions (it then returns
   garbage, as with format 1). Say in the release notes that readers must be
   upgraded first.

### Change a cipher (algorithm, nonce layout, parameters)

1. In the cipher class, **move** the current `_decrypt` logic to
   `_decrypt_suite_<n>` (n = the current `SUITE_VERSION`), then implement the new
   `_encrypt` / `_decrypt` and bump `SUITE_VERSION`:

   ```python
   class AesCryptor(Cryptor):
       SUITE_VERSION = 2                        # was 1

       def _encrypt(self, chunk): ...           # new algorithm
       def _decrypt(self, chunk): ...           # new algorithm

       def _decrypt_suite_1(self, chunk):       # the code which was _decrypt
           ...
   ```

   This is how aes, fernet, nacl and tink went from suite 0 to suite 1 (header
   authentication): `_decrypt_suite_0` is the code of the previous releases.
2. New files carry `suite_version = 1` in the header of every chunk; old files
   (0) are routed to `_decrypt_suite_0`; an unknown suite raises
   `UnsupportedVersionError`. A wrong suite word can not give wrong data: the
   cipher authenticates (and the suites should not share keys unless intended).
3. Tests: reuse `SuiteOne` in `tests/test_versioning.py` as the model, add a
   golden file for the old suite (the existing `fixtures/legacy_v0` ones already
   are suite 0), and keep `test_real_ciphers_declare_their_suite` in step.

### Authenticate the header in a new cipher

The header of a chunk is passed to the cipher as `aad` (`Cryptor.header_aad(format_version, suite)`:
the 32 bytes header with the size set to 0). A cipher opts in by setting
`AAD_SUITE` to the first suite which authenticates it:

```python
class MyCryptor(Cryptor):
    SUITE_VERSION = 1
    AAD_SUITE = 1                                # suites >= 1 bind the header

    def _encrypt_aad(self, chunk, aad): ...      # AEAD: aad = associated data
    def _decrypt_aad(self, chunk, aad): ...

    def _decrypt_suite_0(self, chunk): ...       # without header, for old files
```

`_encrypt` / `_decrypt` stay the suite 0 implementation (used when no `aad` is
given). With an AEAD, pass `aad` as the associated data. Without associated data
(Fernet, SecretBox), encrypt `aad + chunk`, and on decrypt compare the first
bytes with `aad` in constant time and raise the backend authentication error if
they differ (see `fernetfile` and `naclfile`). A cipher without `AAD_SUITE`
(`None`, the default) keeps an unauthenticated header.

Tests: `tests/test_header_aad.py` (toy AEAD) shows the attacks to cover: every
header relabelled as legacy, a removed or reordered chunk with relabelled
headers, a relabelled suite, a modified size, and `verify_tail`. Add the cipher
to the lists of `test_real_ciphers_declare_their_suite`,
`test_current_file_header` and `test_current_files_can_not_be_read_as_legacy_by_a_downgrade`.

If the key format changes (e.g. a new key length), validate it in the cryptor's
`__init__` (before any file is opened) and keep accepting the old ones.

### Strengthen the key derivation

1. Add a profile to the cipher's `KDF_PROFILES` and make it the `default`.
   Profiles are **frozen literals**: never edit an existing one, never compute a
   value from a library constant (libraries change their constants).

   ```python
   KDF_PROFILES = KdfProfiles({
       1: dict(...),   # never edit
       2: dict(...),   # never edit
       3: dict(key_len=32, N=2 ** 19, r=8, p=1, salt_len=16),   # new
   }, default=3)
   ```
2. Compute the key of a fixed password and salt with the new profile and add it
   to `tests/test_kdf.py` (`MODULES[...]["keys"]` and `["frozen"]`). The tests
   check that: every profile still gives its known key, no profile was edited,
   the default is the strongest, and a new default does not cost less than the
   old ones.
3. Add a row to the table in this file and tell the developers in the release
   notes: the same password and salt now give a **different key** by default.

### Golden files

`tests/fixtures/legacy_v0/` holds the files written by the original release,
described in `tests/legacy_cases.py`. They are committed and never regenerated.
For a new format, create a sibling directory (`current_v2/`) from the release
which introduces it, with a generator next to `generate_legacy.py` which refuses
to run on any other release, and a test file modeled on `test_compat_legacy.py`.

### Checklist before a release which changes anything persistent

- [ ] No existing profile, format or suite was edited (`git diff` on `formats.py`,
      `KDF_PROFILES`, `_decrypt_suite_*`).
- [ ] `pytest tests` is green, including `test_compat_legacy.py` and `test_kdf.py`.
- [ ] Golden files of the new version were added.
- [ ] A cipher change keeps `_decrypt_suite_<n>` for every previous suite and
      the files of the previous suites still read (golden files).
- [ ] `docs/FORMAT.md` and this file describe the change.
- [ ] The planned hardening items of [AUDITS.md](AUDITS.md) which ship in this
      release are implemented, documented above and in the release notes.
- [ ] The release notes say which readers must be upgraded first.
