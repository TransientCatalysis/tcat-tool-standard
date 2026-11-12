"""tcat-tool-standard -- the analysis hub. Contracts, not implementations.

This hub is the counterpart to the data hub, and deliberately symmetric with it:

    tcat-data-standard  defines what a valid DATASET is.  Data lives in data spokes.
    tcat-tool-standard       defines what a valid TOOL is.     Code lives in analysis spokes.

Neither hub holds the thing it contracts about. A hub that accumulated
implementations would become the place everyone edits, and then it stops being
stable enough for three institutions to build against -- which is the only thing
a hub is for.

What is here
------------
``declare``     load and validate tool declarations and capability registries
``conform``     run an actual installed command against the contract, and report
``cli``         ``tcat-tools`` and ``tcat-conform``
``sdk``         an OPTIONAL reference implementation for Python tools
``tools/``      ``tcat-provenance`` and ``tcat-store`` -- infrastructure, not science

What is NOT here, on purpose
----------------------------
Sensor models, fitting methods, model implementations, design criteria. Those are
spoke code. Their NAMES live here, in ``declarations/capabilities/``, because a
name like ``microkinetic`` or ``hold_constant`` is hashed into artifact ids and is
therefore part of the contract -- if two spokes independently mint one name for
different procedures, two computations collide on a single id and the store starts
serving the wrong bytes with no error anywhere.

So the registries are simultaneously the contract and the roadmap: an entry with
no implementation says what is missing and who could supply it, which is more
useful than a stub because an agent can read it.

The SDK is a convenience, not the contract
------------------------------------------
A tool conforms if it obeys the contract: one artifact id on stdout and nothing
else, progress on stderr, deterministic ids over hashed parameters, a working
``--dry-run``, atomic commit, and a provenance record. A Rust or MATLAB command
doing that conforms exactly as well as one built on ``sdk.Tool``. ``tcat-conform``
checks the behaviour of a real command and knows nothing about how it was written.

The dependency rule
-------------------
This depends on ``tcat-data-standard``, never the reverse. If a feature here seems
to need a schema change there, that is evidence the schema is wrong.
"""

from .declare import (
    CONTRACT_VERSION,
    DeclarationError,
    capabilities,
    capability,
    capability_values,
    check_all,
    hashed_parameters,
    tool,
    tools,
)
from .version import __version__, git_sha

__all__ = [
    "CONTRACT_VERSION",
    "DeclarationError",
    "capabilities",
    "capability",
    "capability_values",
    "check_all",
    "git_sha",
    "hashed_parameters",
    "tool",
    "tools",
    "__version__",
]


def scaffold_dir():
    """Where the tool-spoke skeleton ships (`tcat-spoke init --kind tool` materialises it)."""
    from pathlib import Path
    return Path(__file__).resolve().parent / "scaffold" / "tool"
