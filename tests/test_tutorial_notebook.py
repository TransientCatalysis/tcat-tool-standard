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

NOTEBOOK = Path(__file__).resolve().parents[1] / "examples" / "tutorial_01_the_pipeline.ipynb"
BUILDER = Path(__file__).resolve().parents[1] / "examples" / "build_tutorial.py"


@pytest.fixture(scope="module")
def notebook() -> dict:
    if not NOTEBOOK.is_file():
        pytest.fail(f"{NOTEBOOK.name} is missing. Run `python examples/build_tutorial.py`.")
    return json.loads(NOTEBOOK.read_text(encoding="utf-8"))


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


def test_the_payoff_cells_actually_produced_output(notebook):
    """The two cells the tutorial is built around: the provenance chain, and the
    staleness query. A notebook that ran but printed nothing teaches nothing, and
    would pass every other check here."""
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


def test_the_notebook_is_generated_and_says_so(notebook):
    """Editing the .ipynb directly is how its prose and its numbers drift apart."""
    assert BUILDER.is_file()
    prose = "\n".join(
        "".join(c["source"]) for c in notebook["cells"] if c["cell_type"] == "markdown"
    )
    assert "build_tutorial.py" in prose, "the notebook does not say what generates it"


def test_it_needs_no_credentials_or_real_data(notebook):
    """The tutorial must run for someone with no org access and no instrument
    export. If it ever starts reading the PSU spoke, it stops being a tutorial
    and becomes a demo only insiders can follow."""
    source = "\n".join(
        "".join(c["source"]) for c in notebook["cells"] if c["cell_type"] == "code"
    )
    for forbidden in ("tcat-data-psu-coox", "TCAT_HUB_TOKEN", "psu_b29"):
        assert forbidden not in source, f"the tutorial reaches for {forbidden}"
