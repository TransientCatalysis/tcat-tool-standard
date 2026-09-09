#!/usr/bin/env python3
"""The worked example: a full pipeline, end to end, on synthetic data.

    python examples/worked_example.py --store /tmp/tcat-demo

What this proves, and what it does not
--------------------------------------
It uses the REAL machinery -- the real tool contract, the real content-addressed
store, the real provenance writer, the real chain printer. The three tool BODIES
are toy stand-ins defined in this file and labelled as such, because the real ones
are stubs waiting on real instrument data.

So this demonstrates that the infrastructure works: ids are deterministic,
re-running recomputes nothing, provenance chains back to raw including the
calibration, and revising a calibration identifies exactly which downstream
artifacts went stale. It demonstrates nothing whatsoever about catalysis.

The final printout is the deliverable the design was aiming at. If the chain is
complete and readable, provenance was actually recorded rather than merely
intended, and any artifact in the store can be explained.

Pipeline, mirroring what the real tools will do::

    RAW  = tcat-ingest    --manifest <dataset.json>
    CONC = tcat-calibrate --in $RAW --in $CAL --param interpolation=hold_constant
    FIT  = tcat-fit       --in $CONC --param model=lh-two-site --param method=laplace
           tcat-provenance --in $FIT --format tree
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
import os
from pathlib import Path

from tcat_tool.sdk.contract import RunContext, Tool
from tcat_tool.sdk.interpolation import apply_rule
from tcat_tool.sdk.store import LocalStore
from tcat_tool.sdk import Ensemble

HERE = Path(__file__).resolve().parent


def _standard_examples() -> Path:
    """Where the data standard's example documents are.

    The synthetic dataset and calibration live in the data standard's examples,
    so there is ONE synthetic dataset in the project rather than two that can
    disagree. That is worth the awkwardness of needing a second checkout.

    They are not package data -- `pip install tcat-data-standard` ships the
    schema tree but not `examples/` -- so having the package is not enough, and
    this looked only at a sibling directory. That works on a developer's machine,
    where every repository sits side by side, and never works in CI, where each
    job checks out one repository. The result was ten errors on every CI run of
    this repository for eleven days, passing locally the whole time.

    So: an explicit override first, for CI and for anyone whose checkouts are not
    siblings; then the sibling convention.
    """
    override = os.environ.get("TCAT_STANDARD_EXAMPLES")
    if override:
        return Path(override).expanduser().resolve()
    return HERE.parent.parent / "tcat-data-standard" / "examples"


STANDARD_EXAMPLES = _standard_examples()


#: The toy tools' own version. They are toys, but they declare an identity like
#: any other implementation -- an example that skipped the requirement would
#: teach people to skip it.
EXAMPLE_VERSION = "0.1.0"


# ======================================================================
# TOY BODIES -- stand-ins for the real stubs. Not science.
# ======================================================================


def _toy_ingest(ctx: RunContext) -> None:
    """Copy the canonical CSV into the artifact and carry its channel metadata.

    The real tcat-ingest converts an instrument-native file and validates the
    result. This one takes an already-canonical CSV, because the converters are
    stubs -- but it does exercise the part that matters here: emitting a canonical
    artifact with an explicit dataset document beside it.
    """
    manifest_path = Path(ctx.args.manifest)
    document = json.loads(manifest_path.read_text(encoding="utf-8"))

    source = manifest_path.parent.parent / document["files"][0]["path"]
    if not source.is_file():
        # The manifest path is relative to the standard's repo root.
        source = STANDARD_EXAMPLES.parent / document["files"][0]["path"]

    shutil.copy2(source, ctx.workdir / "canonical.csv")
    (ctx.workdir / "dataset.json").write_text(
        json.dumps(document, indent=2) + "\n", encoding="utf-8"
    )
    ctx.log(f"  ingested {document['dataset_id']} ({document['files'][0]['rows']} rows)")


def _toy_calibrate(ctx: RunContext) -> None:
    """Apply MS sensitivities to turn ion currents into concentrations.

    Divides each channel by its sensitivity and propagates BOTH the data sigma and
    the calibration sigma. That second term is the part usually dropped, and
    dropping it makes a derived trace look more certain than it is -- so the toy
    does it too, in the crudest possible way (relative errors in quadrature),
    purely to keep the shape honest.

    Uses the real interpolation code, so the single-entry calibration goes through
    the general time-indexed path with no special case.
    """
    signal_dir = ctx.store.get(ctx.inputs[0])
    calibration_dir = ctx.store.get(ctx.inputs[1])

    dataset = json.loads((signal_dir / "dataset.json").read_text(encoding="utf-8"))
    calibration = json.loads((calibration_dir / "calibration.json").read_text(encoding="utf-8"))

    rule = ctx.parameters.get("interpolation", "hold_constant")
    when = dataset["time_base"]["t0"]
    entry = apply_rule(rule, calibration["entries"], when)
    ctx.log(f"  calibration {calibration['calibration_id']} via {rule} at {when}")

    channels = entry["channels"]
    with open(signal_dir / "canonical.csv", newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))

    signal_names = [c for c in channels if c in rows[0]]
    out_columns = ["time_s"] + [f"{c}_conc" for c in signal_names] + [
        f"{c}_conc_sigma" for c in signal_names
    ]

    with open(ctx.workdir / "concentrations.csv", "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow(out_columns)
        for row in rows:
            out = [row["time_s"]]
            sigmas = []
            for name in signal_names:
                sens = channels[name]["sensitivity"]
                sens_sigma = channels[name].get("sensitivity_sigma", 0.0)
                value = float(row[name])
                data_sigma = float(row.get(f"{name}_sigma", 0.0))
                conc = value / sens
                # Relative errors in quadrature. Crude, and deliberately visible:
                # the calibration term is the one that gets silently dropped.
                rel = ((data_sigma / value) ** 2 if value else 0.0) + (sens_sigma / sens) ** 2
                sigmas.append(abs(conc) * rel ** 0.5)
                out.append(f"{conc:.6e}")
            out.extend(f"{s:.6e}" for s in sigmas)
            writer.writerow(out)

    derived = {
        **{k: v for k, v in dataset.items() if k not in ("files", "channels", "provenance")},
        "dataset_id": dataset["dataset_id"] + "-conc",
        "layer": "derived",
        "calibration_ref": f"art://{calibration['calibration_id']}",
        "notes": (
            "TOY DERIVED TRACE from examples/worked_example.py. Concentrations, not "
            "ion currents -- note the quantity changed, which is why the sensor model "
            "is a separate cited artifact."
        ),
    }
    (ctx.workdir / "dataset.json").write_text(
        json.dumps(derived, indent=2) + "\n", encoding="utf-8"
    )
    ctx.log(f"  wrote {len(rows)} concentration rows for {', '.join(signal_names)}")


def _toy_fit(ctx: RunContext) -> None:
    """Emit a plausible-shaped uncertainty ensemble. THE NUMBERS ARE MADE UP.

    No solve happens. What this exercises is the ensemble contract: a point
    estimate plus a sample, in the same shape a real sampler would produce, with
    `method` and `method_family` set so nobody mistakes one for the other.
    """
    import random

    conc_dir = ctx.store.get(ctx.inputs[0])
    with open(conc_dir / "concentrations.csv", newline="", encoding="utf-8") as fh:
        n_rows = sum(1 for _ in fh) - 1

    method = ctx.parameters.get("method", "laplace")
    names = ["log10_k_ads", "log10_k_des", "log10_k_rxn"]
    centre = [-3.2, -1.7, 0.4]
    # Seeded, so the example is reproducible -- an unseeded ensemble would change
    # the sample file on every run while the artifact id stayed the same, which
    # would break content addressing's central promise.
    rng = random.Random(20260820)
    samples = [[c + rng.gauss(0.0, 0.05) for c in centre] for _ in range(500)]

    ensemble = Ensemble(
        method=method,
        parameter_names=names,
        parameter_units=["log10(1/(Pa s))", "log10(1/s)", "log10(1/s)"],
        parameter_transform="log10",
        point_estimate=centre,
        samples=samples,
        identifiability={
            "identifiable": ["log10_k_rxn"],
            "unidentifiable": ["log10_k_ads", "log10_k_des"],
            "criterion": "none -- these values are fabricated",
            "notes": "TOY. Present to show the field exists; it is what an "
                     "is stated in terms of.",
        },
        notes=(
            f"TOY ENSEMBLE from examples/worked_example.py, nominally over {n_rows} "
            f"rows. point_estimate is an arbitrary centre, not an optimum. "
            f"No solve was performed."
        ),
    )
    ensemble.write(ctx.workdir)
    ctx.log(f"  ensemble: {ensemble.n_samples} samples, method={method} "
            f"({ensemble.method_family})")


# ======================================================================
# The tools, assembled from the REAL contract
# ======================================================================


def _ingest_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--manifest", required=True)


def _ingest_hash(args, params):
    document = json.loads(Path(args.manifest).read_text(encoding="utf-8"))
    return {
        **params,
        "dataset_id": document.get("dataset_id"),
        "source_sha256": sorted(f["sha256"] for f in document["files"]),
    }


def _ingest_name(args, inputs):
    return json.loads(Path(args.manifest).read_text(encoding="utf-8"))["dataset_id"]


INGEST = Tool(
    spoke="tcat-analysis-example",
    version=EXAMPLE_VERSION,
    name="tcat-ingest", prefix="canon", help="toy ingest",
    run=_toy_ingest, min_inputs=0, max_inputs=0,
    add_arguments=_ingest_args, hashed_parameters=_ingest_hash, artifact_name=_ingest_name,
    notes="TOY BODY from examples/worked_example.py.",
)

CALIBRATE = Tool(
    spoke="tcat-analysis-example",
    version=EXAMPLE_VERSION,
    name="tcat-calibrate", prefix="conc", help="toy calibrate",
    run=_toy_calibrate, min_inputs=2, max_inputs=2,
    notes="TOY BODY from examples/worked_example.py.",
)

FIT = Tool(
    spoke="tcat-analysis-example",
    version=EXAMPLE_VERSION,
    name="tcat-fit", prefix="fit", help="toy fit",
    run=_toy_fit, min_inputs=1,
    notes="TOY BODY from examples/worked_example.py. The numbers are fabricated.",
)


def _seed_calibration(store: LocalStore, *, sensitivity_scale: float = 1.0) -> str:
    """Put the example calibration into the store as an artifact.

    In production a calibration arrives from an instrument owner through a spoke.
    Here it is committed directly, with its id recomputed when the sensitivities
    are perturbed -- which is what makes the staleness demonstration below work.
    """
    from tcat_tool.sdk import provenance as prov
    from tcat_tool.sdk.ids import artifact_id

    document = json.loads(
        (STANDARD_EXAMPLES / "calibration-fixed.json").read_text(encoding="utf-8")
    )

    if sensitivity_scale == 1.0:
        # Use the id the document already carries. Recomputing it would invent a
        # second identity for the same artifact -- exactly what content addressing
        # exists to prevent -- and would leave every dataset that cites the
        # example calibration pointing at something that does not exist.
        aid = document["calibration_id"]
    else:
        for channel in document["entries"][0]["channels"].values():
            channel["sensitivity"] *= sensitivity_scale
        document["notes"] = (
            f"REVISED calibration: sensitivities scaled by {sensitivity_scale}. "
            "Stands in for finding an m/z 44 artifact months later."
        )
        aid = artifact_id(
            prefix="cal", name="msq1-synthetic", tool_name="tcat-calibrate",
            tool_version=EXAMPLE_VERSION,
            inputs=[], parameters={"scale": sensitivity_scale, "source": "example"},
        )
        document["calibration_id"] = aid

    if store.exists(aid):
        return aid

    with store.staging() as work:
        (work / "calibration.json").write_text(
            json.dumps(document, indent=2) + "\n", encoding="utf-8"
        )
        prov.write_record(
            prov.build_record(
                artifact_id=aid, tool_name="tcat-calibrate", inputs=[],
                parameters={"scale": sensitivity_scale, "source": "example"},
                durability="durable", site=store.site,
                # A hand-seeded record: the example's version, no source digest,
                # because no tool ran. Absence of the digest means exactly that.
                tool_version=EXAMPLE_VERSION, spoke="tcat-analysis-example",
                notes="Calibration seeded by examples/worked_example.py.",
            ),
            work,
        )
        store.put(work, aid, durability="durable")
    return aid


def _run(tool: Tool, argv: list[str]) -> str:
    """Run a tool, capture the single id from stdout, and fail loudly otherwise."""
    import contextlib
    import io

    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        code = tool.main(argv)
    if code != 0:
        raise SystemExit(f"{tool.name} exited {code}")
    lines = buffer.getvalue().split()
    if len(lines) != 1:
        raise SystemExit(
            f"{tool.name} wrote {len(lines)} things to stdout; the contract allows "
            "exactly one artifact id"
        )
    return lines[0]


def _tree(store_root: str, artifact_id: str, *, extra: list[str] | None = None) -> str:
    """Capture tcat-provenance's output so it can be printed in order.

    Captured rather than left to write straight through, because everything
    explanatory in this script goes to stderr and the tools write to stdout. On a
    pipe those two buffer differently, so without capturing, the interesting
    output all arrives at the end in the wrong order.
    """
    import contextlib
    import io

    from tcat_tool.tools import provenance as provenance_tool

    buffer = io.StringIO()
    argv = ["--in", artifact_id, "--store", store_root, *(extra or [])]
    with contextlib.redirect_stdout(buffer):
        provenance_tool.main(argv)
    return buffer.getvalue()


def _capture(fn, argv: list[str]) -> str:
    """Same, for any tool that prints to stdout."""
    import contextlib
    import io

    buffer = io.StringIO()
    with contextlib.redirect_stdout(buffer):
        fn(argv)
    return buffer.getvalue()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--store", default=None, help="store root (default: a temp dir)")
    ap.add_argument("--keep", action="store_true", help="do not delete a temp store")
    args = ap.parse_args(argv)

    import tempfile

    temp = None
    if args.store:
        root = Path(args.store)
    else:
        temp = tempfile.mkdtemp(prefix="tcat-demo-")
        root = Path(temp)

    store = LocalStore(root, site="example")
    manifest = str(STANDARD_EXAMPLES / "dataset-prbs-co-ox.json")
    common = ["--store", str(root)]

    def banner(text: str) -> None:
        print(f"\n{'=' * 70}\n{text}\n{'=' * 70}", file=sys.stderr)

    try:
        banner("1. Plan the pipeline with --dry-run, before doing any work")
        planned = _run(INGEST, ["--dry-run", "--manifest", manifest, *common])
        print(f"tcat-ingest would produce: {planned}", file=sys.stderr)

        banner("2. Run it")
        cal = _seed_calibration(store)
        print(f"calibration seeded: {cal}", file=sys.stderr)

        raw = _run(INGEST, ["--manifest", manifest, *common])
        assert raw == planned, "--dry-run must predict the real id, or it cannot plan"
        conc = _run(CALIBRATE, ["--in", raw, "--in", cal,
                                "--param", "interpolation=hold_constant", *common])
        fit = _run(FIT, ["--in", conc, "--param", "model=lh-two-site",
                         "--param", "method=laplace", *common])

        banner("3. THE DELIVERABLE: the full chain back to raw")
        print(_tree(str(root), fit, extra=["--params"]), end="", file=sys.stderr)

        banner("4. Re-run unchanged: identical ids, zero recomputation")
        raw2 = _run(INGEST, ["--manifest", manifest, *common])
        conc2 = _run(CALIBRATE, ["--in", raw2, "--in", cal,
                                 "--param", "interpolation=hold_constant", *common])
        fit2 = _run(FIT, ["--in", conc2, "--param", "model=lh-two-site",
                          "--param", "method=laplace", *common])
        assert (raw2, conc2, fit2) == (raw, conc, fit)
        print("identical ids, every step a cache hit", file=sys.stderr)

        banner("5. Change one parameter: only what depends on it is recomputed")
        conc_linear = _run(CALIBRATE, ["--in", raw, "--in", cal,
                                       "--param", "interpolation=linear", *common])
        print(f"hold_constant -> {conc}", file=sys.stderr)
        print(f"linear        -> {conc_linear}", file=sys.stderr)
        assert conc_linear != conc, "the interpolation rule is part of the identity"
        print("the rule is in the id AND in provenance, so the choice is auditable",
              file=sys.stderr)

        banner("6. Revise the calibration: what just went stale?")
        revised = _seed_calibration(store, sensitivity_scale=1.05)
        print(f"revised calibration: {revised}", file=sys.stderr)
        conc_r = _run(CALIBRATE, ["--in", raw, "--in", revised,
                                  "--param", "interpolation=hold_constant", *common])
        fit_r = _run(FIT, ["--in", conc_r, "--param", "model=lh-two-site",
                           "--param", "method=laplace", *common])
        print(f"re-derived: {conc_r}\n            {fit_r}", file=sys.stderr)

        print("\nEverything downstream of the ORIGINAL calibration -- i.e. what a "
              "revision makes stale:", file=sys.stderr)
        print(_tree(str(root), cal, extra=["--reverse"]), end="", file=sys.stderr)

        banner("7. What is in the store")
        from tcat_tool.tools import store_cli
        print(_capture(store_cli.main, ["--store", str(root), "ls", "--long"]),
              end="", file=sys.stderr)

        print(
            "\nWhat this showed: deterministic ids, free caching, an auditable "
            "parameter choice,\nand a staleness query that names exactly which "
            "artifacts a revised calibration\ninvalidates. The tool bodies were "
            "toys; the infrastructure was real.\n",
            file=sys.stderr,
        )
        return 0
    finally:
        if temp and not args.keep:
            shutil.rmtree(temp, ignore_errors=True)
        elif temp:
            print(f"store kept at {temp}", file=sys.stderr)


if __name__ == "__main__":
    raise SystemExit(main())
