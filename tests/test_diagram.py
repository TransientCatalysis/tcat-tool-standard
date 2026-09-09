"""tcat-diagram: diagrams derived from provenance, and their round trip.

The property under test is the whole reason the tool exists: a diagram is a
faithful, machine-checkable projection of the store. So the tests build a real
(tiny) store through the real provenance writer, generate a diagram, parse it
back, and assert equality with the records -- then break the agreement both
ways (edit the diagram, delete from the store) and require --check to name the
drift by node and field. Replay is tested for exactness of the reconstructed
commands, including the JSON value round trip the artifact hash is sensitive
to (1 vs 1.0, 1e-08 vs 0.00000001).
"""

from __future__ import annotations

import json
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from tcat_analysis.sdk import provenance as prov
from tcat_analysis.sdk.provenance import chain
from tcat_analysis.tools import diagram
from tcat_standard.ids import make_artifact_id, parse_artifact_id

FIT_PARAMS = {"rtol": 1e-08, "dt": 0.05, "multistart": 12, "model": "microkinetic"}


def _mint(prefix, name, *, tool_name, inputs, parameters):
    # The LIVE version, never a literal: the fixture's provenance records are
    # written under the live version, and the hash must be minted under the
    # same one or the round-trip test compares two different computations
    # (caught when 0.1.0 -> 0.2.0 broke the literal).
    from tcat_analysis.version import __version__
    return make_artifact_id(tool=prefix, name=name, when="2026-08-26",
                            tool_name=tool_name, tool_version=__version__,
                            inputs=inputs, parameters=parameters)


def _commit(store, aid, *, tool_name, inputs, parameters, conforming=True):
    with store.staging() as work:
        (work / "payload.json").write_text("{}", encoding="utf-8")
        # The LIVE version, as _mint hashes it: the record's version and the
        # hashed tool_version must be the same string or the round-trip test
        # compares two different computations.
        from tcat_analysis.version import __version__
        record = prov.build_record(tool_version=__version__,
            artifact_id=aid, tool_name=tool_name, inputs=inputs,
            parameters=parameters, durability="durable", site=store.site,
        )
        if not conforming:
            record["tool"]["conforming"] = False
        prov.write_record(record, work)
        store.put(work, aid, durability="durable")
    return aid


@pytest.fixture
def diamond(store):
    """cal feeds two concs; both concs feed one fit. The cal is a manual
    deposit (conforming false); the canons come from the boundary tool."""
    cal = _commit(store, _mint("cal", "sens", tool_name="manual-deposit",
                               inputs=[], parameters={}),
                  tool_name="manual-deposit", inputs=[], parameters={},
                  conforming=False)
    concs = []
    for run in ("runa", "runb"):
        canon = _commit(store, _mint("canon", run, tool_name="tcat-ingest",
                                     inputs=[], parameters={"converter": "ms"}),
                        tool_name="tcat-ingest", inputs=[],
                        parameters={"converter": "ms"})
        conc_params = {"floor_policy": "apply"}
        concs.append(_commit(
            store,
            _mint("conc", run, tool_name="tcat-calibrate",
                  inputs=[canon, cal], parameters=conc_params),
            tool_name="tcat-calibrate", inputs=[canon, cal],
            parameters=conc_params))
    fit = _commit(store, _mint("fit", "campaign", tool_name="tcat-fit",
                               inputs=concs, parameters=FIT_PARAMS),
                  tool_name="tcat-fit", inputs=concs, parameters=FIT_PARAMS)
    return store, fit, cal, concs


# --------------------------------------------------------------- generation


def test_the_diagram_is_the_records_node_for_node(diamond, tmp_path):
    """Generate, parse back, compare against the store: node set, ORDERED
    edges, and every embedded attribute. This is the fidelity contract."""
    store, fit, cal, concs = diamond
    nodes = diagram.collect(chain(store, fit))
    xml = diagram.render_instance_drawio(nodes, fit, site=store.site)
    path = tmp_path / "run.drawio"
    path.write_text(xml, encoding="utf-8")

    parsed, edges, meta = diagram.parse_drawio(path)
    assert meta["diagram_kind"] == "instance"
    assert meta["root_artifact_id"] == fit
    assert set(parsed) == set(nodes)

    for aid, node in parsed.items():
        record = store.provenance(aid)
        assert node.tool["name"] == record["tool"]["name"]
        assert node.parameters == record["parameters"]
        assert node.durability == record["durability"]
        assert node.inputs == list(record["inputs"]), (
            f"{aid}: edge order must reproduce the record's ordered inputs -- "
            "order is hashed, so it is part of the specification")


def test_a_diamond_input_appears_exactly_once(diamond, tmp_path):
    """chain() returns a tree, so the shared calibration arrives twice; the
    diagram must show one block with two outgoing edges."""
    store, fit, cal, _concs = diamond
    xml = diagram.render_instance_drawio(diagram.collect(chain(store, fit)), fit)
    assert xml.count(f'artifact_id="{cal}"') == 1
    path = tmp_path / "run.drawio"
    path.write_text(xml, encoding="utf-8")
    _nodes, edges, _meta = diagram.parse_drawio(path)
    fed_by_cal = [t for t, pairs in edges.items()
                  if any(src == cal for _i, src in pairs)]
    assert len(fed_by_cal) == 2


def test_a_missing_ancestor_is_drawn_not_dropped(store, tmp_path):
    ghost = "canon-gone-2026-08-26-abc123"
    aid = _commit(store, _mint("conc", "orphan", tool_name="tcat-calibrate",
                               inputs=[ghost], parameters={}),
                  tool_name="tcat-calibrate", inputs=[ghost], parameters={})
    nodes = diagram.collect(chain(store, aid))
    assert nodes[ghost].missing
    xml = diagram.render_instance_drawio(nodes, aid)
    assert "not in this store" in xml


def test_a_manual_deposit_is_visibly_a_trust_boundary(diamond):
    store, fit, cal, _concs = diamond
    nodes = diagram.collect(chain(store, fit))
    assert "dashed=1" in diagram._style(nodes[cal])
    assert "dashed" not in diagram._style(nodes[fit])


def test_the_embedded_metadata_reproduces_the_artifact_hash(diamond):
    """The strong form of 'the diagram maps to the code': recomputing the id
    from a block's own attributes must give the block's own hash."""
    store, fit, _cal, _concs = diamond
    nodes = diagram.collect(chain(store, fit))
    node = nodes[fit]
    parsed = parse_artifact_id(fit)
    recomputed = make_artifact_id(
        tool=parsed.tool, name=parsed.name, when=parsed.date,
        tool_name=node.tool["name"], tool_version=node.tool["version"],
        inputs=node.inputs, parameters=node.parameters)
    assert recomputed == fit


def test_svg_rendering_carries_the_same_nodes(diamond):
    store, fit, cal, concs = diamond
    nodes = diagram.collect(chain(store, fit))
    svg = diagram.render_instance_svg(nodes, fit)
    for aid in [fit, cal, *concs]:
        assert f'data-artifact-id="{aid}"' in svg


# -------------------------------------------------------------------- check


def test_check_passes_on_a_fresh_diagram(diamond, tmp_path):
    store, fit, _cal, _concs = diamond
    path = tmp_path / "run.drawio"
    path.write_text(diagram.render_instance_drawio(
        diagram.collect(chain(store, fit)), fit), encoding="utf-8")
    assert diagram.check(path, store) == []


def test_check_names_an_edited_parameter_by_node_and_field(diamond, tmp_path):
    """The audit mode's whole job: an edited diagram must fail, and the
    failure must say WHICH block and WHICH field, or nobody can act on it."""
    store, fit, _cal, _concs = diamond
    path = tmp_path / "run.drawio"
    xml = diagram.render_instance_drawio(
        diagram.collect(chain(store, fit)), fit)
    doctored = xml.replace(
        json.dumps(FIT_PARAMS, sort_keys=True).replace('"', "&quot;"),
        json.dumps({**FIT_PARAMS, "multistart": 3},
                   sort_keys=True).replace('"', "&quot;"))
    assert doctored != xml, "the tamper must actually land"
    path.write_text(doctored, encoding="utf-8")
    problems = diagram.check(path, store)
    assert any(fit in p and "parameters" in p for p in problems)


def test_check_names_an_artifact_deleted_from_the_store(diamond, tmp_path):
    import shutil

    store, fit, _cal, concs = diamond
    path = tmp_path / "run.drawio"
    path.write_text(diagram.render_instance_drawio(
        diagram.collect(chain(store, fit)), fit), encoding="utf-8")
    shutil.rmtree(store.path_for(concs[0]))
    problems = diagram.check(path, store)
    assert any(concs[0] in p and "not in the store" in p for p in problems)


# ------------------------------------------------------------------- replay


def test_replay_reconstructs_the_exact_commands(diamond):
    """Boundary and manual nodes are prerequisites; everything else becomes a
    command whose --param values are JSON, which --param parses back --
    an exact round trip including 1e-08 and 0.05."""
    store, fit, cal, concs = diamond
    nodes = diagram.collect(chain(store, fit))
    prerequisites, commands = diagram.plan_replay(
        nodes, command_map={"tcat-fit": "tcat-fit-coox"}, store_arg="/s")

    assert cal in prerequisites, "a manual deposit cannot be replayed"
    assert all(aid.startswith(("cal-", "canon-")) for aid in prerequisites), (
        "boundary ingests are prerequisites too -- their inputs were files, "
        "and provenance records ids, not paths")

    by_id = dict(commands)
    fit_argv = by_id[fit]
    assert fit_argv[0] == "tcat-fit-coox", "--map must bind the installed command"
    assert fit_argv[1:1 + 2 * len(concs)] == [
        arg for c in concs for arg in ("--in", c)], "input order is hashed"
    assert "--param" in fit_argv and "rtol=1e-08" in fit_argv
    assert "dt=0.05" in fit_argv and "multistart=12" in fit_argv
    assert fit_argv[-2:] == ["--store", "/s"]

    order = [aid for aid, _ in commands]
    assert order.index(fit) > max(order.index(c) for c in concs), (
        "a consumer must be replayed after its inputs")


def test_replay_against_the_producing_store_is_all_cache_hits(diamond, tmp_path):
    """The first verification regime: same store, every command a cache hit,
    minted ids equal drawn ids. Uses a stand-in command that mimics the
    contract's cache behaviour (echo the id if it exists), because the hub has
    no science tools to run."""
    store, fit, _cal, concs = diamond
    nodes = diagram.collect(chain(store, fit))

    # Stand-in conforming tool: for each argument list, print the id the store
    # already holds -- exactly what a cache hit does. Keyed on each conc's own
    # canon input so the two calibrate invocations answer differently.
    canon_a, canon_b = nodes[concs[0]].inputs[0], nodes[concs[1]].inputs[0]
    fake = tmp_path / "fake-tool"
    fake.write_text(
        "#!/bin/sh\n"
        f"case \"$*\" in\n"
        f"  *{canon_a}*) echo {concs[0]};;\n"
        f"  *{canon_b}*) echo {concs[1]};;\n"
        f"  *) echo {fit};;\n"
        "esac\n")
    fake.chmod(0o755)

    prerequisites, commands = diagram.plan_replay(
        nodes, command_map={"tcat-fit": str(fake), "tcat-calibrate": str(fake)},
        store_arg=None)
    problems = diagram.execute_replay(prerequisites, commands, store)
    assert problems == [], problems


def test_execute_stops_when_a_minted_id_disagrees(diamond, tmp_path):
    store, fit, _cal, _concs = diamond
    nodes = diagram.collect(chain(store, fit))
    liar = tmp_path / "liar"
    liar.write_text("#!/bin/sh\necho fit-other-2026-08-26-ffffff\n")
    liar.chmod(0o755)
    prerequisites, commands = diagram.plan_replay(
        nodes, command_map={"tcat-fit": str(liar), "tcat-calibrate": str(liar)},
        store_arg=None)
    problems = diagram.execute_replay(prerequisites, commands, store)
    assert problems and "minted" in problems[0]


def test_execute_refuses_when_a_prerequisite_is_absent(diamond, tmp_path):
    import shutil

    store, fit, cal, _concs = diamond
    nodes = diagram.collect(chain(store, fit))
    prerequisites, commands = diagram.plan_replay(
        nodes, command_map={}, store_arg=None)
    shutil.rmtree(store.path_for(cal))
    problems = diagram.execute_replay(prerequisites, commands, store)
    assert any(cal in p and "prerequisite" in p for p in problems)


# ------------------------------------------------------------------- schema


def test_the_schema_diagram_shows_every_declared_tool(tmp_path):
    from tcat_analysis import declare

    xml = diagram.render_schema_drawio()
    for name in declare.tools():
        assert f'id="tool:{name}"' in xml
    assert 'diagram_kind="schema"' in xml
    # path inputs are drawn as the world outside the store
    assert "parallelogram" in xml


def test_a_schema_diagram_neither_checks_nor_replays(tmp_path, store):
    path = tmp_path / "pipeline.drawio"
    path.write_text(diagram.render_schema_drawio(), encoding="utf-8")
    problems = diagram.check(path, store)
    assert problems and "schema" in problems[0]
    assert diagram.main(["--replay", str(path)]) == 2


# ---------------------------------------------------------------------- cli


def test_the_cli_round_trip_end_to_end(diamond, tmp_path, capsys):
    store, fit, _cal, _concs = diamond
    out = tmp_path / "run.drawio"
    assert diagram.main(["--in", fit, "--store", str(store.root),
                         "-o", str(out)]) == 0
    assert diagram.main(["--check", str(out), "--store", str(store.root)]) == 0
    assert diagram.main(["--replay", str(out), "--store", str(store.root)]) == 0
    printed = capsys.readouterr().out
    assert "tcat-fit" in printed and "# prerequisites" in printed


def test_the_cli_refuses_a_malformed_id(capsys):
    assert diagram.main(["--in", "not-an-id!"]) == 2


def test_a_new_mint_date_is_information_not_failure(diamond, tmp_path):
    """The id's date records WHEN an artifact was minted and is deliberately
    unhashed, so a replay run tomorrow mints the same hash under a new date.
    Observed on the first real-data --execute: verifying the full id string
    would make every replay fail one day after generation. Identity is
    (prefix, name, hash); the date drift is reported, and downstream commands
    get the re-minted id substituted for the drawn one."""
    store, fit, _cal, concs = diamond
    nodes = diagram.collect(chain(store, fit))

    def redate(aid):
        parsed = parse_artifact_id(aid)
        return f"{parsed.tool}-{parsed.name}-2026-09-30-{parsed.short_hash}"

    canon_a, canon_b = nodes[concs[0]].inputs[0], nodes[concs[1]].inputs[0]
    fake = tmp_path / "fake-tool"
    fake.write_text(
        "#!/bin/sh\n"
        f"case \"$*\" in\n"
        # The fit must receive its DRAWN conc ids -- they still exist in this
        # store, and its hash covers the input strings, so substituting the
        # re-dated ones would make exact verification impossible.
        f"  *{concs[0]}*{concs[1]}*) echo {redate(fit)};;\n"
        f"  *{canon_a}*) echo {redate(concs[0])};;\n"
        f"  *{canon_b}*) echo {redate(concs[1])};;\n"
        f"  *) echo fit-wrong-2026-09-30-000000;;\n"
        "esac\n")
    fake.chmod(0o755)

    prerequisites, commands = diagram.plan_replay(
        nodes, command_map={"tcat-fit": str(fake), "tcat-calibrate": str(fake)},
        store_arg=None)
    problems = diagram.execute_replay(prerequisites, commands, store)
    assert problems == [], problems


def test_a_fresh_store_replay_rebases_consumers_visibly(diamond, tmp_path, capsys):
    """When a drawn input is ABSENT from the target store, the re-minted id is
    substituted and the consumer is reported as REBASED -- its hash is new by
    construction (it covers the input id strings), so failing it would punish
    a faithful replay, and silently passing it would overclaim. Measured on
    the first real cross-day --execute: five calibrates reproduced their
    hashes exactly, then the fit was handed re-dated inputs and its 'mismatch'
    was pure date propagation."""
    import shutil

    store, fit, _cal, concs = diamond
    nodes = diagram.collect(chain(store, fit))

    def redate(aid):
        parsed = parse_artifact_id(aid)
        return f"{parsed.tool}-{parsed.name}-2026-09-30-{parsed.short_hash}"

    canon_a, canon_b = nodes[concs[0]].inputs[0], nodes[concs[1]].inputs[0]
    fake = tmp_path / "fake-tool"
    fake.write_text(
        "#!/bin/sh\n"
        f"case \"$*\" in\n"
        f"  *{redate(concs[0])}*) echo fit-campaign-2026-09-30-0ddba1;;\n"
        f"  *{canon_a}*) echo {redate(concs[0])};;\n"
        f"  *{canon_b}*) echo {redate(concs[1])};;\n"
        f"  *) echo fit-wrong-2026-09-30-000000;;\n"
        "esac\n")
    fake.chmod(0o755)

    prerequisites, commands = diagram.plan_replay(
        nodes, command_map={"tcat-fit": str(fake), "tcat-calibrate": str(fake)},
        store_arg=None)
    for conc in concs:
        shutil.rmtree(store.path_for(conc))
    problems = diagram.execute_replay(prerequisites, commands, store)
    assert problems == [], problems
    assert "REBASED" in capsys.readouterr().err


# ----------------------------------------------------------------- campaign


@pytest.fixture
def campaign_record(diamond):
    """Two competing fits sharing the diamond's inputs, plus the record that
    names them a study."""
    store, fit, cal, concs = diamond
    rival_params = {**FIT_PARAMS, "multistart": 24}
    rival = _commit(store, _mint("fit", "rival", tool_name="tcat-fit",
                                 inputs=concs, parameters=rival_params),
                    tool_name="tcat-fit", inputs=concs,
                    parameters=rival_params)
    record = {
        "schema_version": "0.1.0",
        "campaign_id": "test-diamond",
        "title": "Diamond test campaign",
        "description": "Do two fits share their lineage in one picture?",
        "status": "active",
        "artifacts": [
            {"ref": fit, "kind": "artifact", "role": "baseline fit"},
            {"ref": rival, "kind": "artifact", "role": "rival fit"},
            {"ref": "10.0000/external", "kind": "external",
             "role": "reference dataset"},
        ],
    }
    return store, record, fit, rival, cal


def test_a_campaign_diagram_unions_chains_and_badges_roles(campaign_record, tmp_path):
    """The zoomed-out view: two fits, one shared lineage, each root badged
    with the role the campaign record assigns it -- and the shared
    calibration appears exactly once."""
    store, record, fit, rival, cal = campaign_record
    xml = diagram.render_campaign_drawio(record, store)
    path = tmp_path / "campaign.drawio"
    path.write_text(xml, encoding="utf-8")

    nodes, edges, meta = diagram.parse_drawio(path)
    assert meta["diagram_kind"] == "campaign"
    assert meta["campaign_id"] == "test-diamond"
    assert fit in nodes and rival in nodes
    assert xml.count(f'artifact_id="{cal}"') == 1
    assert 'campaign_role="baseline fit"' in xml
    assert 'campaign_role="rival fit"' in xml
    # External members are named in the title block, never silently dropped.
    assert "10.0000/external" in xml


def test_a_campaign_diagram_checks_and_replays_like_any_other(campaign_record, tmp_path, capsys):
    store, record, fit, rival, _cal = campaign_record
    rec_path = tmp_path / "campaign.json"
    rec_path.write_text(json.dumps(record), encoding="utf-8")
    out = tmp_path / "campaign.drawio"
    assert diagram.main(["--campaign", str(rec_path), "--store",
                         str(store.root), "-o", str(out)]) == 0
    assert diagram.main(["--check", str(out), "--store", str(store.root)]) == 0
    assert diagram.main(["--replay", str(out), "--store", str(store.root)]) == 0
    printed = capsys.readouterr().out
    assert printed.count("tcat-fit ") == 2, "both fits replay"


def test_a_campaign_with_an_absent_member_is_refused_by_name(campaign_record, tmp_path):
    store, record, _fit, _rival, _cal = campaign_record
    record["artifacts"].append(
        {"ref": "fit-ghost-2026-08-26-abcdef", "kind": "artifact",
         "role": "vanished"})
    rec_path = tmp_path / "campaign.json"
    rec_path.write_text(json.dumps(record), encoding="utf-8")
    assert diagram.main(["--campaign", str(rec_path), "--store",
                         str(store.root), "-o", str(tmp_path / "x.drawio")]) == 1


# -------------------------------------------------------- spoke attribution


def test_the_spoke_rides_on_every_block(store, tmp_path):
    """tool.spoke, when the record carries it, must survive the round trip and
    be checked like any other field -- it is how a reader sees WHICH analysis
    spoke's code produced a block without parsing free-text notes."""
    aid = _mint("conc", "attributed", tool_name="tcat-calibrate",
                inputs=[], parameters={})
    with store.staging() as work:
        (work / "payload.json").write_text("{}", encoding="utf-8")
        record = prov.build_record(tool_version="0.0.0",
            artifact_id=aid, tool_name="tcat-calibrate", inputs=[],
            parameters={}, durability="durable", site=store.site,
            spoke="tcat-analysis-coox")
        prov.write_record(record, work)
        store.put(work, aid, durability="durable")

    nodes = diagram.collect(chain(store, aid))
    assert nodes[aid].tool["spoke"] == "tcat-analysis-coox"
    xml = diagram.render_instance_drawio(nodes, aid)
    assert 'spoke="tcat-analysis-coox"' in xml
    assert "@ tcat-analysis-coox" in xml
    path = tmp_path / "run.drawio"
    path.write_text(xml, encoding="utf-8")
    assert diagram.check(path, store) == []
    doctored = xml.replace('spoke="tcat-analysis-coox"', 'spoke="somewhere-else"')
    path.write_text(doctored, encoding="utf-8")
    assert any("spoke" in p for p in diagram.check(path, store))


def test_a_spec_input_names_the_flavor_on_the_block_face(store, tmp_path):
    """Two fits of different mechanisms wear the same tool name; the spec input
    is what distinguishes them, and it is already in the DAG -- so the block
    shows it rather than making a reader open Edit Data to find out which
    flavor of tcat-fit ran."""
    spec = _commit(store, _mint("spec", "co-ox-5step-thermo-consistent",
                                tool_name="tcat-spec", inputs=[],
                                parameters={}),
                   tool_name="tcat-spec", inputs=[], parameters={})
    conc = _commit(store, _mint("conc", "runa", tool_name="tcat-calibrate",
                                inputs=[], parameters={}),
                   tool_name="tcat-calibrate", inputs=[], parameters={})
    fit = _commit(store, _mint("fit", "campaign", tool_name="tcat-fit",
                               inputs=[spec, conc], parameters=FIT_PARAMS),
                  tool_name="tcat-fit", inputs=[spec, conc],
                  parameters=FIT_PARAMS)

    design = _commit(store, _mint("design", "campaign-next",
                                  tool_name="tcat-design", inputs=[fit],
                                  parameters={"criterion": "ds-optimal"}),
                     tool_name="tcat-design", inputs=[fit],
                     parameters={"criterion": "ds-optimal"})

    nodes = diagram.collect(chain(store, design))
    xml = diagram.render_instance_drawio(nodes, design)
    assert xml.count("spec: co-ox-5step-thermo-consistent") == 2, (
        "the flavor is transitive: the design built on the fit is as "
        "spec-specific as the fit itself")
    assert f'model_spec="{spec}"' in xml
    # The flavor rides on consumers -- direct and downstream -- never on the
    # spec itself or on blocks with no spec in their ancestry.
    root = ET.fromstring(xml)
    flavored = sorted(o.get("artifact_id") for o in root.iter("object")
                      if o.get("model_spec"))
    assert flavored == sorted([fit, design])

    svg = diagram.render_instance_svg(nodes, design)
    assert svg.count("spec: co-ox-5step-thermo-consistent") == 2

    # A derived label must never break the audit round trip.
    path = tmp_path / "run.drawio"
    path.write_text(xml, encoding="utf-8")
    assert diagram.check(path, store) == []


def test_same_tool_siblings_show_what_makes_them_different(store, tmp_path):
    """Two designs off one fit, differing only in criterion, were pixel-wise
    identical on the canvas while being different computations -- the exact
    thing the id's hash covers. The differing parameter now rides on the face;
    parameters they AGREE on stay off it, so the line reads as "what makes
    this one different" rather than as a settings dump."""
    fit = _commit(store, _mint("fit", "campaign", tool_name="tcat-fit",
                               inputs=[], parameters=FIT_PARAMS),
                  tool_name="tcat-fit", inputs=[], parameters=FIT_PARAMS)
    made = {}
    for criterion in ("ds-optimal", "max-discrimination"):
        params = {"criterion": criterion, "n_candidates": 60}
        made[criterion] = _commit(
            store, _mint("design", "campaign-next", tool_name="tcat-design",
                         inputs=[fit], parameters=params),
            tool_name="tcat-design", inputs=[fit], parameters=params)

    nodes = diagram.collect(chain(store, made["ds-optimal"]))
    nodes.update(diagram.collect(chain(store, made["max-discrimination"])))
    xml = diagram.render_instance_drawio(nodes, made["max-discrimination"])

    assert "criterion=ds-optimal" in xml
    assert "criterion=max-discrimination" in xml

    shown = diagram._disambiguators(nodes)
    assert shown[made["ds-optimal"]] == ("criterion=ds-optimal",)
    assert shown[made["max-discrimination"]] == ("criterion=max-discrimination",)
    # An overlong value is elided rather than dropped or left to overflow.
    assert diagram._short_value("a" * 40).endswith("…")
    assert len(diagram._short_value("a" * 40)) == 18
    assert all("n_candidates" not in entry for entry in shown[fit]
               + shown[made["ds-optimal"]]), (
        "a parameter both designs share is not a disambiguator")
    # The fit has no sibling, so nothing distinguishes it and it gets no line.
    assert shown[fit] == ()

    # Derived lines must never break the audit round trip.
    path = tmp_path / "run.drawio"
    path.write_text(xml, encoding="utf-8")
    assert diagram.check(path, store) == []

    svg = diagram.render_instance_svg(nodes, made["max-discrimination"])
    assert "criterion=ds-optimal" in svg


# ----------------------------------------------------------- schema stages


def test_declared_stages_render_inside_their_tool_container():
    """The transparency the campaign view cannot give: what one tool box
    HIDES, drawn from the declaration's stages -- documentation-grade by
    design, since runtime identity stays at the tool boundary."""
    xml = diagram.render_schema_drawio()
    assert 'id="stage:tcat-fit:0"' in xml
    assert "swimlane" in xml
    root = __import__("xml.etree.ElementTree", fromlist=["ET"]).fromstring(xml)
    stages = [o for o in root.iter("object")
              if o.get("id", "").startswith("stage:tcat-fit:")]
    assert len(stages) >= 5, "the fit declares its internal pipeline"
    for stage in stages:
        cell = stage.find("mxCell")
        assert cell.get("parent") == "tool:tcat-fit", (
            "stages are children of their tool container, not free-floating")
        assert stage.get("summary"), "a stage without a summary is a shrug"
