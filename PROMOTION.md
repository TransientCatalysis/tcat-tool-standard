# Promotion: how code gets into the analysis hub

Two zones, one gate.

## The spiking zone is unconstrained

Forks, scratch branches, notebooks, no review, no CI. Let agents thrash. Nothing
in this repository's process should slow down the part of the work where you do
not yet know what you are building.

The one rule that applies everywhere: **every run writes a provenance record,
regardless of zone.** An exploratory run whose provenance was not recorded cannot
later be turned into a result, and the moment you find something interesting is
the moment you need to know exactly how you got it.

## Promotion into the hub is the single expensive gate

Making it the only expensive gate is the point. A process with three medium gates
gets routed around; a process with one real gate and a free playground does not.

A promoted contribution arrives as a **small documented tool with a declared
interface**:

1. **What dataset shape it consumes** — as a `measurement_type` and the channels it
   requires, not "a CSV like the one Rob sent".
2. **What artifact it emits** — which schema the output validates against.
3. **A runnable example against a real pinned dataset.** Not synthetic, once real
   data exists. Synthetic data validates plumbing and proves nothing about the
   science.
4. **The contract, obeyed.** Use `tcat_analysis.contract.Tool`; do not hand-roll
   argument parsing, id computation, or the commit. The contract exists so a new
   tool cannot get those subtly wrong in its own private way.
5. **Tests.** At minimum: the id is deterministic, and a changed parameter changes
   the id. Both are one-liners and both catch real breakage.
6. **An honest docstring.** If it only works for one modality, or assumes a
   particular export format, say so at the top.

### What blocks promotion

- **A `git_sha` of `dirty` in the example's provenance.** A result whose code
  cannot be recovered is a result nobody else can reproduce.
- **stdout carrying anything but the artifact id.** One stray `print` in a solver
  breaks every pipeline downstream. `ctx.log` goes to stderr; use it.
- **A parameter that affects the output but is not in the hash.** This is the
  worst available failure: the cache returns a stale artifact under an id that
  looks correct, silently, forever. If you add a knob, fold it into
  `hashed_parameters`.
- **Writing into the store directly instead of into `ctx.workdir`.** It defeats
  the atomic commit, which is what stops a killed solver from poisoning the cache.

## Sensor models clear a higher bar

Everything downstream depends on calibration code, so it gets a tighter gate than
a fitting tool.

1. **Reviewed by whoever owns the instrument.** Not by whoever is available. The
   MS sensor model is Rioux's lab's to approve; the XAS model is Frenkel's.
2. **Never silently applied to existing artifacts.** A calibration change produces
   new artifacts with new ids. It does not mutate old ones — which is why
   `calibration_id` is content-addressed rather than a hand-written label that
   could be edited in place.
3. **Calibration uncertainty must propagate.** Dropping it makes every derived
   trace look more certain than it is, and the loss is invisible downstream.
4. **Background subtraction and reference selection stay separate.** They are
   transformations with their own artifacts, not preprocessing folded into the
   sensor model. Fold them in and a later revision cannot be traced to the traces
   it affected.
5. **State the range of validity.** A sensitivity factor determined over one
   concentration range and applied outside it is a judgement call that should be
   visible in the record, not a silent extrapolation.

Before promoting a sensor model, run `tcat-provenance --in <derived> --format tree
--params` on a real example and read it. If the printout does not let a reviewer
see which calibration was applied and under what interpolation rule, it is not
ready.

## Deprecating a tool

Content addressing means old artifacts stay valid and stay explainable — their
provenance names a tool version that no longer exists, which is correct and
sufficient. So deprecation is:

1. Stop calling it.
2. Leave the code and the version in place, or note the removal in `CHANGELOG.md`.
3. **Never delete or edit the artifacts it produced.** Their ids are how published
   results are traced.

## Checklist

```
[ ] Uses tcat_analysis.contract.Tool
[ ] stdout is exactly one artifact id
[ ] Every output-affecting parameter is in hashed_parameters
[ ] Writes only into ctx.workdir
[ ] Emits a validated artifact, or refuses to emit
[ ] Test: id is deterministic
[ ] Test: a changed parameter changes the id
[ ] Runnable example, provenance not 'dirty'
[ ] Docstring states the modality and any assumed export format
[ ] Sensor model only: instrument owner has reviewed it
```
