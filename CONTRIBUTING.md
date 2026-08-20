# Contributing

Read [`PROMOTION.md`](PROMOTION.md) first — it is the actual process. This file covers the mechanics.

## Setup

```bash
pip install -e ".[dev,fit]"
pytest
python -m tcat_analysis.status        # what works and what is a stub
python examples/worked_example.py     # the pipeline, end to end
```

## Where to start, by what you have

| You have | Do this |
|---|---|
| Real instrument exports | Implement a converter in `tcat-data-standard`. It is the single biggest unblocker — nearly every stub here is waiting on one. |
| A fitting method | Register it in `models/__init__.py`, implement the body, emit an `Ensemble`. |
| A design criterion | See `doe/criteria.py`, then [`AFFILIATED-TOOLS.md`](AFFILIATED-TOOLS.md) — `discopt-doe` likely already implements it, so the work is integration. |
| A calibration procedure | `sensors/`. Higher bar; instrument-owner review required. |
| An hour and no data | `models/lh_two_site.py` is the least-blocked thing here: it needs a stiff solver body, not a catalyst down-select, and finishing it turns the worked example's toy fit into a real one. |

## Adding a tool

Use `contract.Tool`. Do not hand-roll argument parsing, id computation, or the commit — the contract exists so a new tool cannot get those subtly wrong in its own way.

```python
from tcat_analysis.contract import Tool, entry_point, RunContext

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

Then add it to `[project.scripts]`.

### The mistake that matters

**A parameter that affects the output but is not in the hash.** The cache then returns a stale artifact under an id that looks correct — silently, and forever, and at every institution. Nothing else in this codebase fails as badly. If you add a knob, fold it into `hashed_parameters` and add the two-line test that a changed value changes the id.

Deliberate exception: `--resume-from` on `tcat-fit`. A fit resumed from a checkpoint and one run straight through are the same computation and must land on the same id.

## Tests

```bash
pytest                          # default: fast, offline
pytest -m integration           # the worked-example pipeline
pytest -m "not slow"            # the default already excludes slow
```

Two tests every new tool needs, both one-liners, both catching real breakage:

```python
def test_id_is_deterministic(...): ...
def test_a_changed_parameter_changes_the_id(...): ...
```

Style, following what is already here: test names are sentences, and a docstring says *why the test exists* when the reason is not obvious from the name. `test_a_killed_write_leaves_no_artifact` in `test_store_local.py` is the model — it explains what breaks if the property fails, which is what makes it survivable when someone later wants to "simplify" the store.

## Adding a stub

Stubs are welcome — an interface agreed now is cheaper than one retrofitted later. But a stub must be legible:

```python
raise NotImplementedError(
    "thing is a stub in tcat-analysis 0.1.0. "
    "Blocked on: <the specific missing file, decision, or person to ask>"
)
```

`tests/test_stubs_are_honest.py` enforces this mechanically, including a minimum length on the reason, because "TODO" is not a work item.

## Provenance

Never write a record by hand. `provenance.build_record` stamps the tool version, git sha, and schema version, and validates against the data standard before writing. Manual logging is the first thing to rot, and a record that is sometimes accurate is worse than none because it invites trust it has not earned.

## Before opening a PR

```
[ ] pytest passes in this repo
[ ] python -m tcat_analysis.status still reflects reality
[ ] examples/worked_example.py still runs
[ ] CHANGELOG.md updated
[ ] PROMOTION.md checklist satisfied, if this is a promotion
```

## Release checklist

Per the project DMSP:

- `CITATION.cff` version bumped
- release notes written
- tagged release archived to a DOI-minting service
- released datasets reported to DOE OSTI with their repository DOIs
- third-party licenses checked — see the note at the end of [`AFFILIATED-TOOLS.md`](AFFILIATED-TOOLS.md)
