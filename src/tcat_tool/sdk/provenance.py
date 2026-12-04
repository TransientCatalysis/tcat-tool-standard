"""Provenance records: written by every tool, on every run, identical shape.

Nothing here is manually logged. Tools stamp their own version, their git sha,
and the data-schema version they validated against, because manual logging is the
first thing to rot -- and a provenance record that is sometimes accurate is worse
than none, since it invites trust it has not earned.

Every record is validated against ``tcat-data-standard``'s provenance schema
before it is written. This is the one place the two repositories touch, and the
direction is one-way: the analysis hub depends on the data hub, never the reverse.
"""

from __future__ import annotations

import json
import platform
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Mapping, Sequence

from tcat_data import CURRENT_SCHEMA_VERSION
from tcat_data.validate import validate_or_raise

from ..version import __version__, git_sha

PROVENANCE_FILENAME = "provenance.json"

#: Autonomy level this project operates at. A1-A2, human-gated. Recorded on every
#: artifact because it is nearly free now and unrecoverable later; raise it only
#: when something genuinely runs unattended, at which point an agent card is also
#: owed (see the TRACE-AI profile).
DEFAULT_AUTONOMY_LEVEL = "A1"


def loaded_packages() -> dict[str, str]:
    """Each installed distribution with a module imported in THIS process, by version.

    Recorded, never hashed. A tool's identity is a digest of its own source and the
    tcat-* libraries it declares, so a jax or scipy release can change a number
    under an unchanged artifact id (the unhashed-input failure, from outside the tree):
    CI and a fresh install take the newest release, because nothing caps the
    floors. Hashing these versions would instead re-mint every artifact on every
    upgrade and break the cross-institution id match (two sites a patch release
    apart would never agree), so the record is where they go: a disputed number
    can be traced to the library that moved.

    Read from ``sys.modules`` at record time rather than from the declared
    dependency tree, because the question is what RAN, and an optional extra that
    was installed but never imported did not compute anything.
    """
    from importlib import metadata

    owners = metadata.packages_distributions()
    imported = {name.partition(".")[0] for name in list(sys.modules)}
    found: dict[str, str] = {}
    for module in imported:
        for dist in owners.get(module, ()):
            try:
                found[dist] = metadata.version(dist)
            except metadata.PackageNotFoundError:
                continue
    return dict(sorted(found.items(), key=lambda item: item[0].lower()))


def utc_now() -> str:
    """Current instant, ISO 8601, UTC, seconds precision."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def build_record(
    *,
    artifact_id: str,
    tool_name: str,
    inputs: Sequence[str],
    parameters: Mapping[str, Any],
    durability: str,
    tool_version: str,
    autonomy_level: str = DEFAULT_AUTONOMY_LEVEL,
    spoke: str | None = None,
    source_digest: str | None = None,
    libraries: Sequence[Mapping[str, str]] | None = None,
    git_sha_value: str | None = None,
    package_digest: str | None = None,
    determinism: str = "deterministic",
    content_sha256: str | None = None,
    site: str | None = None,
    runtime_s: float | None = None,
    notes: str | None = None,
    inputs_detail: Sequence[Mapping[str, str]] | None = None,
    include_environment: bool = False,
) -> dict[str, Any]:
    """Build a provenance record. Does not write it; see :func:`write_record`.

    ``include_environment`` is off by default. The environment block is useful
    when a result is disputed, but it changes between machines, so recording it
    on every ephemeral intermediate adds noise to the very artifacts nobody will
    ever audit. Turn it on for durable results.
    """
    record: dict[str, Any] = {
        "artifact_id": artifact_id,
        "tool": {
            "name": tool_name,
            "version": tool_version,
            # The TOOL's repository when the caller says so; the hub's otherwise, which is
            # what every record before schema 0.3.0 meant by this field.
            # A record written without a tool (a hand-seeded deposit) records the
            # sha of the SDK that wrote it, scoped to the SDK's own package: the
            # whole-tree default made a notebook builder's uncommitted file mark a
            # seeded calibration `dirty` (tutorial 1, 2026-09-09) -- the wrong
            # granularity, in the default itself.
            "git_sha": git_sha_value if git_sha_value is not None else git_sha(
                paths=(str(Path(__file__).resolve().parents[1]),)),
        },
        "inputs": list(inputs),
        "parameters": dict(parameters),
        "data_schema_version": CURRENT_SCHEMA_VERSION,
        "autonomy_level": autonomy_level,
        "durability": durability,
        "created_at": utc_now(),
        # No `host` since schema 0.9.0: a machine name leaked into a durable,
        # synced record (a VPN hostname, tcat-tool-standard#17). The architecture
        # is what matters when two sites disagree (#22), and it is recorded, never
        # hashed: the same computation on two architectures mints one id.
        "arch": platform.machine() or "unknown",
        # What the id promises: one set of bytes (deterministic), or one
        # computation with realizations told apart by content_sha256.
        "determinism": determinism,
    }
    if content_sha256:
        record["content_sha256"] = content_sha256
    if spoke:
        # IDENTITY, since 0.3.0 -- not informational, whatever an older comment
        # here said. A tool is `spoke@version` and BOTH halves are hashed
        # (contract.Tool.tool_version), because a version alone is not unique
        # across spokes: two spokes implementing one declared tool used to mint
        # identical ids, which CONTRACT.md section 10 promised could not happen.
        # It is recorded here beside a plain semver `version` rather than as a
        # composite string, because a composite would mean relaxing the
        # standard's semver constraint to store something derivable.
        record["tool"]["spoke"] = spoke
    if source_digest:
        # IDENTITY, derived from the source: the artifact id hashed
        # `<version>+<source_digest[:8]>`. Recorded in full so the digest a reader
        # finds here can be traced to a commit through .tcat-fingerprint.json.
        record["tool"]["source_digest"] = source_digest
    if package_digest:
        # The tool's OWN digest, which its .tcat-fingerprint.json indexes; the
        # combined one above cannot be traced to a commit (#16).
        record["tool"]["package_digest"] = package_digest
    if libraries:
        record["tool"]["libraries"] = [dict(entry) for entry in libraries]
    if site:
        record["site"] = site
    if runtime_s is not None:
        record["runtime_s"] = round(runtime_s, 3)
    if notes:
        record["notes"] = notes
    if inputs_detail:
        record["inputs_detail"] = [dict(d) for d in inputs_detail]
    if include_environment:
        record["environment"] = {
            "python": sys.version.split()[0],
            "platform": platform.platform(),
            "packages": loaded_packages(),
        }
    return record


def write_record(record: Mapping[str, Any], directory: str | Path) -> Path:
    """Validate a record, then write it into an artifact directory.

    Validation happens before writing, not after, so an invalid record never
    reaches the store. The record sits INSIDE the artifact directory rather than
    beside it, which is what lets the payload and its provenance be committed in
    a single atomic rename -- see ``store/local.py``. An artifact that exists
    without provenance is not a state this design permits.
    """
    validate_or_raise(dict(record), "provenance")
    path = Path(directory) / PROVENANCE_FILENAME
    path.write_text(json.dumps(record, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    return path


def read_record(directory: str | Path) -> dict[str, Any]:
    """Read a provenance record from an artifact directory."""
    return json.loads(
        (Path(directory) / PROVENANCE_FILENAME).read_text(encoding="utf-8")
    )


def chain(store, artifact_id: str, *, _seen: set[str] | None = None) -> dict[str, Any]:
    """Walk provenance backwards to the raw boundary.

    Returns a nested dict: ``{"artifact_id", "tool", "parameters", "inputs": [...]}``
    where each input is itself a chain, or a leaf marked ``missing`` when the
    artifact is not in this store.

    Cycles are impossible by construction -- an id is a hash of its inputs, so an
    artifact cannot be its own ancestor -- but the guard is kept because a
    hand-edited provenance record could produce one, and an infinite loop in the
    tool that explains what happened is a bad way to find out.
    """
    seen = _seen or set()
    if artifact_id in seen:
        return {"artifact_id": artifact_id, "cycle": True, "inputs": []}
    seen = seen | {artifact_id}

    if not store.exists(artifact_id):
        return {"artifact_id": artifact_id, "missing": True, "inputs": []}

    record = read_record(store.get(artifact_id))
    return {
        "artifact_id": artifact_id,
        "tool": record.get("tool", {}),
        "parameters": record.get("parameters", {}),
        "durability": record.get("durability"),
        "created_at": record.get("created_at"),
        "inputs": [chain(store, dep, _seen=seen) for dep in record.get("inputs", [])],
    }


def _flatten_chain(node: Mapping[str, Any]) -> list[Mapping[str, Any]]:
    out = [node]
    for child in node.get("inputs") or []:
        out.extend(_flatten_chain(child))
    return out


def reverse_dependents(store, target: str) -> list[str]:
    """Every artifact in ``store`` whose provenance chain includes ``target``.

    The staleness query: what goes stale if ``target`` is revised. Answering it
    walks the whole store, which is fine at this scale and is what the shared
    index exists to make cheap later. ``store`` needs ``iter_ids`` beside the
    four-method interface, as ``LocalStore`` provides.
    """
    stale = []
    for aid in store.iter_ids():
        if aid == target:
            continue
        if any(node["artifact_id"] == target for node in _flatten_chain(chain(store, aid))):
            stale.append(aid)
    return sorted(stale)
