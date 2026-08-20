"""The artifact store.

The interface is four methods. That is the whole surface, and it is deliberately
thin so that a local directory today becomes object storage later without any
tool changing. **Resist adding to it.** Every method added is a method every
future backend has to implement, and the pressure to add is constant -- someone
always wants a listing, a search, a bulk copy. Those belong in the shared index
or in a store-specific extension, not in the interface tools depend on.

Concrete stores may expose extra methods (``LocalStore`` does), but nothing that
takes an ``ArtifactStore`` may call them.

Why references and not payloads
-------------------------------
Stiff solver runs and fitting ensembles are far too slow and too large for true
Unix piping. So bytes live in the store and only ids move through pipes. A
pipeline is a sequence of ids, and the store is what turns an id into bytes when
-- and only when -- something actually needs them.
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal, Protocol, runtime_checkable

from .meta import ArtifactMeta

Durability = Literal["durable", "ephemeral"]


@runtime_checkable
class ArtifactStore(Protocol):
    """Content-addressed artifact storage."""

    def exists(self, artifact_id: str) -> bool:
        """True if the artifact is complete and available locally.

        Must be False for a partially-written artifact. This is what makes the
        cache safe: a killed solver leaves nothing that ``exists`` will admit to,
        so the next run recomputes instead of reading a truncated result.
        """
        ...

    def get(self, artifact_id: str) -> Path:
        """Materialise the artifact locally and return its path.

        May pull bytes from another site. Implementations must support a
        staging-only mode as a *configuration choice* rather than a rewrite,
        because it is not yet known whether compute nodes on the HPC allocation
        have outbound network access -- see ``staged.py``.
        """
        ...

    def put(self, path: Path, artifact_id: str, *, durability: Durability) -> None:
        """Commit bytes under an id, atomically.

        ``durability`` is marked here, at creation, and never inferred later.
        Without it the project ships gigabytes of solver scratch between
        institutions.
        """
        ...

    def stat(self, artifact_id: str) -> ArtifactMeta:
        """Size, sites holding copies, and provenance."""
        ...


from .local import LocalStore  # noqa: E402  (after the Protocol it implements)
from .staged import StagedStore  # noqa: E402

__all__ = ["ArtifactMeta", "ArtifactStore", "Durability", "LocalStore", "StagedStore"]
