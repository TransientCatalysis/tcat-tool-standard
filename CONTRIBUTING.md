# Contributing

Read [`CONTRACT.md`](CONTRACT.md) first — it is the rulebook — then [`PROMOTION.md`](PROMOTION.md) for how a spoke gets connected. This file covers the mechanics of changing the hub itself.

**If you are implementing a tool, you are probably in the wrong repository.** Implementations live in analysis spokes; start from [`tcat-tool-spoke-template`](https://github.com/TransientCatalysis/tcat-tool-spoke-template).

## Setup

```bash
pip install -e ".[dev]"
pytest
tcat-tools list                       # what is declared, and what implements it
tcat-tools roadmap                    # what is blocked, and on what
python examples/worked_example.py     # the pipeline, end to end
```

Note there is no `fit` extra any more. The hub has no numerics and should not grow any — a spoke that needs `numpy` declares it itself, which is the whole point of the split.

## What belongs here, and what does not

This repository holds the contract. **Implementations do not belong here** — they go in an analysis spoke, and the hub only needs to know they exist.

| You want to | Where |
|---|---|
| Implement a fitting method, sensor model, or design criterion | An analysis spoke. Start from [`tcat-tool-spoke-template`](https://github.com/TransientCatalysis/tcat-tool-spoke-template). |
| Change a tool's interface | Here: `declarations/tools/<verb>.tool.json` |
| Add a model, criterion, or rule NAME | Here: `declarations/capabilities/` — see below |
| Say that a spoke implements something | Here: an `implementations` entry on the declaration |
| Fix the conformance checker or the SDK | Here |
| Write a converter | `tcat-data-standard`. The single biggest unblocker: nearly everything is waiting on one. |

## Changing a tool declaration

A declaration is an interface three institutions build against, so the bar is the bar for changing an API — with the mitigating fact that right now nothing implements any of these, which makes today the cheapest possible moment to change one.

```
[ ] tcat-tools check passes
[ ] Every parameter says whether it is hashed, and any exception says why
[ ] The agent block says when NOT to use the tool, and its cost
[ ] Any spoke listed under `implementations` is told, or its status downgraded
[ ] CONTRACT.md changelog updated if the change is to the contract itself
```

### The hashing decision is the one that matters

For every parameter: **does it affect the output?** If yes, `hashed: true`. If no, `hashed: false` *and* an explanation.

An unhashed parameter that does affect the output makes the cache serve a stale artifact under an id that looks correct — silently, forever, at every institution. Nothing else in this design fails without an error, which is why this is the field a reviewer should look at first.

The legitimate exceptions are narrow: a parameter that genuinely cannot affect the output (verbosity), or one where two calls differing only in it are the **same computation** (a wall-clock ceiling that refuses rather than truncates, such as `tcat-design`'s `design_budget_s`).

## Adding a capability name

Model names, criterion names, interpolation rules, converter names. Anything whose **value is hashed into an artifact id**.

```json
{
  "name": "my-method",
  "description": "What it does, in a sentence a reader outside the project can follow.",
  "status": "declared",
  "blocked_on": "the specific missing file, decision, or person to ask"
}
```

`status: declared` reserves the name while you build. Flip to `available` when it works.

**Never rename or remove an entry.** Every artifact that recorded the old name must keep meaning what it meant, so entries are append-only: deprecate with a `superseded_by`, and leave it in place.

## Changing the SDK

The SDK is a reference implementation, not the contract. A change here must not change what conformance *means* — if it would, the contract changed and `CONTRACT.md` needs updating too, with a version bump.

```python
from tcat_tool.sdk.contract import Tool, entry_point, RunContext

def _run(ctx: RunContext) -> None:
    signal = ctx.input_path(0)                 # store.get(), may pull
    ctx.log("working")                         # stderr, never stdout
    (ctx.workdir / "out.csv").write_text(...)  # staging; committed atomically

def _hashed_parameters(args, params):
    # EVERY flag that affects the output must be folded in here.
    return {**params, "my_flag": args.my_flag}

TOOL = Tool(name="tcat-verb", prefix="verb", help="one line",
            run=_run, min_inputs=1, hashed_parameters=_hashed_parameters)
main = entry_point(TOOL)
```

That is what a spoke writes. Keep it short: every line the SDK saves is a line a spoke cannot get subtly wrong.

## Changing the conformance checker

`tcat-conform` is the thing that makes "conforms" a fact rather than a claim, so its own tests matter more than most.

**Both fixtures must keep working.** `tests/fixtures/conforming_tool.py` must pass; `tests/fixtures/broken_tool.py` must fail, on each of the five violations it commits. A checker that passes a broken tool is worse than no checker, because it certifies the thing it was supposed to catch.

Adding a check: add it to `conform()`, add a violation to the broken fixture, and add the assertion. If the new rule is a *new contract requirement* rather than a better test of an existing one, `CONTRACT.md` changes too.

Keep it **black-box**. Never import the tool under test. That is what lets a Rust or MATLAB command be checked exactly like a Python one, and importing would quietly make the contract Python-only.

### The mistake that matters

**A parameter that affects the output but is not in the hash.** The cache then returns a stale artifact under an id that looks correct — silently, and forever, and at every institution. Nothing else in this codebase fails as badly. If you add a knob, fold it into `hashed_parameters` and add the two-line test that a changed value changes the id.

Deliberate exception: `design_budget_s` on `tcat-design`. Scoring refuses rather than truncates when the budget runs out, so two budgets that both complete produce byte-identical output and must land on the same id.

## Tests

```bash
pytest                          # default: fast, offline
pytest -m integration           # the worked-example pipeline
tcat-tools check                # every declaration and cross-reference
```

`tests/test_declarations.py` is the one that enforces the properties this repository exists for: prefixes unique, hashing justified, every declared thing saying what it is blocked on, every agent block saying when not to use its tool. It replaced the old `test_stubs_are_honest.py` — the same property, checked on declarations instead of Python stubs, which is a better place for it because a declaration says what is missing to anyone who asks.

Style, following what is already here: test names are sentences, and a docstring says *why the test exists* when the reason is not obvious from the name. `test_a_killed_write_leaves_no_artifact` in `test_store_local.py` is the model — it explains what breaks if the property fails, which is what makes it survivable when someone later wants to "simplify" the store.

## Declaring something unbuilt

Encouraged — an interface agreed now is far cheaper than one retrofitted later, and `status: declared` is a legitimate, useful state. But it must be legible:

```json
{ "status": "declared",
  "blocked_on": "the specific missing file, decision, or person to ask" }
```

`tests/test_declarations.py` enforces this with a minimum length, because "TODO" is not a work item. `tcat-tools roadmap` reads every `blocked_on` in the repository as a work list — which is why a declaration is more useful than a stub: a stub says "not implemented" to whoever runs it, while a declaration says what is missing to anyone who asks, including an agent.

## Provenance

Never write a record by hand. `provenance.build_record` stamps the tool version, git sha, and schema version, and validates against the data standard before writing. Manual logging is the first thing to rot, and a record that is sometimes accurate is worse than none because it invites trust it has not earned.

## Before opening a PR

```
[ ] pytest passes
[ ] tcat-tools check passes
[ ] examples/worked_example.py still runs
[ ] Both conformance fixtures still behave: conforming passes, broken fails
[ ] CHANGELOG.md updated; CONTRACT.md too if the contract itself changed
[ ] Any spoke affected by an interface change is named in the PR
```

## Release checklist

Per the project DMSP:

- `CITATION.cff` version bumped
- release notes written
- tagged release archived to a DOI-minting service
- released datasets reported to DOE OSTI with their repository DOIs
- third-party licenses checked — see the note at the end of [`AFFILIATED-TOOLS.md`](AFFILIATED-TOOLS.md)
