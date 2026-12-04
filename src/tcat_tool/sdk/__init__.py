"""Reference implementation of the tool contract, for Python tools.

**Optional.** The contract is a behavioural specification, not this package. A
tool conforms if it prints exactly one artifact id on stdout, sends progress to
stderr, computes deterministic ids over its hashed parameters, supports
``--dry-run``, commits atomically, and writes a provenance record. A Rust command
doing that conforms exactly as well as one built here, and ``tcat-conform``
cannot tell the difference -- by design.

The SDK exists because getting all of that right is fiddly and a spoke should not
have to. Using it means the contract's hard parts -- id hashing, atomic commit,
stdout purity -- come for free and cannot be got subtly wrong in a private way.

What is here
------------
``contract``       ``Tool`` and ``RunContext``: declare a tool, get the contract
``ids``            artifact ids, delegating the hash rule to the data standard
``provenance``     records built, validated, written; chain walking
``store``          the four-method store interface and a local implementation
``ensemble``       the sample-not-summary uncertainty container
``identity``       a tool's identity, derived from its source

Nothing here implements science. Sensor models, interpolation rules and
candidate protocols are spoke code, named in the hub's capability registries.
"""

from .contract import RunContext, Tool, ToolError, entry_point, parse_param
from .ensemble import METHOD_FAMILIES, Ensemble, EnsembleError
from .ids import artifact_id, short_name, short_name_from, today_utc
from .provenance import build_record, chain, read_record, reverse_dependents, write_record
from .store import ArtifactMeta, ArtifactStore, LocalStore

__all__ = [
    "METHOD_FAMILIES",
    "ArtifactMeta",
    "ArtifactStore",
    "Ensemble",
    "EnsembleError",
    "LocalStore",
    "RunContext",
    "Tool",
    "ToolError",
    "artifact_id",
    "build_record",
    "chain",
    "entry_point",
    "parse_param",
    "read_record",
    "reverse_dependents",
    "short_name",
    "short_name_from",
    "today_utc",
    "write_record",
]
