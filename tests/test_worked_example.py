"""The worked example, as an integration test.

Runs the real contract, the real store, the real provenance writer, and the real
chain printer, with the toy bodies from ``examples/worked_example.py``. So it
tests the infrastructure end to end without pretending to test any science.

This is the test that would catch the pieces drifting apart -- the contract, the
store's atomicity, the id rule, the provenance schema, and the interpolation code
all have to agree for it to pass.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

EXAMPLES = Path(__file__).resolve().parent.parent / "examples"
sys.path.insert(0, str(EXAMPLES))

# The worked example reads the data standard's `examples/` directory, which is
# NOT package data -- installing the package does not bring it. Skip rather than
# error when it is absent, so someone who cloned only this repository gets a
# sentence they can act on instead of ten tracebacks. CI sets the variable, and
# a step there asserts these tests actually ran, so the skip cannot quietly
# become "we stopped testing the worked example".
worked_example = pytest.importorskip("worked_example")

# Both marks in one list. They were two assignments to `pytestmark` for a moment
# while this was being written, and the second silently discarded the first --
# which is the whole failure mode this file is being fixed for, in miniature.
pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not worked_example.STANDARD_EXAMPLES.is_dir(),
        reason=(
            f"the data standard's examples are not at "
            f"{worked_example.STANDARD_EXAMPLES}. Clone tcat-data-standard beside "
            "this repository, or point TCAT_STANDARD_EXAMPLES at its examples/ "
            "directory."
        ),
    ),
]


@pytest.fixture(scope="module")
def pipeline(tmp_path_factory):
    """Run the pipeline once and hand every test the resulting ids."""
    from tcat_tool.sdk.store import LocalStore

    root = tmp_path_factory.mktemp("demo-store")
    store = LocalStore(root, site="test")
    manifest = str(worked_example.STANDARD_EXAMPLES / "dataset-prbs-co-ox.json")
    common = ["--store", str(root)]

    cal = worked_example._seed_calibration(store)
    raw = worked_example._run(worked_example.INGEST, ["--manifest", manifest, *common])
    conc = worked_example._run(
        worked_example.CALIBRATE,
        ["--in", raw, "--in", cal, "--param", "interpolation=hold_constant", *common],
    )
    fit = worked_example._run(
        worked_example.FIT,
        ["--in", conc, "--param", "model=lh-two-site", "--param", "method=laplace", *common],
    )
    return {"root": root, "store": store, "manifest": manifest,
            "cal": cal, "raw": raw, "conc": conc, "fit": fit}


def test_the_pipeline_runs_end_to_end(pipeline):
    for key in ("raw", "conc", "fit"):
        assert pipeline["store"].exists(pipeline[key])


def test_dry_run_predicts_the_real_id(pipeline):
    """If it does not, --dry-run cannot be used to plan or stage a pipeline, and
    the whole staging workflow for egress-free compute nodes falls over."""
    planned = worked_example._run(
        worked_example.INGEST,
        ["--dry-run", "--manifest", pipeline["manifest"], "--store", str(pipeline["root"])],
    )
    assert planned == pipeline["raw"]


def test_the_chain_reaches_raw_and_includes_the_calibration(pipeline):
    """The deliverable. A chain that omitted the calibration would look complete
    and be useless: the whole audit story is that a derived concentration cites
    both its signal and the sensor model that produced it."""
    from tcat_tool.sdk.provenance import chain

    tree = chain(pipeline["store"], pipeline["fit"])
    ids = []

    def walk(node):
        ids.append(node["artifact_id"])
        for child in node["inputs"]:
            walk(child)

    walk(tree)
    assert set(ids) == {pipeline["fit"], pipeline["conc"], pipeline["raw"], pipeline["cal"]}
    assert not any("missing" in n for n in [tree])


def test_the_tree_printout_is_readable(pipeline):
    text = worked_example._tree(str(pipeline["root"]), pipeline["fit"], extra=["--params"])
    assert pipeline["fit"] in text
    assert pipeline["cal"] in text, "the calibration must appear in the printout"
    assert "tcat-calibrate" in text
    assert "interpolation" in text, "--params must show the auditable choice"
    assert "└──" in text or "├──" in text


def test_rerunning_recomputes_nothing(pipeline):
    """Same ids, and no new artifacts in the store."""
    before = set(pipeline["store"].iter_ids())
    common = ["--store", str(pipeline["root"])]

    raw = worked_example._run(worked_example.INGEST, ["--manifest", pipeline["manifest"], *common])
    conc = worked_example._run(
        worked_example.CALIBRATE,
        ["--in", raw, "--in", pipeline["cal"], "--param", "interpolation=hold_constant", *common],
    )
    fit = worked_example._run(
        worked_example.FIT,
        ["--in", conc, "--param", "model=lh-two-site", "--param", "method=laplace", *common],
    )

    assert (raw, conc, fit) == (pipeline["raw"], pipeline["conc"], pipeline["fit"])
    assert set(pipeline["store"].iter_ids()) == before


def test_changing_the_interpolation_rule_changes_the_artifact(pipeline):
    """The rule is part of the identity AND is recorded in provenance, which is
    what makes hold_constant versus linear an auditable decision instead of a
    default nobody can find."""
    common = ["--store", str(pipeline["root"])]
    other = worked_example._run(
        worked_example.CALIBRATE,
        ["--in", pipeline["raw"], "--in", pipeline["cal"],
         "--param", "interpolation=linear", *common],
    )
    assert other != pipeline["conc"]
    record = pipeline["store"].provenance(other)
    assert record["parameters"]["interpolation"] == "linear"


def test_a_revised_calibration_identifies_what_went_stale(pipeline):
    """The payoff of content addressing: swap one calibration id and the store can
    name exactly which downstream fits are now wrong."""
    from tcat_tool.tools.provenance import _reverse_dependents

    stale = _reverse_dependents(pipeline["store"], pipeline["cal"])
    assert pipeline["conc"] in stale
    assert pipeline["fit"] in stale
    assert pipeline["raw"] not in stale, "the raw layer does not depend on a calibration"


def test_the_derived_trace_changed_quantity(pipeline):
    """Ion currents in, concentrations out. If the quantity did not change, the
    sensor model did nothing and should not be a separate artifact."""
    import json

    canonical = json.loads(
        (pipeline["store"].get(pipeline["raw"]) / "dataset.json").read_text(encoding="utf-8")
    )
    derived = json.loads(
        (pipeline["store"].get(pipeline["conc"]) / "dataset.json").read_text(encoding="utf-8")
    )
    assert canonical["layer"] == "canonical"
    assert derived["layer"] == "derived"
    assert canonical["channels"]["m44"]["quantity"] == "ion_current"
    assert derived["calibration_ref"] == f"art://{pipeline['cal']}"


def test_the_emitted_ensemble_validates_and_round_trips(pipeline):
    from tcat_tool.sdk import Ensemble

    ensemble = Ensemble.read(pipeline["store"].get(pipeline["fit"]))
    assert ensemble.n_samples == 500
    assert ensemble.method_family == "asymptotic", (
        "a Laplace ensemble must not present itself as a sampled posterior"
    )
    assert not ensemble.is_posterior_sample


def test_calibration_uncertainty_reached_the_derived_trace(pipeline):
    """Calibration uncertainty propagates but belongs to neither data nor
    parameter uncertainty. Dropping it silently makes a derived trace look more
    certain than it is, so the toy body propagates it and this checks it arrived."""
    import csv

    path = pipeline["store"].get(pipeline["conc"]) / "concentrations.csv"
    with open(path, newline="", encoding="utf-8") as fh:
        row = next(csv.DictReader(fh))
    assert "m44_conc" in row and "m44_conc_sigma" in row
    assert float(row["m44_conc_sigma"]) > 0


def test_the_revised_calibration_can_be_seeded(tmp_path):
    """The staleness demonstration re-seeds the calibration with scaled
    sensitivities and a recomputed id. That branch ran in no test, so when
    `artifact_id` started requiring `tool_version` (0.4.0) it broke silently
    and tutorial 1 failed to build months of commits later."""
    from tcat_tool.sdk.store import LocalStore

    store = LocalStore(str(tmp_path))
    original = worked_example._seed_calibration(store)
    revised = worked_example._seed_calibration(store, sensitivity_scale=1.1)
    assert revised != original and store.exists(revised)
