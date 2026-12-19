# File format

This document describes the bytes written by `cofferfile` (and therefore by
`aesfile`, `fernetfile`, `naclfile` and `tinkfile`). It is the reference to read
when you write another implementation, or when you change the format.

A file is a sequence of **chunks**. Nothing else: there is no file header, no
footer. That is what makes the append mode (`"ab"`) and the mixing of versions
possible.

```
file  = chunk*
chunk = header (32 bytes) || payload (header.size bytes)
```

Three things are versioned, independently (see [UPGRADING.md](UPGRADING.md)):

| what | where | values |
|------|-------|--------|
| chunk format | header word 1 | 0 (legacy), 1 (current) |
| cipher suite | header word 2 | 0 (releases before 2.0), 1 (current) |
| key derivation profile | **nowhere** (not part of the format) | see [Key derivation](#key-derivation-is-not-part-of-the-format) |

| release | chunk format written | cipher suite written | reads |
|---------|----------------------|----------------------|-------|
| before 1.0.0 | 0 | 0 | format 0, suite 0 |
| 1.0.x | 1 | 0 | formats 0 and 1, suite 0 |
| **2.0.0 - 2.0.2** | 1 | **1** | everything above, and suite 1 |

2.0.1 and 2.0.2 change nothing in the bytes: they read and write exactly what 2.0.0 does.
The cipher suite a file gets depends on the **cipher package** too: `aesfile`, `fernetfile`
and `naclfile` 2.0.0 write suite 1; the `tinkfile` published on PyPI (1.0.1) still writes
suite 0, `tinkfile` 2.0.0 (suite 1) is only in its git repository at the time of writing.
Check a file with `cofferfile.read_format_info(path)`.

## Chunk header (32 bytes, little endian)

Eight unsigned 32-bit words (`struct` format `<8I`):

| word | name              | meaning                                                          |
|------|-------------------|------------------------------------------------------------------|
| 0    | `size`            | length of the payload in bytes (at most `MAX_CHUNK_SIZE`, 64 MiB) |
| 1    | `format_version`  | how the plaintext is organised (see below). 0 = legacy.          |
| 2    | `suite_version`   | which cipher implementation encrypted the payload (see below).   |
| 3-7  | reserved          | written as 0, **refused** when not 0 (2.0.2 and later)           |

Files written before the versions existed have 0 in words 1 to 7: they are
valid *format 0 / suite 0* chunks, with no special case in the reader.

### Which parts of the header are authenticated

* **Suite 1** (written by 2.0.0 and later of `aesfile`, `fernetfile`, `naclfile`
  and `tinkfile`): words 1 and 2 are authenticated, by all four
  ciphers (see [Suite 1](#suite-1-current-the-header-is-authenticated)). Modifying
  one of them makes the authentication fail. A cipher package which still writes
  suite 0 (the published `tinkfile` 1.0.1) has none of this protection.
* **Word 0 and words 3 to 7 are never authenticated.** The size is not known
  before the payload is encrypted, and a wrong size cuts the chunk at the wrong
  place, which fails the authentication anyway. The reserved words are **not** bound
  by any cipher, **AEAD ciphers included** (`header_aad` is built from constants, it
  never uses the words found in the file). Since 2.0.2 the readers **refuse** a chunk
  where one of them is not 0 (`UnsupportedVersionError`), so they carry no data and
  are not malleable. 2.0.0 and 2.0.1 readers still ignore them: a future version must
  not give them a meaning without a new cipher suite, because those readers would
  silently misread it.
* **Suite 0** (written before 2.0.0): the header is **not** authenticated. For
  such chunks never trust it for anything but framing (sizes are bounded,
  versions are checked). Format 1 puts a copy of the format version inside the
  authenticated plaintext, which detects some changes, but not all (see the
  limits below).

## Payload

The payload is the output of the cipher for one chunk of plaintext. Its layout
is the business of the cipher and of its suite.

### Suite 0 (releases before 2.0.0, still readable)

No associated data, nothing about the header is authenticated.

| cipher | payload |
|--------|---------|
| aes    | `tag (16) \|\| nonce (15) \|\| ciphertext`, AES-OCB (key of 16, 24 or 32 bytes) |
| fernet | a Fernet token of the plaintext |
| nacl   | NaCl `SecretBox` message: `nonce (24) \|\| MAC (16) \|\| ciphertext` |
| tink   | Tink `Aead` ciphertext (AES-GCM for the keys made by `derive()`), RAW key (no key id prefix), associated data `envelope_chunk` |

### Suite 1 (current): the header is authenticated

Let `header_aad(format_version, suite)` be the 32 bytes header of the chunk with
the size set to 0 and the five reserved words set to 0 (the readers refuse a file
where they are not 0). For a chunk of format 1 and suite 1:

```
header_aad = 00000000 01000000 01000000 00000000 00000000 00000000 00000000 00000000
             size=0   format=1 suite=1  reserved (5 words, 0)
```

| cipher | payload of suite 1 | overhead against suite 0 |
|--------|--------------------|--------------------------|
| aes    | same layout as suite 0; `header_aad` is the **associated data** of the AES-OCB | none |
| tink   | same layout as suite 0; the associated data is `b"envelope_chunk" \|\| header_aad` | none |
| fernet | a Fernet token of `header_aad \|\| plaintext` | 32 bytes per chunk |
| nacl   | a `SecretBox` message of `header_aad \|\| plaintext` | 32 bytes per chunk |

Fernet and NaCl have no associated data: the MAC of the cipher covers the
**copy** of the header put in front of the data. A reader must compare that copy
with the header it found next to the chunk (in constant time) and fail the
authentication if they differ, then remove it before reading the chunk format.

Reader rules for the suite word:

1. suite 1: decrypt with the header as associated data (aes, tink) or compare the
   copy (fernet, nacl); a mismatch is an authentication error;
2. suite 0: decrypt without header. **Fernet and NaCl must then refuse a
   plaintext which starts with the copy of a header**, that is 32 bytes made of a
   zero size, any format word, a suite word greater or equal to 1 and five zero
   words. Otherwise rewriting both the format word and the suite word of a suite 1
   chunk to 0 would get it accepted as a legacy chunk, with no check of the
   sequence. A genuine suite 0 plaintext never looks like that (a chunk of format 1
   starts with the byte 1; a chunk of format 0 is the user's data, which would have
   to start with such a header). aes and tink need no special rule: their
   authentication fails by itself;
3. any other suite is an error (`UnsupportedVersionError`: written by a newer
   release).

## Plaintext of a chunk: the chunk format

### Version 0 (legacy)

The plaintext is the data. Chunks are independent: nothing prevents removing,
reordering or duplicating them, or truncating the file at a chunk boundary.

### Version 1 (current)

The plaintext is `inner header (26 bytes) || data`:

```
offset size field
0      1    version     always 1 (authenticated copy of header word 1)
1      16   stream id   random, the same for all the chunks of a stream
17     8    counter     u64 LE, 0 for the first chunk of the stream, +1 each chunk
25     1    flags       bit 0 = FINAL (last chunk of the stream); other bits must be 0
```

Because this header is inside the encrypted and authenticated payload, it can not
be modified. A **stream** is what one `open(..., "w"/"a")` ... `close()` writes:
its chunks are numbered from 0, and the last one is an **end-of-stream chunk**
(empty data, FINAL flag) written by `close()`.

Reader rules (`cofferfile.formats.V1ChunkFormat.unseal`):

1. outside a stream, a chunk must have counter 0, which opens a stream;
2. inside a stream, a chunk must have the same stream id and the next counter;
3. a chunk with the FINAL flag closes the stream;
4. a legacy chunk is refused while a stream is open (downgrade of one header);
5. at the end of the file no stream may be open, otherwise `TruncatedError`;
6. unknown flags, or an authenticated version different from the header's,
   are errors.

What this detects: truncation (also at a chunk boundary), removed, duplicated,
reordered chunks, chunks spliced from another file encrypted with the same key
into the middle of a stream.

Cost: 26 bytes per chunk, plus one end-of-stream chunk per stream.

## What an attacker without the key can and can not do

With **suite 1** files (written by 2.0.0 or later; see the table above for the
cipher packages), changing the format word, the suite
word, or both, fails the authentication with every cipher. With **suite 0** files
(written before 2.0.0) the header is not authenticated: a reader which accepts
legacy chunks can be fed a file whose format word was set to 0, and the data then
comes out visibly corrupted (the inner headers are in it) and without any check of
the sequence. Use `allow_legacy=False` once all your files are rewritten: legacy
chunks are then refused. Rewriting a file (read, write again) gives it suite 1.

Documented limits, which hold for every suite:

* A **whole stream** can be removed from, or replayed at the end of, a file made
  of several streams (append mode): each stream is valid on its own.
* A whole stream coming from **another file encrypted with the same key** can be
  inserted between two streams, and streams can be reordered, so two files of a
  directory can be swapped without detection. Streams are self-contained: if the
  identity of a file matters, bind it yourself (store the name or the record id
  in the data, or use a different key per file).
* The reserved words (3 to 7) are not authenticated, with any cipher and any suite,
  but since 2.0.2 the readers refuse a chunk where one is not 0: a change is detected
  (`UnsupportedVersionError`, not `AuthenticationError`). 2.0.0 and 2.0.1 readers
  ignore them, so a release which gave them a meaning would still be misread by those.
* An empty **file** (0 byte) is always an error: it can not be told from a
  file truncated to nothing. Writing no data produces one end-of-stream chunk.

## Mixed files

Chunks of different formats and suites can follow each other, e.g. a file written
by 1.0.x to which 2.0.0 appended (`"ab"`): its first streams have suite 0, the
last one suite 1. Each chunk is read with its own suite. A release which does not
know suite 1 (any 1.0.x) raises `UnsupportedVersionError` when it reaches the
first suite 1 chunk: **appending with 2.0.0 to a file makes it unreadable by
1.0.x**. `cofferfile.read_format_info(path)` tells which formats and suites a
file contains, without the key.

## Key derivation is not part of the format

The salt and the parameters used by `derive()` are **not** stored in the files.
See [UPGRADING.md](UPGRADING.md#keys-derived-from-a-password).
