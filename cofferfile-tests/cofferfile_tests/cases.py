# ruff: noqa: C408
"""Definition of the legacy (format version 0) golden files.

The files of ``fixtures/legacy_v0`` were written by the **original release**
(before format versions existed) with ``fixtures/generate_legacy.py``. They are
committed and must never be regenerated with a newer release: they are the
proof that old files stay readable. Test keys only (not secrets).

This module has no dependency on the library, so it can be used both by the
generator (old sources) and by the tests (new sources).
"""
import base64
import json
from pathlib import Path

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "legacy_v0"

MODULES = ("aes", "fernet", "nacl", "tink")
KEY_ARG = {"aes": "aes_key", "fernet": "fernet_key", "nacl": "secret_key", "tink": "tink_key"}
PACKAGE = {"aes": "aesfile", "fernet": "fernetfile", "nacl": "naclfile", "tink": "tinkfile"}

RAW_KEY = bytes(range(32))


def key_for(module):
    """The fixed key of the fixtures of ``module``."""
    if module in ("aes", "nacl"):
        return RAW_KEY
    if module == "fernet":
        return base64.urlsafe_b64encode(RAW_KEY)
    if module == "tink":
        # Same layout as TinkCryptor.derive: one AES256-GCM key, RAW prefix
        value = base64.b64encode(b"\x1a\x20" + RAW_KEY).decode()
        return json.dumps({
            "primaryKeyId": 1,
            "key": [{
                "keyData": {
                    "typeUrl": "type.googleapis.com/google.crypto.tink.AesGcmKey",
                    "value": value,
                    "keyMaterialType": "SYMMETRIC",
                },
                "status": "ENABLED",
                "keyId": 1,
                "outputPrefixType": "RAW",
            }],
        })
    raise KeyError(module)


def text_payload(size):
    """Deterministic, compressible text of ``size`` bytes."""
    line = b"legacy fixture line %05d\n"
    out = b"".join(line % i for i in range(size // 24 + 1))
    return out[:size]


def binary_payload(size):
    """Deterministic, incompressible-looking bytes of ``size`` bytes."""
    out, state = bytearray(), 12345
    while len(out) < size:
        state = (state * 1103515245 + 12345) & 0x7FFFFFFF
        out.append(state >> 16 & 0xFF)
    return bytes(out)


# layer -> case -> description. "chunk_size" is the size used to write it.
CASES = {
    "plain": {
        "small": dict(parts=[b"legacy small payload"], chunk_size=None),
        "multi": dict(parts=[binary_payload(20000)], chunk_size=1024),
        # written with 'wb' then re-opened with 'ab' : two concatenated streams
        "append": dict(parts=[b"first part|", b"second part"], chunk_size=None),
    },
    "zstd": {
        "small": dict(parts=[b"legacy small payload"], chunk_size=None),
        "multi": dict(parts=[text_payload(20000)], chunk_size=1024),
    },
    "tar": {
        "members": dict(members={"a.txt": b"hello legacy", "dir/b.bin": binary_payload(3000)},
            chunk_size=1024),
    },
}


def expected_bytes(layer, case):
    """The plaintext a reader must find in the fixture."""
    return b"".join(CASES[layer][case]["parts"])


def fixture_path(module, layer, case, release="legacy_v0"):
    """Path of a golden file. ``release`` is the directory of ``fixtures/``:
    ``legacy_v0`` (before 1.0), ``release_1x`` (written by the published 1.0.x)
    or ``release_2_0`` (written by 2.0.0)."""
    return FIXTURES.parent / release / f"{module}_{layer}_{case}.bin"


def all_fixtures():
    """Yield ``(module, layer, case)`` for every golden file."""
    for module in MODULES:
        for layer, cases in CASES.items():
            for case in cases:
                yield module, layer, case


# Known answers of derive(): a change here means that existing password keys are lost.
# Profile 1 (and 2 for aes and nacl) come from the original release.
KDF_PASSWORD = "correct horse battery staple"
KDF_SALT = bytes(range(16))
KDF_KEYS = {
    "aes": {
        1: "d7590aca2c9801cf06eeba772a69dc31",
        2: "1b2946da71f41179e83b99dc33842d15741b87c4121c8c7f3781c1df864fb58b",
        3: "1ee6985048dad4565c63afa1a254e70c8d7efbfe4838a4aec902fd55ea43fd77",
    },
    "fernet": {
        1: "9wlwvEFs1YfRpU4LEOGpEIF_0VLDDjcs7ON-W7ZqSDk=",
        2: "RGU5vVxbHszlbyEg2HxkklOVtLsgFtk2nhfmegos2Ns=",
    },
    "nacl": {
        1: "c183a2fb17050f4ba14c06629ab49ccecbc8b5a8db588d65c909ef6a592c5be3",
        2: "aad608b5866cef907f47d5cae529ed01a91301c92c5d5fef46e1a65e394e5742",
        3: "6639864d6679bf2432095781f836ceb2df8a203ccac3ca65e44ed243a899ab70",
    },
    "tink": {  # "value" field of the keyset: b64(b"\\x1a\\x20" + key)
        1: "GiDXWQrKLJgBzwbuuncqadwxzjhiWR2WUirE5rumrR8xpQ==",
        2: "GiAe5phQSNrUVlxjr6GiVOcMjX77/kg4pK7JAv1V6kP9dw==",
    },
}


def kdf_value(name, material):
    """What derive() returned, in the form of KDF_KEYS."""
    if name == "tink":
        import json
        return json.loads(material)["key"][0]["keyData"]["value"]
    if name == "fernet":
        return material.decode() if isinstance(material, bytes) else material
    return material.hex()


CRYPTOR = {"aes": "AesCryptor", "fernet": "FernetCryptor", "nacl": "NaclCryptor",
    "tink": "TinkCryptor"}

FILE = {"aes": "AesFile", "fernet": "FernetFile", "nacl": "NaclFile", "tink": "TinkFile"}

#: content of <module>_context.bin (format 2)
CONTEXT = "cofferfile-tests/context"
CONTEXT_DATA = b"bound to a context\n"
