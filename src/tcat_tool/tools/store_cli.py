"""``tcat-store``: inspect and maintain the local artifact store. WORKING.

    tcat-store ls [--prefix fit]
    tcat-store stat <artifact-id>
    tcat-store path <artifact-id>
    tcat-store sweep [--min-age-hours H]
    tcat-store gc --ephemeral --dry-run

Maintenance, not science. It exists because a content-addressed store is opaque
by design -- ids are hashes, so without a tool the only way to find out what is in
it is to read directory names and guess.

``gc --ephemeral`` is the reason durability is marked at creation. Solver
checkpoints and intermediate residuals accumulate quickly, and without a
mechanical way to identify them the store grows until someone deletes things by
hand and guesses wrong.
"""

from __future__ import annotations

import argparse
import json
import shutil
import sys

from ..sdk.provenance import read_record
from ..sdk.store import LocalStore
from ..version import __version__


def _human(n: int) -> str:
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if n < 1024 or unit == "TiB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024.0
    return f"{n} B"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="tcat-store", description=__doc__.split("\n")[0])
    p.add_argument("--store", default=None, metavar="DIR")
    p.add_argument("--version", action="version", version=f"tcat-store {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    ls = sub.add_parser("ls", help="list artifact ids")
    ls.add_argument("--prefix", default=None, help="only this tool prefix, e.g. fit")
    ls.add_argument("--long", "-l", action="store_true", help="show tool, size, durability")

    stat = sub.add_parser("stat", help="size, files, and provenance for one artifact")
    stat.add_argument("artifact_id")
    stat.add_argument("--json", action="store_true", dest="as_json")

    path = sub.add_parser("path", help="print an artifact's local path")
    path.add_argument("artifact_id")

    sweep = sub.add_parser(
        "sweep", help="remove abandoned in-flight writes under .incoming/ (never a live run's)")
    sweep.add_argument(
        "--min-age-hours", type=float, default=None, metavar="H",
        help="age past which an in-flight write that no live process on this host "
             "owns is removed (default: one week). A write whose owner is a live "
             "process on this host is never removed.")

    gc = sub.add_parser("gc", help="delete artifacts")
    gc.add_argument(
        "--ephemeral",
        action="store_true",
        required=True,
        help="delete artifacts marked ephemeral at creation. Required: this "
             "subcommand deliberately has no way to delete durable artifacts, "
             "because deciding a fitted result is disposable is not a decision a "
             "maintenance tool should be able to make.",
    )
    gc.add_argument("--dry-run", action="store_true", default=True)
    gc.add_argument(
        "--execute",
        dest="dry_run",
        action="store_false",
        help="actually delete (default is a dry run)",
    )

    args = p.parse_args(argv)
    store = LocalStore(args.store)

    if args.cmd == "ls":
        count = 0
        for aid in store.iter_ids(args.prefix):
            if args.long:
                meta = store.stat(aid)
                tool = (meta.provenance or {}).get("tool", {}).get("name", "?")
                flag = "E" if meta.is_ephemeral else "D"
                print(f"{flag}  {_human(meta.size_bytes):>10}  {tool:<16}  {aid}")
            else:
                print(aid)
            count += 1
        print(f"{count} artifact(s) in {store.root}", file=sys.stderr)
        return 0

    if args.cmd == "stat":
        if not store.exists(args.artifact_id):
            print(f"tcat-store: {args.artifact_id} is not in {store.root}", file=sys.stderr)
            return 1
        meta = store.stat(args.artifact_id)
        if args.as_json:
            print(json.dumps({
                "artifact_id": meta.artifact_id,
                "size_bytes": meta.size_bytes,
                "n_files": meta.n_files,
                "sites": meta.sites,
                "durability": meta.durability,
                "provenance": meta.provenance,
            }, indent=2))
        else:
            print(f"id          {meta.artifact_id}")
            print(f"size        {_human(meta.size_bytes)} in {meta.n_files} file(s)")
            print(f"sites       {', '.join(meta.sites)}")
            print(f"durability  {meta.durability}")
            prov = meta.provenance or {}
            tool = prov.get("tool", {})
            print(f"tool        {tool.get('name')} {tool.get('version')} @{tool.get('git_sha')}")
            print(f"created     {prov.get('created_at')} on {prov.get('host')}")
            if prov.get("inputs"):
                print("inputs")
                for i in prov["inputs"]:
                    print(f"            {i}")
            if prov.get("parameters"):
                print("parameters")
                for k in sorted(prov["parameters"]):
                    print(f"            {k} = {prov['parameters'][k]!r}")
        return 0

    if args.cmd == "path":
        if not store.exists(args.artifact_id):
            print(f"tcat-store: {args.artifact_id} is not in {store.root}", file=sys.stderr)
            return 1
        print(store.get(args.artifact_id))
        return 0

    if args.cmd == "sweep":
        kwargs = {} if args.min_age_hours is None else {"min_age_s": args.min_age_hours * 3600}
        report = store.sweep_incoming(**kwargs)
        for name, reason in report.skipped:
            print(f"skipped  {name}: {reason}", file=sys.stderr)
        print(f"removed {len(report.removed)} abandoned in-flight write(s); "
              f"skipped {len(report.skipped)}", file=sys.stderr)
        return 0

    if args.cmd == "gc":
        targets = []
        for aid in store.iter_ids():
            try:
                record = read_record(store.get(aid))
            except (OSError, ValueError):
                continue
            if record.get("durability") == "ephemeral":
                targets.append(aid)

        total = 0
        for aid in targets:
            meta = store.stat(aid)
            total += meta.size_bytes
            print(f"{'would delete' if args.dry_run else 'deleting'}  "
                  f"{_human(meta.size_bytes):>10}  {aid}")
            if not args.dry_run:
                shutil.rmtree(store.path_for(aid), ignore_errors=True)

        verb = "would reclaim" if args.dry_run else "reclaimed"
        print(f"{len(targets)} ephemeral artifact(s), {verb} {_human(total)}", file=sys.stderr)
        if args.dry_run and targets:
            print("dry run: pass --execute to delete", file=sys.stderr)
        return 0

    return 2
