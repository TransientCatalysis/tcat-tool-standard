# Setting up an analysis spoke

Twenty minutes if you are conforming a tool. Two minutes if you are starting a sandbox — which is a perfectly good place to start.

## 1. Decide which way in

| You have | Start from | Effort |
|---|---|---|
| An idea, or code that half works | `sandbox/` | none |
| A working CLI, library, or MATLAB script | `src/.../wrap.py` | hours |
| Nothing yet, and you are writing new code | `src/.../tool.py` | hours |

**Starting in the sandbox is not a lesser option.** Connecting before the interface is obvious means guessing it, and a guessed interface is expensive because it looks finished. The three questions that tell you it is time to connect are at the top of `sandbox/explore.py`.

## 2. Name it

Anything. A spoke is discoverable through its hub declaration, not its name, and nothing joins on it.

```
tcat-fit-cqbax          a wrapper around a specific back-end
prbs-analysis           a lab's analysis code
jsmith-sindy            a student's work
odh-mechanism-tools     a sub-project
```

## 3. Read the declaration you are implementing

```bash
pip install "git+https://github.com/TransientCatalysis/tcat-tool-standard.git"
tcat-tools list
tcat-tools show tcat-fit
```

That printout is the specification: what the tool consumes in what order, what it emits, which parameters are hashed, and — under `FOR AN AGENT` — when it should and should not be used. Read the `do NOT use when` line; it is the half that gets skipped and it is the half that prevents your tool being applied to the wrong data.

If the declaration is wrong or missing something, **say so before you build to it.** An interface argued about before anyone writes code is the cheapest kind of argument, and right now none of these has an implementation to break.

## 4. Keep the science out of the shell

Put the actual work in a module that imports nothing from the SDK, like `science.py`. The contract belongs in a thin shell around it.

This is worth doing even if it feels like ceremony. Science that can only run through a CLI cannot be called from a notebook, cannot be unit-tested without a store, and cannot be reused by the next tool. If a `RunContext` or an artifact id turns up in your solver, the shell has leaked.

## 5. Get the hashed parameters right

The one mistake that matters.

**Every flag that changes the output must enter the artifact id.** One that does not makes the cache serve a stale artifact under an id that looks correct — silently, forever, at every institution. Nothing else here fails as badly, because nothing else fails without an error.

The hub's declaration lists which parameters are hashed and, for any exception, why. Match it. If you add a flag the declaration does not have, add it there too — in the same PR, so the two cannot drift.

The legitimate exceptions are narrow: a parameter that genuinely cannot affect the output (verbosity), or one where two calls differing only in it are the *same computation* (`--resume-from`).

## 6. Check conformance

```bash
pip install -e .
tcat-conform tcat-fit-example --as tcat-fit
```

Black-box: it runs your command and inspects behaviour. It never imports your code, so a Rust or MATLAB implementation is checked exactly like a Python one — the SDK is a convenience, not the contract.

Read the failures; each says what breaks if the rule is not obeyed, not just that it was not.

## 7. Turn on CI

`.github/workflows/conform.yml` runs `tcat-conform` on every push. Make it a **required status check**, or "conforms to the contract" is a claim rather than a fact. The `TransientCatalysis` org is on the **Team plan**, so this works on private repositories.

## 8. Declare yourself in the hub

Open a PR against [`tcat-tool-standard`](https://github.com/TransientCatalysis/tcat-tool-standard) adding an entry to the tool's `implementations`:

```json
{
  "spoke": "my-spoke",
  "repository": "https://github.com/TransientCatalysis/my-spoke",
  "language": "python",
  "install": "pip install git+https://github.com/TransientCatalysis/my-spoke",
  "status": "conforming",
  "uses_sdk": true
}
```

`status` is `sandbox`, `wrapping`, or `conforming`. **The honest one is always right** — a spoke declared `conforming` that is not will be discovered by someone building a pipeline on it, which is a worse moment than now.

Two spokes implementing the same tool is fine. The tool version is hashed, so their outputs stay distinguishable.

## 9. If you need a new capability name

Model names, criterion names, interpolation rules, converter names — anything whose **value gets hashed into an artifact id** — belong to the hub, in `declarations/capabilities/`.

Not bureaucracy. `--param model=lh-two-site` becomes part of an artifact's identity, so two spokes independently minting one name for different procedures makes two computations collide on a single id, and the store serves the wrong bytes with **no error anywhere**. A small PR prevents an unfixable class of bug.

Add the entry with `status: declared` and a `blocked_on` line while you build, then flip it to `available`.

---

## Checklist

```
[ ] Route chosen: sandbox, wrapping, or greenfield
[ ] Read `tcat-tools show <tool>`, including the do-NOT-use-when line
[ ] Disagreements with the declaration raised BEFORE building to it
[ ] Science in a module that imports nothing from the SDK
[ ] Every output-affecting flag is hashed; exceptions justified in the declaration
[ ] tcat-conform passes
[ ] CI runs tcat-conform as a required status check
[ ] Declared in the hub, with an honest status
[ ] Any new capability name added to the hub's registries
[ ] LICENSE and CITATION.cff filled in
```

## Getting help

If a conformance failure is unclear, that is worth an issue on the hub. A checker nobody can read gets worked around, and then the gate stops meaning anything.
