"""tcat-analysis -- the integration layer.

Turns validated datasets into fits, uncertainty ensembles, and designed
experiments. Where the data standard is small and stable, this is expected to
change constantly: it is where scientific judgement lives, and judgement gets
revised.

**The dependency rule: this package depends on tcat-data-standard. Never the
reverse.** If a feature here seems to need a change there, that is evidence the
schema is wrong, not that the boundary should be crossed.

What works in 0.1.0
-------------------
``contract``      the tool contract: arg shape, stdout purity, dry-run, caching,
                  atomic commit
``ids``           artifact ids, delegating the hash rule to the data standard
``provenance``    record building, validation, writing, and chain walking
``store.local``   content-addressed local store with atomic commit
``sensors.interpolation``  time-indexed calibration evaluation
``uncertainty.ensemble``   sample-not-summary container with round-trip
``doe.protocols``          candidate construction, validation, grid enumeration
``tcat-provenance``        chain printer -- the proof the design works
``tcat-store``             store inspection and ephemeral gc

Stubs, with real interfaces and a stated reason each
----------------------------------------------------
``tcat-ingest``, ``tcat-calibrate``, ``tcat-fit`` -- CLI, id computation, and
--dry-run all work; the bodies wait on real instrument data.
``sensors.{ms,ir,xas}``, ``models.*``, ``uncertainty.{laplace,bootstrap,summarize}``,
``doe.criteria``, ``report.trace_ai``, ``store.staged``.

Run ``python -m tcat_analysis.status`` for the current inventory.
"""

from .contract import RunContext, Tool, ToolError, entry_point, parse_param
from .provenance import build_record, chain, read_record, write_record
from .store import ArtifactMeta, ArtifactStore, LocalStore
from .version import __version__, git_sha

__all__ = [
    "ArtifactMeta",
    "ArtifactStore",
    "LocalStore",
    "RunContext",
    "Tool",
    "ToolError",
    "build_record",
    "chain",
    "entry_point",
    "git_sha",
    "parse_param",
    "read_record",
    "write_record",
    "__version__",
]
