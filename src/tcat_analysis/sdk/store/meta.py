"""Artifact metadata returned by :meth:`ArtifactStore.stat`."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class ArtifactMeta:
    """Size, which sites hold a copy, and the provenance record.

    ``sites`` is a list rather than a single value because the design is multiple
    stores that agree on names, not one central store. An artifact legitimately
    exists in several places at once, and a local store only knows about the ones
    it has been told about -- the shared index is what knows the rest.
    """

    artifact_id: str
    size_bytes: int
    n_files: int
    sites: list[str] = field(default_factory=list)
    provenance: dict[str, Any] | None = None

    @property
    def durability(self) -> str | None:
        """``durable`` or ``ephemeral``, from provenance. None if unknown."""
        return (self.provenance or {}).get("durability")

    @property
    def is_ephemeral(self) -> bool:
        """Ephemeral artifacts are garbage-collectable and never synced."""
        return self.durability == "ephemeral"
