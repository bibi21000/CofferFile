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

## Chunk header (32 bytes, little endian)

Eight unsigned 32-bit words. The header is **not authenticated**: never trust it
for anything but framing (sizes are bounded, versions are checked).

| word | name              | meaning                                                          |
|------|-------------------|------------------------------------------------------------------|
| 0    | `size`            | length of the payload in bytes (at most `MAX_CHUNK_SIZE`, 64 MiB) |
| 1    | `format_version`  | how the plaintext is organised (see below). 0 = legacy.          |
| 2    | `suite_version`   | which cipher implementation encrypted the payload. 0 so far.     |
| 3-7  | reserved          | written as 0, ignored when reading                               |

Files written before the versions existed have 0 in words 1 to 7: they are
valid *version 0 / suite 0* chunks, with no special case in the reader.

## Payload

The payload is the output of the cipher for one chunk of plaintext. Its layout
is the business of the cipher and of its suite:

| cipher | suite 0 payload |
|--------|-----------------|
| aes    | `tag (16) \|\| nonce (15) \|\| ciphertext` - AES-OCB |
| fernet | a Fernet token |
| nacl   | NaCl `SecretBox` message (nonce \|\| ciphertext \|\| MAC) |
| tink   | AES-GCM `Aead` ciphertext, RAW key (no key id prefix), associated data `envelope_chunk` |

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
reordered chunks, chunks spliced from another file encrypted with the same key.

Documented limits:

* A **whole stream** can be removed from, or replayed at the end of, a file made
  of several streams (append mode): each stream is valid on its own.
* The header version word is unauthenticated, so a reader which accepts legacy
  chunks can be fed a downgraded file (the data then comes out visibly
  corrupted, with the inner headers inside). Use `allow_legacy=False` once all
  your files are rewritten: legacy chunks are then refused.
* An empty **file** (0 byte) is always an error: it can not be told from a
  file truncated to nothing. Writing no data produces one end-of-stream chunk.

Cost: 26 bytes per chunk, plus one end-of-stream chunk per stream.

## Mixed files

Chunks of different versions can follow each other, e.g. a legacy file to which a
current release appended (`"ab"`). The legacy chunks form legacy streams; the
current chunks form current streams. `cofferfile.read_format_info(path)` tells
which versions a file contains, without the key.

## Key derivation is not part of the format

The salt and the parameters used by `derive()` are **not** stored in the files.
See [UPGRADING.md](UPGRADING.md#key-derivation-profiles).
