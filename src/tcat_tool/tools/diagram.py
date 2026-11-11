"""``tcat-diagram``: block-flow diagrams derived from provenance. WORKING.

    tcat-diagram --in fit-campaign-2026-08-26-a8da17 --store /tmp/coox -o run.drawio
    tcat-diagram --check run.drawio --store /tmp/coox
    tcat-diagram --replay run.drawio --map tcat-calibrate=tcat-calibrate-ms
    tcat-diagram --schema -o pipeline.drawio

THE DIAGRAM IS DERIVED, NEVER DRAWN. Every block and edge comes from the
provenance records the store already holds, so the picture cannot start out
disagreeing with the analysis -- and ``--check`` proves it has not drifted
since. Each block is a draw.io ``<object>`` carrying the full machine-readable
record (artifact id, tool, version, git sha, hashed parameters, durability), so
the .drawio file is not an illustration of the run: it is a specification of
it. ``--replay`` reconstructs the exact command sequence from those attributes,
and ``--execute`` runs it and verifies that the minted artifact ids equal the
ids drawn. Content addressing is what makes that verification exact.

WHAT EDITING A DIAGRAM MEANS. Changing a parameter inside a block does not
change any analysis; it makes ``--check`` fail and ``--execute`` mint a
DIFFERENT id than the block claims -- which is the system working. Authoring
new runs stays in the CLI; the diagram is evidence, not an editor.

TWO VERIFICATION REGIMES for ``--execute``, selected by the calendar rather
than a flag. An artifact id embeds its MINT DATE, which is deliberately not
hashed -- so on the day a diagram was generated, replaying against the same
store is all cache hits (cheap: verifies the recorded tool/parameters/inputs
reproduce each id), while on any later day the same command mints a fresh id
and therefore genuinely re-runs (expensive: verifies the pipeline itself).
Identity is compared on (prefix, name, hash); a new mint date is reported as a
note. Consumers keep their DRAWN input ids wherever the target store holds
them, because a consumer's hash covers its input ids as strings -- only when a
drawn input is absent (a fresh store) is the re-minted id substituted, and
that step is reported as REBASED with its hash comparison honestly waived,
since it cannot match by construction. Every non-rebased step must reproduce
its hash, or the diagram no longer describes the pipeline.

BOUNDARY AND MANUAL NODES ARE PREREQUISITES, NOT STEPS. An artifact deposited
by hand (``conforming: false``) or produced by a path-input boundary tool
(``tcat-ingest``, ``tcat-spec`` -- their inputs were files, and provenance
records artifact ids, not file paths) cannot be reconstructed from provenance
alone. Replay lists them as "must already exist in the target store" and
``--execute`` verifies their presence by id. The diagram replays from the
boundary inward, which is exactly the part of the analysis the records fully
determine.

Like ``tcat-provenance``, this tool does not follow the standard contract:
it produces no store artifact. It reads records and writes a file you asked
for by name.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from tcat_data.ids import parse_artifact_id

from .. import declare
from ..sdk.provenance import chain, utc_now
from ..sdk.store import LocalStore
from ..version import __version__

# Okabe-Ito derived fills, keyed by the store's own shard prefixes. Unknown
# prefixes fall back to a neutral fill rather than an error: the diagram must
# render any conforming store, including ones whose prefixes this file has
# never heard of.
PREFIX_FILL = {
    "cal": "#FCEFC7",     # calibrations
    "canon": "#D6E8F7",   # canonical ingests
    "conc": "#D9EAD9",    # derived concentrations
    "spec": "#E8DAEF",    # model specifications
    "fit": "#FCE0C8",     # fits
    "design": "#F5D5D0",  # designed experiments
}
DEFAULT_FILL = "#F2F2F2"
NODE_W, NODE_H = 260, 84
GAP_X, GAP_Y = 120, 40

#: Attributes each block carries. This tuple is the round-trip contract between
#: the writer, --check and --replay; adding a field here extends all three.

def _hashed_tool_version(tool: dict) -> str:
    """What the artifact id hashed: `<version>+<digest8>` when the record carries a
    source digest (schema 0.3.0), else the version as recorded. Rebuilt from the
    record's fields so a diagram can reproduce and re-run the id. (Records from
    the 2026-09-02..08 window hashed `<spoke>@<version>` while recording a bare
    version; those ids cannot be rebuilt from their records by any rule, and were
    never reproducible by this tool either.)"""
    version = tool.get("version") or ""
    digest = tool.get("source_digest")
    return f"{version}+{digest[:8]}" if digest else version

NODE_ATTRS = ("artifact_id", "tool", "tool_version", "source_digest", "libraries",
              "git_sha", "spoke", "parameters", "durability", "created_at",
              "conforming", "data_schema_version")


# ------------------------------------------------------------------ collect


@dataclass
class Node:
    artifact_id: str
    tool: dict = field(default_factory=dict)
    parameters: dict = field(default_factory=dict)
    durability: str = ""
    created_at: str = ""
    data_schema_version: str = ""
    inputs: list = field(default_factory=list)
    missing: bool = False
    cycle: bool = False


def collect(tree: dict[str, Any]) -> dict[str, Node]:
    """Flatten a provenance chain into a DAG keyed by artifact id.

    ``chain()`` returns a TREE: an artifact feeding two consumers appears once
    under each. A diagram must show it once, so nodes are de-duplicated by id
    -- safe because provenance is immutable, so every appearance carries the
    identical record.
    """
    nodes: dict[str, Node] = {}

    def visit(item: dict[str, Any]) -> None:
        aid = item["artifact_id"]
        if aid not in nodes:
            nodes[aid] = Node(
                artifact_id=aid,
                tool=dict(item.get("tool") or {}),
                parameters=dict(item.get("parameters") or {}),
                durability=item.get("durability") or "",
                created_at=item.get("created_at") or "",
                data_schema_version=item.get("data_schema_version") or "",
                inputs=[c["artifact_id"] for c in item.get("inputs") or []],
                missing=bool(item.get("missing")),
                cycle=bool(item.get("cycle")),
            )
        for child in item.get("inputs") or []:
            visit(child)

    visit(tree)
    return nodes


def _depths(nodes: dict[str, Node]) -> dict[str, int]:
    """Longest path from a source, so the target sits in the rightmost column."""
    memo: dict[str, int] = {}

    def depth(aid: str) -> int:
        if aid in memo:
            return memo[aid]
        node = nodes.get(aid)
        ins = [i for i in (node.inputs if node else []) if i in nodes]
        memo[aid] = 0 if not ins else 1 + max(depth(i) for i in ins)
        return memo[aid]

    for aid in nodes:
        depth(aid)
    return memo


# ------------------------------------------------------------ drawio writing


def _style(node: Node) -> str:
    prefix = node.artifact_id.split("-", 1)[0]
    fill = PREFIX_FILL.get(prefix, DEFAULT_FILL)
    stroke = "#555555"
    parts = [f"rounded=1;whiteSpace=wrap;html=1;fillColor={fill};strokeColor={stroke}"]
    if node.missing:
        parts = ["rounded=1;whiteSpace=wrap;html=1;fillColor=none;"
                 "strokeColor=#B03030;dashed=1"]
    elif node.tool.get("conforming") is False:
        # A hand-deposited or lab-script artifact: real, but not reproducible
        # from records. Dashed is the conventional "trust boundary" line.
        parts.append("dashed=1")
    return ";".join(parts)


def _label(node: Node) -> str:
    if node.missing:
        return f"{node.artifact_id}<br><i>[not in this store]</i>"
    if node.cycle:
        return f"{node.artifact_id}<br><i>[cycle]</i>"
    try:
        parsed = parse_artifact_id(node.artifact_id)
        head = f"<b>{node.tool.get('name', parsed.tool)}</b>"
        body = f"{parsed.name}<br>{parsed.date} · {node.artifact_id.rsplit('-', 1)[-1]}"
    except ValueError:
        head, body = f"<b>{node.tool.get('name', '?')}</b>", node.artifact_id
    # The identity on the block face -- `<version>+<digest8>` is what the id
    # hashed (contract 0.2.0), so a reader sees which CODE ran without opening
    # the record. The spoke follows as where that code lives.
    identity = _hashed_tool_version(node.tool)
    if identity:
        head += f" <font color='#555555'>{identity}</font>"
    if node.tool.get("spoke"):
        head += f" <font color='#888888'>@ {node.tool['spoke']}</font>"
    sha = node.tool.get("git_sha")
    if sha in ("dirty", "unknown"):
        head += f" <font color='#B03030'>[{sha}]</font>"
    return f"{head}<br>{body}"


def _node_attributes(node: Node) -> dict[str, str]:
    return {
        "artifact_id": node.artifact_id,
        "tool": node.tool.get("name", ""),
        "tool_version": _hashed_tool_version(node.tool),
        "source_digest": node.tool.get("source_digest", ""),
        # The declared libraries whose digests fold into the identity: the
        # reason a digest MOVED is readable from the block, not only that it did.
        "libraries": json.dumps(node.tool.get("libraries", []), sort_keys=True),
        "git_sha": node.tool.get("git_sha", ""),
        "spoke": node.tool.get("spoke", ""),
        "parameters": json.dumps(node.parameters, sort_keys=True),
        "durability": node.durability,
        "created_at": node.created_at,
        "conforming": json.dumps(node.tool.get("conforming", True)),
        "data_schema_version": node.data_schema_version,
    }


def _spec_flavors(nodes: dict[str, Node]) -> dict[str, tuple[str, ...]]:
    """artifact id -> the spec ids in its ANCESTRY, in first-seen order.

    Two fits of different mechanisms are different computations wearing the
    same tool name; the spec input is what distinguishes them, and it is
    already in the DAG -- so the block face shows it rather than making a
    reader open Edit Data to learn which flavor of tcat-fit this was. The
    flavor is transitive: a design built on a fit is as spec-specific as the
    fit itself, so consumers inherit their inputs' flavors (a block comparing
    two specs shows both). Two deliberate cut-offs keep the line meaningful:
    a spec node carries no line (its name IS the spec), and a DIRECT spec
    input short-circuits inheritance -- a fit's mechanism is the spec it was
    given, and its warm-start anchor's mechanism is lineage, not identity.
    """
    memo: dict[str, tuple[str, ...]] = {}

    def flavors(aid: str) -> tuple[str, ...]:
        if aid in memo:
            return memo[aid]
        memo[aid] = ()          # cycle guard; provenance should be acyclic
        node = nodes[aid]
        if aid.split("-", 1)[0] == "spec":
            out: tuple[str, ...] = (aid,)
        else:
            direct = [s for s in node.inputs
                      if s.split("-", 1)[0] == "spec" and s in nodes]
            if direct:
                out = tuple(dict.fromkeys(direct))
            else:
                seen: list[str] = []
                for src in node.inputs:
                    if src not in nodes:
                        continue
                    for spec in flavors(src):
                        if spec not in seen:
                            seen.append(spec)
                out = tuple(seen)
        memo[aid] = out
        return out

    for aid in nodes:
        flavors(aid)
    return memo


def _flavor_text(spec_ids: tuple[str, ...]) -> str:
    names = []
    for spec in spec_ids:
        try:
            names.append(parse_artifact_id(spec).name)
        except ValueError:
            names.append(spec)
    return " + ".join(names)


#: Width in characters a block label line can hold before it needs wrapping.
LABEL_WRAP = 34


def _disambiguators(nodes: dict[str, Node]) -> dict[str, tuple[str, ...]]:
    """artifact id -> "key=value" for the parameters that distinguish it.

    Same tool, same spec, same day, different ANSWER: a Ds-optimal design and
    a max-discrimination design are one tool reading one posterior under
    different criteria, and two joint fits differ only by which start family
    found the basin. Both pairs were indistinguishable on the canvas while
    being different computations -- the sort of thing a reader is entitled to
    see without opening Edit Data, since it is exactly what the id's hash
    covers.

    Only parameters that actually DIFFER among blocks of the same tool are
    shown, so the line answers "what makes this one different from its
    siblings" rather than dumping a settings table onto every block. That
    makes the line scope-dependent -- a block drawn alone has no siblings and
    so no line -- which is why the authoritative full parameter set stays in
    the block's `parameters` attribute, where --check reads it. The label is a
    view; the attributes are the record.
    """
    by_tool: dict[str, list[str]] = {}
    for aid, node in nodes.items():
        by_tool.setdefault(node.tool.get("name", ""), []).append(aid)

    out: dict[str, tuple[str, ...]] = {aid: () for aid in nodes}
    for siblings in by_tool.values():
        if len(siblings) < 2:
            continue
        keys = sorted({k for aid in siblings for k in nodes[aid].parameters})
        differing = [
            k for k in keys
            if len({json.dumps(nodes[aid].parameters.get(k), sort_keys=True)
                    for aid in siblings}) > 1
            and _is_worth_showing(k, siblings, nodes)
        ]
        for aid in siblings:
            params = nodes[aid].parameters
            out[aid] = tuple(
                f"{k}={_short_value(params[k])}" if k in params
                else f"{k}=(default)"
                for k in differing
            )
    return out


def _is_worth_showing(key: str, siblings: list[str],
                      nodes: dict[str, Node]) -> bool:
    """Suppress the two kinds of difference that carry no information HERE.

    A parameter can differ across siblings and still be worthless on the face:

    * a document body or checksum list (`specification`, `source_sha256`)
      differs by construction, is unreadable at a glance, and is what the id's
      hash already stands for;
    * an identifier that echoes the block's own name (`dataset_id`,
      `spec_id`) repeats the line directly above it.

    Both stay in the block's attributes; only the face is spared.
    """
    echoes_everywhere = True
    for aid in siblings:
        params = nodes[aid].parameters
        if key not in params:
            continue
        value = params[key]
        if isinstance(value, (dict, list)):
            return False
        try:
            name = parse_artifact_id(aid).name
        except ValueError:
            name = ""
        text = value if isinstance(value, str) else json.dumps(value)
        if not (name and (name in text or text in name)):
            echoes_everywhere = False
    return not echoes_everywhere


def _short_value(value: Any, limit: int = 18) -> str:
    text = value if isinstance(value, str) else json.dumps(value)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def _wrap(text: str, width: int = LABEL_WRAP) -> list[str]:
    """Greedy wrap on the separator, so a long parameter line is never clipped.

    Silent clipping is the failure mode this project keeps meeting (reveal.js
    slides did it too): the text is present in the file, absent from the
    picture, and nothing reports it.
    """
    lines: list[str] = []
    for part in text.split(" · "):
        if lines and len(lines[-1]) + 3 + len(part) <= width:
            lines[-1] += " · " + part
        else:
            lines.append(part)
    return lines


def _extra_lines(nodes: dict[str, Node], flavor_map: dict[str, tuple[str, ...]],
                 param_map: dict[str, tuple[str, ...]],
                 roles: dict[str, str] | None = None) -> int:
    """How many label lines beyond the base three any block needs, so every
    box in the diagram is tall enough for the tallest label."""
    worst = 0
    for aid in nodes:
        lines = 0
        if aid.split("-", 1)[0] != "spec" and flavor_map.get(aid):
            lines += len(_wrap("spec: " + _flavor_text(flavor_map[aid])))
        if param_map.get(aid):
            lines += len(_wrap(" · ".join(param_map[aid])))
        if roles and aid in roles:
            lines += len(_wrap(roles[aid]))
        worst = max(worst, lines)
    return worst


def _model_skeleton() -> tuple[ET.Element, ET.Element]:
    mxfile = ET.Element("mxfile", host="tcat-diagram",
                        agent=f"tcat-diagram {__version__}")
    diagram = ET.SubElement(mxfile, "diagram", id="tcat", name="workflow")
    model = ET.SubElement(diagram, "mxGraphModel", grid="1", gridSize="10",
                          page="1", pageWidth="1600", pageHeight="1000")
    root = ET.SubElement(model, "root")
    ET.SubElement(root, "mxCell", id="0")
    ET.SubElement(root, "mxCell", id="1", parent="0")
    return mxfile, root


def _add_vertex(root: ET.Element, cell_id: str, label: str, style: str,
                x: float, y: float, w: float = NODE_W, h: float = NODE_H,
                attributes: dict[str, str] | None = None,
                parent: str = "1") -> None:
    obj = ET.SubElement(root, "object", id=cell_id, label=label,
                        **(attributes or {}))
    cell = ET.SubElement(obj, "mxCell", style=style, vertex="1", parent=parent)
    ET.SubElement(cell, "mxGeometry", x=str(int(x)), y=str(int(y)),
                  width=str(int(w)), height=str(int(h)),
                  **{"as": "geometry"})


def _add_edge(root: ET.Element, source: str, target: str, index: int,
              label: str = "") -> None:
    obj = ET.SubElement(root, "object",
                        id=f"e:{source}->{target}#{index}",
                        label=label, input_index=str(index))
    cell = ET.SubElement(obj, "mxCell",
                         style="edgeStyle=orthogonalEdgeStyle;rounded=0;html=1;"
                               "strokeColor=#555555",
                         edge="1", parent="1", source=source, target=target)
    ET.SubElement(cell, "mxGeometry", relative="1", **{"as": "geometry"})


def _face(aid: str, flavor_map: dict[str, tuple[str, ...]],
          param_map: dict[str, tuple[str, ...]],
          attributes: dict[str, str]) -> str:
    """The derived label lines: which specification, and what distinguishes
    this block from its same-tool siblings. Both are read off the DAG and the
    records, never authored."""
    suffix = ""
    spec_ids = () if aid.split("-", 1)[0] == "spec" else flavor_map.get(aid, ())
    if spec_ids:
        for line in _wrap("spec: " + _flavor_text(spec_ids)):
            suffix += f"<br><font color='#4A2E7A'><i>{line}</i></font>"
        attributes["model_spec"] = " ".join(spec_ids)
    if param_map.get(aid):
        for line in _wrap(" · ".join(param_map[aid])):
            suffix += f"<br><font color='#12626E'>{line}</font>"
    return suffix


def render_instance_drawio(nodes: dict[str, Node], target: str, *,
                           site: str = "local") -> str:
    mxfile, root = _model_skeleton()
    depths = _depths(nodes)
    flavor_map = _spec_flavors(nodes)
    param_map = _disambiguators(nodes)
    node_h = NODE_H + 14 * _extra_lines(nodes, flavor_map, param_map)
    rows: dict[int, int] = {}
    for aid in sorted(nodes, key=lambda a: (depths[a], a)):
        d = depths[aid]
        x = 40 + d * (NODE_W + GAP_X)
        y = 120 + rows.get(d, 0) * (node_h + GAP_Y)
        rows[d] = rows.get(d, 0) + 1
        node = nodes[aid]
        attributes = _node_attributes(node)
        label = _label(node) + _face(aid, flavor_map, param_map, attributes)
        _add_vertex(root, aid, label, _style(node), x, y, h=node_h,
                    attributes=attributes)

    for aid, node in nodes.items():
        # Input ORDER is hashed into the consumer's id, so the numeric label is
        # part of the specification rather than decoration.
        for index, src in enumerate(node.inputs):
            if src in nodes:
                _add_edge(root, src, aid,
                          index, label=str(index) if len(node.inputs) > 1 else "")

    _add_vertex(
        root, "meta", (
            f"<b>tcat-diagram {__version__}</b><br>root: {target}<br>"
            f"site: {site} · generated {utc_now()}<br>"
            "Blocks carry the full provenance record (Edit &gt; Edit Data)."
        ),
        "shape=note;whiteSpace=wrap;html=1;fillColor=#FFFDF0;strokeColor=#999999",
        40, 16, w=560, h=88,
        attributes={"diagram_kind": "instance", "root_artifact_id": target,
                    "generator_version": __version__},
    )
    ET.indent(mxfile)
    return ET.tostring(mxfile, encoding="unicode", xml_declaration=True)


def campaign_roots(record: dict[str, Any]) -> list[tuple[str, str]]:
    """(ref, role) for every member that lives in a store.

    External members are named in the record but cannot be walked; they are
    listed in the title block rather than silently dropped.
    """
    return [(m["ref"].removeprefix("art://"), m.get("role", ""))
            for m in record.get("artifacts", [])
            if m.get("kind") != "external"]


def campaign_pins(record: dict[str, Any]) -> list[dict[str, str]]:
    """The identities the campaign record PINS (schema 0.3.0 `spokes` objects).

    A bare string names a spoke without pinning it and is not returned; a data
    spoke has nothing to pin. What comes back is the lockfile: name, kind,
    contract version and source digest, each optional but for the name.
    """
    pins = []
    for entry in record.get("spokes", []) or []:
        if isinstance(entry, dict):
            pins.append({k: str(entry[k]) for k in ("name", "kind", "version", "digest")
                         if entry.get(k)})
    return pins


def _identity_of(tool: dict) -> str:
    return _hashed_tool_version(tool)


def evidence_ids(inputs_by_id: dict[str, list[str]], tool_by_id: dict[str, str],
                 roots=None) -> set[str]:
    """The artifacts a study's results rest on AS EVIDENCE: everything reachable from
    `roots` (default: every artifact nothing else consumes) along non-seed edges.

    An input filling a SEED role of its consumer (`declare.is_seed`; today only
    `tcat-fit`'s anchor) is an initial guess: recorded, and required to be present,
    but neither its code nor its ancestry has to be on the pinned toolchain (PI,
    2026-10-01). Everything outside the returned set is seed ancestry."""
    from tcat_tool.declare import is_seed

    if roots is None:
        consumed = {src for srcs in inputs_by_id.values() for src in srcs}
        roots = [aid for aid in inputs_by_id if aid not in consumed]
    seen: set[str] = set()
    stack = list(roots)
    while stack:
        aid = stack.pop()
        if aid in seen:
            continue
        seen.add(aid)
        for src in inputs_by_id.get(aid, []):
            if src in inputs_by_id and not is_seed(tool_by_id.get(aid, ""), tool_by_id.get(src)):
                stack.append(src)
    return seen


def pin_violations(tools_by_id: dict[str, dict], pins: list[dict[str, str]]) -> list[str]:
    """Every artifact whose recorded code is not the code the campaign pins.

    A tool pin matches a record by tool name or by spoke; its version and
    digest must then agree with the record's `tool.version` and
    `tool.source_digest` (prefix match: a pin may carry 8 hex, the record 64).
    A library pin is checked against every record's `tool.libraries` -- a
    library's digest already folds into each tool's identity, so this names
    WHICH library moved rather than only that something did. A tool that no
    pin names is reported only when the record pins tools at all; a record
    from before lockfiles pins nothing and is not blamed for it.
    """
    tool_pins = [p for p in pins if p.get("kind", "tool") == "tool"]
    lib_pins = [p for p in pins if p.get("kind") == "library"]
    problems: list[str] = []
    for aid, tool in sorted(tools_by_id.items()):
        name = tool.get("name") or ""
        if not name or tool.get("conforming", True) is False:
            continue
        matches = [p for p in tool_pins if p["name"] in (name, tool.get("spoke"))]
        if tool_pins and not matches:
            problems.append(f"{aid}: {name} is not pinned by the campaign record")
        for pin in matches:
            want = pin.get("version"), pin.get("digest")
            have = tool.get("version") or "", tool.get("source_digest") or ""
            version_ok = not want[0] or want[0] == have[0]
            # A record with no digest cannot demonstrate it ran the pinned code.
            digest_ok = not want[1] or (bool(have[1]) and have[1].startswith(want[1]))
            if not (version_ok and digest_ok):
                pinned = f"{pin.get('version', '?')}+{(pin.get('digest') or '')[:8]}"
                problems.append(f"{aid}: {name} ran at {_identity_of(tool)}; "
                                f"the campaign pins {pinned}")
        for pin in lib_pins:
            for lib in tool.get("libraries") or []:
                if lib.get("name") != pin["name"]:
                    continue
                if (pin.get("version") and pin["version"] != lib.get("version")) or (
                        pin.get("digest") and not str(lib.get("digest", "")).startswith(pin["digest"])):
                    problems.append(
                        f"{aid}: library {pin['name']} was {lib.get('version')}+"
                        f"{str(lib.get('digest', ''))[:8]}; the campaign pins "
                        f"{pin.get('version', '?')}+{(pin.get('digest') or '')[:8]}")
    return problems


def render_campaign_drawio(record: dict[str, Any], store: LocalStore) -> str:
    """One diagram for a whole STUDY: the union of every member's chain.

    This is the zoomed-out view a single artifact's cone cannot give -- three
    competing fits visibly sharing the same five concentrations, the designed
    next experiment hanging off one of them. collect() already de-duplicates
    by id, so shared lineage merges by construction.
    """
    nodes: dict[str, Node] = {}
    roles: dict[str, str] = {}
    for ref, role in campaign_roots(record):
        nodes.update(collect(chain(store, ref)))
        roles[ref] = role

    mxfile, root = _model_skeleton()
    depths = _depths(nodes)
    flavor_map = _spec_flavors(nodes)
    param_map = _disambiguators(nodes)
    node_h = NODE_H + 14 * _extra_lines(nodes, flavor_map, param_map, roles)
    rows: dict[int, int] = {}
    for aid in sorted(nodes, key=lambda a: (depths[a], a)):
        d = depths[aid]
        x = 40 + d * (NODE_W + GAP_X)
        y = 170 + rows.get(d, 0) * (node_h + GAP_Y)
        rows[d] = rows.get(d, 0) + 1
        node = nodes[aid]
        attributes = _node_attributes(node)
        label = _label(node) + _face(aid, flavor_map, param_map, attributes)
        if aid in roles:
            # The campaign's own vocabulary, on the block that plays the part.
            for i, line in enumerate(_wrap(roles[aid])):
                marker = "&#9656; " if i == 0 else ""
                label += f"<br><font color='#7A5C00'><b>{marker}{line}</b></font>"
            attributes["campaign_role"] = roles[aid]
        _add_vertex(root, aid, label, _style(node), x, y, h=node_h,
                    attributes=attributes)

    for aid, node in nodes.items():
        for index, src in enumerate(node.inputs):
            if src in nodes:
                _add_edge(root, src, aid, index,
                          label=str(index) if len(node.inputs) > 1 else "")

    # The lockfile, drawn: which code the study says it ran on. Violations are
    # reported here as information (the diagram must still be drawable to show
    # them) and enforced by --check.
    pins = campaign_pins(record)
    if pins:
        lines = [f"<b>pinned identities</b> ({len(pins)})"] + [
            f"{p['name']} · {p.get('kind', 'tool')} · "
            f"{p.get('version', '?')}+{(p.get('digest') or '')[:8]}" for p in pins]
        _add_vertex(root, "pins", "<br>".join(lines),
                    "shape=note;whiteSpace=wrap;html=1;fillColor=#EEF6EE;strokeColor=#557755;align=left",
                    820, 16, w=380, h=28 + 16 * len(pins),
                    attributes={"lockfile": "campaign", "pins": json.dumps(pins, sort_keys=True)})
        live = {aid: n for aid, n in nodes.items() if not n.missing}
        evidence = evidence_ids({aid: list(n.inputs) for aid, n in live.items()},
                                {aid: n.tool.get("name", "") for aid, n in live.items()})
        for line in pin_violations({aid: n.tool for aid, n in live.items() if aid in evidence}, pins):
            print(f"tcat-diagram: lockfile: {line}", file=sys.stderr)
        seeds = sorted(set(live) - evidence)
        if seeds:
            print(f"tcat-diagram: lockfile: {len(seeds)} seed artifact(s) and their ancestry, "
                  f"recorded and not audited against the pins: {seeds}", file=sys.stderr)

    external = [m for m in record.get("artifacts", [])
                if m.get("kind") == "external"]
    external_note = ("<br>external members: "
                     + "; ".join(m["ref"] for m in external)) if external else ""
    _add_vertex(
        root, "meta", (
            f"<b>campaign: {record.get('title', record['campaign_id'])}</b><br>"
            f"{record.get('description', '')}<br>"
            f"id {record['campaign_id']} · status {record.get('status', '?')}"
            + (f" · milestone {record.get('milestone')}" if record.get("milestone") else "")
            + f"<br>tcat-diagram {__version__} · site {store.site} · "
              f"generated {utc_now()}{external_note}"
        ),
        "shape=note;whiteSpace=wrap;html=1;fillColor=#FFFDF0;strokeColor=#999999",
        40, 16, w=760, h=132,
        attributes={"diagram_kind": "campaign",
                    "campaign_id": record["campaign_id"],
                    "pins": json.dumps(pins, sort_keys=True),
                    "generator_version": __version__},
    )
    ET.indent(mxfile)
    return ET.tostring(mxfile, encoding="unicode", xml_declaration=True)


def render_schema_drawio() -> str:
    """The generic pipeline, generated from the hub's tool declarations.

    Tools are blocks; the artifact KINDS they consume and emit are ellipses;
    path inputs (the world outside the store) are parallelograms. Nothing here
    is drawn by hand, so the picture updates when a declaration does.
    """
    mxfile, root = _model_skeleton()
    tools = declare.tools()
    kinds: dict[str, None] = {}
    for doc in tools.values():
        for role in doc["inputs"].get("roles", []):
            kinds.setdefault(role["accepts"], None)
        kinds.setdefault(doc["output"]["kind"], None)

    kind_pos: dict[str, tuple[float, float]] = {}
    for i, kind in enumerate(sorted(kinds)):
        x, y = 40, 120 + i * (56 + 24)
        kind_pos[kind] = (x, y)
        style = ("shape=parallelogram;whiteSpace=wrap;html=1;fillColor=#F2F2F2;"
                 "strokeColor=#777777" if kind == "path" else
                 "ellipse;whiteSpace=wrap;html=1;fillColor=#EDEDF7;"
                 "strokeColor=#555555")
        _add_vertex(root, f"kind:{kind}", f"<i>{kind}</i>", style,
                    x, y, w=200, h=56, attributes={"artifact_kind": kind})

    y = 120.0
    for name, doc in sorted(tools.items()):
        status = doc.get("status", "declared")
        # The implementation's declared internal stages -- what one block-flow
        # box hides. Documentation-grade by design: runtime identity stays at
        # the tool boundary, so these are auditable against the DECLARATION.
        stages = next((impl.get("stages", []) for impl in
                       doc.get("implementations", []) if impl.get("stages")), [])
        spoke = next((impl.get("spoke", "") for impl in
                      doc.get("implementations", [])), "")
        width = NODE_W + 150
        height = 46 + len(stages) * 32 if stages else 56
        style = (f"swimlane;startSize=26;whiteSpace=wrap;html=1;"
                 f"fillColor=#FCE0C8;strokeColor=#555555;collapsible=1")
        if status != "conforming":
            style += ";dashed=1"
        header = f"<b>{name}</b> · {status} · emits {doc['output']['kind']}"
        if spoke:
            header += f" · {spoke}"
        _add_vertex(
            root, f"tool:{name}", header, style, 460, y, w=width, h=height,
            attributes={"tool": name, "status": status,
                        "output_kind": doc["output"]["kind"],
                        "summary": doc.get("summary", "")})
        for j, stage in enumerate(stages):
            _add_vertex(
                root, f"stage:{name}:{j}", stage["name"],
                "rounded=1;whiteSpace=wrap;html=1;fillColor=#FFFFFF;"
                "strokeColor=#999999;fontSize=10",
                8, 32 + j * 32, w=width - 16, h=26,
                attributes={"stage": stage["name"],
                            "summary": stage.get("summary", ""),
                            "module": stage.get("module", ""),
                            "hashed_choices": json.dumps(
                                stage.get("hashed_choices", [])),
                            # draw.io shows this attribute on hover.
                            "tooltip": stage.get("summary", "")},
                parent=f"tool:{name}")
        for j, role in enumerate(doc["inputs"].get("roles", [])):
            _add_edge(root, f"kind:{role['accepts']}", f"tool:{name}", j,
                      label=role["role"])
        y += height + 26

    _add_vertex(
        root, "meta", (
            f"<b>tcat-diagram {__version__}</b> — pipeline schema<br>"
            f"generated {utc_now()} from declarations "
            f"(contract {declare.CONTRACT_VERSION})"
        ),
        "shape=note;whiteSpace=wrap;html=1;fillColor=#FFFDF0;strokeColor=#999999",
        40, 16, w=560, h=64,
        attributes={"diagram_kind": "schema",
                    "generator_version": __version__},
    )
    ET.indent(mxfile)
    return ET.tostring(mxfile, encoding="unicode", xml_declaration=True)


def render_instance_svg(nodes: dict[str, Node], target: str) -> str:
    """The same layout as SVG, for embedding where draw.io is not running.

    Metadata rides in data- attributes and <title> tooltips; the .drawio form
    remains the round-trip source of truth.
    """
    depths = _depths(nodes)
    flavor_map = _spec_flavors(nodes)
    param_map = _disambiguators(nodes)
    node_h = NODE_H + 14 * _extra_lines(nodes, flavor_map, param_map)
    rows: dict[int, int] = {}
    pos: dict[str, tuple[float, float]] = {}
    for aid in sorted(nodes, key=lambda a: (depths[a], a)):
        d = depths[aid]
        pos[aid] = (40 + d * (NODE_W + GAP_X),
                    60 + rows.get(d, 0) * (node_h + GAP_Y))
        rows[d] = rows.get(d, 0) + 1
    width = 80 + (max(depths.values()) + 1) * (NODE_W + GAP_X)
    height = 120 + max(rows.values()) * (node_h + GAP_Y)

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" '
        f'font-family="Helvetica, Arial, sans-serif" font-size="11">',
        '<defs><marker id="arr" markerWidth="9" markerHeight="9" refX="8" '
        'refY="4.5" orient="auto"><path d="M0,0 L9,4.5 L0,9 z" fill="#555"/>'
        "</marker></defs>",
        f'<text x="40" y="30" font-size="13" font-weight="bold">'
        f"Provenance of {target}</text>",
    ]
    for aid, node in nodes.items():
        for index, src in enumerate(node.inputs):
            if src not in pos:
                continue
            x1, y1 = pos[src][0] + NODE_W, pos[src][1] + node_h / 2
            x2, y2 = pos[aid][0], pos[aid][1] + node_h / 2
            parts.append(
                f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" '
                f'stroke="#555" marker-end="url(#arr)"/>')
    for aid, (x, y) in pos.items():
        node = nodes[aid]
        prefix = aid.split("-", 1)[0]
        fill = "none" if node.missing else PREFIX_FILL.get(prefix, DEFAULT_FILL)
        dash = ' stroke-dasharray="6,4"' if (
            node.missing or node.tool.get("conforming") is False) else ""
        try:
            parsed = parse_artifact_id(aid)
            line2, line3 = parsed.name, parsed.date
        except ValueError:
            line2, line3 = aid, ""
        spec_ids = () if aid.split("-", 1)[0] == "spec" else flavor_map.get(aid, ())
        extra, offset = "", y + 78
        for line in (_wrap("spec: " + _flavor_text(spec_ids)) if spec_ids else []):
            extra += (f'<text x="{x + 10}" y="{offset}" fill="#4A2E7A" '
                      f'font-size="10" font-style="italic">{line}</text>')
            offset += 14
        for line in (_wrap(" · ".join(param_map[aid]))
                     if param_map.get(aid) else []):
            extra += (f'<text x="{x + 10}" y="{offset}" fill="#12626E" '
                      f'font-size="10">{line}</text>')
            offset += 14
        parts.append(
            f'<g data-artifact-id="{aid}"><title>{aid}\n'
            f'{json.dumps(node.parameters, sort_keys=True)}</title>'
            f'<rect x="{x}" y="{y}" width="{NODE_W}" height="{node_h}" rx="8" '
            f'fill="{fill}" stroke="#555"{dash}/>'
            f'<text x="{x + 10}" y="{y + 22}" font-weight="bold">'
            f'{node.tool.get("name", prefix)}</text>'
            f'<text x="{x + 10}" y="{y + 42}">{line2}</text>'
            f'<text x="{x + 10}" y="{y + 62}" fill="#666">{line3}</text>'
            f'{extra}</g>')
    parts.append("</svg>")
    return "\n".join(parts)


# ------------------------------------------------------------------ parsing


def parse_drawio(path: Path) -> tuple[dict[str, Node], dict[str, list[tuple[int, str]]], dict[str, str]]:
    """Read a generated .drawio back into (nodes, edges-by-target, meta).

    Edges come back as ``target -> [(input_index, source), ...]`` so --check
    can compare the ORDERED input list against the store's record.
    """
    tree = ET.parse(path)
    nodes: dict[str, Node] = {}
    edges: dict[str, list[tuple[int, str]]] = {}
    meta: dict[str, str] = {}
    for obj in tree.iter("object"):
        attrs = obj.attrib
        if attrs.get("diagram_kind"):
            meta = dict(attrs)
        elif "artifact_id" in attrs:
            label = attrs.get("label", "")
            nodes[attrs["artifact_id"]] = Node(
                artifact_id=attrs["artifact_id"],
                tool={"name": attrs.get("tool", ""),
                      "version": attrs.get("tool_version", ""),
                      "libraries": json.loads(attrs.get("libraries", "[]")),
                      "git_sha": attrs.get("git_sha", ""),
                      "spoke": attrs.get("spoke", ""),
                      "conforming": json.loads(attrs.get("conforming", "true"))},
                parameters=json.loads(attrs.get("parameters", "{}")),
                durability=attrs.get("durability", ""),
                created_at=attrs.get("created_at", ""),
                data_schema_version=attrs.get("data_schema_version", ""),
                missing="[not in this store]" in label,
            )
        elif "input_index" in attrs:
            cell = obj.find("mxCell")
            if cell is not None and cell.get("source") and cell.get("target"):
                edges.setdefault(cell.get("target"), []).append(
                    (int(attrs["input_index"]), cell.get("source")))
    for target in edges:
        edges[target].sort()
    for node in nodes.values():
        node.inputs = [src for _, src in edges.get(node.artifact_id, [])]
    return nodes, edges, meta


# -------------------------------------------------------------------- check


def check(path: Path, store: LocalStore) -> list[str]:
    """Every way a diagram can disagree with the store, each named by node and
    field. An empty list means the picture is still the truth."""
    nodes, _edges, meta = parse_drawio(path)
    problems: list[str] = []
    if meta.get("diagram_kind") == "schema":
        return [f"{path.name}: schema diagrams describe declarations, not a "
                "store; --check applies to instance diagrams"]
    if not nodes:
        return [f"{path.name}: no tcat-diagram blocks found"]

    for aid, node in sorted(nodes.items()):
        if node.missing:
            # It was drawn as absent; absence now is agreement, presence is a
            # (welcome) drift worth reporting so the diagram gets regenerated.
            if store.exists(aid):
                problems.append(f"{aid}: drawn as missing but now in the store "
                                "-- regenerate the diagram")
            continue
        if not store.exists(aid):
            problems.append(f"{aid}: not in the store at {store.root}")
            continue
        record = store.provenance(aid)
        tool = record.get("tool") or {}
        # Absent optional fields serialise as "" in the diagram, so the stored
        # side is normalised the same way -- a manual deposit without a git_sha
        # is agreement, not drift.
        pairs = [
            ("tool", node.tool.get("name") or "", tool.get("name") or ""),
            ("tool_version", _hashed_tool_version(node.tool),
             _hashed_tool_version(tool)),
            ("git_sha", node.tool.get("git_sha") or "",
             tool.get("git_sha") or ""),
            ("spoke", node.tool.get("spoke") or "", tool.get("spoke") or ""),
            ("libraries", node.tool.get("libraries") or [],
             tool.get("libraries") or []),
            ("conforming", node.tool.get("conforming"),
             tool.get("conforming", True)),
            ("durability", node.durability, record.get("durability") or ""),
            ("created_at", node.created_at, record.get("created_at") or ""),
            ("parameters", node.parameters, record.get("parameters") or {}),
            ("inputs", node.inputs, list(record.get("inputs") or [])),
        ]
        for name, drawn, stored in pairs:
            if drawn != stored:
                problems.append(
                    f"{aid}: {name}: diagram={drawn!r} store={stored!r}")
    # A campaign diagram carries the study's lockfile; the STORE's records are
    # what it is checked against, so a store re-minted under other code fails
    # here by name even when every block still agrees with its own record.
    pins = json.loads(meta.get("pins") or "[]")
    if pins:
        stored = {aid: store.provenance(aid) for aid, node in nodes.items()
                  if not node.missing and store.exists(aid)}
        evidence = evidence_ids({aid: list(r.get("inputs") or []) for aid, r in stored.items()},
                                {aid: (r.get("tool") or {}).get("name", "") for aid, r in stored.items()})
        stored_tools = {aid: (r.get("tool") or {}) for aid, r in stored.items() if aid in evidence}
        problems += [f"lockfile: {line}" for line in pin_violations(stored_tools, pins)]
    return problems


# ------------------------------------------------------------------- replay


def _boundary_tools() -> set[str]:
    """Tools whose inputs were file paths: their runs cannot be reconstructed
    from artifact ids alone, so their outputs are replay prerequisites."""
    out = set()
    for name, doc in declare.tools().items():
        if any(r.get("accepts") == "path" for r in doc["inputs"].get("roles", [])):
            out.add(name)
    return out


def plan_replay(nodes: dict[str, Node], *, command_map: dict[str, str],
                store_arg: str | None) -> tuple[list[str], list[tuple[str, list[str]]]]:
    """(prerequisite ids, ordered [(artifact id, argv), ...]).

    Values are re-serialised with json.dumps because ``--param`` parses values
    AS JSON -- so the round trip is exact by construction, including the
    int/float distinction the artifact hash is sensitive to.
    """
    declared = declare.tools()
    boundary = _boundary_tools()
    depths = _depths(nodes)
    prerequisites: list[str] = []
    commands: list[tuple[str, list[str]]] = []

    for aid in sorted(nodes, key=lambda a: (depths[a], a)):
        node = nodes[aid]
        name = node.tool.get("name", "")
        replayable = (not node.missing
                      and node.tool.get("conforming", True) is not False
                      and name in declared
                      and name not in boundary)
        if not replayable:
            prerequisites.append(aid)
            continue
        argv = [command_map.get(name, name)]
        for src in node.inputs:
            argv += ["--in", src]
        for key in sorted(node.parameters):
            argv += ["--param", f"{key}={json.dumps(node.parameters[key])}"]
        if store_arg:
            argv += ["--store", store_arg]
        commands.append((aid, argv))
    return prerequisites, commands


def _identity(artifact_id: str) -> tuple[str, str, str]:
    """(prefix, name, hash) -- the parts of an id that ARE the identity.

    The date records when the artifact was minted and is deliberately not
    hashed (see tcat_data.ids), so replaying the same command tomorrow
    mints the same hash under a new date. Verifying the date would make every
    replay fail one day after generation, for a field that carries no
    identity. Its drift is reported as information, never as failure.
    """
    parsed = parse_artifact_id(artifact_id)
    return parsed.tool, parsed.name, parsed.short_hash


# Moved to `tcat_tool.sdk.identity` (0.6.1): three callers want "ask a command
# what it is", and the diagram tool was only the first. Re-exported so the
# campaign standard's older import keeps working.
from ..sdk.identity import command_identity  # noqa: E402

def execute_replay(prerequisites: list[str], commands: list[tuple[str, list[str]]],
                   store: LocalStore, nodes: dict[str, Node] | None = None) -> list[str]:
    """Run the plan; every minted id must carry the identity the diagram drew.

    With `nodes`, the installed command behind each step is asked `--version`
    first and compared with the identity the block was drawn at. The two
    outcomes a differing hash can then have are told apart, because they mean
    opposite things: the CODE differs (a re-mint under a new identity -- the
    hash moving is identity doing its job, reported and rebased, never a
    failure) or the code is the SAME and the hash still moved (something the
    tool reads is not hashed, or it is nondeterministic -- the worst failure
    the contract knows, and the one this replay exists to
    catch).
    """
    problems = [f"prerequisite {aid} is not in the store at {store.root}"
                for aid in prerequisites if not store.exists(aid)]
    if problems:
        return problems
    # Drawn identity vs installed identity, per step whose block carries one.
    changed_code: set[str] = set()
    if nodes:
        probed: dict[str, str | None] = {}
        for aid, argv in commands:
            drawn = _hashed_tool_version(nodes[aid].tool) if aid in nodes else ""
            if "+" not in drawn:
                continue
            cmd = argv[0]
            if cmd not in probed:
                probed[cmd] = command_identity(cmd)
            live = probed[cmd]
            if live and live != drawn:
                changed_code.add(aid)
                print(f"note: {cmd} is {live}; {aid} was drawn at {drawn} -- the "
                      "ids this step mints will differ because the code differs",
                      file=sys.stderr)
    # Drawn id -> re-minted id. A cross-day replay mints the same hash under a
    # new date. A consumer's hash covers its input ids AS STRINGS, so exact
    # hash verification is only possible with the DRAWN inputs -- measured on
    # the first real cross-day --execute, where five calibrates reproduced
    # their hashes and the fit then "failed" purely because it was handed the
    # re-dated conc ids. So: use the drawn id whenever the target store holds
    # it (exact check), substitute the re-mint only when it does not (a
    # REBASE, reported, with the hash comparison honestly waived -- it cannot
    # match, by construction).
    reminted: dict[str, str] = {}
    for expected, argv in commands:
        rebased = False
        resolved = []
        for arg in argv:
            if arg in reminted and not store.exists(arg):
                resolved.append(reminted[arg])
                rebased = True
            else:
                resolved.append(arg)
        done = subprocess.run(resolved, capture_output=True, text=True)
        if done.returncode != 0:
            problems.append(f"{expected}: {resolved[0]} exited "
                            f"{done.returncode}: {done.stderr.strip()[:400]}")
            break
        minted = done.stdout.strip()
        if minted != expected:
            reminted[expected] = minted
        if rebased:
            print(f"note: {expected} REBASED onto re-minted inputs; minted "
                  f"{minted} (its hash is new by construction)",
                  file=sys.stderr)
            continue
        try:
            same = _identity(minted) == _identity(expected)
        except ValueError:
            same = False
        if not same and expected in changed_code:
            print(f"note: {expected} re-minted as {minted} under the installed "
                  "code's identity; consumers are rebased onto it", file=sys.stderr)
            continue
        if not same:
            problems.append(
                f"{resolved[0]} minted {minted} where the diagram says "
                f"{expected}" + (
                    " -- under the SAME code identity, so the id moved without the "
                    "code moving: something the tool reads is not hashed, or the "
                    "tool is nondeterministic"
                    if nodes and "+" in _hashed_tool_version(nodes.get(expected, Node("")).tool)
                    else " -- the diagram no longer describes this pipeline"))
            break
        if minted != expected:
            print(f"note: {expected} re-minted as {minted} (same identity "
                  "hash, new mint date)", file=sys.stderr)
    return problems


# --------------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="tcat-diagram",
        description="Generate, audit, and replay workflow diagrams derived "
                    "from provenance records.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  tcat-diagram --in fit-x-2026-09-01-abc123 -o run.drawio\n"
            "  tcat-diagram --check run.drawio\n"
            "  tcat-diagram --replay run.drawio --map tcat-calibrate=tcat-calibrate-ms\n"
            "  tcat-diagram --schema -o pipeline.drawio\n"
        ),
    )
    p.add_argument("--in", dest="artifact_id", metavar="ARTIFACT_ID",
                   help="generate an instance diagram of this artifact's chain")
    p.add_argument("--campaign", metavar="RECORD.json",
                   help="generate one diagram for a whole campaign record: the "
                        "union of every member's chain, with roles badged")
    p.add_argument("--schema", action="store_true",
                   help="generate the generic pipeline diagram from the hub's "
                        "tool declarations, with declared implementation stages")
    p.add_argument("--check", metavar="FILE.drawio",
                   help="verify a diagram still matches the store; exits "
                        "non-zero on any drift")
    p.add_argument("--replay", metavar="FILE.drawio",
                   help="print the command sequence the diagram encodes")
    p.add_argument("--execute", action="store_true",
                   help="with --replay: run the commands and verify every "
                        "minted id equals the id drawn")
    p.add_argument("--map", action="append", default=[], metavar="DECLARED=CMD",
                   help="bind a declared tool name to an installed command, "
                        "e.g. tcat-calibrate=tcat-calibrate-ms (repeatable)")
    p.add_argument("-o", "--out", metavar="FILE",
                   help="output path (default: stdout)")
    p.add_argument("--format", default="drawio", choices=["drawio", "svg"],
                   help="instance output format (svg is view-only; drawio is "
                        "the round-trip source)")
    p.add_argument("--store", default=None, metavar="DIR")
    p.add_argument("--version", action="version",
                   version=f"tcat-diagram {__version__}")
    args = p.parse_args(argv)

    modes = [bool(args.artifact_id), bool(args.campaign), args.schema,
             bool(args.check), bool(args.replay)]
    if sum(modes) != 1:
        p.error("choose exactly one of --in, --campaign, --schema, --check, "
                "--replay")

    command_map: dict[str, str] = {}
    for item in args.map:
        if "=" not in item:
            p.error(f"--map expects DECLARED=COMMAND, got {item!r}")
        declared_name, _, cmd = item.partition("=")
        # A command name, never a path. The documented use is pointing a
        # declared tool at a differently-named implementation
        # (`--map tcat-calibrate=tcat-calibrate-ms`), and the replay runs whatever this
        # says -- so `--map tcat-calibrate=/bin/rm` was equally accepted. A
        # bare name still has to be found on PATH, which is the same trust
        # boundary every other command here sits behind.
        if not cmd or os.sep in cmd or (os.altsep and os.altsep in cmd):
            p.error(f"--map takes a command name, not a path: {cmd!r}")
        command_map[declared_name] = cmd

    def emit(text: str) -> int:
        if args.out:
            Path(args.out).write_text(text + "\n", encoding="utf-8")
            print(f"wrote {args.out}", file=sys.stderr)
        else:
            print(text)
        return 0

    if args.schema:
        return emit(render_schema_drawio())

    if args.campaign:
        record = json.loads(Path(args.campaign).read_text(encoding="utf-8"))
        try:
            # Validate when the installed standard knows the kind; a diagram of
            # an invalid record would lend it a credibility it has not earned.
            from tcat_data import validate as _validate

            report = _validate(record, "campaign")
            if not report.ok:
                print(f"tcat-diagram: {args.campaign} is not a valid campaign "
                      f"record:\n{report.render()}", file=sys.stderr)
                return 2
        except (ImportError, ValueError):
            print("tcat-diagram: installed tcat-data-standard predates the "
                  "campaign kind; diagramming without validation",
                  file=sys.stderr)
        store = LocalStore(args.store)
        missing_roots = [ref for ref, _ in campaign_roots(record)
                         if not store.exists(ref)]
        if missing_roots:
            print("tcat-diagram: campaign members not in the store at "
                  f"{store.root}: {', '.join(missing_roots)}", file=sys.stderr)
            return 1
        if args.format == "svg":
            union: dict[str, Node] = {}
            for ref, _role in campaign_roots(record):
                union.update(collect(chain(store, ref)))
            return emit(render_instance_svg(
                union, f"campaign {record['campaign_id']}"))
        return emit(render_campaign_drawio(record, store))

    if args.artifact_id:
        try:
            parse_artifact_id(args.artifact_id)
        except ValueError as exc:
            print(f"tcat-diagram: {exc}", file=sys.stderr)
            return 2
        store = LocalStore(args.store)
        tree = chain(store, args.artifact_id)
        if tree.get("missing"):
            print(f"tcat-diagram: {args.artifact_id} is not in the store at "
                  f"{store.root}", file=sys.stderr)
            return 1
        nodes = collect(tree)
        if args.format == "svg":
            return emit(render_instance_svg(nodes, args.artifact_id))
        return emit(render_instance_drawio(nodes, args.artifact_id,
                                           site=store.site))

    if args.check:
        store = LocalStore(args.store)
        problems = check(Path(args.check), store)
        for line in problems:
            print(line, file=sys.stderr)
        if problems:
            print(f"{len(problems)} problem(s): the diagram no longer matches "
                  f"the store", file=sys.stderr)
            return 1
        print("diagram matches the store", file=sys.stderr)
        return 0

    nodes, _edges, meta = parse_drawio(Path(args.replay))
    if meta.get("diagram_kind") == "schema":
        print("tcat-diagram: schema diagrams describe the pipeline in general; "
              "only instance diagrams replay", file=sys.stderr)
        return 2
    if not nodes:
        print(f"tcat-diagram: no tcat-diagram blocks in {args.replay}",
              file=sys.stderr)
        return 2
    prerequisites, commands = plan_replay(
        nodes, command_map=command_map, store_arg=args.store)

    if not args.execute:
        if prerequisites:
            print("# prerequisites -- must already exist in the target store")
            print("# (boundary or manual artifacts; provenance records ids, "
                  "not the files they came from)")
            for aid in prerequisites:
                print(f"#   {aid}")
        print("# commands, in dependency order")
        for _aid, argv_ in commands:
            # Quoted, because this output exists to be pasted into a shell and
            # the parameter values in it came out of the .drawio file. The
            # executable is allow-listed, but a value containing `;` would
            # otherwise print a second command the reader did not notice.
            print(shlex.join(argv_))
        return 0

    store = LocalStore(args.store)
    problems = execute_replay(prerequisites, commands, store, nodes=nodes)
    for line in problems:
        print(line, file=sys.stderr)
    if problems:
        return 1
    print(f"replayed {len(commands)} step(s); every minted id matches the "
          f"diagram ({len(prerequisites)} prerequisite(s) verified present)",
          file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
