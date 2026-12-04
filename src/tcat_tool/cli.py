"""``tcat-tools`` and ``tcat-conform`` -- the hub's own commands.

    tcat-tools                          what tools exist, and their status
    tcat-tools show tcat-fit            the full declaration, for a human
    tcat-tools show tcat-fit --json     the full declaration, for an agent
    tcat-tools capabilities             every capability registry
    tcat-tools capabilities models      one registry, with what is implemented
    tcat-tools check                    validate every declaration (CI runs this)
    tcat-tools roadmap                  what is blocked, and on what

    tcat-conform tcat-fit               does the installed command obey the contract?
    tcat-conform ./my-fitter --as tcat-fit
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .declare import (
    CONTRACT_VERSION,
    DeclarationError,
    capabilities,
    capability,
    check_all,
    tool,
    tools,
)


# ------------------------------------------------------------- tcat-tools


def _list_tools(args) -> int:
    rows = []
    for name, doc in sorted(tools().items()):
        impls = doc.get("implementations") or []
        conforming = [i for i in impls if i.get("status") == "conforming"]
        where = conforming[0]["spoke"] if conforming else (
            impls[0]["spoke"] + " (" + impls[0]["status"] + ")" if impls else "--"
        )
        rows.append((name, doc["status"], doc.get("prefix") or "(utility)", where, doc["summary"]))

    width = max(len(r[0]) for r in rows)
    for name, status, prefix, where, summary in rows:
        print(f"{name:<{width}}  {status:<10}  {prefix:<8}  {where}")
        if args.long:
            print(f"{'':<{width}}  {summary}")
    print(f"\n{len(rows)} tool(s), contract {CONTRACT_VERSION}", file=sys.stderr)
    return 0


def _show_tool(args) -> int:
    try:
        doc = tool(args.name)
    except DeclarationError as exc:
        print(f"tcat-tools: {exc}", file=sys.stderr)
        return 1

    if args.as_json:
        print(json.dumps(doc, indent=2))
        return 0

    print(f"{doc['name']}  [{doc['status']}]")
    print(f"  {doc['summary']}\n")
    if doc.get("description"):
        for para in doc["description"].split("\n\n"):
            print(f"  {para}\n")

    inputs = doc["inputs"]
    # `max` is optional in a declaration (absent means unbounded, like null);
    # indexing it crashed `show` on the first declaration to omit it.
    bound = inputs.get("max")
    bound = "unbounded" if bound is None else bound
    print(f"  INPUTS  min {inputs.get('min', 0)}, max {bound}  (ORDER IS HASHED)")
    for i, role in enumerate(inputs["roles"]):
        opt = " [optional]" if role.get("optional") else ""
        layer = f" layer={role['layer']}" if role.get("layer") else ""
        print(f"    {i}. {role['role']}: {role['accepts']}{layer}{opt}")
        if role.get("description"):
            print(f"       {role['description']}")

    out = doc["output"]
    print(f"\n  OUTPUT  {out['kind']}" + (f" ({out['layer']} layer)" if out.get("layer") else ""))
    if out.get("quantity_change"):
        print(f"    quantity change: {out['quantity_change']}")
    if out.get("validates_against"):
        print(f"    validates against: {out['validates_against']} (refuses to emit on failure)")

    if doc.get("parameters"):
        print("\n  PARAMETERS")
        for p in doc["parameters"]:
            default = f" = {p['default']!r}" if "default" in p else " (required)"
            allowed = ""
            if p.get("capability"):
                allowed = f"  [{p['capability']}]"
            elif p.get("enum"):
                allowed = f"  {p['enum']}"
            print(f"    {p['name']}: {p['type']}{default}{allowed}"
                  f"{'' if p['hashed'] else '  NOT HASHED'}")
            print(f"       {p['description']}")
            if not p["hashed"]:
                print(f"       why not hashed: {p['hashed_exception_reason']}")

    agent = doc.get("agent") or {}
    if agent:
        print("\n  FOR AN AGENT")
        if agent.get("cost"):
            print(f"    cost: {agent['cost']}")
        for key, label in (("when_to_use", "use when"), ("when_not_to_use", "do NOT use when")):
            if agent.get(key):
                print(f"    {label}: {agent[key]}")
        if agent.get("prefer_instead"):
            print(f"    prefer instead: {'; '.join(agent['prefer_instead'])}")
        if agent.get("runs_after"):
            print(f"    runs after: {', '.join(agent['runs_after'])}")
        if agent.get("runs_before"):
            print(f"    runs before: {', '.join(agent['runs_before'])}")

    if doc.get("utility"):
        print("\n  non-minting utility: commits no artifact, hashes nothing")
    else:
        print(f"\n  durability default: {doc['durability_default']}"
              f"{'   resumable' if doc.get('resumable') else ''}")

    if doc.get("implementations"):
        print("\n  IMPLEMENTATIONS")
        for impl in doc["implementations"]:
            sdk = ", uses SDK" if impl.get("uses_sdk") else ""
            print(f"    {impl['spoke']}  [{impl['status']}{sdk}]")
            if impl.get("install"):
                print(f"      install: {impl['install']}")
            if impl.get("notes"):
                print(f"      {impl['notes']}")
    else:
        print("\n  IMPLEMENTATIONS: none")

    if doc.get("blocked_on"):
        print(f"\n  BLOCKED ON\n    {doc['blocked_on']}")
    return 0


def _capabilities(args) -> int:
    if args.registry:
        try:
            doc = capability(args.registry)
        except DeclarationError as exc:
            print(f"tcat-tools: {exc}", file=sys.stderr)
            return 1
        if args.as_json:
            print(json.dumps(doc, indent=2))
            return 0
        print(f"{doc['registry']}  ({len(doc['entries'])} entries"
              f"{', HASHED into artifact ids' if doc.get('hashed', True) else ''})")
        print(f"  {doc['description']}\n")
        for e in doc["entries"]:
            impls = e.get("implementations") or []
            where = f"  <- {', '.join(i['spoke'] for i in impls)}" if impls else ""
            print(f"  {e['name']:<22} {e['status']:<11}{where}")
            print(f"    {e['description']}")
            if e.get("blocked_on"):
                print(f"    blocked on: {e['blocked_on']}")
            print()
        if doc.get("notes"):
            print(f"  NOTE: {doc['notes']}")
        return 0

    for name, doc in sorted(capabilities().items()):
        counts: dict[str, int] = {}
        for e in doc["entries"]:
            counts[e["status"]] = counts.get(e["status"], 0) + 1
        summary = ", ".join(f"{n} {s}" for s, n in sorted(counts.items()))
        print(f"{name:<22} {len(doc['entries']):>2} entries  ({summary})")
    return 0


def _check(args) -> int:
    problems = check_all()
    for p in problems:
        print(f"  {p}", file=sys.stderr)
    if problems:
        print(f"FAIL: {len(problems)} problem(s)", file=sys.stderr)
        return 1
    print(
        f"OK: {len(tools())} tool declaration(s), {len(capabilities())} capability "
        f"registr(ies), contract {CONTRACT_VERSION}",
        file=sys.stderr,
    )
    return 0


#: Statuses the roadmap lists, by what they mean: `declared` is a reserved name
#: with no implementation, `prototype` one that is implemented in part. A
#: `blocked_on` left behind on an available, conforming or deprecated entry is
#: history, not work, so the roadmap keys on the STATUS and never on the field's
#: presence -- keyed on the field, a finished entry kept being counted as blocked.
ROADMAP_STATUSES = ("declared", "prototype")


def roadmap_items() -> list[dict[str, str]]:
    """Every unfinished tool and registry entry, in the order the roadmap prints."""
    items: list[dict[str, str]] = []
    for name, doc in sorted(tools().items()):
        if doc.get("status") in ROADMAP_STATUSES:
            items.append({"kind": "tool", "name": name, "status": doc["status"],
                          "blocked_on": doc.get("blocked_on", "")})
    for registry, doc in sorted(capabilities().items()):
        for e in doc["entries"]:
            if e.get("status") in ROADMAP_STATUSES:
                items.append({"kind": registry, "name": e["name"], "status": e["status"],
                              "blocked_on": e.get("blocked_on", "")})
    return items


def _roadmap(args) -> int:
    """What is unfinished and on what -- the registries read as a work list.

    This is why the registries replaced Python stubs: a stub says "not
    implemented" to whoever runs it, whereas a declaration says what is missing to
    anyone who asks, including an agent.
    """
    items = roadmap_items()
    if args.as_json:
        print(json.dumps(items, indent=2))
        return 0

    current = None
    for item in items:
        if item["kind"] != current:
            print(f"\n{item['kind'].upper()}")
            current = item["kind"]
        print(f"  {item['name']}  [{item['status']}]")
        print(f"    {item['blocked_on'] or '(no blocker stated)'}")
    blocked = sum(1 for i in items if i["status"] == "declared")
    print(f"\n{blocked} declared and {len(items) - blocked} prototype item(s)",
          file=sys.stderr)
    return 0


def tools_main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="tcat-tools",
        description="Inspect the analysis hub's tool declarations and capability registries.",
    )
    ap.add_argument("--version", action="version", version=f"tcat-tools contract {CONTRACT_VERSION}")
    sub = ap.add_subparsers(dest="cmd")

    ls = sub.add_parser("list", help="list declared tools (default)")
    ls.add_argument("--long", "-l", action="store_true")
    ls.set_defaults(func=_list_tools)

    show = sub.add_parser("show", help="show one tool's full declaration")
    show.add_argument("name")
    show.add_argument("--json", action="store_true", dest="as_json")
    show.set_defaults(func=_show_tool)

    caps = sub.add_parser("capabilities", help="list capability registries, or show one")
    caps.add_argument("registry", nargs="?")
    caps.add_argument("--json", action="store_true", dest="as_json")
    caps.set_defaults(func=_capabilities)

    chk = sub.add_parser("check", help="validate every declaration and cross-reference")
    chk.set_defaults(func=_check)

    road = sub.add_parser("roadmap", help="what is blocked, and on what")
    road.add_argument("--json", action="store_true", dest="as_json")
    road.set_defaults(func=_roadmap)

    args = ap.parse_args(argv)
    if not getattr(args, "func", None):
        args = ap.parse_args([*(argv or []), "list"]) if argv else ap.parse_args(["list"])
    return args.func(args)


# ----------------------------------------------------------- tcat-conform


def conform_main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="tcat-conform",
        description="Check that an installed command obeys the tool contract.",
        epilog=(
            "Black-box by design: it runs the command and inspects behaviour, so a\n"
            "Rust or MATLAB implementation is checked exactly like a Python one."
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("command", help="the command to check, on PATH or a path to an executable")
    ap.add_argument(
        "--as",
        dest="declared_as",
        default=None,
        help="which declaration to check against, if the command is not named after it",
    )
    ap.add_argument(
        "--declaration",
        default=None,
        metavar="PATH",
        help="a LOCAL tool declaration (*.tool.json, the hub's format) for a tool the hub does "
             "not declare -- a spoke outside the collaboration. Validated against the hub's tool "
             "schema; it may not claim a hub tool's name",
    )
    ap.add_argument(
        "--fixture-dir",
        default=None,
        metavar="DIR",
        help="directory holding the files a path-input tool's `conformance.fixture.argv` "
             "names ({fixture} in it), when the declaration does not carry them inline",
    )
    ap.add_argument("--json", action="store_true", dest="as_json")
    ap.add_argument("--version", action="version", version=f"tcat-conform contract {CONTRACT_VERSION}")
    args = ap.parse_args(argv)

    from .conform import conform

    declaration = None
    if args.declaration:
        try:
            declaration = json.loads(Path(args.declaration).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            print(f"tcat-conform: cannot read --declaration {args.declaration}: {exc}", file=sys.stderr)
            return 2
    report = conform(args.command, args.declared_as, declaration, fixture_dir=args.fixture_dir)

    if args.as_json:
        print(json.dumps({
            "command": report.command,
            "declared_as": report.declared_as,
            "contract_version": CONTRACT_VERSION,
            "conforms": report.ok,
            "checks": [
                {"rule": c.rule, "passed": c.passed, "required": c.required, "detail": c.detail}
                for c in report.checks
            ],
        }, indent=2))
    else:
        print(report.render())

    return 0 if report.ok else 1
