[![CircleCI](https://dl.circleci.com/status-badge/img/gh/bibi21000/CofferFile/tree/main.svg?style=shield)](https://dl.circleci.com/status-badge/redirect/gh/bibi21000/CofferFile/tree/main)
[![CodeQL](https://github.com/bibi21000/CofferFile/actions/workflows/codeql.yml/badge.svg)](https://github.com/bibi21000/CofferFile/actions/workflows/codeql.yml)
[![codecov](https://codecov.io/gh/bibi21000/CofferFile/graph/badge.svg?token=4124GIOJAK)](https://codecov.io/gh/bibi21000/CofferFile)
![PyPI - Downloads](https://img.shields.io/pypi/dm/cofferfile)

# CofferFile

A python xxxFile like (ie TarFile, GzipFile, BZ2File, pyzstd.ZstdFile, ...)
for encrypting files with Fernet, Nacl, ...

 - encrypting / decrypting data using chunks to reduce memory footprint
 - chainable with other python xxxFile interfaces (stream mode)
 - interface to compress/encrypt and decrypt/decompress (with pyzstd) in stream mode
 - look at BENCHMARK.md ... and chain :)
 - For statistics about python versions, look at RUNTIME.md

If you're looking for a more powerfull storage for your sensible datas,
look at PyCoffer : https://github.com/bibi21000/PyCoffer.

This is the main library.
Look at https://github.com/bibi21000/NaclFile, https://github.com/bibi21000/FernetFile,
https://github.com/bibi21000/TinkFile or https://github.com/bibi21000/AesFile for implementations with cryptograhics tools.

## Security

* Read [SECURITY.md](https://github.com/bibi21000/CofferFile/blob/main/SECURITY.md): how to report a vulnerability, what is protected and what is not.
* [AUDITS.md](https://github.com/bibi21000/CofferFile/blob/main/AUDITS.md): the security and robustness audit reports, newest first
  (produced with AI models: they record what was checked and found, they are not the certification of an independent audit).
* **Python 3.11 or later**; `cofferf convert` brings 1.x and 2.x files to format 2.
* **3.0 is a major release** with a new chunk format, legacy files refused by default, the
  caller's file object left open and writes through symbolic links refused: read
  [UPGRADING.md](https://github.com/bibi21000/CofferFile/blob/main/UPGRADING.md) first.
* **Upgrading from 1.x**: 2.0 is a major release, the files it writes can not be read by 1.0.x
  ([UPGRADING.md](https://github.com/bibi21000/CofferFile/blob/main/UPGRADING.md)).
* Opening a file you do not trust: lower `max_chunk_size`, and do not act on the data before the end
  of the file was read without error.
* Writing: use a `with` block. A writer which failed or was not closed is never sealed. See the
  [known issues](https://github.com/bibi21000/CofferFile/blob/main/SECURITY.md#known-issues).
* Extracting an untrusted tar archive needs a recent Python (3.10.22, 3.11.17, 3.12.15, 3.13.16,
  3.14.9 or later, and always the latest patch release): the `tarfile` filters have been bypassed
  repeatedly. Python 3.9 has no upstream fix and always warns.

Look at documentation : https://bibi21000.github.io/CofferFile.

