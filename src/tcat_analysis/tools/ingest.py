"""``tcat-ingest``: raw file plus manifest -> canonical artifact. STUB BODY.

Consumes:  a manifest path (this is the raw boundary, so there are no artifact
           inputs -- it is the one tool that reads a path)
Emits:     a canonical-layer artifact (CSV or Zarr) plus provenance
Validates: against the pinned data-standard schema, and REFUSES TO EMIT on
           failure

The refusal matters more than it looks. An invalid canonical artifact sitting in
the store under a valid id is worse than no artifact: every downstream consumer
reads it, content addressing says it is exactly what it claims to be, and nothing
reports a problem. So validation happens before commit, and a failure is an exit
code rather than a warning.

Emits raw quantities. A converter that returns concentrations has folded a
calibration into ingestion, and the day someone finds an m/z 44 artifact
eighteen months from now there is no calibration id to swap. Ion currents in,
ion currents out; ``tcat-calibrate`` is what changes the quantity.
"""

from __future__ import annotations

import argparse
from typing import Any

from ..contract import Tool, entry_point


def _add_arguments(p: argparse.ArgumentParser) -> None:
    p.add_argument(
        "--manifest",
        required=True,
        metavar="PATH",
        help="path to the dataset document describing what to ingest. The only "
             "path-valued argument in the whole tool palette, because ingestion "
             "is where the store's world begins.",
    )
    p.add_argument(
        "--converter",
        default=None,
        metavar="NAME",
        help="force a converter (ms-csv, ir-spectra, xas) instead of sniffing the file",
    )


def _hashed_parameters(args: argparse.Namespace, params: dict[str, Any]) -> dict[str, Any]:
    """Fold the tool's own flags into the hash.

    The manifest is folded in by CONTENT, not by path: the same file ingested from
    two different working directories must produce the same id, or the cross-site
    cache never hits. Reading it here rather than in the body is what lets
    --dry-run report a correct id without doing any work.
    """
    import json
    from pathlib import Path

    out = dict(params)
    manifest_path = Path(args.manifest)
    if manifest_path.is_file():
        doc = json.loads(manifest_path.read_text(encoding="utf-8"))
        # The dataset id and its files' checksums are what determine the output.
        # The manifest's own path, mtime, and formatting must not.
        out["dataset_id"] = doc.get("dataset_id")
        out["source_sha256"] = sorted(
            f.get("sha256", "") for f in (doc.get("files") or [])
        )
        out["schema_version"] = doc.get("schema_version")
    else:
        out["manifest_missing"] = str(manifest_path)
    if args.converter:
        out["converter"] = args.converter
    return out


def _artifact_name(args: argparse.Namespace, inputs: list[str]) -> str:
    """Name the artifact after the dataset it ingests, so listings read well."""
    import json
    import re
    from pathlib import Path

    path = Path(args.manifest)
    if path.is_file():
        try:
            did = json.loads(path.read_text(encoding="utf-8")).get("dataset_id")
            if did:
                return re.sub(r"[^a-z0-9-]+", "-", str(did).lower()).strip("-")
        except (json.JSONDecodeError, OSError):
            pass
    return re.sub(r"[^a-z0-9-]+", "-", path.stem.lower()).strip("-") or "ingest"


TOOL = Tool(
    name="tcat-ingest",
    prefix="canon",
    help=__doc__.split("\n")[0],
    epilog=(
        "STUB: the body is not implemented. --dry-run works and reports the id this\n"
        "call would produce, which is enough to plan a pipeline."
    ),
    run=None,
    stub_reason=(
        "all three converters in tcat-data-standard are stubs, because no real "
        "instrument files exist yet. Needed first: two or three real exports per "
        "modality (including one from a run that went wrong), a written column "
        "dictionary, and an answer on whether the instrument already "
        "background-subtracts"
    ),
    min_inputs=0,
    max_inputs=0,
    add_arguments=_add_arguments,
    hashed_parameters=_hashed_parameters,
    artifact_name=_artifact_name,
    default_durability="durable",
    notes="Canonical-layer ingestion. Emits raw quantities; applies no calibration.",
)

main = entry_point(TOOL)
