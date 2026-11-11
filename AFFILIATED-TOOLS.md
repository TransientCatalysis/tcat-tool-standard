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
| Plugin | [`discopt-doe`](https://github.com/jkitchin/discopt-doe) — active-learning optimization, classical factorial/mixture designs, model-based D/A/E-optimal design. **License still undeclared.** |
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
| Install | `pip install git+https://github.com/jkitchin/discopt-mkm` — **not on PyPI** |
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

### The Gusmão differentiable-DAE solver (`cqbax`/`cspax` — NAME UNSETTLED) — Gabriel Gusmão

**Naming rule (AJM, 2026-08-25):** the package name is unsettled — the private
repo is `cqbax`, the identifiability draft publicly cites `cspax`, and Gusmão has
not said which is canonical. Until he does: refer to it in prose as **"the Gusmão
differentiable-DAE solver"**, never bind a dependency, import, spoke command
name, or capability `implementations.spoke` value to either spelling, and treat
every existing occurrence of either string as a placeholder for one future
search-and-replace (grep `cqbax\|cspax` — today it appears in 11 files, all
prose and registry notes, no code). A spoke wrapping it should be named for what
it does (`tcat-fit-dae` or similar), not for the package.

Differentiable solver for stiff DAE-constrained ODEs `ẋ = M f(x)` with a fast algebraic pseudo-steady-state block, in JAX. Re-solves the algebraic constraint inside the right-hand side ("PSSH-on-RHS"), with an SVD-conditioned Newton inner solve, and provides exact forward- and reverse-mode gradients through the constrained manifold via the implicit function theorem.

| | |
|---|---|
| Language | Python / JAX (`jax`, `diffrax`, `equinox`) |
| License | MIT, declared in `pyproject.toml` |
| Visibility | **Private.** AJM has access. |
| Note | Repository is `cqbax`; there is also a `cspax` with the same description. **New evidence toward cspax being canonical:** the group's kinetics-identifiability draft (Gusmao & Medford, targeting ACS Catalysis) cites CSPAX at github.com/gusmaogabriels/cspax as its forward solver, with the implicit-function-theorem adjoint (`dx*/dp = -(dg/dx)^-1 dg/dp`, cost independent of parameter count) validated against central finite differences to <=0.1%. Still ask Gusmão to confirm and to state visibility/DOI plans. |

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
  ├── spoke: forward solve, stiff, differentiable .... cqbax       (JAX, MIT)
  └── spoke: parameter estimation / NLP ............. pounce      (Rust, EPL-2.0)

tcat-design       declared in the hub
  └── spoke: D/A/E-optimal, identifiability,
      model discrimination ......................... discopt + discopt-doe
```

`discopt-mkm` is the near-term one: it is public, MIT, and has already fitted this project's real CO-oxidation data. `cqbax` remains the answer if the transient forward solve turns out to need adjoint gradients at a parameter count where forward-mode stops paying.

The seam is clean, which is the useful part: `cqbax` supplies `f` and `∇f` through a stiff constrained solve, `pounce` optimises over them, and `discopt-doe` consumes the resulting Fisher information or ensemble to design the next experiment.

And nothing in the contract has to change to accommodate any of them. Which back-end ran is a **hashed parameter** recorded in provenance (`solver=cqbax`, `criterion=d-optimal`), which is exactly what the criterion-as-a-named-argument design was for — swapping one produces a new artifact rather than a code change. Two spokes implementing `tcat-fit` differently is an allowed and comparable state, not a conflict.

## Why the hub still depends on none of them

The spoke framing answers most of what used to be a list of hesitations: a spoke carries its own dependencies, its own license, and its own CI, so JAX's stack and EPL-2.0's terms stay inside the spoke that chose them.

One of the three blockers cleared: **`discopt-mkm` is public and MIT**, so it can be depended on by a spoke today. Two remain before the others become spokes anyone else can install:

1. **`cqbax` is private.** A spoke nobody can `pip install` cannot be a dependency of a reproducible pipeline, and it cannot be cited in a publication until it is public or archived with a DOI. Ask Gusmão about visibility and a Zenodo deposit. Note also: there is a private `cspax` with the same description — confirm which is canonical.
2. **`discopt-doe` declares no license.** No license means no permission to use, strictly read. `discopt` and `pounce` are EPL-2.0, so this is likely an oversight and a one-line fix upstream — but it needs asking before anything depends on the plugin. The DMSP names third-party license incompatibility as a legitimate reason to deviate from open release, so it is much better found now than at submission.

On **EPL-2.0 alongside our MIT**: a weak file-level copyleft, used through published APIs, in a spoke that is not part of the hub. That does not change the license of anything else, and both packages ship on PyPI expressly to be used that way. Worth a line in the release checklist rather than a discovery at submission, and worth a real answer from the institution's side rather than mine.

## Questions these raise

| Question | Ask |
|---|---|
| Is `cqbax` or `cspax` the canonical repository, and will it be public or DOI-archived? | Solver author |
| Can `discopt-doe` get a license declared? `discopt-mkm` shipped with MIT, so the plugin convention exists — this looks more like an oversight than a decision. | discopt author |
| Will `discopt-mkm` be released on PyPI and archived with a DOI? A `git+https` install pin is workable for development but is not a citable dependency for a publication. | discopt author |
| Does `TransientRun` want to grow a fitted `scale` and a mesh strategy for measured (non-square-wave) inlets, or is the custom-integrator path the intended one for data like ours? | discopt author / maintainer |
| Should the wrapped `tcat-fit-discopt` reuse the notebook's custom integrator, or drive `discopt-mkm`'s packaged transient API once the two limits above are addressed? | Maintainer / discopt author |
| Should MBDoE be re-scoped from "implement" to "wrap `discopt-doe` as a spoke"? | Maintainer / discopt author |
| Does `discopt`'s identifiability analysis meet what this project's identifiability claim needs, or does it need profile likelihood on top? | Maintainer / discopt author |
| Which of `cqbax` and `pounce` owns the optimisation loop when both are in play — JAX-side optimiser over cqbax gradients, or pounce driving cqbax as a function evaluator? The worked fit is evidence for the JAX side, though it never tried the alternative. | Maintainer / tool authors |

The last one is a genuine architectural fork and is worth settling before either stub body is written, since it decides whether the fitting loop lives in JAX or in Rust.
