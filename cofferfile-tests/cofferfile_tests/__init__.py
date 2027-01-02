"""Contract tests shared by the cipher packages (aesfile, fernetfile, naclfile, tinkfile).

In a cipher package, ``tests/test_contract.py``::

    from cofferfile_tests import CipherContract, CipherSpec, CompatContract

    SPEC = CipherSpec("nacl", payload_size=lambda n: n + 122)

    class TestContract(CipherContract):
        spec = SPEC

    class TestCompat(CompatContract):
        spec = SPEC

Install ``cofferfile-tests`` (development only). Only what is specific to a cipher stays in
the tests of its package.
"""
import base64
import importlib
import inspect
import io
import os
import shutil
import struct
import tarfile
from array import array
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import ClassVar

import pytest

from cofferfile import META_SIZE, cli, read_format_info
from cofferfile.errors import (
    AuthenticationError,
    CofferError,
    IntegrityError,
    LegacyFormatError,
    UnsafeExtractionError,
    UnsupportedVersionError,
)

from . import cases

__all__ = ["CipherContract", "CipherSpec", "CompatContract"]

#: release directory -> (chunk format, cipher suite) of its files
RELEASES = {"legacy_v0": (0, 0), "release_1x": (1, 0), "release_2_0": (1, 1),
    "release_2_1": (1, 1), "release_3_0": (2, 1)}


@dataclass(frozen=True)
class CipherSpec:
    """What the contract needs to know about a cipher package.

    ``name`` is ``aes``, ``fernet``, ``nacl`` or ``tink``; ``payload_size(n)`` is the
    size of the encrypted payload of a chunk holding ``n`` bytes (format 2).
    """
    name: str
    payload_size: Callable[[int], int]

    @property
    def package(self):
        return importlib.import_module(cases.PACKAGE[self.name])

    def module(self, layer):
        return importlib.import_module(f"{cases.PACKAGE[self.name]}.{layer}")

    @property
    def kw(self):
        return {cases.KEY_ARG[self.name]: cases.key_for(self.name)}

    @property
    def other_kw(self):
        raw = bytes(range(32, 64))
        key = cases.key_for(self.name)
        if self.name in ("aes", "nacl"):
            key = raw
        elif self.name == "fernet":
            key = base64.urlsafe_b64encode(raw)
        else:
            old = base64.b64encode(b"\x1a\x20" + cases.RAW_KEY).decode()
            key = key.replace(old, base64.b64encode(b"\x1a\x20" + raw).decode())
        return {cases.KEY_ARG[self.name]: key}


def split_chunks(blob):
    """The chunks (header and payload) of an encrypted file."""
    pos, out = 0, []
    while pos < len(blob):
        end = pos + META_SIZE + struct.unpack_from("<I", blob, pos)[0]
        out.append(blob[pos:end])
        pos = end
    return out


def _set_word(blob, index, value):
    blob = bytearray(blob)
    struct.pack_into("<I", blob, 4 * index, value)
    return bytes(blob)


def _add(tar, name, data):
    info = tarfile.TarInfo(name)
    info.size = len(data)
    tar.addfile(info, io.BytesIO(data))


class _Base:
    spec: CipherSpec

    def encrypt(self, data, **kwargs):
        buf = io.BytesIO()
        with self.spec.package.open(buf, "wb", **{**self.spec.kw, **kwargs}) as f:
            f.write(data)
        return buf.getvalue()

    def decrypt(self, blob, **kwargs):
        with self.spec.package.open(io.BytesIO(blob), "rb",
                **{**self.spec.kw, **kwargs}) as f:
            return f.read()

    def put(self, path, data, mode="wb", **kwargs):
        with self.spec.package.open(path, mode, **{**self.spec.kw, **kwargs}) as f:
            f.write(data)

    def get(self, path, **kwargs):
        with self.spec.package.open(path, "rb", **{**self.spec.kw, **kwargs}) as f:
            return f.read()


class CipherContract(_Base):
    """The behaviour every cipher package must have."""

    # -- round trips ---------------------------------------------------------
    @pytest.mark.parametrize("size", [0, 1, 99, 100, 101, 201, 5000])
    def test_roundtrip_around_the_chunk_size(self, size):
        data = os.urandom(size)
        blob = self.encrypt(data, chunk_size=100, write_buffer_size=100)
        assert self.decrypt(blob) == data
        info = read_format_info(io.BytesIO(blob))
        assert info.format_versions == (2,)
        assert info.suite_versions == (1,)

    def test_open_accepts_the_arguments_of_the_constructor(self):
        constructor = inspect.signature(getattr(self.spec.package,
            cases.FILE[self.spec.name]).__init__).parameters
        accepted = inspect.signature(self.spec.package.open).parameters
        missing = {name for name, p in constructor.items()
            if p.kind is not p.VAR_KEYWORD} - set(accepted) - {"self", "fileobj"}
        assert not missing

    def test_text_mode(self, tmp_path):
        with self.spec.package.open(tmp_path / "f", "wt", encoding="utf-8", **self.spec.kw) as f:
            f.write("é\nà\n")
        with self.spec.package.open(tmp_path / "f", "rt", encoding="utf-8", **self.spec.kw) as f:
            assert f.readlines() == ["é\n", "à\n"]

    @pytest.mark.parametrize("size", [1, 64, 4096])
    def test_payload_size_and_inclusive_max_chunk_size(self, size):
        blob = self.encrypt(b"x" * size, chunk_size=size)
        biggest = max(len(c) - META_SIZE for c in split_chunks(blob))
        assert biggest == self.spec.payload_size(size)
        assert self.decrypt(blob, max_chunk_size=biggest) == b"x" * size
        with pytest.raises(ValueError, match="too large"):
            self.decrypt(blob, max_chunk_size=biggest - 1)

    # -- integrity -----------------------------------------------------------
    def test_wrong_key(self):
        with pytest.raises(AuthenticationError):
            self.decrypt(self.encrypt(b"secret"), **self.spec.other_kw)

    def test_modified_payload(self):
        blob = bytearray(self.encrypt(b"x" * 100))
        # middle of the first payload (a Fernet token ends with ignored base64 bits)
        blob[META_SIZE + struct.unpack_from("<I", blob)[0] // 2] ^= 1
        with pytest.raises(CofferError):
            self.decrypt(bytes(blob))

    @pytest.mark.parametrize("word, value", [(1, 0), (1, 1), (2, 0), (3, 1), (7, 1)])
    def test_modified_header_is_refused_even_in_legacy_mode(self, word, value):
        blob = _set_word(self.encrypt(b"x" * 100), word, value)
        with pytest.raises(CofferError):
            self.decrypt(blob, allow_legacy=True)

    @pytest.mark.parametrize("word, value", [(1, 3), (1, 255), (2, 2)])
    def test_unknown_format_or_suite(self, word, value):
        with pytest.raises(UnsupportedVersionError):
            self.decrypt(_set_word(self.encrypt(b"data"), word, value))

    def test_truncation(self):
        chunks = split_chunks(self.encrypt(b"x" * 300, chunk_size=100))
        for blob in (b"".join(chunks[:-1]), b"".join(chunks)[:-1]):
            with pytest.raises(CofferError):
                self.decrypt(blob)

    def test_chunks_can_not_be_reordered(self):
        chunks = split_chunks(self.encrypt(b"x" * 300, chunk_size=100))
        chunks[0], chunks[1] = chunks[1], chunks[0]
        with pytest.raises(IntegrityError):
            self.decrypt(b"".join(chunks))

    # -- appending -------------------------------------------------------------
    def test_appended_sessions_are_chained(self, tmp_path):
        path = tmp_path / "f"
        self.put(path, b"one|")
        first = path.stat().st_size
        self.put(path, b"two|", "ab")
        second = path.stat().st_size
        self.put(path, b"three", "ab")
        assert self.get(path) == b"one|two|three"
        blob = path.read_bytes()
        a, b, c = blob[:first], blob[first:second], blob[second:]
        for forged in (b + c, a + c, a + c + b, a + b + b + c):
            with pytest.raises(IntegrityError):
                self.decrypt(forged)

    def test_two_files_can_not_be_concatenated(self):
        with pytest.raises(IntegrityError):
            self.decrypt(self.encrypt(b"one") + self.encrypt(b"two"))

    @pytest.mark.skipif(os.name != "posix", reason="advisory locks")
    def test_a_second_appender_is_refused(self, tmp_path):
        path = tmp_path / "f"
        self.put(path, b"0")
        with self.spec.package.open(path, "ab", **self.spec.kw) as first:
            with pytest.raises(BlockingIOError):
                self.spec.package.open(path, "ab", **self.spec.kw)
            first.write(b"1")
        assert self.get(path) == b"01"

    # -- files -----------------------------------------------------------------
    @pytest.mark.skipif(os.name != "posix", reason="links")
    def test_writing_through_a_link_needs_nofollow_false(self, tmp_path):
        path, link = tmp_path / "f", tmp_path / "link"
        self.put(path, b"old")
        link.symlink_to(path)
        with pytest.raises(OSError):
            self.put(link, b"new")
        assert self.get(path) == b"old"
        self.put(link, b"new", nofollow=False)
        assert link.is_symlink() and self.get(path) == b"new"

    def test_atomic_write_keeps_the_old_file_on_error(self, tmp_path):
        path = tmp_path / "f"
        self.put(path, b"old")
        with pytest.raises(RuntimeError), \
                self.spec.package.open(path, "wb", atomic=True, **self.spec.kw) as f:
            f.write(b"new")
            raise RuntimeError
        assert self.get(path) == b"old"
        assert list(tmp_path.iterdir()) == [path]

    @pytest.mark.parametrize("layer", ["plain", "zstd"])
    def test_failed_flush_in_text_mode_keeps_the_previous_file(self, tmp_path, layer):
        if layer == "zstd":
            pytest.importorskip("pyzstd")
        module = self.spec.package if layer == "plain" else self.spec.module(layer)
        path = tmp_path / "f"
        with module.open(path, "wt", encoding="ascii", **self.spec.kw) as f:
            f.write("old")
        before = path.read_bytes()
        stream = module.open(path, "wt", encoding="ascii", atomic=True, **self.spec.kw)
        stream.write("new")

        def interrupted(*args):
            raise KeyboardInterrupt

        stream.buffer.flush = interrupted
        with pytest.raises(KeyboardInterrupt):
            stream.close()
        assert path.read_bytes() == before
        assert list(tmp_path.iterdir()) == [path]

    def test_the_file_object_of_the_caller_stays_open(self):
        buf = io.BytesIO()
        with self.spec.package.open(buf, "wb", **self.spec.kw) as f:
            f.write(b"x")
        assert not buf.closed

    def test_repr_after_close(self, tmp_path):
        with self.spec.package.open(tmp_path / "f", "wb", **self.spec.kw) as f:
            pass
        assert repr(f)

    def test_context_and_anchor(self, tmp_path):
        path = tmp_path / "f"
        with self.spec.package.open(path, "wb", context="a", **self.spec.kw) as f:
            f.write(b"one")
        with pytest.raises(CofferError):
            self.get(path, context="b")
        first = path.read_bytes()
        self.put(path, b"two", "ab", context="a")
        with self.spec.package.open(path, "rb", context="a", **self.spec.kw) as f:
            assert f.read() == b"onetwo"
            anchor = f.anchor
        path.write_bytes(first)
        with pytest.raises(IntegrityError):
            self.get(path, context="a", anchor=anchor)

    # -- limits ------------------------------------------------------------------
    def test_truncation_at_every_offset(self):
        blob = self.encrypt(b"hello world" * 3, chunk_size=10)
        for size in range(len(blob)):
            with pytest.raises(CofferError):
                self.decrypt(blob[:size])

    def test_every_modified_byte_is_refused_or_harmless(self):
        data = b"hello world" * 3
        blob = self.encrypt(data, chunk_size=10)
        for offset in range(len(blob)):
            bad = bytearray(blob)
            bad[offset] ^= 1
            try:
                result = self.decrypt(bytes(bad))
            except CofferError:
                continue
            # Fernet: the unused bits of the base64 text can change
            assert self.spec.name == "fernet" and result == data, offset

    def test_huge_chunk_length_is_refused_before_reading_it(self):
        blob = _set_word(self.encrypt(b"data"), 0, 2**32 - 1)
        with pytest.raises(ValueError, match="too large"):
            self.decrypt(blob)

    @pytest.mark.parametrize("chunk_size", [0, -1, 1.5, 2**25 + 1])
    def test_invalid_chunk_size(self, chunk_size):
        with pytest.raises(ValueError, match="chunk_size"):
            self.encrypt(b"data", chunk_size=chunk_size)

    def test_empty_file(self, tmp_path):
        path = tmp_path / "f"
        path.write_bytes(b"")
        with pytest.raises(CofferError):
            self.get(path)
        self.put(path, b"x", "ab")
        assert self.get(path) == b"x"

    def test_seek_at_chunk_boundaries(self):
        data = bytes(range(256)) * 4
        blob = self.encrypt(data, chunk_size=100)
        with self.spec.package.open(io.BytesIO(blob), "rb", **self.spec.kw) as f:
            for position in (99, 100, 101, 0, 1023, 1024, 5000):
                f.seek(position)
                assert f.read(3) == data[position:position + 3]

    def test_write_counts_bytes_not_items(self):
        items = array("I", range(100))
        buf = io.BytesIO()
        with self.spec.package.open(buf, "wb", chunk_size=64, **self.spec.kw) as f:
            assert f.write(items) == len(items) * items.itemsize
        assert self.decrypt(buf.getvalue()) == items.tobytes()

    def test_write_after_close(self):
        f = self.spec.package.open(io.BytesIO(), "wb", **self.spec.kw)
        f.close()
        f.close()
        with pytest.raises(ValueError):
            f.write(b"x")

    @pytest.mark.parametrize("context", ["", b""])
    def test_empty_context_is_refused(self, context):
        with pytest.raises(ValueError, match="context"):
            self.encrypt(b"data", context=context)

    @pytest.mark.parametrize("key", [None, b""])
    def test_missing_key(self, key):
        with pytest.raises(ValueError):
            self.spec.package.open(io.BytesIO(), "wb",
                **{cases.KEY_ARG[self.spec.name]: key})

    @pytest.mark.parametrize("layer", ["zstd", "tar"])
    def test_truncated_zstd_and_tar(self, tmp_path, layer):
        pytest.importorskip("pyzstd")
        module, path = self.spec.module(layer), tmp_path / "f"
        data = os.urandom(200_000)
        if layer == "zstd":
            with module.open(path, "wb", **self.spec.kw) as f:
                f.write(data)
        else:
            with module.open(path, "w", **self.spec.kw) as t:
                _add(t, "a", data)
        blob = path.read_bytes()
        for size in (len(blob) // 2, len(blob) - 40):
            path.write_bytes(blob[:size])
            with pytest.raises(CofferError):
                if layer == "zstd":
                    with module.open(path, "rb", **self.spec.kw) as f:
                        f.read()
                else:
                    with module.open(path, "r", **self.spec.kw) as t:
                        for member in t.getmembers():
                            t.extractfile(member).read()

    def test_invalid_key(self):
        bad = "{not a keyset" if self.spec.name == "tink" else b"not a key"
        with pytest.raises(ValueError):
            self.spec.package.open(io.BytesIO(), "wb", **{cases.KEY_ARG[self.spec.name]: bad})

    # -- zstd and tar ------------------------------------------------------------
    def test_zstd_roundtrip_and_append(self, tmp_path):
        pytest.importorskip("pyzstd")
        zstd, path = self.spec.module("zstd"), tmp_path / "f"
        for mode, data in (("wb", b"a" * 5000), ("ab", b"b" * 10)):
            with zstd.open(path, mode, **self.spec.kw) as f:
                f.write(data)
        with zstd.open(path, "rb", **self.spec.kw) as f:
            assert f.read() == b"a" * 5000 + b"b" * 10

    def test_tar_write_and_append(self, tmp_path):
        pytest.importorskip("pyzstd")
        tar, path = self.spec.module("tar"), tmp_path / "f"
        # 'a' creates a missing archive, then rewrites it
        for name in ("one", "two"):
            with tar.open(path, "a", **self.spec.kw) as t:
                _add(t, name, name.encode())
        with tar.open(path, "r", **self.spec.kw) as t:
            assert t.getnames() == ["one", "two"]
            assert t.extractfile("two").read() == b"two"
        assert list(tmp_path.iterdir()) == [path]

    @pytest.mark.skipif(os.name != "posix", reason="advisory locks")
    def test_tar_second_appender_is_refused(self, tmp_path):
        pytest.importorskip("pyzstd")
        tar, path = self.spec.module("tar"), tmp_path / "f"
        with tar.open(path, "w", **self.spec.kw):
            pass
        with tar.open(path, "a", **self.spec.kw), pytest.raises(BlockingIOError):
            tar.open(path, "a", **self.spec.kw)

    def test_tar_append_to_a_used_file_object_is_refused(self):
        pytest.importorskip("pyzstd")
        tar, buf = self.spec.module("tar"), io.BytesIO()
        with tar.TarFile(None, "a", fileobj=buf, **self.spec.kw) as t:
            _add(t, "a", b"x")
        with pytest.raises(ValueError, match="empty seekable"):
            tar.TarFile(None, "a", fileobj=io.BytesIO(buf.getvalue()), **self.spec.kw)

    def test_tar_unsafe_member_is_not_extracted(self, tmp_path):
        pytest.importorskip("pyzstd")
        tar, path = self.spec.module("tar"), tmp_path / "f"
        with tar.open(path, "w", **self.spec.kw) as t:
            _add(t, "../evil", b"x")
        with tar.open(path, "r", **self.spec.kw) as t, \
                pytest.raises((UnsafeExtractionError, tarfile.TarError)):
            t.extractall(tmp_path / "out")
        assert not (tmp_path / "evil").exists()


class CompatContract(_Base):
    """Files written by the published releases stay readable. The golden files are
    shipped in ``cofferfile_tests/fixtures`` and are never regenerated."""

    FIXTURES: ClassVar = [(release, layer, case) for release in RELEASES
        for layer, items in cases.CASES.items() for case in items]

    def read_golden(self, layer, path, **kwargs):
        if layer == "plain":
            return self.get(path, **kwargs)
        if layer == "zstd":
            with self.spec.module("zstd").open(path, "rb", **self.spec.kw, **kwargs) as f:
                return f.read()
        with self.spec.module("tar").open(path, "r", **self.spec.kw, **kwargs) as t:
            return {m.name: t.extractfile(m).read() for m in t.getmembers()}

    def golden(self, tmp_path, release, layer, case):
        src = cases.fixture_path(self.spec.name, layer, case, release)
        return shutil.copy(src, tmp_path / src.name)

    @staticmethod
    def expected(layer, case):
        if layer == "tar":
            return cases.CASES[layer][case]["members"]
        return cases.expected_bytes(layer, case)

    @pytest.mark.parametrize("release, layer, case", FIXTURES)
    def test_golden_file(self, tmp_path, release, layer, case):
        if layer != "plain":
            pytest.importorskip("pyzstd")
        path = self.golden(tmp_path, release, layer, case)
        fmt, suite = RELEASES[release]
        info = read_format_info(path)
        assert (info.format_versions, info.suite_versions) == ((fmt,), (suite,))
        legacy = {"allow_legacy": True} if fmt == 0 else {}
        assert self.read_golden(layer, path, **legacy) == self.expected(layer, case)
        if fmt == 0:
            with pytest.raises(LegacyFormatError):
                self.read_golden(layer, path)

    @pytest.mark.parametrize("release", ["release_1x", "release_2_0", "release_2_1"])
    def test_append_in_format_1_for_a_rolling_upgrade(self, tmp_path, release):
        path = self.golden(tmp_path, release, "plain", "multi")
        self.put(path, b"+new", "ab", format_version=1)
        assert self.get(path) == self.expected("plain", "multi") + b"+new"
        assert read_format_info(path).format_versions == (1,)

    @pytest.mark.parametrize("release", ["release_1x", "release_2_0", "release_2_1"])
    def test_format_2_can_not_be_appended_to_an_old_file(self, tmp_path, release):
        path = self.golden(tmp_path, release, "plain", "multi")
        before = Path(path).read_bytes()
        with pytest.raises((CofferError, ValueError)):
            self.put(path, b"+new", "ab")
        assert Path(path).read_bytes() == before

    @pytest.mark.parametrize("release", ["release_2_0", "release_2_1"])
    @pytest.mark.parametrize("word, value", [(1, 0), (2, 0), (2, 2)])
    def test_modified_header_of_a_suite_1_file(self, tmp_path, release, word, value):
        path = self.golden(tmp_path, release, "plain", "multi")
        blob = _set_word(Path(path).read_bytes(), word, value)
        with pytest.raises((AuthenticationError, UnsupportedVersionError)):
            self.decrypt(blob, allow_legacy=True)

    def test_golden_file_bound_to_a_context(self, tmp_path):
        src = cases.FIXTURES.parent / "release_3_0" / f"{self.spec.name}_context.bin"
        assert self.decrypt(src.read_bytes(), context=cases.CONTEXT) == cases.CONTEXT_DATA
        for context in (None, "another"):
            with pytest.raises(CofferError):
                self.decrypt(src.read_bytes(), context=context)

    # -- migration and passwords -------------------------------------------------
    @pytest.mark.parametrize("release", list(RELEASES))
    def test_golden_file_converted_by_cofferf(self, tmp_path, release):
        path = self.golden(tmp_path, release, "plain", "multi")
        key = cases.key_for(self.spec.name)
        key = key.encode() if isinstance(key, str) else key
        key_file = tmp_path / "key"
        key_file.write_bytes(key)
        args = ["convert", "--cipher", self.spec.name, "--key-file", str(key_file)]
        if release == "legacy_v0":
            args.append("--allow-legacy")
        assert not cli.main([*args, str(path)])
        assert read_format_info(path).format_versions == (2,)
        assert self.get(path) == self.expected("plain", "multi")

    # the profiles need up to 512 MiB: one at a time
    @pytest.mark.xdist_group("kdf")
    @pytest.mark.parametrize("profile", [1, 2, 3])
    def test_known_derived_key(self, profile):
        expected = cases.KDF_KEYS[self.spec.name]
        if profile not in expected:
            pytest.skip("no such profile")
        cryptor = getattr(self.spec.package, cases.CRYPTOR[self.spec.name])
        _, material = cryptor.derive(cases.KDF_PASSWORD, cases.KDF_SALT, profile=profile)
        assert cases.kdf_value(self.spec.name, material) == expected[profile]
