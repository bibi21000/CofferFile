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

| release | writes (chunk format / cipher suite) | reads |
|---------|--------------------------------------|-------|
| before 1.0.0 | 0 / 0 | 0 / 0 |
| 1.0.x   | 1 / 0 | chunk formats 0 and 1, suite 0 |
| **2.0.0 - 2.1.0** | 1 / **1** | everything above, and suite 1 |

The bytes are described in [FORMAT.md](FORMAT.md).

---

## For application developers

### Which release are you coming from?

| you use | read |
|---------|------|
| **2.0.2** | [Upgrading from 2.0.2 to 2.1.0](#upgrading-from-202-to-210) |
| **2.0.0 or 2.0.1** | [Upgrading from 2.0.0 or 2.0.1 to 2.0.2](#upgrading-from-200-or-201-to-202), then the 2.1.0 section |
| **1.0.x** (`cofferfile`, `fernetfile`, `naclfile`, `tinkfile` 1.0.x or `aesfile` 1.0.0) | [Upgrading from 1.0.x to 2.0](#upgrading-from-10x-to-20) |
| a release **before 1.0** (files without format versions) | [Upgrading from a release before 1.0](#upgrading-from-a-release-before-10), then the 1.0.x section above it: 2.0 is where you end up |

### Upgrading from 2.x (or 1.x) to 3.0

**What stays compatible:** 3.0 reads the files written by 1.x and 2.x (format 1) with the same keys and
the same KDF profiles, with no option. Files from before 1.0 need `allow_legacy=True`.
**What does not:** 1.x and 2.x can not read what 3.0 writes.

#### Procedure

1. Python 3.11 or later.
2. Upgrade `cofferfile` **and** `aesfile` / `fernetfile` / `naclfile` / `tinkfile` to 3.0 together.
3. Deploy every reader before the first writer. During a rolling upgrade write with `format_version=1`.
4. Convert the files you keep (optional, see below), then record their anchors.

#### Converting files: `cofferf`

```bash
cofferf info *.enc                                             # no key needed
cofferf convert --cipher aes --key-file my.key --dry-run *.enc # can they all be read?
cofferf convert --cipher aes --key-file my.key --backup *.enc
```

The key is read from a file or from an environment variable (`--key-env NAME`, base64 for `aes` and
`nacl`), never from the command line. A file is replaced only once it was fully read and authenticated.
`--context TEXT` binds the result, `--allow-legacy` accepts files from before 1.0 (check their origin:
nothing protects the order of their chunks), `--backup` keeps `FILE.bak`. Appended sessions become one:
their order **at the time of the conversion** is what gets protected. Zstd and tar files are converted the
same way (only the encryption layer is rewritten). The new file has a new owner if someone else runs the
tool; symbolic links are refused.

#### What may show

| Change | What to do |
|---|---|
| Chunk format 2 is written | To append to a 1.x/2.x file, convert it or pass `format_version=1` |
| `'a'` must read the file (format 2) | No write-only file object, pipe or device; no `verify_append=False` on a non-empty file |
| `cat a b` of two files is refused | Append with `'a'` |
| A second appender raises `BlockingIOError` (POSIX) | Retry, or serialise the writers |
| `allow_legacy` is `False` | Convert legacy files |
| `close()` leaves your `fileobj` open (and flushes it) | Close it yourself |
| `nofollow` is on for `'w'`, `'a'`, `'x'` (not with `atomic=True`) | `nofollow=False` to write through a link |
| `derive()` refuses `128*N*r*p` above 2 GiB, and `key_len` below 16 | Raise `MAX_KDF_COST` in a subclass; `allow_weak=True` |
| After a read error, later reads raise `IntegrityError` | `seek()` back or reopen |
| Junk `mode` strings, `profile=2.0` | `ValueError`, `TypeError` |
| A backward `seek()` returns where the file object was at opening | `seek(0)` a `BytesIO` before reading it |
| `ZstdTarFile(..., "a")` raises `io.UnsupportedOperation` | It never worked |
| Tar `'a'` of the cipher packages now works: it rewrites the archive | Room for a second copy |

#### New: anchor and context

```python
with aesfile.open(path, "wb", aes_key=key, context="ledger:2026") as f:
    f.write(data)
anchor = f.anchor                     # keep it somewhere else

with aesfile.open(path, "rb", aes_key=key, context="ledger:2026", anchor=anchor) as f:
    data = f.read()
```

* `context` binds a file to a name or an identifier: swapped files are refused. It must be given to
  every later read and append. It is not stored in clear and can not be recovered if lost.
* `anchor` detects removed sessions, even followed by new ones, and a replaced file. Sessions appended
  after the anchor are accepted: refresh it after each write. It can not detect the removal of what was
  appended after it.

#### For authors of cipher packages

Subclass `cofferfile.zstd.ZstdCofferFile` and `cofferfile.tar.TarCofferFile` rather than copying the
layers, set `key_args` on your `EncryptFile`, and use `cofferfile.HeaderCopyCryptor` for a cipher without
associated data.

### Upgrading from 2.0.2 to 2.1.0

Nothing to migrate: files and keys are unchanged. What may show:

- `allow_legacy=` accepts only `True` or `False`. If it comes from a configuration file or an environment
  variable, convert it yourself (`value.lower() == "true"`, not `bool(value)`): `"false"`, `0`, `1` and
  `None` now raise `TypeError`.
- With `atomic=True`, an error while closing the temporary file now leaves the destination untouched.
- `UnpatchedTarfileWarning` appears on more interpreters: before Python 3.10.22, 3.11.17, 3.12.15,
  3.13.16 and 3.14.9, and on every 3.9. If your tests turn warnings into errors, extracting a tar archive
  there now fails. Upgrade Python; for archives which are yours only, or if your distribution backported the
  fixes, silence it with `warnings.simplefilter("ignore", UnpatchedTarfileWarning)`.
- `allow_weak=` and `unsafe=` accept only `True` or `False` (`None`, `0` and `1` raise `TypeError`).
- With `atomic=True`, a replaced file keeps its `0o777` permission bits only; replacing a symbolic link gives
  a `0600` file. Pass `permissions=` for another mode.
- A file object you passed which is false (empty `__len__()`) is now closed with the coffer file, as others are.
- On a non-blocking source, expect short reads and `BlockingIOError`, never a premature end of file. After
  `readline()`, a line without its newline may only be incomplete; `readlines()` loses the lines already
  read if it raises: use `read()` there.
- **Close your writers.** A writer dropped without `close()` was closed (and sealed) by the garbage
  collector; it is now aborted, with a `ResourceWarning`: the file is truncated, or with `atomic=True`
  not written at all. Run your tests with `python -W error::ResourceWarning` or `-X dev` to find them.
- After a failed `write()` or `flush()`, later writes and `close()` raise `OSError`. Call `abort()`
  first if you want to close silently.

Read the known issues of 2.1.0 in [SECURITY.md](SECURITY.md#known-issues-of-the-writer) and check the Python
version you use to [extract tar archives](SECURITY.md#what-is-protected-and-what-is-not).

### Upgrading from 2.0.0 or 2.0.1 to 2.0.2

Nothing to migrate: the files, the cipher suites and the key derivation profiles are
unchanged, in both directions (2.0.0 and 2.0.1 read what 2.0.2 writes). What may show:

- `permissions=` is validated: only `None` or an `int` from `0` to `0o777` is accepted. A
  `bool`, a `str`, a negative number or a value with the set-id / sticky bits (`0o4755`)
  now raises `ValueError` when the file is opened, instead of creating a file with an
  unexpected mode (`-1` gave `0o7777`).
- Reading with small `read()` sizes (`io.BufferedReader`, `io.TextIOWrapper`,
  `readline()`) no longer accumulates the plaintext: memory is about four times a chunk,
  and the time is linear. Big files read in text mode are the ones which benefit.
- A chunk header whose reserved words (3 to 7) are not 0 is now refused with
  `UnsupportedVersionError` (also when opening a file in append mode). No release has
  ever written anything else than 0 there: only a corrupted file, or one written by a
  future release, is concerned. 2.0.0 and 2.0.1 still ignore these words.
- `atomic=True` with `permissions=` now obeys the umask, as a plain write does (it used to
  ignore it): with `permissions=0o666` and `umask 077` the file is `0o600`, it was `0o666`. If you
  relied on the old behaviour to get a mode wider than your umask allows, `chmod` the file after
  closing it.
- A sink whose `write()` takes fewer bytes than given (pipe, socket, raw stream) now receives all of the
  data, where the rest used to be lost silently; one which takes nothing raises `OSError`.
- `atomic=True` on an existing destination which is not a regular file (FIFO, device, socket) now raises
  `OSError` when opened, instead of replacing it by a regular file.
- `profile=True` / `profile=False` (KDF) now raise `TypeError`; pass the number (`1`, `0`) you meant.
  `ZstdTarFile(..., level_or_option=<int>)` is now accepted, and `tell()` works on a non-seekable source.
- Code which reads the attribute `Cryptor.unsent_data` finds a `bytearray` (it was
  `bytes`); `decrypt()` still returns `bytes`. `cofferfile.SEEK_BLOCK_SIZE` is new.

### Upgrading from 1.0.x to 2.0

2.0 is a **major** release because the files it writes can not be read by 1.0.x.
What changes in the files: **cipher suite 1**, which authenticates the chunk header
(see [How the header is authenticated](#how-the-header-is-authenticated)). The chunk
format (1) and the key derivation are unchanged.

| | file written by 1.0.x | file written by 2.0 |
|---|---|---|
| read by **2.0** | yes | yes |
| read by **1.0.x** | yes | **no**: `UnsupportedVersionError: Unsupported cipher suite 1` (the read fails, nothing is returned silently) |

Also checked with the published 1.0.x packages:

* **Appending (`"ab"`) with 2.0 to a file written by 1.0.x** gives a file with two
  suites (`read_format_info(path).suite_versions == (0, 1)`). 2.0 reads it, 1.0.x
  raises `UnsupportedVersionError` when it reaches the first suite 1 chunk. Do not
  append with 2.0 to a file which 1.0.x programs still read.
* **The 1.0.x cipher packages running on the 2.0 `cofferfile`** keep working and keep
  writing suite 0, so upgrading `cofferfile` alone does not change any file. The 2.0
  cipher packages require `cofferfile>=2.0.0,<3`: upgrade them together
  (`pip install -U cofferfile fernetfile`).
* **Keys derived from a password are the same**: the default profile of every cipher
  and the frozen profiles are unchanged, the same password and salt give the same
  key. Nothing to do with `derive()` (it only validates its arguments more strictly,
  see below).

What to do:

1. Upgrade every program which **reads** the files, then the programs which **write**
   them ([Deployment order](#deployment-order-readers-first)).
2. Rewrite the files you want protected, at your pace. A file written by 1.0.x stays
   readable, but its headers stay unauthenticated until it is rewritten
   ([recipe](#finding-and-rewriting-the-old-files): the files to rewrite are the ones
   with `0 in info.suite_versions`).
3. When no file contains format 0 chunks any more, use
   [strict mode](#strict-mode) (`allow_legacy=False`).

The other changes of 2.0 are listed in [Other behaviour changes](#other-behaviour-changes)
and [Hardening from the security audits](#hardening-from-the-security-audits-of-2026-12).

### Upgrading from a release before 1.0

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
versions but without cipher suite 1 (**any 1.0.x**) refuses the new files with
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
info.format_versions    # chunk formats: e.g. (0,), (1,) or (0, 1) for a legacy file appended to
info.suite_versions     # cipher suites: (0,) written by 1.0.x, (1,) by 2.0, (0, 1) mixed
info.has_legacy         # True: it has format 0 chunks
info.is_current         # True: only the current chunk FORMAT (says nothing about the suite!)

needs_rewrite = info.has_legacy or 0 in info.suite_versions
```

`is_current` only looks at the chunk format: a file written by 1.0.x (format 1,
suite 0) is `is_current` but its headers are not authenticated. Rewrite the files
for which `needs_rewrite` is true.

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
the authentication anyway). The reserved words (3 to 7) are not authenticated
either: since 2.0.2 the readers refuse a chunk where one is not 0.

For Fernet and NaCl, a suite 0 chunk whose decrypted data starts with the copy of a
header is **refused** (`AuthenticationError`, since 2.0): that is what a suite 1
chunk looks like when both its format and suite words were rewritten to 0 to get it
read as a legacy chunk. aes and tink fail the authentication by themselves.

Files written by 1.0.x and earlier releases (suite 0) are still read, but their header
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
(`AuthenticationError`, with the four ciphers since 2.0) whatever `allow_legacy` is. The strict mode is still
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

### Other behaviour changes

**New in 2.0** (checked against the published 1.0.x):

* New options of every `open()` and constructor: `atomic=True` (write to a
  temporary file, renamed when closed: it replaces the file, so hard links, the
  owner and a symbolic link are not kept, see
  [SECURITY.md](SECURITY.md#atomic-writes-atomictrue)), `verify_append` (default `True`: check
  the key and the end of the file before appending), `permissions` (mode of the
  created file, for example `0o600`) and `nofollow=True` (refuse a symbolic link).
* An exception leaving a `with` block of a writer aborts the file (no
  end-of-stream chunk), so a reader reports it as truncated instead of
  accepting a partial file.
* The `tar` classes of AesFile, FernetFile and TinkFile now honour `chunk_size` (it
  was replaced by the default; NaclFile already did).
* `max_chunk_size`, `derive(allow_weak=...)`, the new floors of `derive()`, the
  name of the temporary file of `atomic=True`, `cryptor_factory()` refusing what
  is not a `Cryptor` and the `UnpatchedTarfileWarning` are described in
  [Hardening from the security audits](#hardening-from-the-security-audits-of-2026-12).
* `derive()` of every cipher accepts `normalize=` (a Unicode normalization form,
  for example `"NFC"`, applied to a `str` password before it is encoded; off by
  default, so no key changes) and refuses an empty password (`ValueError`).
* `extract()` / `extractall()` of the tar classes raise `UnsafeExtractionError` on a
  Python without extraction filter (before 3.9.17, 3.10.12, 3.11.4) unless you pass
  `unsafe=True` for an archive you trust.

**Already in 1.0.x** (it matters if you come from an older release):

* `open(path, "wb", ...)` validates the key and `chunk_size` **before** opening
  (and truncating) the file; `AesCryptor` checks the key length at once.
* `chunk_size` must be a positive integer, at most 32 MiB.
* Encrypted chunks larger than 64 MiB are refused when reading
  (`Cryptor(max_chunk_size=...)` to change the limit of a reader).
* Writing no data now produces a readable file (one end-of-stream chunk).
* `extractall()` of the tar classes uses `tarfile.data_filter` by default; for an
  archive you trust, `extractall(path, filter="fully_trusted")`.

### Hardening from the security audits of 2026-12

New in 2.0 (checked against the published 1.0.x; items 5 and 7 are defects of code
which was never published, found before the release). The full reports live in
[AUDITS.md](AUDITS.md). Apart from cipher suite 1 described above, none of the
changes below touches the file format or the frozen KDF profiles: old files and
old keys stay readable.

1. **New files default to mode 0600** (finding F-5 — **implemented**). A new
   file used to inherit the process umask, which is usually 0644: encrypted
   data readable by group and others. The default mode of a created file is
   now `0o600`, whatever the umask; pass `permissions=` explicitly if your use
   case really needs group/other access. Existing files are never touched.
2. **`derive()` validates its inputs** (findings F-1 and F-2 —
   **implemented**). A caller-supplied salt must be bytes-like and at least
   `salt_len` bytes long (an empty or too-short salt used to be accepted), and
   the explicit cost overrides are refused below the **weakest frozen profile**
   of the cipher (finding v2-C-3): scrypt `N >= 2**14`, `r >= 8`, `p >= 1`
   (engine, AesFile, TinkFile); argon2id `iterations >= 1` and
   `memory_cost >= 64 MiB` (FernetFile); `ops >= 3` and `mem >= 256 MiB`
   (NaclFile). `N=2` used to silently derive a weak key, and the first floor
   (`N >= 2**10`) was still 16 times weaker than the oldest profile. Only the
   overrides you pass are checked, never the profiles. **A key you derived with an
   explicit weak override is still the same key**: pass `allow_weak=True` to
   `derive()` to get it again (`Cryptor.kdf_floors()` tells the floors). The
   known-answer tests of `tests/test_kdf.py` keep every profile stable.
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
5. **A suite 0 downgrade of Fernet and NaCl chunks is refused** (finding v2-C-1 —
   **implemented**). Rewriting the format and suite words of a suite 1 chunk to 0
   used to get it accepted as a legacy chunk, without any check of the sequence
   (aes and tink were not affected). It now raises `AuthenticationError`. Nothing
   which is written changes. Found before the release: no published version was
   affected (1.0.x has no cipher suite 1).
6. **`max_chunk_size` is reachable from the cipher packages** (finding v2-C-2 —
   **implemented**). A reader allocates a chunk *before* it can authenticate it, and
   the only cap (64 MiB) could not be lowered through `open()` or the classes: it
   is now an option of `open()`, of the `XxxFile` classes and of their `zstd` and
   `tar` layers. Lower it for files you do not trust (`max_chunk_size=1024 * 1024`
   if you know the `chunk_size` they were written with: a bigger chunk is then
   refused with `ValueError`). The default is unchanged.
7. **`atomic=True` works with every valid name** (finding v2-C-5 —
   **implemented**). The temporary file is `.coffer-XXXXXXXX.tmp` in the destination
   directory: its name no longer embeds the destination's, which failed with
   `ENAMETOOLONG` for names of more than 241 bytes. A destination which is a
   directory raises `IsADirectoryError` when the file is opened (it was raised at
   `close()`, after all the data was written). A temporary file left by a crash is
   a `.coffer-*.tmp` of the directory. `atomic` is new in 2.0: this was found before
   the release and no published version had the problem.
8. **`AesCryptor.derive(key_len=...)` must be 16, 24 or 32** (finding v2-A-2 —
   **implemented**): it used to return a key which the constructor then refused.
9. **A cryptor entry point must be a `Cryptor` class** (finding F-13 —
   **implemented**). Any installed distribution can register an entry point in the
   `cofferfile.cryptor` group, and what it pointed to used to be called as it was.
   `cryptor_factory()` now raises `TypeError` unless it is a subclass of
   `Cryptor`. It checks the type only: installing a package which registers a
   cipher is still installing code you trust.
10. **Warning on a Python with bypassable tar filters** (finding v2-C-12 —
    **implemented**). `filter="data"` could be bypassed (CVE-2025-4517 and related)
    before Python 3.9.23, 3.10.18, 3.11.13, 3.12.11 and 3.13.4: `extract()` and
    `extractall()` of the tar classes emit an `UnpatchedTarfileWarning` there
    (`warnings.simplefilter("ignore", UnpatchedTarfileWarning)` to silence it for
    archives which are yours). Run a patched Python for archives you do not fully
    trust.
11. **`seek()` in write mode returns the new position** (finding v2-C-10 —
    **implemented**). It returned the number of bytes already flushed, so
    `f.seek(10)` could return 2 while `tell()` said 10; the data written was always
    correct. The forward seek still **writes** zeros up to the new position, like
    `gzip` (`seek(2 ** 40)` makes a file of that size): never give it an offset you
    do not control. A seek backwards, or from the end, still raises
    `io.UnsupportedOperation`.
12. **`allow_legacy=False` will become the default** (finding F-3, the only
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
5. Document it in `FORMAT.md`, and in the table at the top of this file.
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

Three sets of files, all committed and **never regenerated**, one per generation
of files in the wild (test keys only, described in `tests/legacy_cases.py`):

| directory | written by | chunk format / suite | tests |
|-----------|-----------|----------------------|-------|
| `tests/fixtures/legacy_v0/` | the original release (before 1.0) | 0 / 0 | `test_compat_legacy.py` |
| `tests/fixtures/release_1x/` | the published 1.0.x packages | 1 / 0 | `test_compat_releases.py` |
| `tests/fixtures/release_2_0/` | 2.0.0 | 1 / 1 | `test_compat_releases.py` |

`release_1x` and `release_2_0` are made with `tests/fixtures/generate_release.py`,
run in a clean environment where the **released** packages are installed (it
refuses any other major version, and a directory which already holds files);
`RELEASE.txt` records the versions. For a new format or suite, add a sibling
directory (`release_2_1/`, `release_3_0/`...) from the release which introduces it,
extend `SUITE` in `tests/test_compat_releases.py`, and keep the older directories.
`legacy_v0` was written by `tests/fixtures/generate_legacy.py`, which only runs on
the original sources.

### Checklist before a release which changes anything persistent

- [ ] No existing profile, format or suite was edited (`git diff` on `formats.py`,
      `KDF_PROFILES`, `_decrypt_suite_*`).
- [ ] `pytest tests` is green, including `test_compat_legacy.py` and `test_kdf.py`.
- [ ] Golden files of the new version were added (`generate_release.py`).
- [ ] A cipher change keeps `_decrypt_suite_<n>` for every previous suite and
      the files of the previous suites still read (golden files).
- [ ] `FORMAT.md` and this file describe the change.
- [ ] The version number was bumped in `pyproject.toml`, and the `cofferfile>=`
      bound of every cipher package matches the release which provides what they
      need. Publish `cofferfile` first, then the cipher packages.
- [ ] The planned hardening items of [AUDITS.md](AUDITS.md) which ship in this
      release are implemented, documented above and in the release notes.
- [ ] The release notes say which readers must be upgraded first.
