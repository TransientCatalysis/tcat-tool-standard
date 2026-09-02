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
- and the notebook it points at **already exists, executed, with its outputs
  committed.** Another notebook re-running it would be a slower copy.

So this is a reading guide. Everything is in
[`tcat-analysis-coox/examples/`](https://github.com/TransientCatalysis/tcat-analysis-coox/tree/main/examples):
one committed notebook, and three builders whose executed output is deliberately
withheld — which turns out to be the most useful thing in this part.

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

## The notebook

### `prbs_co_oxidation_from_raw.ipynb` — the pipeline, end to end

Workbook → raw counts → calibrated mole fractions → fitted mechanism, on the real
B27 campaign. This is part 1's notebook with the toys removed: real ingest, the
real four-stage calibration and its bit-exact regression, and a fit that compares
competing mechanisms and ranks them.

It is the one committed executed notebook in the repository, and that is a
deliberate distinction rather than an accident of what got finished.

## Three more exist, and are deliberately not published

The axially-dispersed bed, the two beds compared with the estimability work, and
the simultaneous collocation transcription all have builders in
`tcat-analysis-coox/examples/` — and their executed notebooks are **not
committed**:

| Builder | What it produces |
|---|---|
| `build_axial_notebook.py` | The axially-dispersed packed bed. The gradientless treatment assumes a well-mixed reactor; the published PSU fit assumes a bed. A rate constant is not portable between the two. |
| `build_bed_comparison.py` | The two reactor treatments side by side, plus which parameters this experiment can actually determine — the Yao/McAuley ranking and the Wu/McAuley/Harris subset criterion. |
| `build_simultaneous_notebook.py` | The same bed equations transcribed as one NLP over states *and* constants, rather than marched. Same physics, different numerics. |

**Why they are withheld is the lesson, so do not skip it.**

A committed notebook is read as a result. These have not earned that yet: the
paths are recent, the derivative audit that reworked the solver post-dates some
of what they contain, and nobody has gone through their numbers and stood behind
them.

That is exactly a `sandbox`/`working` record — real work, actively pursued, not
yet vouched for by a named human. Publishing them anyway, in a repository whose
whole argument is that maturity should be stated rather than assumed, would make
the framework's own language a lie the first time it cost anything.

So: the recipes are public, the unvouched-for numbers are not, and when somebody
is willing to sign their name to them — the `reviewed` rung — three lines come
out of a `.gitignore` and they land.

Run them locally if you are working on that analysis. Start with
`examples/AXIAL-NOTEBOOK-RUNBOOK.md`, which carries the cache traps and the
runtimes; several take tens of minutes and one needs a fresh store.

## Read the caveats too — they are the point

The published notebook is re-executed whenever the stack under it changes, so
its numbers are current. The three withheld ones are withheld precisely because
theirs are not.

That distinction is the thing to take away. A derivative audit found the
automatic-differentiation Jacobian **270–660% wrong on the soft directions** at a
real optimum, fabricating linearized half-widths two orders of magnitude too
tight. The **optima were unaffected** — the primal is exact, so constants and R²
stood — but every stderr, covariance and `identifiable` flag minted before the
fix was contaminated.

Notice what that made possible. Somebody could say *exactly which class of number
was no longer trustworthy, and exactly why* — and then act on it, by re-executing
what could be re-executed and withholding what could not.

The alternative is a directory of notebooks where some numbers are stale and
nobody can say which. That is the normal state of a computational project, and it
is what all the apparatus in parts 1–3 exists to avoid.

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
