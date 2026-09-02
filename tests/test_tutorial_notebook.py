"""The tutorial notebook is a committed, EXECUTED artifact.

A prose tutorial rots silently: the code drifts, the prose keeps claiming, and
nobody finds out until a newcomer follows it and it does not work -- which is the
worst possible moment and the worst possible person.

So the committed `.ipynb` carries its outputs, and these tests assert it really
was executed rather than authored and forgotten. They do not re-run it; that is
`build_tutorial.py --no-execute` followed by an execute, and it takes seconds.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"

#: Every tutorial notebook, and the script that generates it.
PARTS = {
    "tutorial_01_the_pipeline.ipynb": "build_tutorial.py",
    "tutorial_02_the_shape.ipynb": "build_tutorial_02.py",
    "tutorial_03_make_a_spoke.ipynb": "build_tutorial_03.py",
}


@pytest.fixture(params=sorted(PARTS), ids=lambda n: n.split("_")[1])
def part(request) -> tuple[str, dict]:
    name = request.param
    path = EXAMPLES / name
    if not path.is_file():
        pytest.fail(f"{name} is missing. Run `python examples/{PARTS[name]}`.")
    return name, json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture
def notebook(part) -> dict:
    return part[1]


def _code_cells(nb: dict) -> list[dict]:
    return [c for c in nb["cells"] if c["cell_type"] == "code"]


def test_the_committed_notebook_has_been_executed(notebook):
    """An unexecuted notebook is an assertion nobody checked."""
    cells = _code_cells(notebook)
    assert cells, "the tutorial has no code cells"
    unrun = [i for i, c in enumerate(cells) if not c.get("execution_count")]
    assert not unrun, (
        f"code cells {unrun} were never run. Regenerate with "
        "`python examples/build_tutorial.py`."
    )


def test_no_cell_errored(notebook):
    errors = [
        (i, o.get("ename"))
        for i, c in enumerate(_code_cells(notebook))
        for o in c.get("outputs", [])
        if o.get("output_type") == "error"
    ]
    assert not errors, f"the tutorial raises: {errors}"


def test_every_code_cell_produced_some_output(notebook):
    """A cell that ran and printed nothing teaches nothing, and would pass every
    other check here."""
    silent = [
        i for i, c in enumerate(_code_cells(notebook))
        if not "".join(
            "".join(o.get("text", []) or []) for o in c.get("outputs", [])
        ).strip()
    ]
    assert not silent, f"code cells {silent} produced no output"


def test_part_one_shows_the_chain_and_the_staleness_query(part):
    """The two cells the tutorial is built around: the provenance chain, and the
    staleness query. A notebook that ran but printed nothing teaches nothing, and
    would pass every other check here."""
    name, notebook = part
    if not name.startswith("tutorial_01"):
        pytest.skip("part 1 only")
    blobs = [
        "".join("".join(o.get("text", []) or []) for o in c.get("outputs", []))
        for c in _code_cells(notebook)
    ]
    joined = "\n".join(blobs)
    assert "tcat-fit" in joined and "tcat-calibrate" in joined, "no provenance chain"
    assert "interpolation = 'hold_constant'" in joined, (
        "the chain printed without parameters -- it needs --params, or the "
        "judgements are invisible and half the point is lost"
    )
    assert "rest on the calibration just superseded" in joined, "no staleness query"


def test_the_notebook_is_generated_and_says_so(part):
    """Editing the .ipynb directly is how its prose and its numbers drift apart."""
    name, notebook = part
    assert (EXAMPLES / PARTS[name]).is_file()
    prose = "\n".join(
        "".join(c["source"]) for c in notebook["cells"] if c["cell_type"] == "markdown"
    )
    assert PARTS[name] in prose, f"{name} does not say what generates it"


def test_no_part_needs_credentials_or_real_data(notebook):
    """The tutorial must run for someone with no org access and no instrument
    export. If it ever starts reading the PSU spoke, it stops being a tutorial
    and becomes a demo only insiders can follow."""
    source = "\n".join(
        "".join(c["source"]) for c in notebook["cells"] if c["cell_type"] == "code"
    )
    for forbidden in ("tcat-data-psu-coox", "TCAT_HUB_TOKEN", "psu_b29"):
        assert forbidden not in source, f"the tutorial reaches for {forbidden}"


def test_a_committed_tutorial_records_a_recoverable_git_sha(part):
    """`dirty` means the code that produced these numbers cannot be recovered.

    A tutorial is the worst place for it: part 1 explains that a dirty sha
    disqualifies a result, and then shows one. It happened -- a builder that
    writes the un-executed `.ipynb` to its real path before executing modifies a
    TRACKED file, so the whole run reports dirty. Invisible until the notebook is
    first committed, because git_sha checks with --untracked-files=no.
    """
    name, notebook = part
    blob = json.dumps(notebook)
    assert "@dirty" not in blob and '"git_sha": "dirty"' not in blob, (
        f"{name} records git_sha 'dirty'. Commit the tree, then regenerate -- and "
        "check the builder executes from a temp file rather than writing the "
        "tracked .ipynb first."
    )
