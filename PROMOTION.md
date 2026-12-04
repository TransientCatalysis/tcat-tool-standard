# How code gets connected

Two zones, one gate — and the gate moved.

In the first draft of this project, promotion meant getting code *into the analysis hub*. It no longer does: the hub holds no implementations. Promotion now means **declaring an interface in the hub and pointing it at a spoke that conforms.** The code stays where it was written.

That is a smaller, cheaper gate, and it is deliberately the only one.

---

## The spiking zone is unconstrained

Forks, scratch branches, notebooks, a `sandbox/` directory in your own spoke. No CLI, no contract, no review, no CI. Let agents thrash.

**Starting here is not a lesser option.** Connecting before the interface is obvious means guessing it, and a guessed interface is expensive precisely because it looks finished. A notebook that reveals a method works is worth more than a conforming tool that does the wrong thing.

The one rule that applies everywhere: **if you run something you might later cite, write a provenance record.** The moment you find something interesting is the moment you need to know exactly how you got it, and reconstructing it afterwards does not work.

## Develop disconnected. The store is a shared resource too.

The spiking zone above is about not guessing an *interface* too early. This is
the other half, and it is the one that quietly costs people work: **while you are
developing, do not fill a shared store and a shared registry with results you do
not believe.**

Nobody sets out to. It happens because a fit that runs is a fit you run again,
and the artifacts accumulate — and later, when somebody asks which of forty
results in the registry were made by the version with the bug in it, the honest
answer is nobody knows.

Four levels, and you should be at 0 or 1 far longer than feels natural:

| | Where you are | What it mints |
|---|---|---|
| **0** | `sandbox/` — not wired to any CLI | nothing at all |
| **1** | conforming tool, scratch store (`--store /tmp/…`) | artifacts nobody else sees |
| **2** | conforming tool, shared store, **uncommitted code** | ephemeral only — automatic, see below |
| **3** | conforming tool, shared store, committed code | durable, registrable |

**Level 2 is enforced, not advised.** A dirty working tree can only mint
`ephemeral` artifacts. The tool says so and carries on:

```
tcat-fit: working tree is dirty, so this artifact is EPHEMERAL rather than durable.
  Its provenance would record git_sha 'dirty' -- the code behind it could not be
  recovered -- so it must not enter a registry or sync between institutions.
  It is still written and still cached; commit and re-run to mint a durable one.
```

That connects two rules that already existed and were never joined: `git_sha:
dirty` disqualifies a result, and ephemeral artifacts are never registered and
never synced. So uncommitted code cannot reach a shared registry, and **nobody
has to remember anything** — which matters, because this has to hold for students
and for agents, and neither will read a convention.

It downgrades rather than refuses on purpose. You are supposed to run tools while
developing; blocking that breaks the loop this exists to protect. You keep the
artifact and the caching. What you lose is the ability to register or promote it,
which you should not have wanted yet.

Uncommitted code includes a NEW module: an untracked `*.py` file under the
package counts as dirty, because it ran and the commit does not contain it.

A package without git metadata reads the commit its install recorded: a
`git+https://...@<sha>` install records it under PEP 610, and a wheel built by the
`setup.py` build hook carries `_tcat_build.json` (the commit, and whether the
package was dirty when it was built). With neither it reports `unknown` and, since
contract 0.7.0, is downgraded like `dirty`: code whose commit cannot be named is as
unrecoverable as uncommitted code.

### Level 2 is per SESSION, not per tree

The four levels above describe one worker. Two agents in one working copy is now
the normal case, and it breaks level 2 in a way discipline cannot fix: **the
version is a property of the TREE and the work is a property of a SESSION.**
`tool_version` is hashed, so one session's commit landing mid-run re-hashes
everything the other session mints from that moment on. Measured: a half-hour
notebook build came out 30 artifacts at one version and 1 at another, inside a
single provenance chain, with nothing in the record saying so. Separately, four
notebooks were built against three different source states all stamped with the
same version number, because nothing compares two consecutive builds.

So take a worktree, one per session, and name the store after it:

```bash
git worktree add ../wt/my-chain <commit>       # pinned; your source cannot move
export TCAT_STORE=~/tcat-stores/my-chain       # and neither can your store
```

That is the only measure here that PREVENTS the fork. Everything else detects
it: a source fingerprint taken at the start of a build and re-checked before the
exhibit is written turns a silent corruption into a loud refusal, and a refusal
to start while `tcat-spoke fingerprint --check` fails catches a spoke whose
version does not describe its own source. Detection is worth having — it is the
difference between finding out now and quoting it at a meeting — but it is the
fallback, and a session that is deliberately holding uncommitted work is exactly
the session that cannot use the fix.

One asymmetry worth knowing before you edit: **a dirty analysis HUB blocks every
spoke.** `git_sha()` reads the hub's tree, so an edit anywhere in it — a
docstring included — refuses notebook builds in spokes that do not depend on
what you changed. Hub edits belong in their own session, landed as a commit
before spoke work resumes. (The converse is a gap, not a feature: `git_sha()`
cannot see the SPOKE at all, so a spoke running edited source still stamps
`durable` on the strength of the hub being clean. Closing that is owed.)

### While you iterate, change the store

A fresh `--store` gives you isolation from your own earlier results immediately,
for free, without invalidating anybody else's cache. Since contract 0.2.0 the
identity digest already distinguishes your edited tree from a colleague's, so a
version bump adds nothing to that -- and the version now means one thing, the
CONTRACT, bumped only when the invocable surface changes.
`org-profile/COLLABORATION.md` §5 has the patch/minor/major rule for that case.

## Declaring a sandbox

Even unconnected code should be discoverable, so nobody duplicates it:

```json
"implementations": [
  { "spoke": "jsmith-sindy", "status": "sandbox",
    "notes": "Derivative-estimator experiments on the legacy PRBS trace. Not wired to the CLI shape." }
]
```

`tcat-tools capabilities models` then shows it. That is the whole obligation.

## When to connect

When you can answer three questions without hedging:

1. **What does it consume?** A document kind and a layer, not "a CSV like the one Rob sent".
2. **What does it emit?** A schema it validates against.
3. **Which parameters change the answer?** Those become the hashed ones.

If any answer is still "it depends", stay in the sandbox. That is the correct place to be.

---

## The gate

A connected contribution is a **declaration in the hub plus a spoke that passes `tcat-conform`.**

### In the hub (a small PR)

```
[ ] A tool declaration, or an entry added to an existing tool's `implementations`
[ ] Any new capability name added to declarations/capabilities/ (see below)
[ ] `tcat-tools check` passes
[ ] The agent block says when NOT to use the tool, and what it costs
```

### In the spoke

```
[ ] tcat-conform passes, and its CI runs it as a required status check
[ ] Every output-affecting parameter is hashed, matching the declaration
[ ] Writes only into its working directory
[ ] Emits an artifact that validates, or refuses to emit
[ ] A runnable example against a real pinned dataset -- once real data exists
[ ] An honest docstring: which modality, which assumed export format
```

### The status must be honest

`sandbox`, `wrapping`, or `conforming`. A spoke declared `conforming` that is not will be discovered by someone building a pipeline on it, which is a worse moment than now.

---

## What blocks connection

**A parameter that affects the output but is not hashed.** The cache then serves a stale artifact under an id that looks correct — silently, forever, at every institution. Nothing else in this design fails as badly, because nothing else fails without an error. `tcat-conform` catches the common case; the declaration is where the choice is reviewable.

**stdout carrying anything but the artifact id.** One stray `print` breaks every pipeline that captures the id. Checked mechanically.

**A `git_sha` of `dirty` in the example's provenance.** A result whose code cannot be recovered is a result nobody else can reproduce.

**Writing into the store directly instead of a working directory.** It defeats the atomic commit, which is what stops a killed solver from poisoning the cache.

**Claiming the bare declared name as your command.** Two installed spokes would fight over `tcat-fit` and which one won would depend on install order. Name it `tcat-fit-<spoke>` and use `tcat-conform --as`.

---

## Capability names are the one non-optional process

Model names, criterion names, interpolation rules, converter names — anything whose **value is hashed into an artifact id** — must be added to `declarations/capabilities/` before a spoke uses it.

Not bureaucracy. `--param model=microkinetic` becomes part of an artifact's identity, so two spokes independently minting one name for different procedures makes two computations collide on a single id, and the store serves the wrong bytes with **no error anywhere**. A small PR prevents an unfixable class of bug.

Add the entry with `status: declared` and a `blocked_on` line while you build; flip it to `available` when it works.

**Renaming or removing a name is breaking.** Every artifact that recorded it must keep meaning what it meant, so entries are append-only in practice: deprecate with a `superseded_by`, never delete.

---

## Sensor models clear a higher bar

Everything downstream depends on calibration code, so it gets a tighter gate than a fitting tool.

1. **Reviewed by whoever owns the instrument.** Not by whoever is available. The MS sensor model is the mass spectrometer's owners' to approve; the XAS model is the beamline group's. The spoke manifest's `contacts` block exists so the reviewer is identifiable.
2. **Never silently applied to existing artifacts.** A calibration change produces new artifacts with new ids; it does not mutate old ones. The data standard enforces a content-addressed `calibration_id` so a hand-written label cannot be edited in place.
3. **Calibration uncertainty must propagate.** Dropping it makes every derived trace look more certain than it is, and the loss is invisible downstream.
4. **Background subtraction and reference selection stay separate**, each with its own cited artifact. Fold either into the sensor model and a later revision cannot be traced to the traces it affected.
5. **State the range of validity.** A sensitivity factor determined over one concentration range and applied outside it is a judgement call that should be visible in the record.

Before connecting a sensor model, run `tcat-provenance --in <derived> --format tree --params` on a real example and read it. If the printout does not let a reviewer see which calibration was applied under which interpolation rule, it is not ready.

---

## Two spokes, one tool

Allowed, and sometimes desirable. The tool's source digest is hashed, so two implementations of the same interface produce distinguishable artifacts, and comparing them against the same data is a legitimate experiment rather than a conflict.

## Deprecating

Content addressing means old artifacts stay valid and stay explainable — their provenance names a tool version that no longer exists, which is correct and sufficient.

1. Set the implementation's `status` to `abandoned` in the hub, with a note.
2. Leave the spoke's code and its released versions in place.
3. **Never delete or edit the artifacts it produced.** Their ids are how published results are traced.
