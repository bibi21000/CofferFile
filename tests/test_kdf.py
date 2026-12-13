"""Key derivation profiles.

* Known-answer tests: the keys produced by the ORIGINAL release (values taken
  from the original sources) must still be reachable with the legacy profiles.
* The profiles are frozen: this file holds a literal copy of each of them, so
  editing one (instead of adding a new one) fails here.
* The default is the strongest profile.
"""
import importlib
import json

import pytest

import cofferfile
from cofferfile import KdfProfiles, UnsupportedVersionError

PASSWORD = "correct horse battery staple"
SALT = bytes(range(16))

TINK_VALUE = {  # "value" field of the keyset: b64(b"\x1a\x20" + key)
    1: "GiDXWQrKLJgBzwbuuncqadwxzjhiWR2WUirE5rumrR8xpQ==",
    2: "GiAe5phQSNrUVlxjr6GiVOcMjX77/kg4pK7JAv1V6kP9dw==",
}

# module -> (package, class, backend, {profile: expected key}, frozen profiles, default)
MODULES = {
    "aes": dict(
        package="aesfile", cls="AesCryptor", backend="Crypto", default=3,
        keys={  # profile 1 and 2 come from the original release
            1: "d7590aca2c9801cf06eeba772a69dc31",
            2: "1b2946da71f41179e83b99dc33842d15741b87c4121c8c7f3781c1df864fb58b",
            3: "1ee6985048dad4565c63afa1a254e70c8d7efbfe4838a4aec902fd55ea43fd77",
        },
        frozen={
            1: dict(key_len=16, N=2 ** 14, r=8, p=1, salt_len=16),
            2: dict(key_len=32, N=2 ** 17, r=8, p=1, salt_len=16),
            3: dict(key_len=32, N=2 ** 18, r=8, p=1, salt_len=16),
        }),
    "fernet": dict(
        package="fernetfile", cls="FernetCryptor", backend="cryptography", default=2,
        keys={
            1: "9wlwvEFs1YfRpU4LEOGpEIF_0VLDDjcs7ON-W7ZqSDk=",
            2: "RGU5vVxbHszlbyEg2HxkklOVtLsgFtk2nhfmegos2Ns=",
        },
        frozen={
            1: dict(key_len=32, iterations=1, lanes=4, memory_cost=65536, salt_len=16),
            2: dict(key_len=32, iterations=3, lanes=4, memory_cost=262144, salt_len=16),
        }),
    "nacl": dict(
        package="naclfile", cls="NaclCryptor", backend="nacl", default=3,
        keys={
            1: "c183a2fb17050f4ba14c06629ab49ccecbc8b5a8db588d65c909ef6a592c5be3",
            2: "aad608b5866cef907f47d5cae529ed01a91301c92c5d5fef46e1a65e394e5742",
            3: "6639864d6679bf2432095781f836ceb2df8a203ccac3ca65e44ed243a899ab70",
        },
        frozen={
            1: dict(algo="argon2i", ops=8, mem=536870912, key_len=32, salt_len=16),
            2: dict(algo="argon2id", ops=3, mem=268435456, key_len=32, salt_len=16),
            3: dict(algo="argon2id", ops=8, mem=536870912, key_len=32, salt_len=16),
        }),
    "tink": dict(
        package="tinkfile", cls="TinkCryptor", backend="tink", default=2,
        keys={1: TINK_VALUE[1], 2: TINK_VALUE[2]},
        frozen={
            1: dict(N=2 ** 14, r=8, p=1, key_len=32, salt_len=16),
            2: dict(N=2 ** 18, r=8, p=1, key_len=32, salt_len=16),
        }),
}


@pytest.fixture(params=sorted(MODULES))
def kdf(request):
    spec = dict(MODULES[request.param], name=request.param)
    pytest.importorskip(spec["backend"])
    spec["cryptor"] = getattr(importlib.import_module(spec["package"]), spec["cls"])
    return spec


def _key(spec, material):
    """Normalise what derive() returns to something comparable."""
    if spec["name"] == "tink":
        return json.loads(material)["key"][0]["keyData"]["value"]
    if isinstance(material, bytes) and spec["name"] == "fernet":
        return material.decode()
    return material.hex() if isinstance(material, bytes) else material


def test_every_profile_reproduces_its_known_key(kdf):
    """profiles 1 and 2 (aes, nacl) / 1 (fernet, tink) = the original releases."""
    for profile, expected in kdf["keys"].items():
        salt, material = kdf["cryptor"].derive(PASSWORD, SALT, profile=profile)
        assert salt == SALT
        assert _key(kdf, material) == expected, f"profile {profile} changed: old keys are lost!"


def test_profiles_are_frozen(kdf):
    profiles = kdf["cryptor"].KDF_PROFILES
    assert profiles.numbers == tuple(sorted(kdf["frozen"]))
    for number, expected in kdf["frozen"].items():
        assert profiles.params(number) == expected, (
            f"profile {number} was edited: add a new profile instead (UPGRADING.md)")


def test_default_is_the_strongest_profile(kdf):
    profiles = kdf["cryptor"].KDF_PROFILES
    assert profiles.default == kdf["default"] == max(profiles.numbers)
    assert kdf["cryptor"].kdf_params() == kdf["frozen"][kdf["default"]]


def test_default_derivation_uses_the_default_profile(kdf):
    cryptor = kdf["cryptor"]
    _, by_default = cryptor.derive(PASSWORD, SALT)
    _, explicit = cryptor.derive(PASSWORD, SALT, profile=kdf["default"])
    assert by_default == explicit
    _, previous = cryptor.derive(PASSWORD, SALT, profile=kdf["default"] - 1)
    assert by_default != previous


def test_default_costs_at_least_as_much_as_every_older_profile(kdf):
    """A new default never lowers the memory (nor the time) below an old one."""
    profiles = kdf["cryptor"].KDF_PROFILES

    def memory(p):
        if "N" in p:
            return 128 * p["N"] * p["r"]
        return p["memory_cost"] * 1024 if "memory_cost" in p else p["mem"]

    def passes(p):
        return p.get("iterations", p.get("ops", p.get("N", 0)))

    newest = profiles.params(profiles.default)
    for number in profiles.numbers:
        older = profiles.params(number)
        assert memory(newest) >= memory(older)
        if older.get("key_len") == newest.get("key_len"):   # aes profile 1 is AES-128
            assert passes(newest) >= passes(older)
    # and it is strictly stronger than the previous release's profile
    previous = profiles.params(profiles.default - 1)
    assert (memory(newest), passes(newest)) != (memory(previous), passes(previous))


# cheap parameters: tests of the logic do not need the real cost
CHEAP = {
    "aes": dict(N=2 ** 10, allow_weak=True),
    "fernet": dict(memory_cost=64, allow_weak=True),
    "nacl": dict(ops=1, mem=8192, allow_weak=True),
    "tink": dict(N=2 ** 10, allow_weak=True),
}


def test_salt_is_random_and_long_enough_by_default(kdf):
    cryptor = kdf["cryptor"]
    cheap = CHEAP[kdf["name"]]
    a, _ = cryptor.derive(PASSWORD, **cheap)
    b, _ = cryptor.derive(PASSWORD, **cheap)
    assert a != b
    assert len(a) >= 16 and cryptor.kdf_params()["salt_len"] >= 16


def test_password_str_and_bytes_are_equivalent(kdf):
    cryptor = kdf["cryptor"]
    c = CHEAP[kdf["name"]]
    ref = cryptor.derive(PASSWORD, SALT, **c)[1]
    assert ref == cryptor.derive(PASSWORD.encode(), SALT, **c)[1]
    assert ref != cryptor.derive(PASSWORD + "x", SALT, **c)[1]
    assert ref != cryptor.derive(PASSWORD, SALT[::-1], **c)[1]


def test_unknown_profile_is_refused(kdf):
    for bad in (0, 99, -1, "2", 1.5):
        with pytest.raises(UnsupportedVersionError):
            kdf["cryptor"].derive(PASSWORD, SALT, profile=bad)
    with pytest.raises(UnsupportedVersionError):
        kdf["cryptor"].kdf_params(99)


def test_derived_key_opens_a_file(kdf, tmp_path):
    """End to end with the default profile: derive, write, derive again, read."""
    from . import conftest
    name = kdf["name"]
    mod = importlib.import_module(kdf["package"])
    key_arg = conftest.KEY_ARG[name]
    salt, key = kdf["cryptor"].derive(PASSWORD)
    path = tmp_path / "k.enc"
    with mod.open(path, "wb", **{key_arg: key}) as f:
        f.write(b"derived key content")
    _, key2 = kdf["cryptor"].derive(PASSWORD, salt)
    with mod.open(path, "rb", **{key_arg: key2}) as f:
        assert f.read() == b"derived key content"


def test_explicit_legacy_arguments_still_work():
    """The signatures of derive() before the profiles: same positions, same results."""
    pytest.importorskip("Crypto")
    from aesfile import AesCryptor
    assert AesCryptor.derive(PASSWORD, SALT, 16, 2 ** 14)[1].hex() == MODULES["aes"]["keys"][1]
    assert AesCryptor.derive(PASSWORD, SALT, 32, 2 ** 17, 8, 1)[1].hex() == MODULES["aes"]["keys"][2]


def test_nacl_explicit_algo_keeps_its_old_meaning():
    pytest.importorskip("nacl")
    from naclfile import NaclCryptor
    assert NaclCryptor.derive(PASSWORD, SALT, algo="argon2i")[1].hex() == MODULES["nacl"]["keys"][1]
    with pytest.raises(ValueError):
        NaclCryptor.derive(PASSWORD, SALT, algo="md5")
    with pytest.raises(ValueError):
        NaclCryptor.derive(PASSWORD, SALT, algo="scrypt")


def test_nacl_frozen_profiles_match_libsodium_constants_of_their_time():
    """Profiles hold literals on purpose; check they are the sodium limits they
    stand for (profile 3 is a custom, stronger set)."""
    pytest.importorskip("nacl")
    import nacl.pwhash.argon2i as a2i
    import nacl.pwhash.argon2id as a2id
    from naclfile import NaclCryptor
    p = NaclCryptor.KDF_PROFILES
    assert (p.params(1)["ops"], p.params(1)["mem"]) == (a2i.OPSLIMIT_SENSITIVE, a2i.MEMLIMIT_SENSITIVE)
    assert (p.params(2)["ops"], p.params(2)["mem"]) == (a2id.OPSLIMIT_MODERATE, a2id.MEMLIMIT_MODERATE)
    assert p.params(3)["ops"] > a2id.OPSLIMIT_MODERATE and p.params(3)["mem"] > a2id.MEMLIMIT_MODERATE


def test_base_cryptor_profiles():
    base = cofferfile.Cryptor
    assert base.KDF_PROFILES.numbers == (1, 2)
    legacy = base.derive(PASSWORD, bytes(range(32)), profile=1)[1].hex()
    assert legacy == "531d2fa8ea8f5557e3b8aafb7434bf21014946f86c8bfaece2881b76c18a0ecb"
    assert len(base.derive(PASSWORD)[0]) == 32


# ------------------------------------------------------------ the registry

def test_kdf_profiles_registry():
    reg = KdfProfiles({1: dict(a=1, b=2), 3: dict(a=5, b=6)}, default=3)
    assert reg.numbers == (1, 3) and reg.default == 3
    assert reg.params() == dict(a=5, b=6)
    assert reg.params(1, b=9, a=None) == dict(a=1, b=9)      # None keeps the profile value
    params = reg.params(1)
    params["a"] = 100                                         # copies: the registry is not altered
    assert reg.params(1) == dict(a=1, b=2)
    with pytest.raises(UnsupportedVersionError):
        reg.params(2)
    with pytest.raises(ValueError):
        KdfProfiles({1: {}}, default=2)
