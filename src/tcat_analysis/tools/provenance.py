"""``tcat-provenance``: print an artifact's chain back to raw. WORKING.

    tcat-provenance --in fit-vox-c3h8-2026-09-01-9b12ee --format tree

The full chain back to raw, including every calibration id. That printout is the
deliverable that proves the design works: if it is complete and readable, then
provenance was actually recorded rather than merely intended, and any artifact in
the store can be explained.

It also answers the question the audit story exists for. When someone finds an
m/z 44 artifact eighteen months from now, `--reverse` on the calibration id names
every artifact that is now stale.

This tool does not follow the standard contract, because it produces no artifact.
It reads the store and prints. Making it emit an artifact for the privilege of
being consistent would mean every `--format tree` call wrote to the store, which
is worse than the inconsistency.
"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from tcat_standard.ids import parse_artifact_id

from ..sdk.provenance import chain
from ..sdk.store import LocalStore
from ..version import __version__

TREE_MID = "├── "
TREE_END = "└── "
TREE_BAR = "│   "
TREE_GAP = "    "


def _render_tree(node: dict[str, Any], *, prefix: str = "", is_last: bool = True,
                 show_params: bool = False, root: bool = True) -> list[str]:
    """Render a chain as an indented tree."""
    lines: list[str] = []
    aid = node["artifact_id"]

    if node.get("missing"):
        label = f"{aid}  [not in this store]"
    elif node.get("cycle"):
        label = f"{aid}  [cycle -- provenance was hand-edited]"
    else:
        tool = node.get("tool") or {}
        bits = []
        if tool.get("name"):
            bits.append(tool["name"])
        if tool.get("version"):
            bits.append(f"v{tool['version']}")
        sha = tool.get("git_sha")
        if sha and sha != "unknown":
            # 'dirty' is surfaced rather than tidied away: it means the code that
            # produced this artifact is not recoverable, which a reader needs to know.
            bits.append(f"@{sha}")
        if node.get("durability") == "ephemeral":
            bits.append("EPHEMERAL")
        label = aid + (f"  ({' '.join(bits)})" if bits else "")

    if root:
        lines.append(label)
    else:
        lines.append(prefix + (TREE_END if is_last else TREE_MID) + label)

    child_prefix = prefix if root else prefix + (TREE_GAP if is_last else TREE_BAR)

    if show_params and node.get("parameters"):
        for key in sorted(node["parameters"]):
            lines.append(f"{child_prefix}{TREE_BAR}  {key} = {node['parameters'][key]!r}")

    inputs = node.get("inputs") or []
    for i, child in enumerate(inputs):
        lines.extend(
            _render_tree(
                child,
                prefix=child_prefix,
                is_last=(i == len(inputs) - 1),
                show_params=show_params,
                root=False,
            )
        )
    return lines


def _flatten(node: dict[str, Any], depth: int = 0) -> list[tuple[int, dict[str, Any]]]:
    out = [(depth, node)]
    for child in node.get("inputs") or []:
        out.extend(_flatten(child, depth + 1))
    return out


def _reverse_dependents(store: LocalStore, target: str) -> list[str]:
    """Every artifact whose chain includes ``target``.

    The staleness query. Answering it requires walking the whole store, which is
    fine at this scale and is what the shared index exists to make cheap later.
    """
    stale = []
    for aid in store.iter_ids():
        if aid == target:
            continue
        flat = _flatten(chain(store, aid))
        if any(node["artifact_id"] == target for _, node in flat):
            stale.append(aid)
    return sorted(stale)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(
        prog="tcat-provenance",
        description="Print an artifact's provenance chain.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  tcat-provenance --in fit-x-2026-09-01-abc123 --format tree\n"
            "  tcat-provenance --in cal-msq1-2026-09-01-a3f91c --reverse\n"
            "      what would go stale if this calibration were revised\n"
        ),
    )
    p.add_argument("--in", dest="artifact_id", required=True, metavar="ARTIFACT_ID")
    p.add_argument(
        "--format",
        default="tree",
        choices=["tree", "json", "flat"],
        help="tree (default) for reading, json for tooling, flat for grepping",
    )
    p.add_argument("--params", action="store_true", help="show each step's parameters")
    p.add_argument(
        "--reverse",
        action="store_true",
        help="instead of ancestors, list every artifact DOWNSTREAM of this one -- "
             "i.e. what goes stale if this artifact is revised",
    )
    p.add_argument("--store", default=None, metavar="DIR")
    p.add_argument("--version", action="version", version=f"tcat-provenance {__version__}")
    args = p.parse_args(argv)

    try:
        parse_artifact_id(args.artifact_id)
    except ValueError as exc:
        print(f"tcat-provenance: {exc}", file=sys.stderr)
        return 2

    store = LocalStore(args.store)

    if args.reverse:
        if not store.exists(args.artifact_id):
            print(
                f"tcat-provenance: {args.artifact_id} is not in the store at {store.root}",
                file=sys.stderr,
            )
            return 1
        dependents = _reverse_dependents(store, args.artifact_id)
        if args.format == "json":
            print(json.dumps({"artifact_id": args.artifact_id, "dependents": dependents}, indent=2))
        else:
            if not dependents:
                print(f"nothing downstream of {args.artifact_id}", file=sys.stderr)
            for aid in dependents:
                print(aid)
        return 0

    tree = chain(store, args.artifact_id)

    if tree.get("missing"):
        print(
            f"tcat-provenance: {args.artifact_id} is not in the store at {store.root}",
            file=sys.stderr,
        )
        return 1

    if args.format == "json":
        print(json.dumps(tree, indent=2))
    elif args.format == "flat":
        for depth, node in _flatten(tree):
            marker = "  " * depth
            tool = (node.get("tool") or {}).get("name", "?")
            print(f"{marker}{node['artifact_id']}\t{tool}")
    else:
        for line in _render_tree(tree, show_params=args.params):
            print(line)
        missing = [n["artifact_id"] for _, n in _flatten(tree) if n.get("missing")]
        if missing:
            print(
                f"\n{len(missing)} ancestor(s) are not in this store; the chain is "
                "incomplete. Stage them in to see the full history.",
                file=sys.stderr,
            )

    return 0
