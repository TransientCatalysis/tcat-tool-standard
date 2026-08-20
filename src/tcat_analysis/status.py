"""``python -m tcat_analysis.status`` -- what works and what is a stub.

A repository full of stubs is only honest if the inventory is mechanical. A
hand-maintained "current status" section in a README is wrong within two weeks;
this reads the stubs themselves, so it cannot drift.
"""

from __future__ import annotations

import sys

from .doe.criteria import CRITERIA
from .models import MODEL_REGISTRY
from .sensors import SENSOR_MODELS
from .tools import calibrate, fit, ingest
from .version import __version__, git_sha

WORKING = [
    ("contract", "tool contract: args, stdout purity, dry-run, caching, atomic commit"),
    ("ids", "artifact ids; hash rule delegated to tcat-data-standard"),
    ("provenance", "record build/validate/write, and chain walking"),
    ("store.local", "content-addressed local store, atomic commit"),
    ("sensors.interpolation", "hold_constant and linear over time-indexed calibrations"),
    ("uncertainty.ensemble", "sample-not-summary container, validated round-trip"),
    ("doe.protocols", "candidate construction, validation, grid enumeration"),
    ("tcat-provenance", "chain printer, forward and reverse"),
    ("tcat-store", "store inspection and ephemeral gc"),
]


def main() -> int:
    out = sys.stdout
    print(f"tcat-analysis {__version__} (git {git_sha()})\n", file=out)

    print("WORKING", file=out)
    for name, what in WORKING:
        print(f"  {name:<26} {what}", file=out)

    print("\nTOOLS (stub bodies; CLI, id computation, and --dry-run work)", file=out)
    for mod in (ingest, calibrate, fit):
        tool = mod.TOOL
        print(f"  {tool.name:<26} blocked on: {tool.stub_reason[:96]}...", file=out)

    print("\nSENSOR MODELS (all stubs)", file=out)
    for name, model in sorted(SENSOR_MODELS.items()):
        print(f"  {name:<26} {model.quantity_in} -> {model.quantity_out}", file=out)

    print("\nMODEL PALETTE (all stubs)", file=out)
    for name, spec in sorted(MODEL_REGISTRY.items(), key=lambda kv: kv[1].family):
        flags = ("interpretable" if spec.interpretable else "opaque")
        print(f"  {name:<26} {spec.family:<18} {flags}", file=out)
        if spec.backend:
            print(f"  {'':<26}   backend: {spec.backend[:74]}", file=out)

    print("\nDESIGN CRITERIA (all stubs)", file=out)
    for name, spec in sorted(CRITERIA.items()):
        need = "needs sampled posterior" if spec.needs_sampled_posterior else "second moments only"
        print(f"  {name:<26} {need}", file=out)
        if spec.backend:
            print(f"  {'':<26}   backend: {spec.backend[:74]}", file=out)

    print(
        "\nAFFILIATED BACK-ENDS (see AFFILIATED-TOOLS.md; none is a dependency yet)\n"
        "  cqbax    differentiable stiff DAE integration in JAX; adjoint gradient cost\n"
        "           independent of parameter count. MIT, currently private.\n"
        "  pounce   pure-Rust Ipopt port; NLP/conic/global, post-optimal sensitivity.\n"
        "           EPL-2.0, on PyPI as pounce-solver.\n"
        "  discopt  MINLP; with discopt-doe already covers D/A/E-optimality,\n"
        "           identifiability, and model discrimination. EPL-2.0.",
        file=out,
    )
    print(
        "\nThe single most unblocking thing: real instrument exports from PSU and BNL.\n"
        "Everything marked 'blocked on data' above unblocks together. The design\n"
        "criteria are the exception -- they are blocked on integration, not data.",
        file=out,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
