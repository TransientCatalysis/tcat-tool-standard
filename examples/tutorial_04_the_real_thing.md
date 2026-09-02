# How this works, part 4: the real thing

**Before this:** [part 1](tutorial_01_the_pipeline.ipynb) (what the pipeline
does), [part 2](tutorial_02_the_shape.ipynb) (why it is shaped that way),
[part 3](tutorial_03_make_a_spoke.ipynb) (make one).

---

## Why this part is not a notebook

Parts 1–3 run on your laptop in twenty minutes on synthetic data. This one cannot,
and pretending otherwise would waste your afternoon:

- it needs **`tcat-data-psu-coox`**, which holds unreleased PSU data and is
  private to the org;
- the fits take **six to twelve minutes each**, some of them hours;
- and the notebooks it points at **already exist, executed, with their outputs
  committed.** A fifth notebook re-running them would be a slower copy.

So this is a reading guide. The artifacts are in
[`tcat-analysis-coox/examples/`](https://github.com/TransientCatalysis/tcat-analysis-coox/tree/main/examples).
Read them in the order below; each assumes the one before it.

---

## What changes when the data is real

Everything in parts 1–3 stays true. What arrives on top is that **real data is
not clean, and the framework's job is to make that visible rather than to hide
it.** Three things the PSU corpus turned up, each of which became a schema
feature:

**The instrument does not record what you think it records.** The canonical layer
here is **raw ion counts**, not the mole fractions the workbook exports. The
four-stage sensor model between them — cracking deconvolution, pressure
normalisation, a CO-tracking baseline, a linear sensitivity — is applied by
`tcat-calibrate` and verified by re-deriving the workbook's own numbers:
**130,537 of 130,560 values bit-identical across 26 runs**, 23 within one unit in
the last place, none worse. Bit precision rather than a tolerance, because a
wrong cracking fraction or a stage applied in the wrong order produces
differences orders of magnitude larger — there is nowhere for one to hide.

**A recorded number may be a bound rather than a measurement.** 18.4% of the CO₂
channel is a **clamp at zero** applied upstream, and once written to a CSV it is
indistinguishable from a real observation — so a least-squares fit treats every
one of them as exact. Channels now carry a `censoring` block, and whether the
clamp is applied is a hashed parameter. The measured cost: about a factor of two
in median interval width, and one identifiable constant out of forty.

**The workbook declares one number and applies another.** `CO→O` appears as
0.005905 in a parameter cell and 0.0106 hard-coded in 32,711 of 32,737 formula
rows. The chain is read from the **formulas**, and the declared value is
preserved under `declared_unused` for PSU to rule on rather than silently
transcribed.

None of those three were anticipated. They were found by reading the raw layer,
and each is now something the schema can express — which is the actual argument
for having a schema.

---

## The four notebooks, in order

### 1. `prbs_co_oxidation_from_raw.ipynb` — the pipeline, end to end

Workbook → raw counts → calibrated mole fractions → fitted mechanism, on the real
B27 campaign. This is part 1's notebook with the toys removed.

**Read it for:** what a real `tcat-ingest` does, the four-stage calibration and
its bit-exact regression, and a fit that compares two competing mechanisms and
ranks them.

### 2. `prbs_co_oxidation_axial.ipynb` — the reactor is part of the hypothesis

The gradientless treatment assumes a well-mixed reactor. PSU's published fit
assumes an **axially-dispersed packed bed**. A rate constant is not portable
between the two, so the project's reproduction milestone could not be evaluated
until this existed.

**Read it for:** how a modelling choice becomes a hashed `reactor` block on a
model-spec rather than a fork of the tool — and for the section titled *"Are the
derivatives right?"*, which is the most instructive thing in the repository. It
audits automatic differentiation against finite differences at a real optimum and
finds the AD Jacobian **270–660% wrong on the soft directions**, fabricating
linearized half-widths two orders of magnitude too tight.

That audit is why the solver was reworked and why every fit now certifies its own
derivatives before minting an interval.

### 3. `bed_comparison.ipynb` — which bed, and what it costs

The two reactor treatments side by side, and the estimability work: **which
parameters this experiment can actually determine**, by the published
Yao/McAuley ranking and the Wu/McAuley/Harris subset criterion.

**Read it for:** the difference between *"the criterion kept 13 of 18
parameters"* and *"the covariance could form two determined directions."* Those
are different questions, and an identifiability claim is stated in terms of the
second.

### 4. `prbs_co_oxidation_simultaneous.ipynb` — the same equations, one NLP

The bed transcribed as a simultaneous collocation problem over states *and*
constants, rather than marched. Same physics, different numerics.

**Read it for:** what it means for two solvers to be *different computations by
construction* — the solver name is hashed, so their artifacts never collide, and
comparing them is an experiment rather than a conflict.

---

## Read the caveats too — they are the point

Some numbers in notebooks 1 and 2 are **known to be stale**, and this is worth
dwelling on rather than skipping.

The derivative rework landed *after* those notebooks were executed. Their
**optima are unaffected** — the primal is exact, so the rate constants and R²
stand. Their **interval products are not**: every stderr, covariance,
`identifiable` flag and ensemble in their outputs came from the tangents that
audit found wrong.

Notice what just happened. Somebody can tell you *exactly which numbers in a
committed artifact are no longer trustworthy, and exactly why* — eighteen months
from now, without having been in the room. That is not an embarrassment; it is
the framework doing the only thing it was built to do.

The alternative is a directory of notebooks where some numbers are stale and
nobody can say which.

Two more caveats worth carrying:

- **Every interval this tree reports is conditional**, and until recently no field
  said so. Each rests on fixed upstream numbers — the calibration stages, the bed
  geometry, the reconstructed inlet, a borrowed site density. The
  marginalized-Laplace bracket now measures what that costs: on the real
  gradientless joint fit, marginalising the MS calibration chain widens intervals
  by **≤7%**. The axial nuisance set is still unmeasured.
- **`superseded` does not mean deleted.** When these notebooks are re-minted, the
  old artifacts keep their ids and keep meaning what they meant. Anything that
  cited them still resolves.

---

## What to take from it

| | |
|---|---|
| **Real data breaks assumptions you did not know you had made** | and the schema's job is to let you say so afterwards |
| **The canonical layer is further upstream than you think** | counts, not the numbers the vendor software hands you |
| **A number can be a bound rather than a measurement** | and nothing downstream can tell unless the record says |
| **Knowing which of your numbers are stale is the deliverable** | not a sign something went wrong |

## Where to go from here

- **Working on the CO-oxidation analysis?** `tcat-analysis-coox/README.md`, then
  `MEETING-2026-09-DISCUSSION.md` for the open questions and the evidence behind
  each.
- **Making your own spoke?** Back to [part 3](tutorial_03_make_a_spoke.ipynb), then
  the template's `START-HERE.md`.
- **Hit a rule and want to know why it exists?** `STANDARD.md` or `CONTRACT.md`.
  Every rule states the failure it prevents.

---

*Part 4 of 4. Parts 1–3 are notebooks in this directory and run on synthetic data.*
