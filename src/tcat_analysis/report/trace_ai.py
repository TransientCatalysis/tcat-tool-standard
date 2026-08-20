"""TRACE-AI checklist generator, run at manuscript time. STUB.

Why this is not a commit gate
-----------------------------
TRACE-AI is a reporting standard, designed to be filled in at publication. This
project needs an operational data model -- something true continuously while three
institutions acquire data. Conflating the two fails in one of two ways: enforce
everything on every commit and the process becomes intolerable and gets routed
around, or enforce nothing until write-up and the fields that had to be captured
at acquisition are already gone.

So the split is drawn on one question: would this information be unrecoverable if
not captured now? Data items A1-A4 are enforced in CI; A5 and B2 are required
schema fields; sections B, C, and D are assembled here, from provenance records
that already exist, at the point a manuscript is prepared.

The one behavioural requirement
-------------------------------
**Report gaps as gaps.** A generated checklist that quietly marks an unexamined
item "N-A" is worse than an empty one: it launders an absence into a claim. When
this cannot substantiate an item, it must say which item, and why -- ideally
naming the artifact or field that would have satisfied it.

Planned interface::

    tcat-report trace-ai --scope <lineage_id> --cites <artifact-id> ...

1. Walk provenance backwards from every cited artifact.
2. Fill the pinned machine-readable checklist with evidence pointers -- artifact
   ids, not file paths, because a path is not evidence anyone else can check.
3. Emit unsubstantiated items as gaps with reasons.
4. Generate autonomy run logs from agent records, where any exist.
5. Record the pinned checklist version, per upstream's own guidance to cite the
   version used.
"""

from __future__ import annotations

from typing import Any, Sequence


def generate(store: Any, cites: Sequence[str], **kwargs: Any) -> dict[str, Any]:
    raise NotImplementedError(
        "report.trace_ai.generate is a stub in tcat-analysis 0.1.0. Not blocked on "
        "an external answer -- it is blocked on there being provenance records worth "
        "reporting on, which means a working tcat-ingest. See "
        "tcat-data-standard/profiles/trace-ai/enforcement.md for the item-by-item "
        "split this will implement."
    )
