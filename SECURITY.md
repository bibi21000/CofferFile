# Security Policy

## Supported versions

| Version | Supported |
| ------- | --------- |
| 2.0.x   | yes: security fixes are released as 2.0.y |
| < 2.0   | **no**: upgrade. The files written by 1.0.x stay readable (see [UPGRADING.md](UPGRADING.md)) |

## Reporting a vulnerability

**Please do not open a public issue** for a vulnerability.

Use the private reporting of GitHub: on the page of the repository, *Security* tab, then
*Report a vulnerability*, or directly
<https://github.com/bibi21000/CofferFile/security/advisories/new>.

Please give the version of the package and of Python, what you expected and what
happens, and a minimal reproduction (a file and the key to open it, when it is
about the format). Say whether it breaks confidentiality, integrity (a modified,
removed, reordered or replayed chunk read without error) or availability
(memory, disk, CPU).

This is a project maintained by one person, on a best-effort basis: expect an
acknowledgement within about a week and no fixed deadline for the fix. A confirmed
vulnerability is fixed in a new release, published with a GitHub security advisory
and an entry in [CHANGELOG.md](CHANGELOG.md); the reporter is credited unless they
prefer not to be.

## What is protected, and what is not

With the key, the library protects the **confidentiality and the integrity** of
the data, of the **order and number of the chunks**, of the **end of the stream**
(a truncated, reordered or spliced stream raises an error) and, since 2.0, of the
**chunk header** (cipher suite 1). See [FORMAT.md](FORMAT.md).

It does **not** protect:

* the metadata: the size of the file, the number of chunks and the moments at
  which they were written are visible to whoever holds the file;
* the key: how you store it, rotate it and erase it is up to you. The KDF
  (`derive()`) turns a password into a key, but its **salt and profile are not
  stored in the file**: keep them with your data;
* the identity of a file: a whole stream from another file encrypted with the same
  key can be inserted, replayed or swapped. Bind a name or a record id to the data
  yourself when it matters (see *Documented limits* in [FORMAT.md](FORMAT.md));
* anything against someone who holds the key.

Things to do on your side:

* **Streaming.** Data is returned as it is decrypted, and the end-of-stream marker is
  only checked at the end. Do not act on what you read (extract, parse, execute,
  delete the source) before the end was reached without error, or call `verify()`
  first.
* **Untrusted files.** A reader allocates a chunk *before* it can authenticate it.
  The default limit is 64 MiB; pass `max_chunk_size` (for example
  `max_chunk_size=1024 * 1024`) when you open files you do not trust and know the
  `chunk_size` they were written with. The memory of a reader depends on the size of
  a chunk, not on the size of the file (since 2.0.2, whatever the size of the
  `read()` calls): measured, about 4 times the size of the encrypted chunk, so a
  hostile chunk of 60 MiB costs about 240 MiB of RAM with the default limit.
* **tar archives.** `extract()` and `extractall()` use the `data` filter of
  `tarfile`, which has been bypassed several times. To extract an archive you do not
  fully trust, run **3.10.22, 3.11.17, 3.12.15, 3.13.16, 3.14.9 or a later release**
  (state at 2026-12-27: always take the latest one). Older releases, and **every
  3.9** (end of life, no upstream fix), emit `UnpatchedTarfileWarning`. A version
  number can not reveal a fix backported by your distribution, nor an advisory published
  after this release. Where the interpreter has no extraction filter at all,
  `UnsafeExtractionError` is raised.
* **Permissions.** New files are created with mode 0600 (`permissions=` for another
  mode). `permissions=` must be an `int` from `0` to `0o777`, anything else raises
  `ValueError` before the file is opened (since 2.0.2). The umask can only
  remove bits, with or without `atomic=True` (both create the file the same way since 2.0.2).
  A file which is replaced by `atomic=True` keeps its permission bits, but not
  its owner (see [Atomic writes](#atomic-writes-atomictrue)).

## Failed and forgotten writers

Since 2.0.3, a writer whose `write()` or `flush()` failed is never sealed nor committed:
`close()` raises `OSError`. A writer which is not closed is aborted by the garbage collector
(`ResourceWarning`). Use a `with` block.

## Known issues of the writer

Open in 2.0.3 (audit v8.0, see [AUDITS.md](AUDITS.md)). Until they are fixed:

* **zstd and tar options of the cipher packages:** with the releases `aesfile` 2.0.0 and the current ones of `fernetfile`,
  `naclfile` and `tinkfile`, check them before opening: a bad value can empty an existing file,
  atomic or not (v8-C-2). Upgrade these packages once they have released the fix.
* **`tinkfile` 1.0.1:** its `zstd` layer seals a file left by an exception (v8-C-3).
* **Append mode:** the removal of the last appended streams is not detectable; if an append is
  aborted the file ends in `TruncatedError` and further appends are refused; nothing prevents two
  processes from appending at the same time.
* **Reading:** a non-blocking source which returns `None`, or a custom cipher raising `OSError`,
  can end a read early without error (v8-C-5, v8-C-6).
* `allow_weak=` and `unsafe=` must be given real booleans (v8-C-7).

## Atomic writes (`atomic=True`)

`atomic=True` (a filename and the `'w'` mode) writes to a temporary file
`.coffer-XXXXXXXX.tmp` in the destination directory, `fsync`s it, and renames it over
the destination when the file is closed without error. A crash, an exception leaving
the `with` block or `abort()` leaves the previous version untouched (with the exceptions listed in
[Known issues of the writer](#known-issues-of-the-writer)), and a reader
never sees a half-written file. The `'a'` and `'x'` modes and file objects are refused
with `ValueError`.

It **replaces the file**, it does not rewrite it in place. Compared with a plain
write:

* **Hard links are broken.** The destination becomes a new file: the other names of
  the old one keep the old content.
* **A symbolic link is replaced** by a regular file, and its target is left
  untouched (a plain write goes through the link). To write the target, pass
  `os.path.realpath(path)`. The new file takes the permission bits of the **target**
  of the link (v8-C-8). `nofollow=True` refuses a link when the file is opened; a
  name which becomes a link after that is replaced, never followed: nothing is
  written through it.
* **The owner and the group become those of the process.** The permission bits of the
  replaced file are kept (`0600` for a new file, or `permissions=`); ACLs and
  extended attributes (SELinux labels, capabilities...) are **not** copied.
* **It needs the right to create files in the directory**, not only to write the
  destination. In a directory with the sticky bit (like `/tmp`), replacing a file
  which belongs to someone else is refused. This error, like any error of the final
  rename (the destination became a directory, for example), is raised by `close()`,
  after all the data was written; the previous version is kept and the temporary
  file removed.
* **The temporary file is visible** to whoever can list the directory while the file
  is written (mode `0600`, encrypted data). It is removed when the file is closed,
  aborted or fails. A process which is killed (`SIGKILL`) or a power failure leaves
  it behind: a `.coffer-*.tmp` file of the directory, with no writer running, can be
  deleted.

If one of these matters (backups with hard links, files owned by another user, a
symbolic link you want to keep), do not use `atomic=True` for that file: write to a
temporary file yourself and copy what you need, or write in place.

## Security audits

The reports in [AUDITS.md](AUDITS.md), newest first, were produced with AI models: they
record what was checked and what was found, they are **not** the certification of an
independent audit. The findings which are still open are pinned by `xfail(strict=True)`
tests, which fail when the defect is fixed so that the report is updated.

## Cipher packages

`cofferfile` is the engine: the ciphers live in [AesFile](https://github.com/bibi21000/AesFile),
[FernetFile](https://github.com/bibi21000/FernetFile), [NaclFile](https://github.com/bibi21000/NaclFile)
and [TinkFile](https://github.com/bibi21000/TinkFile), each with its own `SECURITY.md`
for what is specific to the cipher. Report a problem of the format or of the engine here.
