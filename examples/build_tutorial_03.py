"""Author `tutorial_03_make_a_spoke.ipynb` from source, then execute it.

Part 3 of the project tutorial: make a spoke and watch the tooling write the
parts you would otherwise hand-edit.

This deliberately does NOT restate the two START-HERE.md tracks. Those are the
instructions for making YOUR spoke and they live in the templates, where they are
exercised. This notebook is the thing they cannot be: a live demonstration, run
in a temporary directory, of what `tcat-spoke init` actually does and what the
validator says afterwards.

Runs anywhere the data standard is installed. No credentials, no data, no
template checkout required.

    python examples/build_tutorial_03.py
    python examples/build_tutorial_03.py --no-execute
"""

from __future__ import annotations

import argparse
import json
import pathlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = HERE / "tutorial_03_make_a_spoke.ipynb"

CELLS: list[tuple[str, str]] = []


def md(text: str) -> None:
    CELLS.append(("markdown", text.strip("\n")))


def code(text: str) -> None:
    CELLS.append(("code", text.strip("\n")))


md("""
# How this works, part 3: make a spoke

**Before this:** [part 1](tutorial_01_the_pipeline.ipynb) (what the pipeline
does) and [part 2](tutorial_02_the_shape.ipynb) (why it is shaped that way).

This part is short, because making a spoke is short. **One command**, and the
things people used to hand-edit — a manifest, a CODEOWNERS, a CITATION.cff — get
written for you.

We make one here in a temporary directory so you can watch. When you make your
own, you will start from a template instead and follow its `START-HERE.md`; this
notebook does not repeat those instructions, because a second copy of them would
drift from the one that gets exercised.
""")

code("""
import json, shutil, tempfile
from pathlib import Path

from tcat_data import spoke, validate
from tcat_data.spoke_cli import main as tcat_spoke

scratch = Path(tempfile.mkdtemp(prefix="tutorial-"))
work = scratch / "example-prbs-lab"          # the spoke itself
work.mkdir()
print("working in", work)
""")

md("""
---
## 1. The one file a spoke must have

`.tcat-spoke.json`. It says which standard version the manifest is written
against, what kind of spoke this is, and — the part with consequences —
**who is answerable for it**.

Normally `tcat-spoke init` asks these questions interactively. Here we answer
them in a file, which is also how you would drive it from a script or hand it to
an agent.
""")

code("""
answers = {
    "standard_version": "0.2.0",
    "spoke_id": "example-prbs-lab",
    "kind": "data",
    "name": "Example lab, PRBS reactor campaigns",
    "granularity": "campaign",
    "stewards": [
        {"name": "A Maintainer", "institution": "Example University",
         "role": "data_steward", "github": "a-maintainer",
         "orcid": "0000-0002-1825-0097", "credit_roles": ["data-curation"]},
        {"name": "An Instrument Owner", "institution": "Example University",
         "role": "instrument_owner", "github": "an-instrument-owner",
         "orcid": "0000-0002-1825-0098"},
    ],
    "maturity": {"rung": "sandbox"},
    "layout": {"calibration": ["calibrations"]},
}
# Deliberately OUTSIDE the spoke: `tcat-validate all` walks the spoke, and a
# scratch file that happens to look like a manifest would be walked too.
(scratch / "answers.json").write_text(json.dumps(answers, indent=2))
print("answers written")
""")

md("""
Two of those answers are worth pausing on.

**`stewards` is the only block with a consequence outside the validator.**
`.github/CODEOWNERS` is generated from it, so a GitHub handle here becomes a real
review permission and a typo becomes a wrong one. `instrument_owner` is
load-bearing: a calibration change is that person's review, and the review is
worthless if nobody knows who they are.

**`maturity: sandbox` is the honest answer** when you are starting, and it costs
nothing later. It means *this may be rewritten without notice and nothing should
depend on it* — which is true, and saying so is worth more than a claim you have
not earned.
""")

# ======================================================================
md("""
---
## 2. Run it
""")

code("""
rc = tcat_spoke(["init", str(work), "--answers", str(scratch / "answers.json")])
print("\\nexit code:", rc)
""")

md("""
That is the whole thing. Look at what it wrote:
""")

code("""
print("--- .tcat-spoke.json ---")
print((work / ".tcat-spoke.json").read_text())
""")

code("""
print("--- .github/CODEOWNERS ---")
print((work / ".github" / "CODEOWNERS").read_text())
""")

md("""
Note the second line. **The instrument owner owns `calibrations/` specifically** —
because the manifest said they own the instrument, and the layout said
calibrations live there.

That single generated line is what turns *"a calibration change is reviewed by
whoever owns the instrument, not by whoever is available"* from a sentence in a
document into a review GitHub will actually require.

And note the header: the file says it is generated and must not be hand-edited.
Ownership recorded in two places diverges, and **the copy that is wrong is always
the one nobody is looking at.**
""")

# ======================================================================
md("""
---
## 3. The check that keeps it honest

`tcat-spoke check` is the CI gate. It verifies the manifest is valid, that no
template placeholder survived, and that CODEOWNERS still matches the stewards.
""")

code("""
print("check:", "PASS" if tcat_spoke(["check", str(work)]) == 0 else "FAIL")
""")

md("""
Now break it the way it actually gets broken — somebody edits CODEOWNERS by hand,
because it was quicker than editing the manifest:
""")

code("""
(work / ".github" / "CODEOWNERS").write_text("*\\t@somebody-else\\n")
rc = tcat_spoke(["codeowners", "--check", str(work)])
print("\\nexit code:", rc, "-- CI would fail here")
""")

code("""
# Put it back the way the manifest says it should be.
tcat_spoke(["codeowners", str(work)])
print("check:", "PASS" if tcat_spoke(["check", str(work)]) == 0 else "FAIL")
""")

md("""
This is the mechanism by which *"the metadata and the repository permission
cannot drift"* is true rather than merely intended. There is one source, and the
other is generated from it.
""")

# ======================================================================
md("""
---
## 4. Now put a record in it

A spoke with no records is a spoke. But the point is the records, so here is one
— the smallest thing that validates.
""")

code("""
# The smallest sample that validates -- which is what a first record actually
# looks like, before anybody has gone back and filled things in.
sample = {
    "schema_version": "0.2.0",
    "sample_id": "DEMO-1",
    "status": "ok",
    "access_status": "internal",
    "license": "CC-BY-4.0",
}
(work / "samples").mkdir(exist_ok=True)
(work / "samples" / "DEMO-1.json").write_text(json.dumps(sample, indent=2))
print("wrote samples/DEMO-1.json")
""")

code("""
from tcat_data.cli import main as tcat_validate
print("validate:", "PASS" if tcat_validate(["all", str(work)]) == 0 else "FAIL")
""")

md("""
**Warnings are advice and never fail anything.** If you saw some above, that is
the validator pointing at things that are valid and probably unwise — an empty
`notes`, a missing chemical identifier, no expected release date.

The honest thing to do with a warning you have decided to live with is to
*record* it rather than silence it. That is what `warnings_accepted` is for, and
it is what makes a `working` claim mean something:
""")

code("""
record = json.loads((work / "samples" / "DEMO-1.json").read_text())
before = validate(record, "sample", version="0.2.0")
print(f"{len(before.warnings)} warning(s) on this record\\n")

record["maturity"] = {
    "rung": "working",
    "entered_at": "2026-09-02",
    "warnings_accepted": [
        {"pointer": w.pointer,
         "reason": "accepted for this demonstration, with a reason of real length"}
        for w in before.warnings
    ],
}
after = validate(record, "sample", version="0.2.0")
claim = [w for w in after.warnings if w.pointer == "/maturity/rung"]
print("claims `working` with every warning accounted for:",
      "quiet" if not claim else claim[0].message)
""")

md("""
Had we claimed `working` without accounting for them, the validator would have
said so — by name and by count. That is the only place in the standard where an
advisory check has a consequence, and the consequence attaches to a **claim
somebody chose to make**, never to a build.
""")

code("""
shutil.rmtree(scratch, ignore_errors=True)
print("cleaned up", scratch)
""")

# ======================================================================
md("""
---
## What you just saw

| | |
|---|---|
| **One command makes a spoke** | manifest, CODEOWNERS and CITATION.cff written, not hand-edited |
| **`stewards` becomes a permission** | and the instrument owner owns the calibrations directory |
| **CODEOWNERS is generated** | so it cannot drift from who actually owns the repository |
| **Warnings never fail** | but a maturity claim has to account for them |

## Now make your own

Not here — from a template, which gives you the layout, the CI workflow and the
worked examples as well:

- **Data** → [`tcat-data-spoke-template`](https://github.com/TransientCatalysis/tcat-data-spoke-template),
  then its `START-HERE.md`
- **Code** → [`tcat-tool-spoke-template`](https://github.com/TransientCatalysis/tcat-tool-spoke-template),
  then its `START-HERE.md`

Press **"Use this template"**, clone, and run `tcat-spoke init`. You have now
seen what that does.

**When you get stuck, open an issue.** A confusing error message is a bug in the
tooling, not a gap in your knowledge — and it is the single most useful thing you
can report, because everyone who wrote this has been reading it for months and
can no longer see what is missing from it.

## Next

**[Part 4](tutorial_04_the_real_thing.md)** — the same pipeline on 26 real PSU
CO-oxidation runs, and what changes when the data is not synthetic.

---

*Generated by `examples/build_tutorial_03.py`. Edit that, not this notebook.*
""")
def build() -> dict:
    cells = []
    for index, (kind, text) in enumerate(CELLS):
        # A stable, derived id rather than a random one: nbformat requires ids,
        # and a random one makes every regeneration a diff even when nothing
        # changed.
        cell = {"cell_type": kind, "id": f"c{index:02d}", "metadata": {},
                "source": text.splitlines(keepends=True)}
        if kind == "code":
            cell.update({"outputs": [], "execution_count": None})
        cells.append(cell)
    return {
        "cells": cells,
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python",
                           "name": "python3"},
            "language_info": {"name": "python"},
        },
        "nbformat": 4, "nbformat_minor": 5,
    }


def _refuse_if_dirty() -> None:
    """Refuse to execute while the tree that stamps provenance is dirty.

    `git_sha()` reads the ANALYSIS HUB's working tree, and a tool records
    `git_sha: dirty` whenever it is modified -- which PROMOTION.md makes
    disqualifying, because the code behind the number cannot be recovered.

    A pre-flight check rather than a convention, because the convention failed
    three times in one afternoon and the failure mode is nasty: an edit made
    ANYWHERE in the hub, at any point during a run that takes half an hour,
    silently stamps whichever artifacts happen to be minted after it. The result
    is a notebook that is mostly clean and partly disqualified, and nothing says
    so. Better to refuse for thirty seconds than to spend thirty minutes
    producing something unusable.
    """
    from tcat_tool.version import git_sha

    # Scoped to the code that MINTS: the SDK and the toy tools the tutorials run
    # (`examples/worked_example.py` defines them, so an edit there is what a
    # record's git_sha exists to recover). Not the whole tree: a sibling builder
    # writing its own tracked notebook must not refuse this one (tutorial 3 was
    # refused because tutorial 2 had just written its .ipynb), and not `src/`
    # alone: tutorial 1 minted `dirty` under an uncommitted worked_example.py.
    sha = git_sha(paths=("src", "examples/worked_example.py"))
    if sha in ("dirty", "unknown"):
        raise SystemExit(
            f"REFUSING TO EXECUTE: the analysis hub's tree is {sha!r}.\n"
            "  Every artifact minted now would record git_sha "
            f"{sha!r}, which disqualifies it -- the code behind the numbers "
            "cannot be recovered.\n"
            "  Commit (or stash) in tcat-tool-standard first, and do not edit it while "
            "this runs: a change made half-way through stamps only the artifacts "
            "minted after it, which is worse than failing outright."
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-execute", action="store_true")
    parser.add_argument("--timeout", type=int, default=600)
    args = parser.parse_args()

    document = json.dumps(build(), indent=1) + "\n"

    if args.no_execute:
        TARGET.write_text(document, encoding="utf-8")
        print(f"wrote {TARGET.name} ({len(CELLS)} cells, not executed)")
        return

    _refuse_if_dirty()

    import tempfile

    import nbformat
    from nbclient import NotebookClient

    # Execute from a TEMPORARY file, and only write TARGET at the end.
    #
    # Writing the un-executed notebook to its real path first would modify a
    # TRACKED file, which makes `git status` dirty -- and the tools record
    # `git_sha: dirty` for the whole run. Every regeneration of a
    # already-committed notebook then stamps itself as unreproducible, which is
    # the one thing PROMOTION.md says disqualifies a result. The artifact would
    # be freshly computed and permanently unpromotable.
    with tempfile.TemporaryDirectory() as tmp:
        staging = pathlib.Path(tmp) / TARGET.name
        staging.write_text(document, encoding="utf-8")
        nb = nbformat.read(staging, as_version=4)
        NotebookClient(nb, timeout=args.timeout, kernel_name="python3",
                       resources={"metadata": {"path": str(HERE)}}).execute()
        nbformat.write(nb, staging)
        TARGET.write_text(staging.read_text(encoding="utf-8"), encoding="utf-8")
    print(f"executed and wrote outputs into {TARGET.name}")


if __name__ == "__main__":
    main()
