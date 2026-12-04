"""A workflow that cannot START produces no failing step and no log.

Found 2026-09-09: an edit removed a step's `uses:` line, leaving a step with
neither `uses` nor `run`. GitHub rejected the file before any job ran, so
`gh run view` showed conclusion=failure with zero jobs, `--log-failed` said
"log not found", and the workflow's name came back as its own path -- none of
which says what is wrong. The only place that class of mistake can be caught is
here, before it is pushed.

Deliberately structural rather than a schema check: these are the rules whose
violation is INVISIBLE in the run, not every rule GitHub has.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml  # in the `dev` extra: a skipped structural check passes CI without running

WORKFLOWS = sorted((Path(__file__).resolve().parents[1] / ".github" / "workflows").glob("*.yml"))


def test_there_is_at_least_one_workflow():
    assert WORKFLOWS, "no workflows found; this test would pass vacuously"


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_the_workflow_parses_and_declares_jobs(path):
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    assert isinstance(document, dict), f"{path.name} is not a mapping"
    # `on:` parses as the boolean True in YAML 1.1, which is normal and which
    # GitHub accepts; assert on the key it is spelled as.
    assert True in document or "on" in document, f"{path.name} declares no triggers"
    assert document.get("jobs"), f"{path.name} declares no jobs"


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_every_step_runs_something(path):
    """A step must have `uses` or `run`. This is the one that fired."""
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    offenders = [
        f"{path.name}: job {job!r} step {index} ({step.get('name', '(unnamed)')!r}) has neither `uses` nor `run`"
        for job, spec in document["jobs"].items()
        for index, step in enumerate(spec.get("steps") or [])
        if "uses" not in step and "run" not in step
    ]
    assert not offenders, "\n".join(offenders)


@pytest.mark.parametrize("path", WORKFLOWS, ids=lambda p: p.name)
def test_no_step_is_empty_of_content(path):
    """An empty `run:` is startable and useless -- the other half of a bad edit."""
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    empty = [
        f"{path.name}: job {job!r} step {index} ({step.get('name', '(unnamed)')!r}) has an empty `run`"
        for job, spec in document["jobs"].items()
        for index, step in enumerate(spec.get("steps") or [])
        if "run" in step and not str(step["run"]).strip()
    ]
    assert not empty, "\n".join(empty)


def test_the_guard_fails_on_a_step_with_neither(tmp_path):
    """The counter-case, because a guard that cannot fail is worse than none."""
    broken = tmp_path / "broken.yml"
    broken.write_text("name: x\non: push\njobs:\n  j:\n    runs-on: ubuntu-latest\n    steps:\n      - name: orphan\n")
    document = yaml.safe_load(broken.read_text())
    offenders = [s for spec in document["jobs"].values() for s in (spec.get("steps") or [])
                 if "uses" not in s and "run" not in s]
    assert offenders, "the shape this file exists to catch must be detectable"
