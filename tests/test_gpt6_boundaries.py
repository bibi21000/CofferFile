"""GPT-6 adversarial boundary regression tests for the shared CofferFile engine."""
import struct
import pytest
from cofferfile import MAX_CHUNK_SIZE

def test_rejects_chunk_length_one_byte_over_limit_before_payload_read(cipher):
    # The untrusted length is the first word of the 32-byte chunk header.
    # No payload is supplied: rejection must happen from the header alone.
    hostile_header = struct.pack("<8I", MAX_CHUNK_SIZE + 1, 1, 1, 0, 0, 0, 0, 0)
    with pytest.raises(ValueError, match="too large"):
        cipher.decrypt(hostile_header)
