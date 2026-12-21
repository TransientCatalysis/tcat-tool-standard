# Candidate analysis spokes

Four existing packages from project-affiliated groups. Under the hub/spoke split, they are not "back-ends to vendor" — they are **candidate analysis spokes**, and the wrapping route in `tcat-tool-spoke-template` exists largely for them.

That reframing matters practically. A back-end implies the hub depends on it, which would mean the hub inherits its install burden, its license, and its release cadence for all three institutions. A spoke implies the opposite: the package stays where it is, keeps its own license and CI, and a thin adapter presents the declared interface. `tcat-tool-standard` never depends on any of them, and `tcat-conform` cannot tell which language they are written in.

So the integration work is: write an adapter, pass `tcat-conform`, add an `implementations` entry to the relevant declaration. Nothing about the hub changes.

Verified against the live repositories on **2026-08-20**, and re-checked on
**2026-08-24** after `discopt-mkm` was published and its author produced a worked fit of real
CO-oxidation PRBS data.

---

## The four

### [`pounce`](https://github.com/jkitchin/pounce) — Kitchin, CMU

Pure-Rust interior-point optimization solver, originally a faithful port of Ipopt and now a family sharing one numerical backbone: NLP (filter line-search IPM plus active-set SQP), conic and quadratic (LP, QP, SOCP, SDP, exponential and power cones), and certified global optima for nonconvex *polynomial* problems via SOS/Lasserre relaxations.

| | |
|---|---|
| Language | Rust, with Python packages on PyPI: `pounce-solver`, `pyomo-pounce` |
| License | EPL-2.0 |
| DOI | [10.5281/zenodo.20387011](https://doi.org/10.5281/zenodo.20387011) |
| Docs | https://kitchingroup.cheme.cmu.edu/pounce/ |

**Where it fits:** the NLP solver under parameter estimation in `tcat-fit`. Two properties matter for us specifically. Pure Rust with no Fortran, HSL, or system BLAS requirement makes it far easier to install on a university cluster and on a facility analysis node than an Ipopt build — dependency friction at three institutions is a real cost, not a footnote. And its post-optimal sensitivity support is directly relevant to `uncertainty/laplace.py`, which needs curvature at the optimum.

### [`discopt`](https://github.com/jkitchin/discopt) — Kitchin, CMU

MINLP solver: spatial branch-and-bound over rigorous convex relaxations, Rust core with Python orchestration, POUNCE-backed AD tape for derivatives.

| | |
|---|---|
| Language | Python over a Rust core; PyPI `discopt` |
| License | EPL-2.0 |
| DOI | [10.5281/zenodo.19762815](https://doi.org/10.5281/zenodo.19762815) |
| Docs | http://kitchingroup.cheme.cmu.edu/discopt/ |
| Plugin | [`discopt-doe`](https://github.com/jkitchin/discopt-doe) — active-learning optimization, classical factorial/mixture designs, model-based D/A/E-optimal design, Fisher information with exact Jacobians, profile likelihood. **EPL-2.0** since December 2026 (read at `90244b0`, 2026-12-21). |
| Plugin | [`discopt-mkm`](https://github.com/jkitchin/discopt-mkm) — **public, MIT**, since 2026-06-27. Microkinetics: mechanism DSL, degree of rate control by implicit AD, mechanism discovery and selection, electrochemistry. See below. |

**Do not `pip install pounce`.** The PyPI name `pounce` is an unrelated file downloader; the solver ships inside `discopt`. `pounce-solver` is the right name if you want it standalone. This is worth stating because installing the wrong one fails confusingly and late.

**Where it fits:** `doe/criteria.py`, and this is the entry that most changes the plan. That module currently registers `d-optimal`, `a-optimal`, `e-optimal`, `eig`, and `max-discrimination` as stubs. `discopt` already advertises *"parameter estimation — weighted-least-squares estimation with exact Fisher-information Jacobians; model-based design of experiments (D/A/E-optimality, identifiability, model discrimination) via the discopt-doe plugin."*

That is not adjacent to what `doe/criteria.py` describes; it is the same list. Three consequences:

1. **MBDoE is much less green-field than the spec assumed.** The spec calls MBDoE "the least developed part of the pathway" and defers it. It should probably be re-scoped as *integration* work against `discopt-doe` rather than implementation.
2. **Identifiability has an existing implementation.** This project's hardest claim is stated in terms of *identifiable* rate constants with uncertainty bounds, which is the hardest thing in the fitting scope to substantiate honestly. `discopt` claiming exact Fisher-information Jacobians is directly load-bearing for it.
3. **Model discrimination too.** `max-discrimination` — the criterion that matches sub-objective 1b and is least served by standard MBDoE tooling — is on their list.

Also potentially relevant later: neural-network and decision-tree embedding as MINLP constraints, and trainable surrogates that emit symbolic weights so a surrogate can be fit *simultaneously* with a physics model. That last one is close to what the graded tool palette is reaching for at its data-driven end.

### [`discopt-mkm`](https://github.com/jkitchin/discopt-mkm) — Kitchin, CMU

Microkinetic modelling plugin for `discopt`. Published 2026-06-27; the one entry here whose availability changed since the last pass.

| | |
|---|---|
| Language | Python (JAX, numpy, scipy, sympy, networkx, pydantic) |
| License | **MIT** |
| Visibility | **Public** |
| Install | `pip install discopt-mkm` (on PyPI since 0.2.0; 0.2.3 current). No DOI yet |
| Packaging | PEP 420 namespace package; installs as `discopt.mkm`, never shadowing `discopt` itself |

**Where it fits:** underneath `tcat-fit` for every microkinetic entry in the models registry, and it is the only candidate here that has already been run against this project's real data.

What it provides that matters to us: mechanisms declared as **data** (a pydantic-validated spec, not a Python DSL) with thermodynamically consistent reverse rates; steady state posed as a feasibility NLP solved through POUNCE, so no Ipopt or HSL build is needed on a cluster; **degree of rate control by implicit automatic differentiation** rather than finite differences; apparent orders and apparent activation energy; mechanism reduction, selection via a flux-space MILP, and discovery.

Two properties bear directly on decisions we have deferred:

- **Its agent surface is a tool contract of its own.** `validate` / `structure` / `solve` / `degree_of_rate_control` / `apparent_kinetics` / `analyze` / `report` / `spec_schema`, all spec-in and JSON-out, exposed identically through a Python API, an MCP server, and a Claude skill. Specs are strict: an unknown key anywhere is a validation error rather than a silently dropped field, and units are pinned by requiring the caller to declare `R`. That is a compatible target for wrapping and a useful independent check on our own contract's choices — it arrived at strictness and explicit units by the same route.
- **`fit_kinetics_transient` exists but does not fit our data**, and *why* is the interesting part. Its `TransientRun` takes piecewise-constant inlet pressures and solves on a collocation mesh whose size follows the **number of input switches**; the docs put 30-plus switches at minutes per solve. The real MS trace is not a clean square wave — resampled to the fitting grid it is effectively thousands of distinct inlet levels over one run, which is not a tractable mesh. And `TransientRun.scale` is a **fixed** per-run calibration constant, not an estimated parameter, so the shared site-count factor cannot be fitted jointly with the rate constants.

Kitchin's own worked fit therefore bypasses that API: a hand-rolled implicit-trapezoid integrator with two Newton iterations under `jax.lax.scan`, tens of milliseconds per run, verified segment-by-segment against `discopt.mkm.numeric.integrate_coverages` (implicit Radau, `rtol=1e-9`) before being trusted. It fits the measured transients well at every temperature and reproduces the reference manuscript's apparent activation energy, reaction orders, and degree of rate control.

**This is direct evidence on the JAX-versus-Rust question below.** The fastest working path anyone has demonstrated on this project's real data is a JAX-side custom integrator with a scipy optimiser over an analytic `jax.jacfwd` Jacobian — not the packaged solver, and not Rust driving the loop. That does not settle the question, since the packaged path was never tried at a tractable mesh size, but it means the burden has shifted.

Two things to carry forward from it regardless of who wraps what:

- **Only a minority of the rate constants came out identifiable** (95% interval half-width under 0.5 decades), which is uncomfortably close to what an identifiability claim needs, on data that is cleaner than what the claim will be judged on.
- **The fitted site-count factor disagrees with CO chemisorption by a factor of a few**, unresolved. Whatever wraps this inherits that discrepancy.

### In use: a second toolchain for the identifiability paper (2026-12-21)

[`tcat-campaign-identifiability-discopt`](https://github.com/TransientCatalysis/tcat-campaign-identifiability-discopt) (Kitchin; public, MIT) re-runs the identifiability benchmark (arXiv 2612.17205) on discopt v0.17.0, discopt-doe and discopt-mkm 0.2.3, reading the data of `tcat-campaign-identifiability` unchanged and using no `tcat-kinetics` code. It is a **campaign**, not a `tcat-fit` adapter: the paper's data are steady-state outlets and IR coverages, which a campaign pins a library for. Its exhibit sets 33 of the paper's registered numbers against their bands (16 inside, 10 within a stated tolerance, 7 shown and not claimed); its README and `TCAT-NOTES` have the detail. It is the first study run on a toolchain this org does not maintain, which is the case the standards were written for.

It also turned up two gaps in the campaign standard: pins must be semver, and a pin name cannot reach a namespace subpackage (`discopt.doe`). Until those are fixed, discopt, discopt-doe and discopt-mkm are named in its record but not pinned, and their commits are recorded in `toolchain.txt` and in every result.

### `circx`, the Gusmão differentiable-DAE solver — Gabriel Gusmão

**Naming:** the package is `circx`. No tcat tool imports or depends on it yet;
the identifiability campaign uses it only as an independent forward cross-check
and pins its release (below). A spoke wrapping it should be named for what it does
(`tcat-fit-dae` or similar), not for the package.

Differentiable solver for stiff DAE-constrained ODEs `ẋ = M f(x)` with a fast algebraic pseudo-steady-state block, in JAX. Re-solves the algebraic constraint inside the right-hand side ("PSSH-on-RHS"), with an SVD-conditioned Newton inner solve, and provides exact forward- and reverse-mode gradients through the constrained manifold via the implicit function theorem.

| | |
|---|---|
| Language | Python / JAX (`jax`, `diffrax`, `equinox`) |
| License | MIT (`LICENSE`; portions adapted from RxnLab, same author) |
| Visibility | Public: [github.com/gusmaogabriels/circx](https://github.com/gusmaogabriels/circx) |
| Release | v0.1.0, commit `ed4f5ff` (2026-12-07); version DOI [10.5281/zenodo.24916796](https://doi.org/10.5281/zenodo.24916796) |
| Agent access | Public MCP server (schema, examples, input validation; simulations run locally), listed in the MCP Registry as `io.github.gusmaogabriels/circx` |
| Pinned by | `tcat-campaign-identifiability`: its `frozen/circx*` reference outputs match `examples/validation/paper-reference-sha256.txt` at v0.1.0 (17 files) |

**Where it fits:** the stiff-integration core of `tcat-fit`, and `models/microkinetic.py`. This is the closest match of the three to the specific numerical problem in front of us — its stated primary application is heterogeneous catalysis microkinetic modeling, where surface intermediates equilibrate ~10^18 times faster than the gas phase.

Two properties are directly load-bearing:

- **Adjoint gradients whose cost is independent of the number of parameters.** A microkinetic model has tens of rate constants. Finite-difference sensitivities — the only option through a black-box DAE solver — are both expensive and unreliable at this stiffness. This is what makes fitting a real MKM to transient data tractable rather than aspirational.
- **Robustness at extreme stiffness**, where the coupled mass-matrix DAE formulation genuinely fails.

Its README is unusually careful about what it does *not* claim — that a standard BDF on the same formulation is tighter on one benchmark, and that Julia's ForwardDiff beats its adjoint on a 34-parameter Jacobian. Take that at face value when scoping: the value is the combination of on-manifold output, exact differentiability, and extreme-stiffness robustness in one solver, not dominance on any single axis.

---

### Prior art inside the group, not a spoke candidate

**TAPsolver** (Yonge/Medford, Chem. Eng. J. 2021, 10.1016/j.cej.2021.129377) — the FEniCS/dolfin-adjoint TAP-reactor package under the group's own MBDoE paper (Yonge et al., IECR 2024). Not a candidate spoke for THIS project (TAP is the previous project's modality), but the MBDoE layer on top of it is the closest working precedent for `tcat-design`: sequential greedy loop, 135-candidate grid, Bayesian-augmented inverse-FIM criteria, finite-difference design sensitivities at a 1e-5 multiplier. Its lessons are folded into the design-criteria registry entries; its two structural weaknesses — sensitivity pre-screening to dodge a non-invertible FIM, and finite-difference design sensitivities beside Hessian-based fit uncertainties — are precisely what the JAX forward model here does better (exact `jacfwd` both places, and a Bayesian augmentation instead of pre-screening).

## How they compose

```
tcat-fit          declared in the hub
  ├── spoke: mechanism, DRC, steady state ........... discopt-mkm (Python/JAX, MIT)
  ├── spoke: forward solve, stiff, differentiable .... circx       (JAX, MIT)
  └── spoke: parameter estimation / NLP ............. pounce      (Rust, EPL-2.0)

tcat-design       declared in the hub
  └── spoke: D/A/E-optimal, identifiability,
      model discrimination ......................... discopt + discopt-doe
```

`discopt-mkm` is the near-term one: it is public, MIT, and has already fitted this project's real CO-oxidation data. `circx` remains the answer if the transient forward solve turns out to need adjoint gradients at a parameter count where forward-mode stops paying.

The seam is clean, which is the useful part: `circx` supplies `f` and `∇f` through a stiff constrained solve, `pounce` optimises over them, and `discopt-doe` consumes the resulting Fisher information or ensemble to design the next experiment.

And nothing in the contract has to change to accommodate any of them. Which back-end ran is a **hashed parameter** recorded in provenance (`solver=circx`, `criterion=d-optimal`), which is exactly what the criterion-as-a-named-argument design was for — swapping one produces a new artifact rather than a code change. Two spokes implementing `tcat-fit` differently is an allowed and comparable state, not a conflict.

## Why the hub still depends on none of them

The spoke framing answers most of what used to be a list of hesitations: a spoke carries its own dependencies, its own license, and its own CI, so JAX's stack and EPL-2.0's terms stay inside the spoke that chose them.

All three blockers have cleared: **`discopt-mkm` is public and MIT**, so it can be depended on by a spoke today, and `circx` is now public with a DOI. The list below keeps the cleared item for the record:

1. ~~**`circx` is private.**~~ Cleared 2026-12-07: public, MIT, v0.1.0 with a Zenodo DOI (see its entry above).
2. ~~**`discopt-doe` declares no license.**~~ Cleared December 2026: EPL-2.0, the same as `discopt` and `pounce`.

On **EPL-2.0 alongside our MIT**: a weak file-level copyleft, used through published APIs, in a spoke that is not part of the hub. That does not change the license of anything else, and both packages ship on PyPI expressly to be used that way. Worth a line in the release checklist rather than a discovery at submission, and worth a real answer from the institution's side rather than mine.

## Questions these raise

Kitchin answered the discopt rows on 2026-12-19 (in `TCAT-NOTES.md` with his campaign).

| Question | Ask | Answer |
|---|---|---|
| Can `discopt-doe` get a license declared? | discopt author | **Done:** EPL-2.0 |
| Will `discopt-mkm` be released on PyPI and archived with a DOI? | discopt author | **On PyPI** since 0.2.0; no DOI yet |
| Does `TransientRun` want to grow a fitted `scale` and a mesh strategy for measured (non-square-wave) inlets, or is the custom-integrator path the intended one for data like ours? | discopt author / maintainer | Open; not yet worked on |
| Should the wrapped `tcat-fit-discopt` reuse the notebook's custom integrator, or drive `discopt-mkm`'s packaged transient API once the two limits above are addressed? | Maintainer / discopt author | Steady-state data go through a campaign (above). A transient `tcat-fit` implementation over discopt-mkm remains possible; nothing is built |
| Should MBDoE be re-scoped from "implement" to "wrap `discopt-doe` as a spoke"? | Maintainer / discopt author | Kitchin suggests yes: D/A/E-optimal design, Fisher information with exact Jacobians and profile likelihood are there. Our decision is still open |
| Does `discopt`'s identifiability analysis meet what this project's identifiability claim needs, or does it need profile likelihood on top? | Maintainer / discopt author | Yes: `compute_fim` and `profile_likelihood`, both used in the campaign above, whose R5 95% intervals match ours to four decimals |
| Which of `circx` and `pounce` owns the optimisation loop when both are in play — JAX-side optimiser over circx gradients, or pounce driving circx as a function evaluator? The worked fit is evidence for the JAX side, though it never tried the alternative. | Maintainer / tool authors | Open |

The last one is a genuine architectural fork and is worth settling before either stub body is written, since it decides whether the fitting loop lives in JAX or in Rust.
