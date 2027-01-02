#!/usr/bin/make -f
-include makefile.local

ifndef PYTHON
PYTHON:=python3
endif
VERSION := $(shell grep -m 1 '^version' pyproject.toml | tr -s ' ' | tr -d '"' | tr -d "'" | cut -d' ' -f3)

.PHONY: venv tests build checkpypi guard-manual-upload testpypi pypi doc ruff bandit benchmark runtime release release-check sync-version

venv:
	${PYTHON} -m venv venv
	./venv/bin/pip install -e .
	./venv/bin/pip install -e cofferfile-tests/
	./venv/bin/pip install -e .[test]
	./venv/bin/pip install -e .[build]
	./venv/bin/pip install -e .[doc]
#~ 	./venv/bin/pip install .[zstd]
#~ 	./venv/bin/pip install .[store]
#~ 	./venv/bin/pip install .[fernet]
#~ 	./venv/bin/pip install .[pynacl]
#~ 	./venv/bin/pip install .[aes]
#~ 	./venv/bin/pip install .[cli]
	./venv/bin/pip install -e ../FernetFile
	./venv/bin/pip install -e ../NaclFile
	./venv/bin/pip install -e ../AesFile
	./venv/bin/pip install -e ../TinkFile
	./venv/bin/pip install -e ../PyCoffer

# Source archive: `make src.zip`
COMMONSFILES = AUDITS.md CHANGELOG.md pyproject.toml README.md FORMAT.md SECURITY.md tests UPGRADING.md LICENSE

src.zip:
	rm -f $@
	zip -r $@ cofferfile ${COMMONSFILES} -x '*__pycache__*'

build:
	rm -rf dist
	./venv/bin/python3 -m build

checkpypi:
	./venv/bin/python3 -m twine check dist/*

# Manual uploads (twine) carry NO provenance attestation: PyPI then flags the release
# with "Loss of provenance" on the project page, and the attestations can not be added
# afterwards (a file of PyPI is immutable). Releases are published by the GitHub
# workflow with Trusted Publishing (`make release`), so these two targets are refused
# unless you really want it: `make pypi MANUAL_UPLOAD=1`.
guard-manual-upload:
	@test -n "$(MANUAL_UPLOAD)" || { \
		echo "ERROR: a manual upload has no provenance attestation (PyPI will show 'Loss of provenance')."; \
		echo "       Publish with 'make release' (tag push -> .github/workflows/python-publish.yml)."; \
		echo "       If the workflow is broken, fix it rather than bypass it; to upload by hand anyway:"; \
		echo "       make $(MAKECMDGOALS) MANUAL_UPLOAD=1"; \
		exit 1; }

testpypi: guard-manual-upload checkpypi
	./venv/bin/python3 -m twine upload --repository testpypi --verbose dist/*

pypi: guard-manual-upload checkpypi
	./venv/bin/python3 -m twine upload --repository pypi --verbose dist/*

doc:
	./venv/bin/pdoc --output-directory docs cofferfile/decorator.py cofferfile/zstd.py cofferfile/__init__.py

# Copy the version of cofferfile to cofferfile-tests: `make sync-version`
sync-version:
	${PYTHON} scripts/sync_version.py

ruff:
	./venv/bin/ruff check cofferfile/

bandit:
	./venv/bin/bandit -r cofferfile

#~ tests: tests/test_cofferfile_fernet.py tests/test_naclfile_fernet.py
tests:
	./venv/bin/pytest  --random-order -n auto --ignore=tests/test_benchmark.py tests/

benchmark:
	./venv/bin/pip install .[benchmark]
	./venv/bin/pytest tests/test_benchmark.py

runtime:
	./venv/bin/pip install .[benchmark]
	RUNTIME_MD=1 ./venv/bin/pytest tests/test_runtime.py --no-cov

tests/test_fernetfile_fernet.py:
	cd tests && ln -s ../../FernetFile/tests/test_fernet.py test_fernetfile_fernet.py
	cd tests && ln -s ../../FernetFile/tests/test_cryptor.py test_fernetfile_cryptor.py
	cd tests && ln -s ../../FernetFile/tests/test_tar.py test_fernetfile_tar.py
	cd tests && ln -s ../../FernetFile/tests/test_zstd.py test_fernetfile_zstd.py
	cd tests && ln -s ../../FernetFile/tests/test_small_files.py test_fernetfile_small_files.py

tests/test_naclfile_pynacl.py:
	cd tests && ln -s ../../NaclFile/tests/test_pynacl.py test_naclfile_pynacl.py
	cd tests && ln -s ../../NaclFile/tests/test_cryptor.py test_naclfile_cryptor.py
	cd tests && ln -s ../../NaclFile/tests/test_tar.py test_naclfile_tar.py
	cd tests && ln -s ../../NaclFile/tests/test_zstd.py test_naclfile_zstd.py
	cd tests && ln -s ../../NaclFile/tests/test_small_files.py test_naclfile_small_files.py

tests/test_aesfile_aes.py:
	cd tests && ln -s ../../AesFile/tests/test_aes.py test_aesfile_aes.py
	cd tests && ln -s ../../AesFile/tests/test_cryptor.py test_aesfile_cryptor.py
	cd tests && ln -s ../../AesFile/tests/test_tar.py test_aesfile_tar.py
	cd tests && ln -s ../../AesFile/tests/test_zstd.py test_aesfile_zstd.py
	cd tests && ln -s ../../AesFile/tests/test_small_files.py test_aesfile_small_files.py

tests/test_tinkfile_tink.py:
	cd tests && ln -s ../../TinkFile/tests/test_tink.py test_tinkfile_tink.py
	cd tests && ln -s ../../TinkFile/tests/test_cryptor.py test_tinkfile_cryptor.py
	cd tests && ln -s ../../TinkFile/tests/test_tar.py test_tinkfile_tar.py
	cd tests && ln -s ../../TinkFile/tests/test_zstd.py test_tinkfile_zstd.py
	cd tests && ln -s ../../TinkFile/tests/test_small_files.py test_tinkfile_small_files.py

tests/test_pycoffer_market.py:
	cd tests && ln -s ../../PyCoffer/tests/test_market.py test_pycoffer_market.py
	cd tests && ln -s ../../PyCoffer/tests/test_bank.py test_pycoffer_bank.py
	cd tests && ln -s ../../PyCoffer/tests/test_store.py test_pycoffer_store.py
	cd tests && ln -s ../../PyCoffer/tests/test_coffer.py test_pycoffer_coffer.py

# Release: `make release`
#
# The publication itself is done by .github/workflows/python-publish.yml, which runs
# when a tag vX.Y.Z is pushed: build, TestPyPI, PyPI, then the GitHub release (with
# the distributions attached). So this target only checks that everything is ready,
# regenerates the documentation, and pushes the commit and the tag. Do NOT create
# the release by hand (`gh release create`): the workflow would fail at the end.
#
#   make release-check   run all the checks, change nothing
#   make release         checks, doc, commit, tag, push (asks for confirmation)
#   make release YES=1   same, without the question
#
# RELEASE_CHECKS lists the targets run by the checks (the slow one is `tests`):
#   make release-check RELEASE_CHECKS="ruff bandit"
RELEASE_CHECKS ?= ruff bandit tests build checkpypi

release-check:
	@echo "== Release v${VERSION}"
	@test -n "${VERSION}" || { echo "ERROR: no version found in pyproject.toml"; exit 1; }
	@test "$$(git rev-parse --abbrev-ref HEAD)" = "main" \
		|| { echo "ERROR: not on the main branch"; exit 1; }
	-@test -z "$$(git status --porcelain)" \
		|| { echo "ERROR: the working tree is not clean:"; git status --short; exit 1; }
	@git fetch --quiet origin main --tags
	@test "$$(git rev-parse HEAD)" = "$$(git rev-parse origin/main)" \
		|| { echo "ERROR: main is not the same as origin/main (pull or push first)"; exit 1; }
	@! git rev-parse -q --verify "refs/tags/v${VERSION}" >/dev/null \
		|| { echo "ERROR: the tag v${VERSION} already exists (bump the version in pyproject.toml)"; exit 1; }
	@grep -q '^## \[${VERSION}\]' CHANGELOG.md \
		|| { echo "ERROR: no '## [${VERSION}]' section in CHANGELOG.md"; exit 1; }
	@awk '/^## \[Unreleased\]/{f=1;next} /^## \[/{f=0} f && NF{n++} END{exit n>0}' CHANGELOG.md \
		|| { echo "ERROR: [Unreleased] of CHANGELOG.md is not empty: move it to [${VERSION}]"; exit 1; }
	@! curl -fsS -o /dev/null "https://pypi.org/pypi/cofferfile/${VERSION}/json" 2>/dev/null \
		|| { echo "ERROR: cofferfile ${VERSION} is already on PyPI"; exit 1; }
	@${PYTHON} scripts/sync_version.py --check \
		|| { echo "ERROR: cofferfile-test is not synced. Run 'make sync-version'"; exit 1; }
#~ 	$(MAKE) $(RELEASE_CHECKS)
	@echo "== Ready to release v${VERSION}"

release: release-check
	@if [ -z "$(YES)" ]; then \
		printf "Release v${VERSION}? The tag will be pushed and the package published on PyPI (not reversible). [y/N] "; \
		read answer; [ "$$answer" = "y" ] || { echo "Aborted."; exit 1; }; \
	fi
	$(MAKE) doc
	git add -A docs/
	git diff --cached --quiet -- docs/ || git commit -m "Update doc" -- docs/
	git tag -a "v${VERSION}" -m "Release ${VERSION}"
	git push --atomic origin main "v${VERSION}"
	@echo "== v${VERSION} pushed: follow the publication in the Actions tab of the repository"
