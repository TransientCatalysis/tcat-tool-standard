"""The hub's declarations: tool interfaces and capability registries.

This replaces the old `test_stubs_are_honest.py`. The property is the same -- an
unimplemented thing must say what it is blocked on, specifically enough to be a
work item -- but it is now checked on declarations rather than on Python stubs.
That is a better place for it: a stub says "not implemented" to whoever runs it,
whereas a declaration says what is missing to anyone who asks, including an agent.

The tests worth reading are the ones about HASHING. A parameter that affects a
tool's output without entering its artifact id makes the cache serve a stale
artifact under an id that looks correct -- silently, at every institution. The
declaration is where that choice is reviewable, so these tests are what stop it
being made carelessly.
"""

from __future__ import annotations

import pytest

from tcat_tool import declare
from tcat_tool.declare import (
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

ALL_TOOLS = sorted(tools())
ALL_REGISTRIES = sorted(capabilities())


# ------------------------------------------------------ everything validates


def test_every_declaration_validates_and_cross_references():
    """The single check CI runs. Cross-references are the part a per-file check
    cannot see: a parameter naming a registry that does not exist would accept
    anything, and two tools sharing an artifact prefix makes a listing illegible."""
    assert check_all() == []


def test_declarations_are_discoverable_from_an_installed_package():
    """They ship as package data, so `tcat-tools` works from a wheel. A contract
    that only exists in a source checkout stops being consulted."""
    assert declare.CONTRACT_ROOT.is_dir()
    assert (declare.CONTRACT_ROOT / "VERSION").is_file()
    assert ALL_TOOLS and ALL_REGISTRIES


# ------------------------------------------------------------- tool shape


@pytest.mark.parametrize("name", ALL_TOOLS)
def test_a_tool_declares_what_it_consumes_and_emits(name):
    doc = tool(name)
    assert doc["inputs"]["min"] >= 0
    assert doc["output"]["kind"]
    assert len(doc["summary"]) >= 10


@pytest.mark.parametrize("name", ALL_TOOLS)
def test_input_roles_cover_the_required_positions(name):
    """Input ORDER is hashed, so every required position needs a declared role --
    otherwise nobody can tell which position means what."""
    doc = tool(name)
    roles = doc["inputs"]["roles"]
    assert len(roles) >= doc["inputs"]["min"], (
        f"{name} requires {doc['inputs']['min']} inputs but declares {len(roles)} roles"
    )


@pytest.mark.parametrize("name", ALL_TOOLS)
def test_artifact_prefixes_are_unique(name):
    """Every minting tool's prefix is its own; a non-minting utility has none."""
    from tcat_tool.declare import is_utility

    if is_utility(tool(name)):
        assert "prefix" not in tool(name)
        return
    others = {tool(n).get("prefix") for n in ALL_TOOLS if n != name}
    assert tool(name)["prefix"] not in others


#: The only tools allowed to take a filesystem path instead of an artifact id.
#:
#: There are exactly two boundaries where something enters the system with no id
#: yet, and minting the first one is the tool's whole job:
#:
#:   tcat-ingest  measured data arrives from an instrument
#:   tcat-spec    a hypothesis arrives from a person or a discovery run
#:
#: Everything else consumes ids. Adding a third name here needs the same
#: argument: that the thing genuinely has no id yet, not that a path was
#: convenient.
#: The only tools permitted to take a path instead of an artifact id. Each is a
#: place where something ENTERS the system with no id yet, because minting one is
#: what the tool does:
#:
#:   tcat-ingest   measured data      -- the instrument wrote a file
#:   tcat-spec     a hypothesis       -- someone proposed a mechanism
#:   tcat-report   a manuscript record -- someone decided what a paper rests on
#:
#: Adding a fourth needs the same justification: not "it is convenient to pass a
#: path" but "there is no id to pass, and this is where one is created".
BOUNDARY_TOOLS = {"tcat-ingest", "tcat-spec", "tcat-report"}


def test_only_the_boundary_tools_accept_a_path():
    """Inputs are artifact ids. A path is meaningful on one machine and says
    nothing about what produced the bytes, so accepting one is a privilege the
    boundaries have and nothing else does."""
    accepting = {
        name for name in ALL_TOOLS
        if any(r.get("accepts") == "path" for r in tool(name)["inputs"]["roles"])
    }
    assert accepting <= BOUNDARY_TOOLS, (
        f"unexpected tools accept a path: {sorted(accepting - BOUNDARY_TOOLS)}"
    )


def test_a_mechanism_is_never_a_hashed_parameter_name():
    """The design decision this whole restructure turned on.

    A mechanism is the object of study: mechanisms are combinatorially many,
    they are generated by discovery and reduction, and comparing competing ones
    is the science. Naming one in a capability registry puts a pull request in
    front of every hypothesis. They are model-spec ARTIFACTS instead, so
    switching is `--in <other id>`.

    What stays in the registry is the FAMILY, which is a genuine shared
    vocabulary: few, stable, and meaningful across institutions."""
    # Deprecated entries are retained on purpose -- the registry is append-only,
    # so a name that was once minted into ids never silently disappears. They do
    # not count as in use.
    families = {
        e["name"] for e in capability("models")["entries"]
        if e.get("status") != "deprecated"
    }
    instances = {"co-ox-5step", "lh-two-site", "co-ox-3step", "mars-van-krevelen"}
    assert not (families & instances), (
        f"specific mechanisms found in the models registry: {sorted(families & instances)}. "
        "A mechanism belongs in a model-spec artifact, whose id is a content hash."
    )
    assert any(
        r.get("accepts") == "model-spec"
        for r in tool("tcat-fit")["inputs"]["roles"]
    ), "tcat-fit must take the mechanism as an input, not as a parameter name"


# ------------------------------------------------------------ hashing rules


@pytest.mark.parametrize("name", ALL_TOOLS)
def test_an_unhashed_parameter_must_justify_itself(name):
    """The only legitimate reasons: it genuinely cannot affect the output, or two
    calls differing only in it are the SAME computation.

    A tool that commits no artifact gets a shorter bar, because "no artifact is
    committed" is a complete argument -- there is nothing for a parameter to
    affect. Everything else has to explain itself at length, because an unhashed
    parameter that does affect the output is the worst failure this design has.
    """
    doc = tool(name)
    commits_nothing = doc["output"]["kind"] == "report"
    floor = 20 if commits_nothing else 40
    for param in doc.get("parameters", []):
        if not param["hashed"]:
            reason = param.get("hashed_exception_reason", "")
            assert len(reason) >= floor, (
                f"{name}.{param['name']} is unhashed with reason {reason!r} -- too "
                f"short to be a justification"
            )


def test_the_design_wall_clock_budget_is_deliberately_unhashed():
    """Scoring refuses rather than truncates when the budget runs out, so two budgets
    that both complete are the same computation and must land on the same id.
    Hashing the budget would fork the result space by patience. (tcat-fit's
    `resume_from` was this test's subject until the parameter was removed in 0.10.0.)"""
    params = {p["name"]: p for p in tool("tcat-design")["parameters"]}
    assert params["design_budget_s"]["hashed"] is False
    assert "byte-identical" in params["design_budget_s"]["hashed_exception_reason"]


def test_tcat_fit_no_longer_declares_the_removed_resume_pointer():
    """`resume_from` was declared and never read by the code; contract 0.10.0
    removed it rather than keep a declared parameter nothing implements."""
    params = {p["name"] for p in tool("tcat-fit")["parameters"]}
    assert "resume_from" not in params


def test_solver_tolerances_are_hashed():
    """For a stiff problem the solver and its tolerance are not incidental to the
    answer, so they belong in the identity."""
    hashed = hashed_parameters("tcat-fit")
    assert "solver" in hashed and "rtol" in hashed


def test_the_interpolation_rule_is_hashed():
    """Which is what makes hold_constant versus linear an auditable decision
    producing distinct artifacts rather than a default nobody can find."""
    assert "interpolation" in hashed_parameters("tcat-calibrate")


def test_a_tool_that_commits_nothing_hashes_nothing():
    """tcat-provenance, tcat-store and tcat-diagram produce no artifact, so no
    parameter of theirs can affect one; each is declared a non-minting utility."""
    from tcat_tool.declare import is_utility

    for name in ("tcat-provenance", "tcat-store", "tcat-diagram"):
        assert hashed_parameters(name) == []
        assert is_utility(tool(name))
    assert {n for n in ALL_TOOLS if is_utility(tool(n))} == {
        "tcat-provenance", "tcat-store", "tcat-diagram"}


# --------------------------------------------------- honest about being unbuilt


@pytest.mark.parametrize("name", ALL_TOOLS)
def test_a_declared_tool_says_what_it_is_blocked_on(name):
    doc = tool(name)
    if doc["status"] == "declared":
        assert len(doc.get("blocked_on", "")) > 40, (
            f"{name} is declared with blocked_on={doc.get('blocked_on')!r}. A stub "
            f"reason is a work item, not a shrug."
        )
        assert not doc.get("implementations"), (
            f"{name} is `declared` but lists implementations -- one of the two is wrong"
        )


@pytest.mark.parametrize("name", ALL_TOOLS)
def test_a_conforming_tool_has_something_to_conform(name):
    doc = tool(name)
    if doc["status"] == "conforming":
        assert doc["implementations"]


def test_the_hub_implements_only_infrastructure():
    """The hub defines contracts; spokes hold code. A hub that accumulated science
    implementations would become the place everyone edits, and then it stops being
    stable enough for three institutions to build against."""
    hub_implemented = {
        name for name in ALL_TOOLS
        if any(i["spoke"] == "tcat-tool-standard" for i in tool(name).get("implementations", []))
    }
    # tcat-diagram qualifies by the same argument as tcat-provenance: it reads
    # the contract's own records and every institution needs the same picture
    # from it. No chemistry, no fitting method, no sensor model.
    infrastructure = {"tcat-provenance", "tcat-store", "tcat-diagram"}
    assert hub_implemented == infrastructure, (
        f"the hub implements science tools: {hub_implemented - infrastructure}"
    )


def test_the_science_tools_are_not_entry_points_of_the_hub():
    """Installing the hub must not shadow a spoke's real implementation with a
    stub that always fails."""
    import tomllib
    from pathlib import Path

    pyproject = Path(declare.__file__).resolve().parent.parent.parent / "pyproject.toml"
    scripts = tomllib.loads(pyproject.read_text(encoding="utf-8"))["project"]["scripts"]
    for science_tool in ("tcat-ingest", "tcat-calibrate", "tcat-fit", "tcat-design", "tcat-report"):
        assert science_tool not in scripts, (
            f"{science_tool} is an entry point of the hub; it is declared here and "
            f"implemented in a spoke"
        )


# ----------------------------------------------------- capability registries


@pytest.mark.parametrize("registry", ALL_REGISTRIES)
def test_a_registry_says_why_its_names_matter(registry):
    doc = capability(registry)
    assert len(doc["description"]) >= 20
    assert doc["entries"]


@pytest.mark.parametrize("registry", ALL_REGISTRIES)
def test_registry_entry_names_are_unique(registry):
    """Names are hashed into artifact ids. Two entries sharing one means two
    computations collide on a single id and the store serves the wrong bytes with
    no error anywhere."""
    names = [e["name"] for e in capability(registry)["entries"]]
    assert len(names) == len(set(names))


@pytest.mark.parametrize("registry", ALL_REGISTRIES)
def test_a_declared_entry_says_what_it_is_blocked_on(registry):
    for entry in capability(registry)["entries"]:
        if entry["status"] == "declared":
            assert len(entry.get("blocked_on", "")) > 30, (
                f"{registry}.{entry['name']}: blocked_on={entry.get('blocked_on')!r}"
            )


def test_capability_values_can_be_filtered_to_what_actually_runs():
    """The unfiltered list is what the schema allows, because a declared name is
    reserved and an artifact recording it must keep meaning what it meant. The
    filtered list is what a user can run today."""
    allowed = capability_values("models")
    runnable = capability_values("models", only_available=True)
    assert set(runnable) <= set(allowed)
    assert allowed, "the registry should not be empty"


def test_every_protocol_the_data_standard_accepts_is_declared_here():
    """A protocol the data hub validates but the analysis hub cannot name is a
    protocol nobody can design over."""
    from tcat_data import load_schema

    schema_protocols = set(load_schema("protocol")["properties"]["protocol"]["enum"])
    assert schema_protocols == set(capability_values("protocols"))


def test_every_uncertainty_method_the_data_standard_knows_is_declared_here():
    from tcat_tool.sdk.ensemble import METHOD_FAMILIES

    declared = set(capability_values("uncertainty-methods"))
    # The SDK's table may carry extras it can compute; the registry is the contract.
    assert declared <= set(METHOD_FAMILIES), (
        f"declared but unknown to the SDK: {declared - set(METHOD_FAMILIES)}"
    )


def test_a_deprecated_entry_names_its_successor():
    for registry in ALL_REGISTRIES:
        for entry in capability(registry)["entries"]:
            if entry["status"] == "deprecated":
                assert entry.get("superseded_by")


# ----------------------------------------------------------------- lookups


def test_unknown_names_fail_with_the_known_list():
    with pytest.raises(DeclarationError, match="tcat-fit"):
        tool("tcat-nonexistent")
    with pytest.raises(DeclarationError, match="models"):
        capability("nonexistent-registry")


def test_every_declaration_targets_the_current_contract_version():
    for name in ALL_TOOLS:
        assert tool(name)["contract_version"] == CONTRACT_VERSION
    for registry in ALL_REGISTRIES:
        assert capability(registry)["contract_version"] == CONTRACT_VERSION


# --------------------------------------------------------- agentic guidance


@pytest.mark.parametrize("name", ALL_TOOLS)
def test_agent_guidance_says_when_NOT_to_use_the_tool(name):
    """The half that gets skipped and matters more. The analysis layer of this
    project is an agent choosing between tools; a declaration that does not say
    when not to use one is a declaration that gets it used wrongly."""
    agent = tool(name).get("agent") or {}
    assert agent, f"{name} has no agent guidance"
    assert agent.get("when_not_to_use"), f"{name} does not say when NOT to use it"
    assert agent.get("cost"), f"{name} does not declare its cost order of magnitude"


def test_pipeline_direction_is_expressed_unambiguously():
    """`runs_after` / `runs_before` replaced a single `typical_pipeline` list,
    which could not express direction -- and direction is the only thing an agent
    needs it for."""
    fit = tool("tcat-fit")["agent"]
    assert fit["runs_after"] == ["tcat-calibrate"]
    assert "tcat-design" in fit["runs_before"]
    for name in ALL_TOOLS:
        assert "typical_pipeline" not in (tool(name).get("agent") or {})


def test_a_seed_role_is_optional_and_its_kind_is_never_also_evidence_for_that_tool():
    """A seed (an initial guess) is exempt from the lockfile audit, and the role is
    recovered from the input's KIND because provenance lists inputs flat. So a seed
    must be optional, and a kind a tool takes as a seed must not also be a kind it
    takes as evidence -- otherwise the audit could not tell the two apart."""
    from tcat_tool.declare import seed_kinds, tools

    for name, decl in tools().items():
        roles = decl["inputs"].get("roles", [])
        for role in roles:
            if role.get("seed"):
                assert role.get("optional"), f"{name}: seed role {role['role']!r} must be optional"
        plain = {r["accepts"] for r in roles if not r.get("seed")}
        assert not (seed_kinds(name) & plain), name
    assert seed_kinds("tcat-fit") == {"uncertainty-ensemble"}
    assert seed_kinds("tcat-reduce") == frozenset(), "a reduction reads a fit as EVIDENCE"


def test_contract_md_names_the_contract_version_it_documents():
    """The 0.5.0 bump updated every declaration and left CONTRACT.md at 0.4.0 (#19), so a
    newcomer read one version in the contract and another from `tcat-tools`."""
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / "CONTRACT.md").read_text(encoding="utf-8")
    assert f"<!-- VERSION: {CONTRACT_VERSION} -->" in text
    assert f"**Contract version:** {CONTRACT_VERSION}" in text
    assert f"| {CONTRACT_VERSION} |" in text, "CONTRACT.md's changelog table has no row for it"


def test_tcat_fit_accepts_a_reduce_artifact_as_its_parent_seed():
    """Contract 0.8.0 (tcat-campaign-coox#28): a rung that stops `parent-not-optimal`
    hands the parent refit its starting point as an input, so the refit's provenance
    cites the rung. The seed's kind is ambiguous with position 0, so the audit reads
    it as evidence -- the kind-based seed set is unchanged."""
    from tcat_tool.declare import seed_kinds, tool

    roles = {r["role"]: r for r in tool("tcat-fit")["inputs"]["roles"]}
    seed = roles["parent_seed"]
    assert seed["accepts"] == "model-spec" and seed["seed"] and seed["optional"]
    assert "parent-seed.json" in seed["description"]
    assert "parent-seed.json" in tool("tcat-reduce")["output"]["description"]
    assert seed_kinds("tcat-fit") == {"uncertainty-ensemble"}


@pytest.mark.parametrize("name", ALL_TOOLS)
def test_every_path_input_tool_carries_a_conformance_fixture(name):
    """A tool at the raw boundary takes a file tcat-conform cannot invent; without an
    inline fixture its dry-run, determinism and hashed-parameter checks were skipped
    and it was reported conforming on its --help alone."""
    doc = tool(name)
    if doc["status"] == "declared":
        return
    if any(r.get("accepts") == "path" for r in doc["inputs"].get("roles", [])):
        fixture = (doc.get("conformance") or {}).get("fixture")
        assert fixture and fixture.get("files"), f"{name} declares no inline conformance fixture"
        named = {a.split("{fixture}/", 1)[1] for a in fixture["argv"] if "{fixture}/" in a}
        assert named <= set(fixture["files"]), f"{name}: argv names files the fixture lacks"
