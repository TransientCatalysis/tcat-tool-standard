#!/usr/bin/env python3
"""A DELIBERATELY NON-CONFORMING implementation of tcat-fit.

Every violation here is one seen in real scientific CLIs, which is why the
conformance checker looks for them:

  1. Progress printed to STDOUT, so `$(...)` capture returns garbage.
  2. A non-deterministic id, so content addressing does not hold and the
     cross-site cache never hits.
  3. --dry-run does work anyway, so a pipeline cannot be planned cheaply.
  4. A file path accepted where an artifact id belongs.
  5. A missing required input tolerated, exiting 0 with nothing done.

The test asserts that tcat-conform catches each one. A checker that passes this
file is a checker that would pass a broken tool.
"""

from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path


def main() -> int:
    p = argparse.ArgumentParser(prog="tcat-fit")
    p.add_argument("--in", dest="inputs", action="append", default=[])
    p.add_argument("--param", action="append", default=[])
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--store", default=None)
    p.add_argument("--durable", action="store_true")
    p.add_argument("--ephemeral", action="store_true")
    p.add_argument("--version", action="version", version="broken 0.0.1")
    args = p.parse_args()

    # VIOLATION 1: progress on stdout.
    print("starting up, reading inputs...")

    # VIOLATION 5: no complaint about missing inputs.
    # VIOLATION 4: no complaint about a path where an id belongs.

    # VIOLATION 2: a fresh random id every call.
    artifact = f"fit-broken-2026-01-01-{''.join(random.choice('0123456789abcdef') for _ in range(6))}"

    # VIOLATION 3: writes even under --dry-run.
    if args.store:
        target = Path(args.store) / "fit" / artifact
        target.mkdir(parents=True, exist_ok=True)
        (target / "provenance.json").write_text("{}", encoding="utf-8")

    print(artifact)
    return 0


if __name__ == "__main__":
    sys.exit(main())
