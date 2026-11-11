# [SPOKE NAME] — a tcat analysis spoke

> **This is a template.** Create your repository from it, work through [`SPOKE-SETUP.md`](SPOKE-SETUP.md), and replace this file.

**An analysis spoke is where code actually gets developed.** The [analysis hub](https://github.com/TransientCatalysis/tcat-tool-standard) declares what a tool must do; a spoke does it.

That split is the same one the data side uses: the data hub says what a valid dataset is and data lives in data spokes; the analysis hub says what a valid tool is and code lives in analysis spokes. Neither hub holds the thing it contracts about, because a hub that accumulated implementations would become the place everyone edits — and then it stops being stable enough for three institutions to build against, which is the only thing a hub is for.

---

## Three ways in, all legitimate

You do not have to start from a conforming CLI. Most useful code does not.

### 1. Sandbox — code that is not connected yet

Write whatever you want, however you want. No CLI, no contract, no review. `sandbox/` in this template is exactly that, and it stays useful indefinitely: a notebook that reveals a method works is worth more than a conforming tool that does the wrong thing.

Declare it in the hub as `status: sandbox` so it is discoverable, and connect it when the interface is obvious rather than guessing early.

```bash
tcat-tools capabilities models    # see what is declared and what implements it
```

### 2. Wrapping — an existing tool adapted to fit

You have a working CLI, library, or MATLAB script. Write a thin adapter that presents the declared interface and delegates. `src/tcat_spoke_example/wrap.py` shows the shape.

This is usually the fastest route to something the pipeline can use, and it is how `pounce`, `discopt`, and `circx` are expected to arrive. The wrapper carries the contract obligations — one artifact id on stdout, deterministic ids, atomic commit — and the wrapped tool carries the science.

### 3. Greenfield — built to the shape from the start

A new tool written against the contract. `src/tcat_spoke_example/tool.py` shows it: roughly forty lines, because the SDK handles argument parsing, id hashing, the cache check, atomic commit, and provenance.

Cheapest if you are writing new code anyway. Not worth restructuring existing code to reach.

## The contract, in one paragraph

A tool conforms if it prints **exactly one artifact id on stdout and nothing else**, sends progress to stderr, computes **deterministic ids** over its hashed parameters, supports **`--dry-run`** (compute the id, do no work), commits **atomically**, and writes a **provenance record**. That is the whole thing. Read [`CONTRACT.md`](https://github.com/TransientCatalysis/tcat-tool-standard/blob/main/CONTRACT.md) for the reasoning behind each clause.

Check it mechanically:

```bash
tcat-conform my-tool --as tcat-fit
```

The checker is black-box. It runs your command and inspects behaviour — exit codes, stdout versus stderr, whether two identical calls agree. It never imports your code, so **a Rust or MATLAB implementation is checked exactly like a Python one.** The SDK is a convenience, not the contract.

## What is in this template

```
src/tcat_spoke_example/
  tool.py      greenfield: a conforming tool on the SDK, ~40 lines
  wrap.py      wrapping: an adapter around an existing command
  science.py   the actual work, with no contract awareness at all
sandbox/
  explore.py   unconnected code, kept deliberately
tests/
  test_conformance.py   asserts `tcat-conform` passes -- the test that matters
  test_science.py       tests the science, independent of the contract
```

`science.py` importing nothing from the SDK is the point of the layout. The science should be testable, reusable, and callable from a notebook without any contract machinery in the way; the contract lives in a thin shell around it. If you find yourself passing a `RunContext` into a solver, the shell has leaked.

## Declaring yourself in the hub

A spoke is discoverable only if the hub knows about it. Open a PR against [`tcat-tool-standard`](https://github.com/TransientCatalysis/tcat-tool-standard) adding your entry:

```json
"implementations": [
  {
    "spoke": "my-spoke",
    "repository": "https://github.com/TransientCatalysis/my-spoke",
    "language": "python",
    "install": "pip install git+https://github.com/TransientCatalysis/my-spoke",
    "status": "conforming",
    "uses_sdk": true
  }
]
```

`status` is `sandbox`, `wrapping`, or `conforming`, and the honest one is always the right one. **Two spokes may implement the same declared tool** — that is fine and sometimes desirable, since the tool version is hashed and their outputs stay distinguishable.

## What the hub owns, and why you cannot just pick a name

Anything whose **value gets hashed into an artifact id** belongs to the hub: model names, criterion names, interpolation rules, converter names. `--param model=lh-two-site` becomes part of an artifact's identity, so if two spokes independently mint one name for different procedures, two computations collide on a single id and the store starts serving the wrong bytes with **no error anywhere**.

So adding a name is a PR against the hub's `declarations/capabilities/`. It is a small PR, and it is the one piece of process here that is not optional.

## Licensing

MIT for code, CC-BY-4.0 for documentation, per the project DMSP. If you are wrapping something under a different license, say so in your README and in your hub declaration — third-party license incompatibility is a named reason the DMSP allows for deviating from open release, and it is much better found now than at submission.
