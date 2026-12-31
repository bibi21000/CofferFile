"""Perverse boundary tests of the audit v8.0 (2026-12-26, see AUDITS.md).

Author: Claude (Anthropic), Claude Sonnet 5.6.

The earlier suites attack the *bytes* of a file (bit flips, truncation). These attack
everything around them: every possible splicing of the chunks, a source and a sink which
answer one byte at a time, a sink which fails at *each* of its write() calls, writers
which are forgotten, and arguments which are wrong in ways that still look plausible.

Only the engine is exercised, with the identity cipher of the base :class:`Cryptor`: what
is tested is the framing, the reader and the writer. No crypto backend is needed.

The findings with a test here were all fixed after the audit: these are regression tests.
"""
import errno
import gc
import io
import itertools
import os
import random
import stat
import tarfile
import warnings

import pytest

import cofferfile
from cofferfile import META_SIZE, META_STRUCT, Cryptor, EncryptFile, read_format_info
from cofferfile.errors import CofferError, IntegrityError, UnsupportedVersionError


@pytest.fixture(autouse=True)
def identity_cryptor(monkeypatch):
    monkeypatch.setattr(EncryptFile, "cryptor_factory",
        classmethod(lambda cls, name=None: Cryptor))


class Keep(io.BytesIO):
    """A BytesIO which survives close()."""

    def close(self):
        pass


def writer(target, mode="wb", **kwargs):
    if isinstance(target, (str, os.PathLike)):
        return EncryptFile(target, mode, cryptor="plain", **kwargs)
    return EncryptFile(fileobj=target, mode=mode, cryptor="plain", **kwargs)


def reader(source, **kwargs):
    return writer(source, "rb", **kwargs)


def encrypt(data, chunk_size=3):
    out = Keep()
    with writer(out, chunk_size=chunk_size) as f:
        f.write(data)
    return out.getvalue()


def decrypt(blob):
    with reader(io.BytesIO(blob)) as f:
        return f.read()


def chunks_of(blob):
    found, pos = [], 0
    while pos < len(blob):
        end = pos + META_SIZE + META_STRUCT.unpack_from(blob, pos)[0]
        found.append(blob[pos:end])
        pos = end
    assert pos == len(blob)
    return found


# --------------------------------------------------------------------------------------
# 1. Every splicing of the chunks of two streams, not only one removal or one swap
# --------------------------------------------------------------------------------------

def test_every_splicing_of_the_chunks_is_refused_but_the_streams_themselves():
    """All the sequences of 1 to 6 chunks drawn, with repetition, from two streams.

    55 986 files. Since format 2 the only ones which may be read are the two streams alone: not
    even concatenations of whole streams.
    """
    streams = [chunks_of(encrypt(b"abcdef")), chunks_of(encrypt(b"UVWXYZ"))]
    contents = [b"abcdef", b"UVWXYZ"]
    alphabet = [chunk for stream in streams for chunk in stream]
    assert len(alphabet) == 6       # 2 data chunks and 1 end marker, twice

    legitimate = {}
    for count in (1,):
        for picked in itertools.product(range(2), repeat=count):
            key = tuple(c for i in picked for c in streams[i])
            if len(key) <= 6:
                legitimate[key] = b"".join(contents[i] for i in picked)

    accepted = 0
    for length in range(1, 7):
        for sequence in itertools.product(alphabet, repeat=length):
            # The Cryptor alone: the whole file in one call, then "is it complete?"
            cryptor = Cryptor()
            try:
                plain = cryptor.decrypt(b"".join(sequence)) or b""
                cryptor.check_complete()
            except IntegrityError:
                assert sequence not in legitimate
                continue
            assert legitimate.get(sequence) == plain, sequence
            accepted += 1
    assert accepted == len(legitimate) == 2


# --------------------------------------------------------------------------------------
# 2. A source and a sink which cooperate as little as the io contract allows
# --------------------------------------------------------------------------------------

class Dribble(io.RawIOBase):
    """Returns 1 to ``most`` bytes per call, whatever is asked."""

    def __init__(self, data, rng, most):
        super().__init__()
        self.data, self.pos, self.rng, self.most = data, 0, rng, most

    def readable(self):
        return True

    def read(self, size=-1):
        step = self.rng.randint(1, self.most)
        if size >= 0:
            step = min(step, size)
        part = self.data[self.pos:self.pos + step]
        self.pos += len(part)
        return part


class Sip(io.RawIOBase):
    """Accepts 1 to ``most`` bytes per write()."""

    def __init__(self, rng, most):
        super().__init__()
        self.got, self.rng, self.most = bytearray(), rng, most

    def writable(self):
        return True

    def write(self, data):
        step = min(len(data), self.rng.randint(1, self.most))
        self.got += bytes(data[:step])
        return step

    def close(self):
        pass


@pytest.mark.parametrize("seed", range(40))
def test_one_byte_sinks_and_sources_with_flushes_between_streams(seed):
    rng = random.Random(seed)
    most = rng.choice((1, 2, META_SIZE - 1, META_SIZE, META_SIZE + 1))
    sink, expected = Sip(rng, most), bytearray()
    for session in range(rng.randint(1, 3)):     # one stream per session
        with writer(sink, "wb", chunk_size=rng.randint(1, 9), format_version=1,
                    write_buffer_size=rng.randint(1, 50)) as f:
            for _ in range(rng.randint(0, 12)):
                part = bytes([rng.randrange(256)]) * rng.randint(0, 20)
                f.write(part)
                expected += part
                if rng.random() < 0.3:
                    f.flush()
    got = bytearray()
    with reader(Dribble(bytes(sink.got), rng, most)) as f:
        while True:
            part = rng.choice((f.read, f.read1, f.readline))(rng.randint(1, 30))
            if not part:
                break
            got += part
            assert f.tell() == len(got)
        assert f.read() == b""
    assert got == expected


# --------------------------------------------------------------------------------------
# 3. A sink which fails at each of its calls, once, then works again (disk space freed)
# --------------------------------------------------------------------------------------

class FailsOnce(Keep):
    def __init__(self, at, taken=0):
        super().__init__()
        self.calls, self.at, self.taken = 0, at, taken

    def write(self, data):
        self.calls += 1
        if self.calls == self.at:
            if self.taken:
                super().write(bytes(data[:self.taken]))
            raise OSError(errno.ENOSPC, "injected")
        return super().write(data)


def _write_through_a_failure(sink):
    data = bytes(range(64))
    f = writer(sink, chunk_size=4, write_buffer_size=8)
    try:
        for i in range(0, len(data), 8):
            f.write(data[i:i + 8])
    except OSError:
        pass
    try:
        f.close()
    except OSError:
        pass
    return data


@pytest.mark.parametrize("taken", [0, 1, META_SIZE, META_SIZE + 4])
def test_a_failed_write_never_yields_silently_wrong_data(taken):
    """Whatever call fails, and however much of it reached the disk, the result is the
    complete data, an error, or (failure of the very end) a truncation: never a lie."""
    for at in range(1, 40):
        sink = FailsOnce(at, taken)
        data = _write_through_a_failure(sink)
        try:
            got = decrypt(sink.getvalue())
        except (CofferError, ValueError):
            continue
        assert data.startswith(got) and len(got) % 8 == 0, (at, taken)


def test_close_after_a_failed_write_never_commits_an_unreadable_atomic_file(tmp_path, monkeypatch):
    target = tmp_path / "vault"
    real = cofferfile._write_all
    broken = []

    for fail_at in range(1, 12):
        with writer(target) as f:
            f.write(b"previous good version")
        calls = []

        def once(fileobj, data, calls=calls, fail_at=fail_at):
            calls.append(None)
            if len(calls) == fail_at:
                raise OSError(errno.ENOSPC, "injected")
            real(fileobj, data)

        monkeypatch.setattr(cofferfile, "_write_all", once)
        f = writer(target, atomic=True, chunk_size=4, write_buffer_size=8)
        try:
            for _ in range(8):
                f.write(b"newdata!")
        except OSError:
            pass
        try:
            f.close()
        except OSError:
            pass
        monkeypatch.setattr(cofferfile, "_write_all", real)
        try:
            content = decrypt(target.read_bytes())
        except (CofferError, ValueError):
            broken.append(fail_at)
            continue
        assert content in (b"previous good version", b"newdata!" * 8)
    assert broken == [], f"destination destroyed when write() call(s) {broken} failed"


# --------------------------------------------------------------------------------------
# 4. Writers which are never closed
# --------------------------------------------------------------------------------------

@pytest.mark.parametrize("in_a_reference_cycle", [False, True])
def test_a_forgotten_atomic_writer_does_not_replace_the_destination(tmp_path, in_a_reference_cycle):
    target = tmp_path / "vault"
    target.write_bytes(b"previous good version")

    def save():
        f = writer(target, atomic=True)
        f.write(b"half of the new")
        if in_a_reference_cycle:
            cycle = [f]
            cycle.append(cycle)
        raise RuntimeError("the application fails here, outside of a with block")

    with pytest.raises(RuntimeError):
        save()
    gc.collect()
    assert target.read_bytes() == b"previous good version"


@pytest.mark.parametrize("bad", [{"encoding": "no-such-codec"}, {"newline": "\t"},
                                 {"encoding": "utf-8\0"}])
def test_bad_text_arguments_do_not_destroy_an_atomic_destination(tmp_path, bad):
    target = tmp_path / "vault"
    target.write_bytes(b"previous good version")
    with pytest.raises((LookupError, ValueError, TypeError)):
        cofferfile._open_t(str(target), "wt", cryptor="plain", atomic=True, **bad)
    gc.collect()
    assert target.read_bytes() == b"previous good version"


# --------------------------------------------------------------------------------------
# 5. The corners of the fixes of v8-C-1, -2 and -3
# --------------------------------------------------------------------------------------

def _broken_writer(tmp_path, atomic=True, error=None):
    """A writer whose first chunk failed to reach the disk."""
    target = tmp_path / "vault"
    target.write_bytes(b"previous good version")
    real = cofferfile._write_all

    def fail(fileobj, data):
        raise error or OSError(errno.ENOSPC, "injected")

    f = writer(target, atomic=atomic, chunk_size=4, write_buffer_size=8)
    cofferfile._write_all = fail
    try:
        with pytest.raises(type(error) if error else OSError):
            f.write(b"x" * 64)
    finally:
        cofferfile._write_all = real
    return target, f


@pytest.mark.parametrize("error", [None, KeyboardInterrupt(), MemoryError()])
def test_a_failed_writer_refuses_everything_then_close_raises_once(tmp_path, error):
    target, f = _broken_writer(tmp_path, error=error)
    for call in (lambda: f.write(b"more"), lambda: f.write(b""), f.flush):
        with pytest.raises(OSError, match="previous write failed"):
            call()
    with pytest.raises(OSError, match="previous write failed"):
        f.close()
    assert f.closed
    f.close()                                       # a second close is silent
    assert target.read_bytes() == b"previous good version"
    assert list(tmp_path.iterdir()) == [target]     # no temporary file left


def test_abort_acknowledges_a_failed_write(tmp_path):
    target, f = _broken_writer(tmp_path)
    f.abort()
    f.write(b"dropped")
    f.flush()
    f.close()
    assert target.read_bytes() == b"previous good version"
    assert list(tmp_path.iterdir()) == [target]


def test_the_error_leaving_a_with_block_is_not_replaced_by_the_one_of_close(tmp_path):
    target, f = _broken_writer(tmp_path)
    with pytest.raises(RuntimeError, match="the application"), f:
        raise RuntimeError("the application")
    assert f.closed and target.read_bytes() == b"previous good version"


def test_a_subclass_with_its_own_failure_handling_keeps_the_first_error(tmp_path):
    """``aesfile`` 2.0.1 already had ``_check_write_error``, ``_write_error`` and
    ``_discard``: the engine must not use, nor call, these names."""
    class Wrapper(EncryptFile):
        _write_error = None

        def _check_write_error(self):
            if self._write_error is not None:
                raise OSError("the error of the wrapper")

        def _write_raw(self, data):
            try:
                return super()._write_raw(data)
            except BaseException as exc:
                self._write_error = exc
                self.abort()
                raise

    def full(fileobj, data):
        raise OSError(errno.ENOSPC, "disk full")

    real = cofferfile._write_all
    cofferfile._write_all = full
    try:
        with pytest.raises(OSError, match="disk full"), Wrapper(
                tmp_path / "vault", "wb", cryptor="plain", chunk_size=4,
                write_buffer_size=8) as f:
            f.write(b"x" * 64)
    finally:
        cofferfile._write_all = real
    assert f.closed


def test_a_failed_flush_of_the_sink_poisons_the_writer():
    class NoFlush(Keep):
        def flush(self):
            raise OSError(errno.EIO, "injected")

    sink = NoFlush()
    f = writer(sink)
    f.write(b"abc")
    with pytest.raises(OSError, match="injected"):
        f.flush()
    with pytest.raises(OSError, match="previous write failed"):
        f.close()
    with pytest.raises(cofferfile.TruncatedError):
        decrypt(sink.getvalue())


@pytest.mark.parametrize("atomic", [False, True])
@pytest.mark.parametrize("mode", ["wb", "wt"])
def test_a_forgotten_writer_warns_and_is_never_sealed(tmp_path, atomic, mode):
    target = tmp_path / "vault"

    def forget():
        if mode == "wt":
            f = cofferfile._open_t(str(target), mode, cryptor="plain", atomic=atomic)
            f.write("x" * 100)
        else:
            writer(target, atomic=atomic).write(b"x" * 100)

    def forget_and_collect():
        forget()
        gc.collect()

    with pytest.warns(ResourceWarning):
        forget_and_collect()
    if atomic:
        assert list(tmp_path.iterdir()) == []       # nothing published, nothing left
    else:
        with pytest.raises(cofferfile.TruncatedError):
            decrypt(target.read_bytes())


@pytest.mark.filterwarnings("ignore::pytest.PytestUnraisableExceptionWarning")
def test_a_forgotten_writer_stays_unsealed_when_warnings_are_errors(tmp_path):
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        writer(tmp_path / "vault", atomic=True).write(b"partial")
        gc.collect()
    assert list(tmp_path.iterdir()) == []


def test_a_buffer_finalised_before_its_file_never_leads_to_a_sealed_file(tmp_path):
    """The order in which the garbage collector finalises a cycle is not guaranteed."""
    target = tmp_path / "vault"
    f = writer(target, atomic=True)
    f.write(b"partial")
    f._buffer.close()                               # what the collector may do first
    f.close()
    assert f.closed and list(tmp_path.iterdir()) == []


def test_a_text_layer_which_fails_after_the_opening_commits_nothing(tmp_path, monkeypatch):
    target = tmp_path / "vault"
    target.write_bytes(b"previous good version")

    def fail(*args):
        raise MemoryError("injected")

    monkeypatch.setattr(cofferfile, "_TextFile", fail)
    with pytest.raises(MemoryError):
        cofferfile._open_t(str(target), "wt", cryptor="plain", atomic=True)
    assert target.read_bytes() == b"previous good version"
    assert list(tmp_path.iterdir()) == [target]


@pytest.mark.parametrize("mode", ["wt", "xt", "at"])
def test_bad_text_arguments_touch_nothing_in_any_mode(tmp_path, mode):
    target = tmp_path / "vault"
    if mode != "xt":
        target.write_bytes(encrypt(b"previous"))
    before = target.read_bytes() if target.exists() else None
    with pytest.raises(LookupError):
        cofferfile._open_t(str(target), mode, cryptor="plain", encoding="no-such-codec")
    assert (target.read_bytes() if target.exists() else None) == before


# --------------------------------------------------------------------------------------
# 6. Readers which are told less than the truth
# --------------------------------------------------------------------------------------

class Script(io.RawIOBase):
    """read() returns the scripted values, one per call (None: no data *yet*)."""

    def __init__(self, *parts):
        super().__init__()
        self.parts = list(parts)

    def readable(self):
        return True

    def read(self, size=-1):
        return self.parts.pop(0) if self.parts else b""


def two_sessions(one, two):
    """A file written then appended to, and where the second session starts."""
    sink = io.BytesIO(encrypt(one))
    sink.close = lambda: None
    size = len(sink.getvalue())
    with cofferfile.EncryptFile(fileobj=sink, mode="ab", cryptor="plain") as f:
        f.write(two)
    blob = sink.getvalue()
    return blob[:size], blob[size:]


def test_a_source_with_no_data_yet_is_not_the_end_of_the_file():
    """A short read is legitimate (io contract): the end of file is not."""
    first, second = two_sessions(b"first;", b"second;")
    got = bytearray()
    with reader(Script(first, None, None, second)) as f:
        for _ in range(10):
            try:
                part = f.read()
            except BlockingIOError:
                continue
            if not part:
                break
            got += part
    assert got == b"first;second;"


@pytest.mark.parametrize("call", ["verify", "seek_end", "seek_forward"])
def test_no_data_yet_is_never_a_successful_verify_or_seek(call):
    first, second = two_sessions(b"first;", b"second;")

    class Seekable(Script):
        def seekable(self):
            return True

        def seek(self, offset, whence=0):
            return 0

    # None twice: after a single one the call just gets the rest at its next read
    with reader(Seekable(first, None, None, second)) as f, pytest.raises(BlockingIOError):
        {"verify": f.verify, "seek_end": lambda: f.seek(0, io.SEEK_END),
         "seek_forward": lambda: f.seek(12)}[call]()


def test_an_os_error_of_the_cipher_is_never_swallowed(monkeypatch):
    class Remote(Cryptor):
        calls = 0

        def _decrypt(self, chunk):
            type(self).calls += 1
            if type(self).calls == 3:       # first chunk of the second stream
                raise ConnectionError("key service unreachable")
            return chunk

    first, second = encrypt(b"abc"), encrypt(b"def")
    monkeypatch.setattr(EncryptFile, "cryptor_factory", classmethod(lambda cls, name=None: Remote))
    with reader(Script(first, second)) as f:
        try:
            got = f.read()
        except OSError:
            return
    assert got == b"abcdef"


# --------------------------------------------------------------------------------------
# 7. Arguments and files which look reasonable
# --------------------------------------------------------------------------------------

@pytest.mark.parametrize("value", ["false", "0", "no", 1.0])
def test_allow_weak_must_be_a_real_boolean(value):
    with pytest.raises((TypeError, ValueError)):
        Cryptor.derive("password", N=2, allow_weak=value)


def test_unsafe_must_be_a_real_boolean():
    class NoFilter(cofferfile._make_safe_extraction_mixin(None), tarfile.TarFile):
        pass

    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w"):
        pass
    buf.seek(0)
    refused = False
    with NoFilter(fileobj=buf, mode="r") as archive:    # empty: nothing is written
        try:
            archive.extractall(path=os.devnull, unsafe="no")
        except (TypeError, cofferfile.UnsafeExtractionError):
            refused = True
    assert refused


@pytest.mark.parametrize("version", [(3, 11, 16), (3, 12, 14), (3, 13, 15), (3, 14, 0)])
def test_a_python_with_known_tarfile_bypasses_is_not_called_patched(version):
    assert cofferfile._tarfile_filters_are_patched(version) is False


@pytest.mark.skipif(os.name != "posix", reason="POSIX permissions")
def test_replacing_a_symbolic_link_does_not_borrow_the_mode_of_its_target(tmp_path):
    victim, link = tmp_path / "public", tmp_path / "vault"
    victim.write_bytes(b"")
    victim.chmod(0o666)
    link.symlink_to(victim)
    with writer(link, atomic=True) as f:
        f.write(b"secret")
    assert not link.is_symlink() and victim.read_bytes() == b""
    assert stat.S_IMODE(link.stat().st_mode) == 0o600


def test_a_file_object_of_length_zero_is_closed_like_any_other():
    class Sized(io.BytesIO):
        def __len__(self):
            return 0

    target = Sized()
    with writer(target) as f:
        f.write(b"x")
    assert not target.closed and target.getvalue()


@pytest.mark.parametrize("word", range(3, 8))
def test_read_format_info_agrees_with_the_reader_on_reserved_words(word):
    blob = bytearray(encrypt(b"abc"))
    blob[4 * word] = 1
    with pytest.raises(UnsupportedVersionError):
        decrypt(bytes(blob))
    try:
        read_format_info(io.BytesIO(bytes(blob)))
    except UnsupportedVersionError:
        return
    raise AssertionError("accepted by read_format_info(), refused by the reader")


# --------------------------------------------------------------------------------------
# 8. The corners of the fixes of v8-C-6, -7 and -8
# --------------------------------------------------------------------------------------

@pytest.mark.parametrize("cut", [1, META_SIZE - 1, META_SIZE + 1, None])
@pytest.mark.parametrize("call", ["read", "read1", "readline"])
def test_reading_resumes_after_a_source_had_no_data_yet(cut, call):
    """Nothing is lost nor repeated: the None falls in a header, a payload, or
    between two streams (``cut=None``)."""
    first, second = two_sessions(b"first;", b"second;")
    blob = first + second
    cut = len(first) if cut is None else cut
    got, waits = bytearray(), 0
    with reader(Script(blob[:cut], None, None, blob[cut:])) as f:
        while True:
            try:
                part = getattr(f, call)(100)
            except BlockingIOError:
                waits += 1
                assert waits < 10
                continue
            if part is None:
                continue
            if not part:
                break
            got += part
    assert got == b"first;second;"


@pytest.mark.skipif(os.name != "posix", reason="POSIX permissions")
@pytest.mark.parametrize("before, after", [(0o640, 0o640), (0o4755, 0o755),
                                           (0o2770, 0o770), (0o1666, 0o666)])
def test_only_the_permission_bits_of_a_replaced_file_are_kept(tmp_path, before, after):
    target = tmp_path / "vault"
    target.write_bytes(b"")
    target.chmod(before)
    with writer(target, atomic=True) as f:
        f.write(b"secret")
    assert stat.S_IMODE(target.stat().st_mode) == after
