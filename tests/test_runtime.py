# -*- encoding: utf-8 -*-
"""Generate RUNTIME.md from the durations of pytest on CircleCI

``make runtime`` (or ``RUNTIME_MD=1 pytest tests/test_runtime.py``) queries
CircleCI for the projects CofferFile, FernetFile, TinkFile, AesFile and
NaclFile and writes ``RUNTIME.md`` : the duration of the pytest step for each
version of Python.

The tests using the network are skipped unless ``RUNTIME_MD=1``, like the
benchmarks : they must not run in the CI itself. The other ones use a fake
client and always run. See ``circleci_runtime.py`` for the settings
(``CIRCLECI_TOKEN``, ``CIRCLECI_BRANCH``, ...).
"""
import functools
import os
import re
import urllib.error

import pytest

from . import circleci_runtime as cr

ONLINE = os.environ.get("RUNTIME_MD") == "1"
online = pytest.mark.skipif(not ONLINE, reason="set RUNTIME_MD=1 to query CircleCI")


class FakeCircleCI:
    """Answers like CircleCI for a project with 3 pipelines on 2 pages :
    #3 failed, #2 and #1 succeeded, with the jobs ``test-3.9`` and ``test-3.10``."""

    def __init__(self):
        self.calls = []
        # job number -> (seconds of pytest, seconds of the job)
        self.details = {
            301: (10, 100), 302: (20, 120),     # pipeline 3 : failed workflow
            201: (30, 130), 202: (50, 150),     # pipeline 2
            101: (40, 140), 102: (80, 180),     # pipeline 1
        }

    def get(self, path, **params):
        self.calls.append((path, params))
        if path.endswith("/pipeline"):
            assert params.get("branch") == "main"
            if params.get("page-token") is None:
                return {"items": [{"id": "p3", "number": 3}, {"id": "p2", "number": 2}],
                    "next_page_token": "next"}
            assert params["page-token"] == "next"
            return {"items": [{"id": "p1", "number": 1}], "next_page_token": None}
        if path.startswith("/v2/pipeline/") and path.endswith("/workflow"):
            pid = path.split("/")[3]
            return {"items": [
                {"id": "w" + pid, "name": "ci",
                    "status": "failed" if pid == "p3" else "success"},
                {"id": "x" + pid, "name": "other", "status": "success"},
            ]}
        if path.startswith("/v2/workflow/") and path.endswith("/job"):
            n = path.split("/")[3][2]   # "wp2" -> "2"
            return {"items": [
                {"name": "lint", "status": "success", "job_number": int(n) * 100},
                {"name": "test-3.9", "status": "success", "job_number": int(n) * 100 + 1},
                {"name": "test-3.10", "status": "success", "job_number": int(n) * 100 + 2},
                {"name": "audit", "status": "success", "job_number": int(n) * 100 + 3},
                {"name": "build", "status": "success", "job_number": int(n) * 100 + 4},
            ]}
        if path.startswith("/v1.1/project/github/acme/Proj/"):
            step, job = self.details[int(path.rsplit("/", 1)[1])]
            return {"build_time_millis": job * 1000, "steps": [
                {"name": "Checkout code", "actions": [
                    {"name": "Checkout code", "status": "success", "run_time_millis": 1000}]},
                {"name": "pytest (with coverage)", "actions": [
                    {"name": "pytest (with coverage)", "status": "success",
                        "run_time_millis": step * 1000}]},
                {"name": "codecov", "actions": [
                    {"name": "codecov", "status": "success", "run_time_millis": 5000}]},
            ]}
        raise AssertionError("unexpected call %s %s" % (path, params))


def test_step_seconds():
    detail = {"steps": [
        {"name": "a", "actions": [{"name": "pytest (with coverage)", "status": "success",
            "run_time_millis": 1500}]},
        {"name": "b", "actions": [{"name": "codecov", "status": "success",
            "run_time_millis": 9000}]},
    ]}
    assert cr.step_seconds(detail, re.compile(r"^pytest")) == 1.5
    assert cr.step_seconds(detail, re.compile(r"^nothing")) is None
    # A failed pytest is not a runtime
    detail["steps"][0]["actions"][0]["status"] = "failed"
    assert cr.step_seconds(detail, re.compile(r"^pytest")) is None
    assert cr.step_seconds({}, re.compile(r"^pytest")) is None


def test_collect_project():
    client = FakeCircleCI()
    data = cr.collect_project(client, "acme", "Proj", runs=2)
    # The failed workflow of pipeline 3 is skipped, 2 successful runs are enough
    assert sorted(data) == ["3.10", "3.9"]
    assert data["3.9"] == [cr.Sample(2, 30, 130), cr.Sample(1, 40, 140)]
    assert data["3.10"] == [cr.Sample(2, 50, 150), cr.Sample(1, 80, 180)]
    # No need of the details of the jobs which are not part of the matrix
    details = [c[0] for c in client.calls if c[0].startswith("/v1.1/")]
    assert len(details) == 4


def test_collect_project_stops_early():
    client = FakeCircleCI()
    data = cr.collect_project(client, "acme", "Proj", runs=1)
    assert [s.pipeline for s in data["3.9"]] == [2]
    # The second page of pipelines is not needed
    assert [c for c in client.calls if c[1].get("page-token")] == []


def test_collect_project_no_run():
    class Empty:
        def get(self, path, **params):
            return {"items": [], "next_page_token": None}
    assert cr.collect_project(Empty(), "acme", "Proj") == {}


def test_fmt_duration():
    assert cr.fmt_duration(None) == "-"
    assert cr.fmt_duration(0) == "0.0s"
    assert cr.fmt_duration(45.24) == "45.2s"
    assert cr.fmt_duration(83) == "1m 23s"
    assert cr.fmt_duration(3600) == "60m 00s"


def test_render(random_path):
    S = cr.Sample
    results = {
        "CofferFile": {"3.9": [S(2, 30, 130), S(1, 50, 150)], "3.10": [S(2, 90, 190)]},
        "AesFile": {"3.9": [S(2, 10.5, 110)], "3.12": [S(2, 20, 120)]},
        "NaclFile": {},
    }
    md = cr.render(results, branch="master", runs=10)
    assert "# Runtime on CircleCI" in md
    assert "## pytest step" in md and "## Whole job" in md
    # The versions are sorted as numbers (3.10 after 3.9) and are the union
    header = [l for l in md.splitlines() if l.startswith("| Project")][0]
    assert re.findall(r"3\.\d+", header) == ["3.9", "3.10", "3.12"]
    first_table = md.split("## Whole job")[0]
    rows = {l.split("|")[1].strip(): [c.strip() for c in l.split("|")[2:-1]]
        for l in first_table.splitlines() if l.startswith("| ") and "Project" not in l}
    # Median of 30 and 50 for CofferFile 3.9, - where there is no data
    assert rows["CofferFile"][:3] == ["40.0s", "1m 30s", "-"]
    assert rows["AesFile"][:3] == ["10.5s", "-", "20.0s"]
    assert rows["NaclFile"][:3] == ["-", "-", "-"]
    # Written to the file
    path = os.path.join(random_path, "RUNTIME.md")
    cr.write(results, path)
    with open(path) as ff:
        assert ff.read() == cr.render(results)


_STATS = {}


@functools.lru_cache(maxsize=None)
def _fetch(project):
    """One fetch per project for the whole session (shared by the tests)."""
    try:
        _STATS[project] = {}
        return cr.fetch_project(project, stats=_STATS[project])
    except urllib.error.HTTPError as exc:
        if exc.code in (401, 403):
            pytest.fail("CircleCI refuses the access to %s (%s) : set CIRCLECI_TOKEN"
                % (project, exc.code))
        raise
    except urllib.error.URLError as exc:
        pytest.skip("CircleCI is not reachable : %s" % exc.reason)


@online
@pytest.mark.parametrize("project", cr.PROJECTS)
def test_runtime_project(project):
    data = _fetch(project)
    assert data, "no successful run of %s on branch %s (%s). Set CIRCLECI_BRANCH, "\
        "CIRCLECI_WORKFLOW or CIRCLECI_JOB ?" % (project, cr.settings()["branch"],
            cr.explain(_STATS[project]))
    for version, samples in data.items():
        assert samples and all(s.step > 0 for s in samples), version


@online
def test_runtime_md():
    results = {project: _fetch(project) for project in cr.PROJECTS}
    assert any(results.values()), "no data at all"
    conf = cr.settings()
    cr.write(results, "RUNTIME.md", branch=conf["branch"], runs=conf["runs"],
        workflow=conf["workflow"], job=conf["job"])
