"""Load and validate tool declarations and capability registries.

The analysis hub's counterpart to ``tcat_data.schema``. The data hub answers
"is this a valid dataset?"; this answers "is this a valid tool?".

Layout, inside the package so a wheel carries it -- the same reasoning as the
data standard's schema tree, and for the same reason: a hub whose declarations
only exist in a source checkout is a hub that silently stops being consulted.

The directory is `declarations/` rather than `contract/` so that it cannot be
mistaken for an importable module. A data directory named `contract` next to a
package resolves as an empty namespace package, so a stale
``from tcat_tool.contract import Tool`` succeeds and then fails obscurely at
the attribute rather than clearly at the import::

    src/tcat_tool/declarations/
      VERSION
      schema/tool.schema.json
      schema/capability.schema.json
      tools/<verb>.tool.json
      capabilities/<registry>.json
"""

from __future__ import annotations

import functools
import json
from pathlib import Path
from typing import Any

_HERE = Path(__file__).resolve().parent
CONTRACT_ROOT = _HERE / "declarations"

#: Version of the tool contract. One place to bump it.
CONTRACT_VERSION = (CONTRACT_ROOT / "VERSION").read_text(encoding="utf-8").strip()

TOOLS_DIR = CONTRACT_ROOT / "tools"
CAPABILITIES_DIR = CONTRACT_ROOT / "capabilities"
SCHEMA_DIR = CONTRACT_ROOT / "schema"


class DeclarationError(ValueError):
    """A declaration is malformed, or references something that does not exist."""


# ---------------------------------------------------------------- loading


@functools.lru_cache(maxsize=None)
def _schema(name: str) -> dict[str, Any]:
    return json.loads((SCHEMA_DIR / f"{name}.schema.json").read_text(encoding="utf-8"))


@functools.lru_cache(maxsize=None)
def tools() -> dict[str, dict[str, Any]]:
    """Every tool declaration, keyed by executable name."""
    out: dict[str, dict[str, Any]] = {}
    for path in sorted(TOOLS_DIR.glob("*.tool.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        name = doc.get("name")
        if not name:
            raise DeclarationError(f"{path.name} has no `name`")
        if name in out:
            raise DeclarationError(f"two declarations claim the name {name!r}")
        out[name] = doc
    return out


@functools.lru_cache(maxsize=None)
def capabilities() -> dict[str, dict[str, Any]]:
    """Every capability registry, keyed by registry name."""
    out: dict[str, dict[str, Any]] = {}
    for path in sorted(CAPABILITIES_DIR.glob("*.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        name = doc.get("registry")
        if not name:
            raise DeclarationError(f"{path.name} has no `registry`")
        out[name] = doc
    return out


def tool(name: str) -> dict[str, Any]:
    try:
        return tools()[name]
    except KeyError:
        raise DeclarationError(
            f"no declaration for {name!r}; declared tools: " + ", ".join(sorted(tools()))
        ) from None


def capability(registry: str) -> dict[str, Any]:
    try:
        return capabilities()[registry]
    except KeyError:
        raise DeclarationError(
            f"no capability registry {registry!r}; registries: "
            + ", ".join(sorted(capabilities()))
        ) from None


def capability_values(registry: str, *, only_available: bool = False) -> list[str]:
    """Legal values for a parameter backed by a capability registry.

    ``only_available`` filters to entries with an implementation. The unfiltered
    list is what the schema allows, because a `declared` name is reserved and an
    artifact recording it must keep meaning what it meant. The filtered list is
    what a user can actually run today.
    """
    entries = capability(registry)["entries"]
    if only_available:
        entries = [e for e in entries if e.get("status") in ("available", "prototype")]
    return [e["name"] for e in entries]


def hashed_parameters(tool_name: str) -> list[str]:
    """Parameters that enter the artifact id hash, per the declaration.

    An implementation is expected to hash exactly these. Hashing fewer makes the
    cache serve stale artifacts under valid-looking ids; hashing more just means
    fewer cache hits, which is merely wasteful.
    """
    return [p["name"] for p in tool(tool_name).get("parameters", []) if p["hashed"]]


def parameter_names(tool_name: str) -> frozenset[str]:
    """Every parameter the hub declaration of ``tool_name`` names, hashed or not.

    What a tool passes as ``Tool(known_parameters=...)`` to refuse a ``--param``
    key its declaration does not know (see ``CONTRACT.md``, unknown parameters).
    """
    return frozenset(p["name"] for p in tool(tool_name).get("parameters", []))


# ------------------------------------------------------------- validation


def _registry():
    from referencing import Registry, Resource

    docs = [_schema("tool"), _schema("capability")]
    return Registry().with_resources(
        (doc["$id"], Resource.from_contents(doc)) for doc in docs
    )


def validate_declaration(document: dict[str, Any], kind: str = "tool") -> list[str]:
    """Validate one declaration against its schema. Returns error strings."""
    from jsonschema import Draft202012Validator

    validator = Draft202012Validator(_schema(kind), registry=_registry())
    return [
        f"{'/' + '/'.join(str(p) for p in e.absolute_path) if e.absolute_path else '<root>'}: {e.message}"
        for e in sorted(validator.iter_errors(document), key=lambda e: list(e.absolute_path))
    ]


def check_all() -> list[str]:
    """Validate every declaration and every cross-reference between them.

    The cross-reference checks are the ones that earn their keep. A tool
    parameter naming a capability registry that does not exist, or two tools
    claiming the same artifact prefix, are both invisible when each file is
    checked alone -- and both make the system misbehave rather than fail.
    """
    problems: list[str] = []

    for name, doc in tools().items():
        problems += [f"tools/{name}: {e}" for e in validate_declaration(doc, "tool")]
        if doc.get("contract_version") != CONTRACT_VERSION:
            problems.append(
                f"tools/{name}: declares contract_version "
                f"{doc.get('contract_version')!r}, current is {CONTRACT_VERSION!r}"
            )

    for registry, doc in capabilities().items():
        problems += [f"capabilities/{registry}: {e}" for e in validate_declaration(doc, "capability")]
        if doc.get("contract_version") != CONTRACT_VERSION:
            problems.append(
                f"capabilities/{registry}: declares contract_version "
                f"{doc.get('contract_version')!r}, current is {CONTRACT_VERSION!r}"
            )
        seen: set[str] = set()
        for entry in doc["entries"]:
            if entry["name"] in seen:
                problems.append(
                    f"capabilities/{registry}: duplicate entry {entry['name']!r}. Names are "
                    f"hashed into artifact ids, so two entries sharing one name means two "
                    f"computations collide on a single id."
                )
            seen.add(entry["name"])
        for entry in doc["entries"]:
            target = entry.get("superseded_by")
            if target and target not in seen:
                problems.append(
                    f"capabilities/{registry}: {entry['name']!r} is superseded by "
                    f"{target!r}, which is not in this registry"
                )

    # Prefixes lead artifact ids. Two tools sharing one makes a directory listing
    # illegible, which is the only thing the prefix is for.
    prefixes: dict[str, str] = {}
    for name, doc in tools().items():
        if is_utility(doc):
            continue           # a non-minting utility has no prefix to collide
        prefix = doc.get("prefix")
        if prefix in prefixes:
            problems.append(
                f"tools/{name}: prefix {prefix!r} is already used by "
                f"{prefixes[prefix]!r}. Prefixes exist to make a listing readable; "
                f"sharing one defeats that."
            )
        prefixes[prefix] = name

    # A parameter pointing at a registry that does not exist would accept anything.
    known = set(capabilities())
    for name, doc in tools().items():
        for param in doc.get("parameters", []):
            registry = param.get("capability")
            if registry and registry not in known:
                problems.append(
                    f"tools/{name}: parameter {param['name']!r} names capability registry "
                    f"{registry!r}, which does not exist. Known: {', '.join(sorted(known))}"
                )
            if registry and param.get("enum"):
                problems.append(
                    f"tools/{name}: parameter {param['name']!r} declares both `capability` "
                    f"and `enum`. Pick one -- two sources of legal values will disagree."
                )

    return problems


def is_utility(document: dict[str, Any]) -> bool:
    """Whether a declaration is a NON-MINTING UTILITY (`utility: true`): a command
    that reads the contract's records and commits no artifact, so the artifact half
    of the contract -- an id on stdout, a dry run, hashed parameters, a prefix --
    does not apply to it."""
    return document.get("utility") is True


def output_kind(tool_name: str) -> str | None:
    """The document kind a declared tool emits, or None for an undeclared tool."""
    try:
        return tool(tool_name)["output"]["kind"]
    except DeclarationError:
        return None


def seed_kinds(tool_name: str) -> frozenset[str]:
    """Document kinds the tool accepts ONLY as a seed -- an initial guess, not evidence.

    An input of such a kind is recorded (provenance names it, and it must be
    retrievable) but a lockfile audit neither holds it to the pinned code nor walks
    its ancestry: where a computation STARTED does not need to be reproducible, only
    recorded (PI, 2026-10-01). A kind the tool also accepts in a non-seed role is
    not a seed kind, because then the role cannot be read off the kind alone."""
    try:
        roles = tool(tool_name)["inputs"].get("roles", [])
    except DeclarationError:
        return frozenset()
    seeded = {r["accepts"] for r in roles if r.get("seed")}
    plain = {r["accepts"] for r in roles if not r.get("seed")}
    return frozenset(seeded - plain)


def is_seed(consumer_tool: str, input_tool: str | None) -> bool:
    """Whether an input minted by `input_tool` fills a seed role of `consumer_tool`.

    Provenance records inputs as a flat list, so the role is recovered from the
    declarations: the input's kind is what its own tool emits."""
    kind = output_kind(input_tool) if input_tool else None
    return kind is not None and kind in seed_kinds(consumer_tool)
