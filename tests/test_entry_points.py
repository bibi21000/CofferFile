"""Finding F-13: the ``cofferfile.cryptor`` entry point group is open to any installed
distribution, so what an entry point loads must be checked to be a ``Cryptor`` class."""
import pytest

from cofferfile import Cryptor, EncryptFile


def _metadata():
    """The module the engine reads the entry points with: ``importlib.metadata``, or the
    ``importlib_metadata`` backport before Python 3.10 (patching the standard library
    there would change nothing)."""
    return EncryptFile._imp_metadata


def _entry_point(value, name="evil"):
    return _metadata().EntryPoint(name=name, value=value, group="cofferfile.cryptor")


@pytest.fixture
def fake_entry_points(monkeypatch):
    def install(*eps):
        monkeypatch.setattr(_metadata(), "entry_points", lambda **kw: tuple(eps))
    return install


@pytest.mark.parametrize("value", [
    "os.path:join",                   # a function
    "collections:OrderedDict",        # a class which is not a Cryptor
    "os:sep",                         # an attribute which is not even callable
    "cofferfile:CHUNK_SIZE",          # an int
])
def test_an_entry_point_which_is_not_a_cryptor_is_refused(fake_entry_points, value):
    fake_entry_points(_entry_point(value))
    with pytest.raises(TypeError, match="not a subclass of cofferfile.Cryptor"):
        EncryptFile.cryptor_factory("evil")


def test_an_instance_of_a_cryptor_is_refused(fake_entry_points):
    """A Cryptor *instance* is not a class: it would be called as one."""
    fake_entry_points(_entry_point("tests.test_entry_points:INSTANCE"))
    with pytest.raises(TypeError):
        EncryptFile.cryptor_factory("evil")


def test_a_cryptor_subclass_is_accepted(fake_entry_points):
    fake_entry_points(_entry_point("cofferfile:Cryptor", name="plain"))
    assert EncryptFile.cryptor_factory("plain") is Cryptor


def test_a_refused_entry_point_never_reaches_a_file(fake_entry_points, tmp_path):
    """Through the public constructor, and before anything is created."""
    fake_entry_points(_entry_point("os.path:join"))
    target = tmp_path / "x.bin"
    with pytest.raises(TypeError):
        EncryptFile(str(target), "wb", cryptor="evil")
    assert not target.exists()


def test_the_registered_ciphers_still_load(cipher):
    cls = EncryptFile.cryptor_factory(cipher.name)
    assert isinstance(cls, type) and issubclass(cls, Cryptor)


def test_unknown_or_ambiguous_names_still_raise_value_error(fake_entry_points):
    fake_entry_points()
    with pytest.raises(ValueError, match="found 0 matches"):
        EncryptFile.cryptor_factory("nope")
    fake_entry_points(_entry_point("cofferfile:Cryptor", "dup"), _entry_point("cofferfile:Cryptor", "dup"))
    with pytest.raises(ValueError, match="found 2 matches"):
        EncryptFile.cryptor_factory("dup")


INSTANCE = Cryptor()
