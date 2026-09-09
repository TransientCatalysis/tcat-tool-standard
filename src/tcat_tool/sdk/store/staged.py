"""Staging-only store, for compute nodes with no outbound network. STUB.

Why this exists as a stub rather than as nothing
------------------------------------------------
It is not yet known whether the HPC allocation permits outbound network access
from compute nodes. That answer determines whether a tool can pull an artifact
mid-job or whether every input must be staged in advance by the submitting
process.

The point of writing the shape now is that "staging-only" has to be a
*configuration choice*, not a rewrite. If ``get()`` is allowed to assume it can
always fetch, then the day the answer comes back "no egress" the fix is spread
across every tool. If the seam exists from the start, the fix is one class.

Behaviour when implemented
--------------------------
``get()`` returns a local path if the artifact was staged, and otherwise raises a
``NotStagedError`` naming the missing id -- it never blocks on a network call
that cannot succeed. A job's missing inputs are therefore a fast, legible
failure at the top of the run rather than a timeout an hour in.

``put()`` writes locally and records the artifact for a later push by the
submitting process, since the compute node cannot push either.

The submission-side workflow this implies::

    tcat-<verb> --dry-run ...            # plan the pipeline, get the ids
    tcat-store stage <ids...> --to $SCRATCH   # pull everything up front
    sbatch job.sh                             # run with TCAT_STORE=$SCRATCH
    tcat-store push $SCRATCH                  # publish durable results afterwards

That is exactly what ``--dry-run`` is for: computing ids without doing work is
what makes staging plannable.
"""

from __future__ import annotations

from pathlib import Path

from .meta import ArtifactMeta


class NotStagedError(KeyError):
    """An input was needed but not staged, and this store cannot fetch it."""


class StagedStore:
    """Read from a pre-staged directory; never reach the network. STUB."""

    def __init__(self, root: str | Path, *, site: str | None = None):
        self.root = Path(root).expanduser()
        self.site = site or "staged"
        raise NotImplementedError(
            "StagedStore is a stub in tcat-tool-standard 0.1.0. It is blocked on one "
            "question: does the HPC allocation permit outbound network access from "
            "compute nodes? See STANDARD.md open questions in tcat-data-standard. "
            "Until that is answered, use LocalStore with TCAT_STORE pointed at "
            "scratch and stage inputs by hand."
        )

    def exists(self, artifact_id: str) -> bool:  # pragma: no cover - stub
        raise NotImplementedError

    def get(self, artifact_id: str) -> Path:  # pragma: no cover - stub
        raise NotImplementedError

    def put(self, path: Path, artifact_id: str, *, durability: str) -> None:  # pragma: no cover
        raise NotImplementedError

    def stat(self, artifact_id: str) -> ArtifactMeta:  # pragma: no cover - stub
        raise NotImplementedError
