"""GPT-6 adversarial boundary regression tests for the shared CofferFile engine."""
import os
import struct
import pytest
from cofferfile import MAX_CHUNK_SIZE, Cryptor

def test_rejects_chunk_length_one_byte_over_limit_before_payload_read(cipher):
    # The untrusted length is the first word of the 32-byte chunk header.
    # No payload is supplied: rejection must happen from the header alone.
    hostile_header = struct.pack("<8I", MAX_CHUNK_SIZE + 1, 1, 1, 0, 0, 0, 0, 0)
    with pytest.raises(ValueError, match="too large"):
        cipher.decrypt(hostile_header)


def test_allow_legacy_rejects_non_boolean_values(cipher):
    # A string such as "false" is truthy in Python. Silently coercing it to
    # True would disable the caller's intended legacy-format restriction.
    blob = cipher.encrypt(b"legacy policy boundary")
    with pytest.raises(TypeError, match="allow_legacy"):
        cipher.decrypt(blob, allow_legacy="false")
    with pytest.raises(TypeError, match="allow_legacy"):
        Cryptor(allow_legacy="false")


def test_atomic_write_does_not_replace_destination_if_close_fails(tmp_path, cipher, monkeypatch):
    # A successful flush/fsync is not enough: a close error must prevent the
    # temporary file from being published over the previous destination.
    destination = tmp_path / "important.enc"
    destination.write_bytes(b"previous contents")
    real_fdopen = os.fdopen

    def fdopen_with_failing_close(fd, mode):
        raw = real_fdopen(fd, mode)

        class CloseFailure:
            def __getattr__(self, name):
                return getattr(raw, name)

            def close(self):
                raw.close()
                raise OSError("injected close failure")

        return CloseFailure()

    monkeypatch.setattr(os, "fdopen", fdopen_with_failing_close)
    with pytest.raises(OSError, match="injected close failure"):
        with cipher.mod.open(str(destination), "wb", atomic=True, **cipher.key_kw) as stream:
            stream.write(b"replacement contents")

    assert destination.read_bytes() == b"previous contents"
    assert list(tmp_path.iterdir()) == [destination]
