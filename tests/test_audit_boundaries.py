"""Boundary tests added by the second security audit (report v2.0, 2026-12-12,
Claude Sonnet 5.5 -- see AUDITS.md).

They complement ``test_audit_edges.py`` (report v1.0) and are run against every
installed cipher through the ``cipher`` fixture of ``conftest.py``.

Conventions
-----------
* A plain test pins a limit of the public API at (or just past) its boundary.
* ``*_characterization`` tests document the CURRENT behaviour of a point flagged
  by the audit: if the behaviour is hardened, update them.
* ``xfail(strict=True)`` tests assert the DESIRED behaviour of a finding that is
  still open. They are *expected* to fail today; when the finding is fixed they
  XPASS and (being strict) fail the run, which tells you to remove the marker.
  The finding id (``v2-C-n``) is given in the reason.
"""
import errno
import gc
import io
import os
import random
import stat

import pytest

import cofferfile
from cofferfile import (
    MAX_CHUNK_SIZE,
    META_SIZE,
    META_STRUCT,
    AuthenticationError,
    CofferError,
    EncryptFile,
    IntegrityError,
    LegacyFormatError,
    TruncatedError,
)

from .conftest import CIPHERS, KEY_ARG, KeepBytesIO, make_key, split_chunks

CS = 64  # a small chunk size: many chunks, cheap tests
PAYLOAD = bytes(range(200))  # 200 bytes -> 4 data chunks (64, 64, 64, 8) + the end marker


# ----------------------------------------------------------------- helpers

def chunk_positions(blob):
    pos, out = 0, []
    for chunk in split_chunks(blob):
        out.append(pos)
        pos += len(chunk)
    return out


def rewrite_headers(blob, fmt=None, suite=None):
    """Copy of ``blob`` where the (unauthenticated) format / suite words of
    EVERY chunk header are replaced."""
    out = bytearray(blob)
    for pos in chunk_positions(blob):
        words = list(META_STRUCT.unpack_from(out, pos))
        if fmt is not None:
            words[1] = fmt
        if suite is not None:
            words[2] = suite
        META_STRUCT.pack_into(out, pos, *words)
    return bytes(out)


def region(blob, offset):
    """Name the part of the file ``offset`` belongs to, and the distance from
    the end of its chunk payload."""
    for pos in chunk_positions(blob):
        size = META_STRUCT.unpack_from(blob, pos)[0]
        end = pos + META_SIZE + size
        if pos <= offset < end:
            rel = offset - pos
            if rel < 4:
                return "size", 0
            if rel < 8:
                return "format", 0
            if rel < 12:
                return "suite", 0
            if rel < META_SIZE:
                return "reserved", 0
            return "payload", end - offset
    raise AssertionError(offset)


class Dribble(KeepBytesIO):
    """A file object returning at most ``step`` bytes per read(): a socket, a pipe..."""

    step = 1

    def read(self, size=-1):
        if size is None or size < 0 or size > self.step:
            size = self.step
        return super().read(size)


# ----------------------------------------------- chunking: sizes at the edges

@pytest.mark.parametrize("length", [0, 1, CS - 1, CS, CS + 1, 2 * CS - 1, 2 * CS, 2 * CS + 1, 3 * CS])
def test_round_trip_and_chunk_count_around_chunk_size_multiples(cipher, length):
    """Data chunks = ceil(length / chunk_size); a stream always ends with ONE extra
    end-of-stream chunk, even when length is an exact multiple of chunk_size."""
    data = bytes(random.Random(length).randrange(256) for _ in range(length))
    blob = cipher.encrypt(data, chunk_size=CS)
    assert len(split_chunks(blob)) == -(-length // CS) + 1
    assert cipher.decrypt(blob) == data


def test_chunk_size_of_one_byte_round_trips(cipher):
    data = b"abc"
    blob = cipher.encrypt(data, chunk_size=1)
    assert len(split_chunks(blob)) == 4  # 3 data chunks + the end marker
    assert cipher.decrypt(blob) == data


def test_largest_writable_chunk_always_fits_max_chunk_size(cipher):
    """A file we can write must be readable with the default max_chunk_size:
    check the expansion of the cipher (measured on 1 MiB, the expansion is
    affine) against the biggest accepted chunk_size (MAX_CHUNK_SIZE // 2)."""
    n = 1024 * 1024
    blob = cipher.encrypt(bytes(n), chunk_size=n)
    payload = len(split_chunks(blob)[0]) - META_SIZE
    ratio = payload / n
    assert ratio < 1.34  # Fernet's base64 is the worst case (4/3)
    assert (MAX_CHUNK_SIZE // 2) * ratio + 4096 < MAX_CHUNK_SIZE


# --------------------------------------------- truncation, at every offset

def test_truncation_at_every_offset_is_detected(cipher):
    blob = cipher.encrypt(PAYLOAD, chunk_size=CS)
    for cut in range(len(blob)):
        with pytest.raises(TruncatedError):
            cipher.decrypt(blob[:cut])


@pytest.mark.parametrize("extra, error", [
    (1, TruncatedError), (META_SIZE - 1, TruncatedError),   # an incomplete header
    (META_SIZE, CofferError), (META_SIZE + 1, CofferError),  # a complete header of garbage
])
def test_trailing_garbage_boundaries(cipher, extra, error):
    """Bytes after the end marker are never silently accepted: fewer than 32 of
    them are an unfinished header, 32 or more are a (hostile) chunk."""
    blob = cipher.encrypt(PAYLOAD, chunk_size=CS)
    with pytest.raises(error):
        cipher.decrypt(blob + b"\x00" * extra)


# ---------------------------------- single-bit mutations, every offset, every bit

def test_no_single_bit_flip_ever_changes_the_plaintext(cipher):
    """Flip two bits of every byte of the file. The only flips accepted are those in
    the UNAUTHENTICATED zones, and they never change what is read:

    * the 5 reserved header words (finding F-4, known);
    * Fernet only: the unused low bits of the last base64 character of a token
      (non-canonical base64, finding v2-F-2): same decoded token, same plaintext.
    """
    payload = PAYLOAD[:100]
    blob = cipher.encrypt(payload, chunk_size=40)  # 40 + 40 + 20 bytes + end marker
    assert cipher.decrypt(blob) == payload
    accepted = []
    for offset in range(len(blob)):
        for bit in (offset % 8, (offset * 3 + 1) % 8):  # two different bits per byte
            mutated = bytearray(blob)
            mutated[offset] ^= 1 << bit
            try:
                data = cipher.decrypt(bytes(mutated))
            except Exception:  # noqa: BLE001 - any refusal is fine here
                continue
            assert data == payload, f"plaintext changed silently (offset {offset}, bit {bit})"
            accepted.append(region(blob, offset))
    for where, from_end in accepted:
        assert where == "reserved" or (cipher.name == "fernet" and where == "payload" and from_end <= 4), (
            f"undetected modification in the authenticated zone '{where}' ({from_end} from the end)")


def test_multi_byte_corruption_is_never_accepted_with_other_data(cipher):
    rnd = random.Random(2026)
    blob = cipher.encrypt(PAYLOAD, chunk_size=CS)
    for _ in range(400):
        mutated = bytearray(blob)
        for _ in range(rnd.randrange(1, 9)):
            mutated[rnd.randrange(len(mutated))] = rnd.randrange(256)
        try:
            assert cipher.decrypt(bytes(mutated)) == PAYLOAD
        except (CofferError, ValueError, EOFError):
            pass


# ------------------------------------------------ hostile files: no surprises

def test_hostile_files_only_raise_documented_exceptions(cipher):
    """Random headers + random payloads must end in CofferError / ValueError /
    EOFError, never in IndexError, struct.error, OverflowError, MemoryError..."""
    rnd = random.Random(7)
    for _ in range(300):
        size = rnd.choice([0, 1, 15, 16, 31, 32, 33, 60, 100, rnd.randrange(0, 300)])
        header = META_STRUCT.pack(size, rnd.choice([0, 1, 1, 2, 0xFFFFFFFF]),
            rnd.choice([0, 1, 1, 2, 0xFFFFFFFF]), 0, 0, 0, 0, 0)
        blob = header + os.urandom(max(0, size + rnd.choice([-3, 0, 0, 5])))
        try:
            cipher.decrypt(blob)
        except (CofferError, ValueError, EOFError):
            pass


def test_reader_that_returns_one_byte_at_a_time(cipher):
    """A fileobj which returns 1 byte per read() (pipe, socket) must give the same
    data, without being quadratic (the partial chunk is accumulated)."""
    blob = cipher.encrypt(PAYLOAD, chunk_size=CS)
    for step in (1, 3, META_SIZE - 1):
        source = Dribble(blob)
        source.step = step
        with cipher.mod.open(source, "rb", **cipher.key_kw) as f:
            assert f.read() == PAYLOAD


@pytest.mark.parametrize("size", [1, CS - 1, CS, CS + 1, 2 * CS, 10_000, -1])
def test_read_sizes_around_chunk_boundaries(cipher, size):
    blob = cipher.encrypt(PAYLOAD, chunk_size=CS)
    got = bytearray()
    with cipher.mod.open(KeepBytesIO(blob), "rb", **cipher.key_kw) as f:
        while True:
            part = f.read(size)
            if not part:
                break
            got += part
    assert bytes(got) == PAYLOAD


def test_seek_boundaries_match_gzip_semantics(cipher):
    blob = cipher.encrypt(PAYLOAD, chunk_size=CS)
    with cipher.mod.open(KeepBytesIO(blob), "rb", **cipher.key_kw) as f:
        assert f.seek(CS) == CS and f.read(1) == PAYLOAD[CS:CS + 1]       # on a chunk boundary
        assert f.seek(CS - 1) == CS - 1 and f.read(2) == PAYLOAD[CS - 1:CS + 1]  # straddling it
        assert f.seek(len(PAYLOAD)) == len(PAYLOAD) and f.read() == b""   # exactly at the end
        assert f.seek(len(PAYLOAD) + 50) == len(PAYLOAD)                  # past the end: clamped
        assert f.seek(-5, io.SEEK_END) == len(PAYLOAD) - 5
        assert f.read() == PAYLOAD[-5:]
        assert f.seek(-10_000) == 0                                       # before the start: clamped
        assert f.tell() == 0 and f.read(3) == PAYLOAD[:3]


# --------------------------------- downgrade to the legacy (unauthenticated) format

DOWNGRADES = [(0, 1), (1, 0), (0, 0)]


@pytest.mark.parametrize("fmt, suite", DOWNGRADES)
def test_downgrade_is_always_refused_with_allow_legacy_false(cipher, fmt, suite):
    blob = rewrite_headers(cipher.encrypt(PAYLOAD, chunk_size=CS), fmt, suite)
    with pytest.raises((LegacyFormatError, IntegrityError)):
        cipher.decrypt(blob, allow_legacy=False)


@pytest.mark.parametrize("fmt, suite", [(0, 1), (1, 0)])
def test_partial_downgrade_is_refused_by_default(cipher, fmt, suite):
    """Rewriting only ONE of the two words never works, for any cipher."""
    blob = rewrite_headers(cipher.encrypt(PAYLOAD, chunk_size=CS), fmt, suite)
    with pytest.raises(CofferError):
        cipher.decrypt(blob)


def test_downgrade_00_is_refused_by_the_aead_ciphers(cipher):
    """AES-OCB and Tink pass the header as associated data: even with the default
    allow_legacy=True a rewritten header fails the authentication."""
    if cipher.name not in ("aes", "tink"):
        pytest.skip("Fernet / NaCl embed a copy of the header: see the test below")
    blob = rewrite_headers(cipher.encrypt(PAYLOAD, chunk_size=CS), 0, 0)
    with pytest.raises(AuthenticationError):
        cipher.decrypt(blob)


def test_downgrade_00_must_be_refused_by_default(cipher):
    """FINDING v2-C-1 (refines F-3), FIXED.

    Rewriting BOTH header words to 0 used to make the Fernet and NaCl readers take
    the suite-0 path, which did not check the header copy embedded in the
    plaintext: every chunk was accepted as a legacy chunk (no sequence checks) with
    a 58-byte inner header prepended to its data. The suite-0 path now refuses a
    plaintext which starts with the copy of a header (``Cryptor._refuse_header_copy``).
    """
    blob = rewrite_headers(cipher.encrypt(PAYLOAD, chunk_size=CS), 0, 0)
    with pytest.raises(CofferError):
        cipher.decrypt(blob)


def test_forged_removal_after_downgrade_must_not_be_accepted(cipher):
    """Same finding (v2-C-1, FIXED), impact version: drop the end marker and a data chunk."""
    blob = rewrite_headers(cipher.encrypt(PAYLOAD, chunk_size=CS), 0, 0)
    chunks = split_chunks(blob)
    forged = b"".join(chunks[:1] + chunks[2:-1])  # no chunk 1, no end marker
    with pytest.raises(CofferError):
        cipher.decrypt(forged)


# -------------------- whole streams: the documented limit of append mode (v2-C-4)

def test_whole_stream_splice_and_reorder_characterization(cipher):
    """FORMAT.md documents that a whole stream can be removed or replayed. The same
    holds for streams of ANOTHER file written with the same key, and for their
    order: each stream only proves itself. Pinned here; bind the streams to a
    context (filename, id...) at application level if this matters."""
    a = cipher.encrypt(b"A" * 100, chunk_size=CS)
    b = cipher.encrypt(b"B" * 100, chunk_size=CS)
    assert cipher.decrypt(a + b) == b"A" * 100 + b"B" * 100   # splice of two files
    assert cipher.decrypt(b + a) == b"B" * 100 + b"A" * 100   # reorder
    assert cipher.decrypt(a + a) == b"A" * 200                # replay


def test_a_single_chunk_cannot_be_replayed_inside_a_stream(cipher):
    chunks = split_chunks(cipher.encrypt(PAYLOAD, chunk_size=CS))
    for forged in (chunks[:2] + chunks[1:],               # duplicate
                   [chunks[1], chunks[0]] + chunks[2:],  # swap
                   chunks[:1] + chunks[2:]):             # removal
        with pytest.raises(CofferError):
            cipher.decrypt(b"".join(forged))


# --------------------------------------------------------- atomic destination name

def test_atomic_accepts_a_name_of_241_bytes(tmp_path, cipher):
    """The temporary file is named ``.<name>.<8 random>.tmp`` (+14 bytes)."""
    name = "a" * 241
    cipher.mod.open(str(tmp_path / name), "wb", atomic=True, **cipher.key_kw).close()
    assert (tmp_path / name).exists()


def test_atomic_must_accept_every_valid_destination_name(tmp_path, cipher):
    """FINDING v2-C-5 (FIXED): a destination whose name is valid (<= NAME_MAX) but
    longer than 241 bytes worked with atomic=False and failed with atomic=True
    (ENAMETOOLONG), because the temporary name embedded the destination's name. The
    temporary name is now short and fixed (``.coffer-XXXXXXXX.tmp``)."""
    name_max = os.pathconf(tmp_path, "PC_NAME_MAX")
    if name_max < 255:
        pytest.skip("needs NAME_MAX >= 255")
    name = "b" * name_max
    cipher.mod.open(str(tmp_path / name), "wb", **cipher.key_kw).close()   # fine without atomic
    (tmp_path / name).unlink()
    cipher.mod.open(str(tmp_path / name), "wb", atomic=True, **cipher.key_kw).close()
    assert (tmp_path / name).exists()
    assert [p.name for p in tmp_path.iterdir()] == [name]       # no temporary file left


def test_atomic_temporary_name_does_not_depend_on_the_destination(tmp_path, cipher):
    f = cipher.mod.open(str(tmp_path / "some-destination.bin"), "wb", atomic=True, **cipher.key_kw)
    try:
        names = [p.name for p in tmp_path.iterdir()]
        assert len(names) == 1
        assert names[0].startswith(".coffer-") and names[0].endswith(".tmp")
        assert "destination" not in names[0]
    finally:
        f.close()
    assert [p.name for p in tmp_path.iterdir()] == ["some-destination.bin"]


def test_atomic_to_a_directory_fails_at_once_and_leaves_nothing(tmp_path, cipher):
    """FINDING v2-C-5 (second part, FIXED): the error used to come when the file was
    closed, after all the data was written. It is raised by open(), like without atomic."""
    target = tmp_path / "adir"
    target.mkdir()
    with pytest.raises(IsADirectoryError):
        cipher.mod.open(str(target), "wb", atomic=True, **cipher.key_kw)
    assert [p.name for p in tmp_path.iterdir()] == ["adir"]


# --------------------------------------------------- files: symlinks, abort, GC

@pytest.mark.skipif(not hasattr(os, "symlink"), reason="needs symlinks")
def test_symlink_policy(tmp_path, cipher):
    victim = tmp_path / "victim.txt"
    link = tmp_path / "link.enc"
    victim.write_text("PRECIOUS")
    link.symlink_to(victim)
    # nofollow=True refuses, and the target is untouched
    with pytest.raises(OSError):
        cipher.mod.open(str(link), "wb", nofollow=True, **cipher.key_kw)
    assert victim.read_text() == "PRECIOUS"
    # atomic=True replaces the LINK, never the target
    with cipher.mod.open(str(link), "wb", atomic=True, **cipher.key_kw) as f:
        f.write(b"x")
    assert not link.is_symlink() and victim.read_text() == "PRECIOUS"


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="needs symlinks")
def test_default_open_writes_through_a_symlink_characterization(tmp_path, cipher):
    """CHARACTERIZATION (v2-C-8, Info): like open(), the default follows a symlink
    and truncates its target. In a directory others can write to, pass nofollow=True
    or atomic=True."""
    victim = tmp_path / "victim.txt"
    link = tmp_path / "link.enc"
    victim.write_text("PRECIOUS")
    link.symlink_to(victim)
    with cipher.mod.open(str(link), "wb", **cipher.key_kw) as f:
        f.write(b"x")
    assert victim.read_bytes() != b"PRECIOUS"


def test_file_that_was_never_closed_is_never_corrupt(tmp_path, cipher):
    """Dropping a writer without close() (v2-C-9, Info): whether the garbage
    collector seals the file depends on the finalisation order of the inner
    objects, so BOTH outcomes happen. The invariant: the result is either the
    complete data (sealed) or a TruncatedError -- never altered data."""
    path = str(tmp_path / "gc.enc")
    f = cipher.mod.open(path, "wb", **cipher.key_kw)
    f.write(b"partial")
    del f
    gc.collect()
    try:
        with cipher.mod.open(path, "rb", **cipher.key_kw) as r:
            assert r.read() == b"partial"
    except TruncatedError:
        pass


def test_exception_inside_with_leaves_a_truncated_file(tmp_path, cipher):
    path = str(tmp_path / "abort.enc")
    with pytest.raises(RuntimeError):
        with cipher.mod.open(path, "wb", **cipher.key_kw) as f:
            f.write(b"partial")
            raise RuntimeError("boom")
    with pytest.raises(TruncatedError):
        with cipher.mod.open(path, "rb", **cipher.key_kw) as r:
            r.read()


def test_two_concurrent_appenders_are_detected_not_silently_mixed(tmp_path, cipher):
    """No locking (v2-C-9, Info): two handles appending to the same file interleave
    their chunks. The damage is DETECTED at read time (IntegrityError), never
    silent. Serialise writers (filelock...) at application level."""
    path = str(tmp_path / "concurrent.enc")
    with cipher.mod.open(path, "wb", chunk_size=CS, **cipher.key_kw) as f:
        f.write(b"base-")
    a = cipher.mod.open(path, "ab", chunk_size=CS, **cipher.key_kw)
    b = cipher.mod.open(path, "ab", chunk_size=CS, **cipher.key_kw)
    a.write(b"A" * 300)
    b.write(b"B" * 300)
    a.flush()
    b.flush()
    a.close()
    b.close()
    with pytest.raises(IntegrityError):
        with cipher.mod.open(path, "rb", **cipher.key_kw) as r:
            r.read()


def test_forward_seek_in_write_mode_writes_zeros(cipher):
    """gzip-like emulation: seek(n) writes n zero bytes. A caller-controlled offset
    is therefore a disk-filling primitive (v2-C-10, Info): validate it."""
    buf = KeepBytesIO()
    with cipher.mod.open(buf, "wb", chunk_size=CS, **cipher.key_kw) as f:
        f.write(b"ab")
        f.seek(10)
        assert f.tell() == 10
        f.write(b"cd")
        with pytest.raises(io.UnsupportedOperation):
            f.seek(0)  # backwards
        with pytest.raises(io.UnsupportedOperation):
            f.seek(0, io.SEEK_END)
    assert cipher.decrypt(buf.getvalue()) == b"ab" + b"\0" * 8 + b"cd"


def test_seek_in_write_mode_returns_the_new_position(cipher, request):
    """FINDING v2-C-10b (OPEN, Low): seek() returns ``self.offset``, which only counts
    the bytes already flushed through the write buffer: after f.seek(10) it
    returns 2 (the data written before), not 10, although tell() says 10."""
    request.applymarker(pytest.mark.xfail(strict=True, reason="v2-C-10b: stale return value"))
    with cipher.mod.open(KeepBytesIO(), "wb", chunk_size=CS, **cipher.key_kw) as f:
        f.write(b"ab")
        assert f.seek(10) == 10


# ------------------------------------------------- the public API of the wrappers

def test_max_chunk_size_is_reachable_from_the_public_open(cipher):
    """FINDING v2-C-2 (FIXED): the cap on the size of an *unauthenticated* chunk
    (default 64 MiB, 240 MiB of RAM measured for one hostile AES chunk) can only be
    lowered through ``EncryptFile(cryptor=..., max_chunk_size=...)``: none of the
    four ``open()`` / ``XxxFile`` accepted it. They all do now (and so do their
    ``tar`` and ``zstd`` layers, see ``test_max_chunk_size.py``)."""
    blob = cipher.encrypt(PAYLOAD, chunk_size=CS)
    with cipher.mod.open(KeepBytesIO(blob), "rb", max_chunk_size=1024, **cipher.key_kw) as f:
        assert f.read() == PAYLOAD


def test_max_chunk_size_works_through_the_engine(cipher):
    """The engine honours it, and a chunk announcing more than the cap is refused
    BEFORE anything is buffered (the file below is only 32 bytes long)."""
    header = META_STRUCT.pack(2048, 1, 1, 0, 0, 0, 0, 0)
    with EncryptFile(None, "rb", fileobj=KeepBytesIO(header), cryptor=cipher.name,
            max_chunk_size=1024, **cipher.key_kw) as f:
        with pytest.raises(ValueError, match="too large"):
            f.read()


# ------------------------------------------------------------- KDF guard rails

OWASP_SCRYPT_N = 2 ** 17      # OWASP Password Storage Cheat Sheet: N=2^17, r=8, p=1
OWASP_ARGON2_KIB = 19 * 1024  # argon2id: m=19 MiB, t=2, p=1


def _default_kdf(name):
    module = {"aes": "aesfile", "fernet": "fernetfile", "nacl": "naclfile", "tink": "tinkfile"}[name]
    cryptor = {"aes": "AesCryptor", "fernet": "FernetCryptor", "nacl": "NaclCryptor", "tink": "TinkCryptor"}[name]
    cls = getattr(__import__(module), cryptor)
    return cls.kdf_params()


def test_default_kdf_profile_meets_the_owasp_minimum(cipher):
    """Regression guard on the *default* profile (the frozen old ones may be lower)."""
    params = _default_kdf(cipher.name)
    if "N" in params:
        assert params["N"] >= OWASP_SCRYPT_N and params["r"] >= 8 and params["p"] >= 1
    elif "memory_cost" in params:  # fernet: argon2id, KiB
        assert params["memory_cost"] >= OWASP_ARGON2_KIB and params["iterations"] >= 2
    else:  # nacl: argon2id, bytes
        assert params["algo"] == "argon2id"
        assert params["mem"] >= OWASP_ARGON2_KIB * 1024 and params["ops"] >= 2


def test_every_profile_has_a_salt_len_the_derive_helper_enforces(cipher):
    """The salt boundary is ``salt_len`` for every profile: one byte less is refused,
    exactly salt_len and more are accepted (NaCl: libsodium wants exactly 16)."""
    cls = type(cipher_cryptor(cipher))
    for number in cls.KDF_PROFILES.numbers:
        params = cls.kdf_params(number)
        n = params["salt_len"]
        fast = _fast_derive_kwargs(cipher.name)
        with pytest.raises((ValueError, TypeError)):
            cls.derive("pw", salt=os.urandom(n - 1), profile=number, **fast)
        salt, _key = cls.derive("pw", salt=os.urandom(n), profile=number, **fast)
        assert len(salt) == n


def cipher_cryptor(cipher):
    return cofferfile.EncryptFile.cryptor_factory(cipher.name)(**cipher.key_kw)


def _fast_derive_kwargs(name):
    """Cheapest accepted cost for a test (the production profiles are slow by design)."""
    if name == "fernet":
        return {"iterations": 1, "lanes": 1, "memory_cost": 8, "allow_weak": True}
    if name == "nacl":
        return {"ops": 3, "mem": 8192, "allow_weak": True}
    return {"N": 2 ** 10, "allow_weak": True}


def test_derive_cost_floors_are_the_weakest_frozen_profile(cipher):
    """FINDING v2-C-3 (FIXED): the floors added for F-2 only stopped the absurd
    (scrypt N=2**10 = 1 MiB; none at all for Fernet and NaCl). Every cipher now floors
    its cost parameters at the weakest frozen profile it ever shipped, and
    ``allow_weak=True`` lifts the floor on purpose."""
    cls = type(cipher_cryptor(cipher))
    floors = cls.kdf_floors()
    assert floors and set(floors) == set(cls.KDF_FLOOR_KEYS)
    profiles = [cls.KDF_PROFILES.params(n) for n in cls.KDF_PROFILES.numbers]
    for key, floor in floors.items():
        assert floor == min(p[key] for p in profiles if key in p)
        cls._check_kdf_floors(**{key: floor})                      # at the floor: accepted
        if floor > 1:
            with pytest.raises(ValueError, match="allow_weak"):
                cls._check_kdf_floors(**{key: floor - 1})          # just below: refused
            cls._check_kdf_floors(allow_weak=True, **{key: floor - 1})
    cls._check_kdf_floors(**{key: None for key in floors})         # None = take the profile's
    with pytest.raises(ValueError, match="allow_weak"):
        cls.derive("pw", **{k: v for k, v in _below_floor(cls).items()})


def _below_floor(cls):
    """One cost override just below the floor of the first floored parameter."""
    key = cls.KDF_FLOOR_KEYS[0]
    return {key: max(cls.kdf_floors()[key] - 1, 0)}


# ---------------------------------------------------- the key survives its caller

def test_wiping_the_callers_key_buffer_after_opening_changes_nothing(cipher):
    """FINDING v2-A-1 (AesFile only), FIXED: AesFile used to keep a *reference* to a
    bytearray / memoryview key and to build the AES object at every chunk. A caller
    who zeroes its buffer after opening the file (good hygiene) silently got a file
    encrypted with an all-zero key. The key is now copied at once, like the other
    ciphers do."""
    make = {"aes": lambda: bytearray(os.urandom(32)), "fernet": lambda: bytearray(make_key("fernet")),
            "nacl": lambda: bytearray(os.urandom(32)), "tink": None}[cipher.name]
    if make is None:
        pytest.skip("Tink keysets are str: immutable")
    key = make()
    original = bytes(key)
    buf = KeepBytesIO()
    try:
        f = cipher.mod.open(buf, "wb", **{cipher.key_arg: key})
    except (TypeError, ValueError):
        pytest.skip("this cipher refuses a bytearray key")
    key[:] = b"\x00" * len(key)
    f.write(b"top secret" * 10)
    f.close()
    with cipher.mod.open(KeepBytesIO(buf.getvalue()), "rb", **{cipher.key_arg: original}) as r:
        assert r.read() == b"top secret" * 10


def test_key_material_is_not_echoed_by_error_messages(cipher):
    """No exception message or repr of the file object contains the key."""
    key = cipher.key_kw[cipher.key_arg]
    secret = key.decode() if isinstance(key, bytes) and cipher.name == "fernet" else (
        key if isinstance(key, str) else key.hex())
    f = cipher.mod.open(KeepBytesIO(), "wb", **cipher.key_kw)
    assert secret[:16] not in repr(f) + str(vars(f))
    f.close()
    if cipher.name in ("fernet", "tink"):
        bad = key[:-4] + (b"!!!!" if isinstance(key, bytes) else "!!!!")
    else:
        bad = os.urandom(7)
    with pytest.raises((ValueError, TypeError, Exception)) as info:
        cipher.mod.open(KeepBytesIO(), "wb", **{cipher.key_arg: bad})
    assert secret[:16] not in repr(info.value) + str(info.value)


def test_unknown_cipher_for_every_registered_name_is_listed():
    """cryptor_factory(None) lists the installed ciphers; the four wrappers register
    exactly one name each (an entry point named twice makes the factory refuse)."""
    names = sorted(ep.name for ep in EncryptFile.cryptor_factory(None))
    for name in CIPHERS:
        if names.count(name):
            assert names.count(name) == 1
    with pytest.raises(ValueError):
        EncryptFile.cryptor_factory("no-such-cipher")


def test_all_ciphers_agree_on_the_container_header(cipher):
    """Every cipher writes the same 32-byte header layout: size, format 1, the suite,
    five zero words. A guard for third-party implementations (see FORMAT.md)."""
    blob = cipher.encrypt(b"x", chunk_size=CS)
    for chunk in split_chunks(blob):
        size, fmt, suite, *reserved = META_STRUCT.unpack_from(chunk)
        assert size == len(chunk) - META_SIZE
        assert fmt == cofferfile.formats.CURRENT_FORMAT_VERSION
        assert suite >= 1 and reserved == [0] * 5


def test_stat_mode_of_new_files_is_private_even_with_the_atomic_option(tmp_path, cipher):
    for atomic in (False, True):
        path = tmp_path / f"private-{atomic}.enc"
        with cipher.mod.open(str(path), "wb", atomic=atomic, **cipher.key_kw) as f:
            f.write(b"x")
        mode = stat.S_IMODE(path.stat().st_mode)
        assert mode & 0o077 == 0, oct(mode)
    assert errno  # (imported for readers adapting these tests to other platforms)
