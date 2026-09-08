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
- cold, the four demonstration notebooks measured **7 s, 5 min, 40 min and
  44 min** on 2026-09-08, and the axial reproduction behind them cost days of
  compute that were run once, unattended;
- and the notebooks it points at **already exist, executed, with their outputs
  committed.** Another notebook re-running them would be a slower copy.

So this is a reading guide. Everything is in
[`tcat-analysis-coox/examples/`](https://github.com/TransientCatalysis/tcat-analysis-coox/tree/main/examples):
**five committed notebooks, and four builders whose executed output is
deliberately absent** — and the reasons the four are absent are not the same
reason, which turns out to be the most useful thing in this part.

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

## The five notebooks, and the one distinction to read them by

**They divide by REACTOR MODEL, and that division is also the division between
"read this to learn the tools" and "quote this number".** Get that wrong and
everything else in the directory is misleading.

Four of them use the **differential (gradientless)** reactor: the fast model,
and the inaccurate one. Each runs in minutes, so the subject can be *what each
tool takes, returns and refuses* rather than what the rate constants are.

| | notebook | what it is for |
|---|---|---|
| 1 | [`01_ingest.ipynb`](https://github.com/TransientCatalysis/tcat-analysis-coox/blob/main/examples/01_ingest.ipynb) | Workbook → raw counts → calibrated channel. Part 1's notebook with the toys removed: real ingest, the real four-stage calibration and its bit-exact regression, and the CO₂ clamp measured rather than described. |
| 2 | [`02_solve.ipynb`](https://github.com/TransientCatalysis/tcat-analysis-coox/blob/main/examples/02_solve.ipynb) | The forward model at a **fixed** parameter vector, so the only variable is the solver — three of them, and the difference between *converged* and *right*. Nothing is fitted. |
| 3 | [`03_fit.ipynb`](https://github.com/TransientCatalysis/tcat-analysis-coox/blob/main/examples/03_fit.ipynb) | What `tcat-fit` returns, and the much harder question of what may be claimed about it: a fit can be certified, converged, and still the wrong optimum. |
| 4 | [`04_design.ipynb`](https://github.com/TransientCatalysis/tcat-analysis-coox/blob/main/examples/04_design.ipynb) | Which experiment to run next, for which question, and what the criterion refuses to promise. It opens on a joint fit with 17 free parameters and **rank 2** — which is the condition under which designing the next run is worth the trouble. |

The fifth models the bed:

| | notebook | what it is for |
|---|---|---|
| — | [`psu_reproduction.ipynb`](https://github.com/TransientCatalysis/tcat-analysis-coox/blob/main/examples/psu_reproduction.ipynb) | PSU's published fit reproduced from identical inputs — **constants *and* intervals** — on the axially dispersed bed. Milestone M3 is stated against this, and **numbers anybody intends to quote come from here.** |

**Why four and not one, since it was one until recently.** The monolith was 82
cells, and a change to any section cost a re-run of all of it: a prose fix in
the clamp section re-ran ingest, calibration, five fits, a joint fit, two designs
and a discrimination study — 2.5–3 hours, four times over. The split works
because the store is **content-addressed**: each notebook re-derives its inputs
through the same tool calls and gets cache hits, so none hard-codes an id from
another and each is independently runnable. Notebook 4 takes notebook 3's joint
fit as a cache hit, measured.

That is worth pausing on, because it is parts 1–2 paying off in a way that was
not the point at the time. The content-addressed store was built so an artifact
id would mean one computation. It turns out to be the right **seam between
documents** as well — and nothing else in the framework exploits that yet.

## Four builders have no committed notebook, for two different reasons

Do not skip this. The reasons are the lesson, and they are not interchangeable.

**Three are withheld as unvouched-for.** The axially-dispersed bed, the two beds
compared with the estimability work, and the simultaneous collocation
transcription have builders in `tcat-analysis-coox/examples/` and no committed
output:

| Builder | What it produces |
|---|---|
| `build_axial_notebook.py` | The axially-dispersed packed bed. The gradientless treatment assumes a well-mixed reactor; the published PSU fit assumes a bed. A rate constant is not portable between the two. |
| `build_bed_comparison.py` | The two reactor treatments side by side, plus which parameters this experiment can actually determine — the Yao/McAuley ranking and the Wu/McAuley/Harris subset criterion. |
| `build_simultaneous_notebook.py` | The same bed equations transcribed as one NLP over states *and* constants, rather than marched. Same physics, different numerics. |

A committed notebook is read as a result, and these have not earned that: the
paths are recent, the derivative audit that reworked the solver post-dates some
of what they contain, and nobody has gone through their numbers and stood behind
them. That is exactly a `sandbox`/`working` record — real work, actively
pursued, not yet vouched for by a named human. Publishing them anyway, in a
repository whose whole argument is that maturity should be stated rather than
assumed, would make the framework's own language a lie the first time it cost
anything.

So the recipes are public, the unvouched-for numbers are not, and when somebody
signs their name to them — the `reviewed` rung — three lines come out of a
`.gitignore` and they land.

**The fourth is different: `build_notebook.py` is SUPERSEDED, not withheld.** It
is the 82-cell monolith the four demonstration notebooks were split out of. Its
numbers were not doubted; its structure was the problem, and its last execution
predated its own builder by two days — which is precisely the prose-and-numbers
drift the claim register exists to make impossible, so committing it was not an
option either. The builder stays because a builder is the recipe.

Two words for two situations, and a project that uses one word for both cannot
tell you which it is in.

Run any of them locally if you are working on that analysis. Start with
`examples/AXIAL-NOTEBOOK-RUNBOOK.md`, which carries the cache traps and the
runtimes; several take tens of minutes and one needs a fresh store.

## Read the caveats too — they are the point

The five committed notebooks are re-executed whenever the stack under them
changes; all five were re-executed together on 2026-09-08, against one store,
from one commit, and each prints the sha and version that produced it. The three
withheld ones are withheld precisely because theirs were not.

That distinction is the thing to take away, and the example is worth following
carefully **because the first version of this page got it wrong.**

A derivative audit found the automatic-differentiation Jacobian **270–660% wrong
on the soft directions** at a real optimum, fabricating linearized half-widths
two orders of magnitude too tight. This page then said: *the optima were
unaffected — the primal is exact, so constants and R² stood.* That was true of
the axial path and **false of the gradientless one**, which is the path most of
these numbers came from. Its integrator spends a fixed Newton budget per step
with no convergence loop, and at the constants these campaigns fit it was not
converging: worst residuals of **9.06 / 3.8e-2 / 1.33 / 8.45 / 5.4e-11** at the
five temperatures, against an admissibility threshold of 1e-6. Four of five
published temperatures rested on trajectories that do not solve the model.

And an unconverged trajectory can fit the data **better** than any solution of
the equations, so an optimiser that is not told otherwise hunts for one: at
186 °C the unconverged point's residual sum sat **11.8% below** the converged one
at the same constants. So the optima moved too. The fix made the Newton budget
part of the solver's hashed name and made the convergence certificate a **gate**
rather than a recorded number.

Two lessons, and the second is the one this page is an instance of:

- **Never generalise "the primal is exact" from one code path to another.** Read
  that path's own certificate. The axial bed's golden certificates are 1e-16; the
  gradientless path had no gate at all until somebody looked.
- **A document that states its provenance can be corrected; one that does not,
  cannot.** The claim above was wrong for a month. What made it fixable was that
  every number under it named the version that produced it — so the blast radius
  was answerable, which is the entire argument of parts 1–3.

The alternative is a directory of notebooks where some numbers are stale and
nobody can say which. That is the normal state of a computational project, and it
is what all the apparatus in parts 1–3 exists to avoid.

Three more caveats worth carrying:

- **Every interval this tree reports is conditional**, and until recently no field
  said so. Each rests on fixed upstream numbers — the calibration stages, the bed
  geometry, the reconstructed inlet, a borrowed site density. The
  marginalized-Laplace bracket now measures what that costs: on the real
  gradientless joint fit, marginalising the MS calibration chain widens intervals
  by **≤7%**. The axial nuisance set is still unmeasured.
- **A committed notebook is not automatically a `reviewed` one.**
  `psu_reproduction.ipynb` is committed at **`working`**, and its opening cell
  says why: the expensive chain results it reads were minted across five tool
  versions, and **49 of 69 of them rest on a version carrying an entry in
  `tcat-index`'s `defects.yml`**. Re-minting is 1–3 h *per temperature*. What
  survives a version change is the geometry — which constants the data
  determines, why the two reactor models disagree by decades while agreeing about
  which directions are flat — which is why those are its numbered findings and a
  specific rate constant from a specific cell is not. Publishing it at the honest
  rung beats both alternatives: withholding a document nobody can then read, and
  implying a rung it has not reached.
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
| **"Withheld" and "superseded" are different states** | and a project with one word for both cannot tell you which it is in |

## Where to go from here

- **Learning the tools?** Read the four demonstration notebooks in order —
  `01_ingest`, `02_solve`, `03_fit`, `04_design`. They are the fast reactor on
  purpose, so they are about interfaces rather than about rate constants.
- **Need a number you can quote?** `psu_reproduction.ipynb`, and read its
  opening cell before its tables.
- **Working on the CO-oxidation analysis?** `tcat-analysis-coox/README.md`, then
  `MEETING-2026-09-DISCUSSION.md` for the open questions and the evidence behind
  each.
- **Making your own spoke?** Back to [part 3](tutorial_03_make_a_spoke.ipynb), then
  the template's `START-HERE.md`.
- **Hit a rule and want to know why it exists?** `STANDARD.md` or `CONTRACT.md`.
  Every rule states the failure it prevents.

---

*Part 4 of 4. Parts 1–3 are notebooks in this directory and run on synthetic data.*
