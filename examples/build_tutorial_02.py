"""Author `tutorial_02_the_shape.ipynb` from source, then execute it.

Part 2 of the project tutorial: why the project is shaped the way it is. Part 1
showed what the pipeline DOES; this one explains the structure around it -- two
symmetric hubs, spokes of any shape, what gets hashed, and the five state fields
that look alike and are not.

Everything here is DEMONSTRATED rather than asserted: the hub/spoke rule is
proved by listing which repository implements which tool, not by quoting a
sentence about it.

Runs anywhere the two hub packages are installed. No credentials, no data.

    python examples/build_tutorial_02.py
    python examples/build_tutorial_02.py --no-execute
"""

from __future__ import annotations

import argparse
import json
import pathlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
TARGET = HERE / "tutorial_02_the_shape.ipynb"

CELLS: list[tuple[str, str]] = []


def md(text: str) -> None:
    CELLS.append(("markdown", text.strip("\n")))


def code(text: str) -> None:
    CELLS.append(("code", text.strip("\n")))


md("""
# How this works, part 2: why it is shaped like this

**Before this:** [part 1](tutorial_01_the_pipeline.ipynb), which built a pipeline
and broke a calibration on purpose.

Part 1 showed what the machine does. This one is about the structure around it —
the decisions that look like bureaucracy until the day they save you.

Nothing here is asserted. Every claim is checked in a cell, because a tutorial
that says *"the hub holds no implementations"* is worth much less than one that
lists them and shows there are none.

**Twenty minutes. Runs anywhere; no data, no credentials.**
""")

code("""
import contextlib, io, json
from pathlib import Path

from tcat_tool import cli

def tools_cli(*argv):
    \"\"\"Run `tcat-tools` in-process and return what it printed.\"\"\"
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        cli.tools_main(list(argv))
    return buf.getvalue().strip()

print(tools_cli("list"))
""")

# ======================================================================
md("""
---
## 1. Two hubs, and neither holds what it defines

There are two hub repositories, and they are deliberately symmetric:

| | Defines | Where the thing itself lives |
|---|---|---|
| `tcat-data-standard` | what a valid **dataset** is | data **spokes** |
| `tcat-tool-standard` | what a valid **tool** is | analysis **spokes** |

That looks like an odd way round until you ask what happens otherwise. **A hub
that accumulates the thing it defines becomes the place everyone edits** — and
then it is no longer stable enough for three institutions to build against,
which is the only job a hub has.

Check it rather than believe it. Every declared tool names the spoke that
implements it:
""")

code("""
from tcat_tool.declare import tool, tools

by_spoke = {}
for name in sorted(tools()):
    for impl in tool(name).get("implementations", []):
        by_spoke.setdefault(impl["spoke"], []).append(name)

for spoke, names in sorted(by_spoke.items()):
    print(f"{spoke:24} {len(names)}  {', '.join(names)}")
""")

md("""
The hub implements exactly three, and all three are **infrastructure**:
`tcat-provenance` walks a chain, `tcat-store` inspects the cache,
`tcat-diagram` draws what provenance already recorded. No chemistry, no fitting
method, no sensor model.

Everything with science in it lives in a spoke. That is enforced, not encouraged:
""")

code("""
# tests/test_declarations.py::test_the_hub_implements_only_infrastructure
hub = {n for n in tools()
       if any(i["spoke"] == "tcat-tool-standard" for i in tool(n).get("implementations", []))}
print("implemented by the hub:", sorted(hub))
print("\\nadding a fourth is a deliberate act -- the test is an equality, not a subset,")
print("so it fails in BOTH directions and somebody has to argue for the change.")
""")

md("""
The same rule runs the other way on the data side: `tcat-data-standard` holds
thirteen schemas, a validator, and **zero measurements**.

There is one dependency arrow and it never reverses: `tcat-tool-standard` pins
`tcat-data-standard`. If an analysis feature seems to need a schema change, that
is evidence the schema is wrong — not that the boundary should move.
""")

# ======================================================================
md("""
---
## 2. A spoke is smaller than you think

> **A data spoke is any repository whose records validate.**
> **An analysis spoke is any repository whose code implements a declared
> interface — or intends to eventually.**

That is the whole definition, and the vagueness is deliberate.

**Granularity is yours.** One per lab, per student, per campaign, per
sub-project, or a monorepo holding several. Nobody has to decide in advance,
because the registry records which spoke holds what — so re-carving later is a
metadata update rather than a migration.

The one shape worth avoiding is **one repository per dataset**: a repository is a
unit of review and access control, and neither of those varies per dataset.

> **If you are at the bench:** you do not have to reorganise anything. Your files
> stay where they are and keep the names they have. A spoke describes them.
>
> **If you write the code:** an unconnected `sandbox/` directory is a legitimate
> finished state. Connecting before the interface is obvious means guessing it,
> and a guessed interface is expensive precisely because it looks finished.
""")

# ======================================================================
md("""
---
## 3. What gets hashed — the one thing that fails silently

Part 1 showed caching falling out of ids being derived from inputs. Here is the
other edge of that.

**If a parameter changes the answer but is not part of the id, the store returns
a stale artifact under an id that looks correct.** Silently. Forever. At every
institution. Nothing else in this design fails that badly, because nothing else
fails without an error.

So each tool declares which parameters are hashed, and the declaration is the
reviewable artifact:
""")

code("""
decl = tool("tcat-fit")
print("tcat-fit —", decl["summary"], "\\n")
for p in decl["parameters"]:
    mark = "HASHED  " if p.get("hashed") else "not     "
    print(f"  {mark}{p['name']:16} {p.get('description','')[:74]}")
""")

md("""
Look at what is *not* hashed and why. A parameter excluded from the id is a claim
that it cannot change the answer — and that claim is in the declaration where
somebody can disagree with it in review, rather than buried in an
implementation where nobody will ever see it.

`tcat-conform` checks the common cases mechanically: it runs a real command and
inspects its behaviour, never imports it. Which is why a MATLAB or Rust tool is
checked exactly like a Python one.
""")

# ======================================================================
md("""
---
## 4. Capability registries: the shared vocabulary

Some *names* are hashed into artifact ids — a model name, an interpolation rule,
a design criterion. Those live in registries in the hub:
""")

code("""
print(tools_cli("capabilities"))
""")

md("""
This is the one non-optional process in the project, and it is not bureaucracy.

`--param model=lh-two-site` becomes part of an artifact's identity. If two spokes
independently mint the same name for different procedures, two different
computations collide on one id and **the store serves the wrong bytes with no
error anywhere.** A small pull request prevents an unfixable class of bug.

**But a registry is for a shared vocabulary — few, stable, the same everywhere.**
A *mechanism* is not that: mechanisms are combinatorially many, they are
generated by discovery, and comparing them is the science. Naming one in a
registry would put a pull request in front of every hypothesis.

So a mechanism is a **`model-spec` artifact** instead, passed to `tcat-fit` as an
input. Switching mechanism is `--in <other id>`, not a hub change:
""")

code("""
specs = sorted((Path.cwd().parent.parent / "tcat-data-standard" / "examples").glob("model-spec-*.json"))
print(f"{len(specs)} mechanism specifications ship as EXAMPLES, not registry entries:\\n")
for s in specs[:6]:
    d = json.loads(s.read_text())
    print(f"  {d['spec_id']:34} {d.get('name','')}")
print("  ...")
""")

# ======================================================================
md("""
---
## 5. Five fields that look alike and are not

This is the part people get wrong, and the cost of getting it wrong is a record
that says something you did not mean.

| Field | The question it answers |
|---|---|
| `status` | **Is this observation sound?** `ok` / `flagged` / `failed` |
| `access_status` | **Who may see it?** `internal` / `staged` / `public` |
| `autonomy_level` | **How human-gated was the process?** `A0`–`A5` |
| `campaign.status` / `publication.status` | **Where is this STUDY, or this PAPER, in its life?** |
| `maturity` | **How much weight may someone else put on this?** |

They vary **independently**, and every 2×2 has all four cells populated in
practice:

- a `failed` run can be `reviewed` — a well-documented failure is a valuable,
  mature record, and it is what the exclusion table at manuscript time is built
  from;
- a `public` record can be `sandbox` — scratch attached to a preprint;
- an `A0` record written entirely by hand is not thereby checked, and an `A4`
  record is not thereby unreliable.

That last one matters most. Folding `autonomy_level` into `maturity` would let
*"a human did it"* launder itself into *"a human checked it"*, and those are
different claims.
""")

# ======================================================================
md("""
---
## 6. The maturity ladder, and where a human becomes answerable

Four ordered rungs and one terminal state:
""")

code("""
from tcat_data.schema import schema_dir
defs = json.loads((schema_dir() / "defs" / "common.schema.json").read_text())["$defs"]
print("rungs:", defs["maturity_rung"]["enum"], "\\n")

for line in defs["maturity_rung"]["description"].split("\\n\\n")[1:6]:
    print("•", line.strip().replace("\\n", " ")[:300], "\\n")
""")

md("""
The line that matters is between `working` and `reviewed`:

> **Below `reviewed`, a record may be entirely agent-generated with nobody
> claiming it is right. At `reviewed` and above, a named human is claiming it.**

Agent-generated work is not something to hide — `sandbox` and `working` exist to
describe it honestly. What would be a problem is agent-generated work arriving
somewhere it *looks* vouched for without anyone having vouched.

So the criterion is **accountability, not independence**: the reviewer should be
one of the record's own stewards, and a sole steward vetting their own work is
the intended case. What is being asserted is not *"somebody else agreed"* but
*"I am answerable for this"* — which is what a signature is.

Watch the validator hold that line:
""")

code("""
from tcat_data import validate

base = {"schema_version": "0.2.0", "sample_id": "DEMO-1", "status": "ok",
        "access_status": "internal", "license": "CC-BY-4.0"}

def show(label, maturity):
    r = validate({**base, "maturity": maturity}, "sample", version="0.2.0")
    verdict = "accepted" if r.ok else "REFUSED"
    # Prefer the human-phrased restatement over the raw schema error. Both are
    # real; only one of them tells you what to type.
    human = [p.message for p in r.errors if "orcid" in p.message or "rung" in p.message]
    detail = (human[0] if human else (r.errors[0].message if r.errors else ""))[:96]
    print(f"{label:34} {verdict:9} {detail}")

show("no claim at all", {"rung": "sandbox"})
show("claims reviewed, names nobody", {"rung": "reviewed"})
show("reviewer with only a name", {"rung": "reviewed", "reviewed_on": "2026-09-02",
     "review_scope": "x" * 40, "reviewed_by": {"name": "A Person"}})
show("reviewer who can be found", {"rung": "reviewed", "reviewed_on": "2026-09-02",
     "review_scope": "re-derived the mole fractions from the raw counts",
     "reviewed_by": {"name": "A Person", "orcid": "0000-0002-1825-0097"}})
""")

md("""
A reviewer named only by a string is refused. People change institutions and
share names, and **a review attributed to someone nobody can resolve is a review
nobody can ask about.**

Note also that `review_scope` has a minimum length. A name is easy to type; a
sentence saying *what was checked, against what* is what makes the signature
auditable in eighteen months.
""")

# ======================================================================
md("""
---
## 7. Where the rules live

Two rulebooks, one per hub, and they are reference rather than tutorial:

| | |
|---|---|
| `tcat-data-standard/STANDARD.md` | what a valid dataset is |
| `tcat-tool-standard/CONTRACT.md` | what a valid tool is |

Both are organised as numbered sections tagged `[FIXED]` or `[ADAPTABLE]`:
`[FIXED]` cannot be overridden locally and changing one is a major version;
`[ADAPTABLE]` is a default a lab may diverge from, in writing.

**Every rule states the failure it prevents, not just the requirement.** That is
deliberate — the reason is the part that gets lost, and it is what stops someone
"simplifying" a load-bearing constraint eighteen months later.

Which means: read them **when you hit a rule**, not before. Nobody needs either
document to make a spoke.
""")

md("""
---
## What you just saw

| | |
|---|---|
| **Neither hub holds what it defines** | so the thing three institutions build against stays stable |
| **A spoke is any repo whose records validate** | granularity is yours, and re-carving is metadata |
| **Every output-affecting parameter is hashed** | the one failure mode with no error anywhere |
| **Registries hold vocabulary, not research objects** | a mechanism is an artifact, so comparing two is `--in`, not a pull request |
| **Five state fields, all independent** | and folding any two together loses a distinction somebody needs |
| **`reviewed` is where a human becomes answerable** | below it, nobody is claiming the work is right |

## Next

**[Part 3](tutorial_03_make_a_spoke.ipynb)** — make one, and watch the tooling
write the parts you would otherwise hand-edit.

---

*Generated by `examples/build_tutorial_02.py`. Edit that, not this notebook.*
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
