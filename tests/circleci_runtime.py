# -*- encoding: utf-8 -*-
"""Build ``RUNTIME.md`` from the durations of the pytest step on CircleCI.

All the projects (CofferFile, FernetFile, ...) share the same CircleCI
pipeline : a workflow ``ci`` with a job ``test`` run through a matrix on
``python-version``, which gives the jobs ``test-3.9``, ``test-3.10``, ...
The durations are read with the CircleCI API :

- v2 : the pipelines of a branch, their workflows and their jobs ;
- v1.1 : the steps of a job (the only one which gives the duration of a step).

This module does not depend on pytest : the network access (``CircleCI``)
is kept apart from the logic (``collect_project``, ``render``) which can then
be tested with a fake client. Only the standard library is used.

Settings, from the environment (all optional) :

========================  ===========  ====================================
``CIRCLECI_TOKEN``        (none)       Personal API token (``Circle-Token``)
``CIRCLECI_ORG``          bibi21000    GitHub organisation / user
``CIRCLECI_BRANCH``       main         Branch to look at (empty : all)
``CIRCLECI_RUNS``         10           Successful runs to keep per version
``CIRCLECI_WORKFLOW``     ci           Name of the workflow
``CIRCLECI_JOB``          test         Name of the (matrix) job
``CIRCLECI_STEP``         ^pytest      Regex of the name of the step
========================  ===========  ====================================
"""
import json
import os
import re
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, namedtuple

API = "https://circleci.com/api"
PROJECTS = ["CofferFile", "FernetFile", "TinkFile", "AesFile", "NaclFile"]

# One successful run of one job : seconds of the pytest step, seconds of the
# whole job, number of the pipeline.
Sample = namedtuple("Sample", "pipeline step job")


def settings():
    """Settings read from the environment."""
    return dict(
        token=os.environ.get("CIRCLECI_TOKEN") or None,
        org=os.environ.get("CIRCLECI_ORG", "bibi21000"),
        # CIRCLECI_BRANCH="" : all the branches
        branch=os.environ.get("CIRCLECI_BRANCH", "main") or None,
        runs=int(os.environ.get("CIRCLECI_RUNS", "10")),
        workflow=os.environ.get("CIRCLECI_WORKFLOW", "ci"),
        job=os.environ.get("CIRCLECI_JOB", "test"),
        step=os.environ.get("CIRCLECI_STEP", r"^pytest"),
    )


class CircleCI:
    """Minimal client of the CircleCI REST API (JSON over urllib)."""

    def __init__(self, token=None, base=API, timeout=30, retries=3):
        self.token = token
        self.base = base.rstrip("/")
        self.timeout = timeout
        self.retries = retries

    def get(self, path, **params):
        """GET ``path`` (ie ``/v2/pipeline/xxx/workflow``) and decode the JSON."""
        params = {k: v for k, v in params.items() if v is not None}
        url = self.base + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        headers = {"Accept": "application/json"}
        if self.token:
            headers["Circle-Token"] = self.token
        for attempt in range(self.retries + 1):
            request = urllib.request.Request(url, headers=headers)
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    return json.loads(response.read().decode("utf-8"))
            except urllib.error.HTTPError as exc:
                # Rate limited : wait as asked and try again
                if exc.code == 429 and attempt < self.retries:
                    time.sleep(float(exc.headers.get("Retry-After", 2 ** attempt)))
                    continue
                raise


def pipelines(client, org, project, branch, max_pages=15):
    """Pipelines of a branch, newest first."""
    token = None
    for _ in range(max_pages):
        page = client.get("/v2/project/gh/%s/%s/pipeline" % (org, project),
            branch=branch, **{"page-token": token})
        for item in page.get("items", []):
            yield item
        token = page.get("next_page_token")
        if not token:
            return


def step_seconds(detail, step_re):
    """Seconds spent in the steps of a v1.1 job detail whose name matches.

    ``None`` if no successful step matches."""
    total, found = 0, False
    for step in detail.get("steps") or []:
        for action in step.get("actions") or []:
            name = action.get("name") or step.get("name") or ""
            if step_re.search(name) and action.get("status") == "success":
                total += action.get("run_time_millis") or 0
                found = True
    return total / 1000.0 if found else None


def collect_project(client, org, project, branch="main", runs=10,
        workflow="ci", job="test", step=r"^pytest", stats=None):
    """Durations of the successful runs of the ``job`` matrix of a project.

    Returns ``{"3.9": [Sample, ...], "3.10": [...]}`` : at most ``runs``
    samples per Python version, newest first.

    ``stats``, if given, is filled with what was seen (``pipelines``,
    ``workflows`` and ``jobs`` as Counters) to explain an empty result."""
    if stats is None:
        stats = {}
    stats.update(pipelines=0, workflows=Counter(), jobs=Counter())
    job_re = re.compile(r"^%s-(\d+(?:\.\d+)*)$" % re.escape(job))
    step_re = re.compile(step)
    result, kept = {}, 0
    for pipeline in pipelines(client, org, project, branch):
        stats["pipelines"] += 1
        listing = client.get("/v2/pipeline/%s/workflow" % pipeline["id"])
        for wf in listing.get("items", []):
            stats["workflows"]["%s:%s" % (wf.get("name"), wf.get("status"))] += 1
            if wf.get("name") != workflow or wf.get("status") != "success":
                continue
            kept += 1
            jobs = client.get("/v2/workflow/%s/job" % wf["id"])
            for item in jobs.get("items", []):
                stats["jobs"]["%s:%s" % (item.get("name"), item.get("status"))] += 1
                match = job_re.match(item.get("name") or "")
                if match is None or item.get("status") != "success" \
                        or item.get("job_number") is None:
                    continue
                detail = client.get("/v1.1/project/github/%s/%s/%s"
                    % (org, project, item["job_number"]))
                seconds = step_seconds(detail, step_re)
                if seconds is None:
                    continue
                result.setdefault(match.group(1), []).append(Sample(
                    pipeline.get("number"), seconds,
                    (detail.get("build_time_millis") or 0) / 1000.0))
        # Checked here, not at the top of the loop : the generator would fetch
        # the next page of pipelines just to be dropped.
        if kept >= runs:
            break
    if stats["pipelines"] == 0 and branch:
        # Nothing on this branch : look at what exists, whatever the branch
        page = client.get("/v2/project/gh/%s/%s/pipeline" % (org, project))
        stats["other_branches"] = Counter(
            (item.get("vcs") or {}).get("branch") for item in page.get("items", []))
    return result


def explain(stats):
    """One line saying what was seen, for an empty result."""
    text = "pipelines seen: %d, workflows: %s, jobs: %s" % (
        stats.get("pipelines", 0), dict(stats.get("workflows", {})),
        dict(stats.get("jobs", {})))
    if "other_branches" in stats:
        if stats["other_branches"]:
            text += "; but pipelines exist on the branches %s" % dict(stats["other_branches"])
        else:
            text += "; no pipeline on any branch : token missing or wrong project slug ?"
    return text


def fetch_project(project, **overrides):
    """``collect_project`` with the settings of the environment."""
    conf = settings()
    conf.update(overrides)
    client = CircleCI(conf.pop("token"))
    return collect_project(client, conf.pop("org"), project, **conf)


def version_key(version):
    return tuple(int(part) for part in version.split("."))


def fmt_duration(seconds):
    """``None`` -> ``-``, 45.2 -> ``45.2s``, 83 -> ``1m 23s``."""
    if seconds is None:
        return "-"
    if seconds < 60:
        return "%.1fs" % seconds
    minutes, secs = divmod(int(round(seconds)), 60)
    return "%dm %02ds" % (minutes, secs)


def _table(results, versions, field):
    name_w = max([len(p) for p in results] + [len("Project")])
    head = "| %-*s |" % (name_w, "Project")
    sep = "|:%s|" % ("-" * (name_w + 1))
    for version in versions:
        head += " %7s |" % version
        sep += "--------:|"
    lines = [head, sep]
    for project, data in results.items():
        line = "| %-*s |" % (name_w, project)
        for version in versions:
            values = [getattr(s, field) for s in data.get(version, [])]
            line += " %7s |" % fmt_duration(statistics.median(values) if values else None)
        lines.append(line)
    return lines


def render(results, branch="main", runs=10, workflow="ci", job="test"):
    """Markdown of ``{project: {version: [Sample]}}``."""
    versions = sorted({v for data in results.values() for v in data}, key=version_key)
    lines = [
        "",
        "",
        "# Runtime on CircleCI",
        "",
        "Duration of the tests on CircleCI, by Python version : median of the last %d "
        "successful runs of the workflow `%s` on %s." % (runs, workflow,
            "the branch `%s`" % branch if branch else "all the branches"),
        "Each version runs in its own job (`%s-<version>`, resource class medium) "
        "and `-` means that there is no successful run." % job,
        "",
        "## pytest step",
        "",
        "Only the step running pytest.",
        "",
    ]
    lines += _table(results, versions, "step")
    lines += [
        "",
        "## Whole job",
        "",
        "Checkout, installation of the dependencies, pytest and upload to codecov.",
        "",
    ]
    lines += _table(results, versions, "job")
    lines.append("")
    return "\n".join(lines)


def write(results, path="RUNTIME.md", **kwargs):
    """Write the Markdown of ``results`` to ``path``."""
    with open(path, "wt") as ff:
        ff.write(render(results, **kwargs))
