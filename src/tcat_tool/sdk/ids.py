"""Artifact ids for analysis-hub tools.

The hashing rule itself lives in ``tcat_data.ids``, not here. That is not an
accident of layering: content addressing is only site-independent if every
institution canonicalises parameters identically, so the rule belongs in the
artifact all three institutions pin. This module supplies the *inputs* to that
rule for a given tool run.
"""

from __future__ import annotations

from datetime import date, datetime, timezone
from typing import Any, Mapping, Sequence

from tcat_data.ids import make_artifact_id, parse_artifact_id

from ..version import __version__


def today_utc() -> date:
    """UTC date for the id's date segment.

    UTC rather than local, so an id computed at one institution at 8pm and one
    computed at another at 9pm on the same run do not disagree about which
    day it is.
    """
    return datetime.now(timezone.utc).date()


def artifact_id(
    *,
    prefix: str,
    name: str,
    tool_name: str,
    inputs: Sequence[str],
    parameters: Mapping[str, Any],
    tool_version: str,
    when: date | None = None,
) -> str:
    """Compute the id a tool run will produce.

    ``prefix`` is the short human-facing segment (``conc``, ``fit``); ``tool_name``
    is the executable name that goes into the hash and the provenance record.
    They differ because the prefix should stay short in a shell and the tool name
    should stay unambiguous in a record.
    """
    return make_artifact_id(
        tool=prefix,
        name=name,
        when=when or today_utc(),
        tool_name=tool_name,
        tool_version=tool_version,
        inputs=list(inputs),
        parameters=dict(parameters),
    )


def short_name_from(inputs: Sequence[str], fallback: str = "run") -> str:
    """Derive a readable name segment from the first input's name segment.

    Purely cosmetic -- the prefix carries no authority -- but it is what makes a
    directory listing or a pipeline in a shell readable, which is the whole reason
    ids have human-facing parts at all.
    """
    for candidate in inputs:
        try:
            return parse_artifact_id(candidate).name
        except ValueError:
            continue
    return fallback


def short_name(text: str) -> str:
    """A name segment for an artifact id: lowercase, hyphenated, no run of dashes.

    The id grammar allows ``[a-z0-9]`` separated by single hyphens. Names usually
    come from document ids (a dataset, a spec, a publication) that satisfy it
    already; they are normalised anyway so an id is never rejected for a
    character nobody chose deliberately. Cosmetic: the name segment is not
    hashed. One public definition, so a tool does not import a library it does
    not otherwise use just to borrow this, and so every tool names alike.
    """
    cleaned = "".join(ch if ch.isalnum() else "-" for ch in text.lower())
    return "-".join(part for part in cleaned.split("-") if part) or "artifact"
