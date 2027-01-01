"""Run the shared contract with the four cipher packages."""
import pytest
from cofferfile_tests import CipherContract, CipherSpec, CompatContract


def _fernet_size(n):
    return 4 * ((57 + 16 * ((n + 82) // 16 + 1) + 2) // 3)


SPECS = [CipherSpec("aes", lambda n: n + 81), CipherSpec("fernet", _fernet_size),
    CipherSpec("nacl", lambda n: n + 122), CipherSpec("tink", lambda n: n + 78)]


@pytest.fixture(autouse=True, params=SPECS, ids=[s.name for s in SPECS])
def spec_of_the_class(request):
    pytest.importorskip(request.param.name + "file")
    request.instance.spec = request.param


class TestContract(CipherContract):
    pass


class TestCompat(CompatContract):
    pass
