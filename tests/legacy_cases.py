"""Alias of ``cofferfile_tests/cases.py``, loaded by path: the fixture generators
run with old releases, where ``cofferfile_tests`` is not installed."""
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

_PATH = Path(__file__).resolve().parent.parent / "cofferfile-tests" / "cofferfile_tests" / "cases.py"
_SPEC = spec_from_file_location("_coffer_cases", _PATH)
_CASES = module_from_spec(_SPEC)
_SPEC.loader.exec_module(_CASES)

globals().update({name: value for name, value in vars(_CASES).items() if not name.startswith("__")})
