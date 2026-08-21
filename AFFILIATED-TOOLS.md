# Candidate analysis spokes

Three existing packages from project-affiliated groups. Under the hub/spoke split, they are not "back-ends to vendor" — they are **candidate analysis spokes**, and the wrapping route in `tcat-analysis-spoke-template` exists largely for them.

That reframing matters practically. A back-end implies the hub depends on it, which would mean the hub inherits its install burden, its license, and its release cadence for all three institutions. A spoke implies the opposite: the package stays where it is, keeps its own license and CI, and a thin adapter presents the declared interface. `tcat-analysis` never depends on any of them, and `tcat-conform` cannot tell which language they are written in.

So the integration work is: write an adapter, pass `tcat-conform`, add an `implementations` entry to the relevant declaration. Nothing about the hub changes.

Verified against the live repositories on **2026-08-20**.

---

## The three

### [`pounce`](https://github.com/jkitchin/pounce) — Kitchin, CMU

Pure-Rust interior-point optimization solver, originally a faithful port of Ipopt and now a family sharing one numerical backbone: NLP (filter line-search IPM plus active-set SQP), conic and quadratic (LP, QP, SOCP, SDP, exponential and power cones), and certified global optima for nonconvex *polynomial* problems via SOS/Lasserre relaxations.

| | |
|---|---|
| Language | Rust, with Python packages on PyPI: `pounce-solver`, `pyomo-pounce` |
| License | EPL-2.0 |
| DOI | [10.5281/zenodo.20387011](https://doi.org/10.5281/zenodo.20387011) |
| Docs | https://kitchingroup.cheme.cmu.edu/pounce/ |

**Where it fits:** the NLP solver under parameter estimation in `tcat-fit`. Two properties matter for us specifically. Pure Rust with no Fortran, HSL, or system BLAS requirement makes it far easier to install on PACE and on a BNL analysis node than an Ipopt build — dependency friction at three institutions is a real cost, not a footnote. And its post-optimal sensitivity support is directly relevant to `uncertainty/laplace.py`, which needs curvature at the optimum.

### [`discopt`](https://github.com/jkitchin/discopt) — Kitchin, CMU

MINLP solver: spatial branch-and-bound over rigorous convex relaxations, Rust core with Python orchestration, POUNCE-backed AD tape for derivatives.

| | |
|---|---|
| Language | Python over a Rust core; PyPI `discopt` |
| License | EPL-2.0 |
| DOI | [10.5281/zenodo.19762815](https://doi.org/10.5281/zenodo.19762815) |
| Docs | http://kitchingroup.cheme.cmu.edu/discopt/ |
| Plugin | [`discopt-doe`](https://github.com/jkitchin/discopt-doe) — active-learning optimization, classical factorial/mixture designs, model-based D/A/E-optimal design |

**Where it fits:** `doe/criteria.py`, and this is the entry that most changes the plan. That module currently registers `d-optimal`, `a-optimal`, `e-optimal`, `eig`, and `max-discrimination` as stubs. `discopt` already advertises *"parameter estimation — weighted-least-squares estimation with exact Fisher-information Jacobians; model-based design of experiments (D/A/E-optimality, identifiability, model discrimination) via the discopt-doe plugin."*

That is not adjacent to what `doe/criteria.py` describes; it is the same list. Three consequences:

1. **MBDoE is much less green-field than the spec assumed.** The spec calls MBDoE "the least developed part of the pathway" and defers it. It should probably be re-scoped as *integration* work against `discopt-doe` rather than implementation.
2. **Identifiability has an existing implementation.** Milestone M9 is stated in terms of *identifiable* rate constants with uncertainty bounds, which is the hardest claim in the GT scope to substantiate honestly. `discopt` claiming exact Fisher-information Jacobians is directly load-bearing for it.
3. **Model discrimination too.** `max-discrimination` — the criterion that matches sub-objective 1b and is least served by standard MBDoE tooling — is on their list.

Also potentially relevant later: neural-network and decision-tree embedding as MINLP constraints, and trainable surrogates that emit symbolic weights so a surrogate can be fit *simultaneously* with a physics model. That last one is close to what the graded tool palette is reaching for at its data-driven end.

### [`cqbax`](https://github.com/gusmaogabriels/cqbax) (CSPAX) — Gabriel Gusmão

Differentiable solver for stiff DAE-constrained ODEs `ẋ = M f(x)` with a fast algebraic pseudo-steady-state block, in JAX. Re-solves the algebraic constraint inside the right-hand side ("PSSH-on-RHS"), with an SVD-conditioned Newton inner solve, and provides exact forward- and reverse-mode gradients through the constrained manifold via the implicit function theorem.

| | |
|---|---|
| Language | Python / JAX (`jax`, `diffrax`, `equinox`) |
| License | MIT, declared in `pyproject.toml` |
| Visibility | **Private.** AJM has access. |
| Note | Repository is `cqbax`; there is also a private `cspax` with the same description. Ask which is canonical before depending on either. |

**Where it fits:** the stiff-integration core of `tcat-fit`, and `models/microkinetic.py`. This is the closest match of the three to the specific numerical problem in front of us — its stated primary application is heterogeneous catalysis microkinetic modeling, where surface intermediates equilibrate ~10^18 times faster than the gas phase.

Two properties are directly load-bearing:

- **Adjoint gradients whose cost is independent of the number of parameters.** A microkinetic model has tens of rate constants. Finite-difference sensitivities — the only option through a black-box DAE solver — are both expensive and unreliable at this stiffness. This is what makes fitting a real MKM to transient data tractable rather than aspirational.
- **Robustness at extreme stiffness**, where the coupled mass-matrix DAE formulation genuinely fails.

Its README is unusually careful about what it does *not* claim — that a standard BDF on the same formulation is tighter on one benchmark, and that Julia's ForwardDiff beats its adjoint on a 34-parameter Jacobian. Take that at face value when scoping: the value is the combination of on-manifold output, exact differentiability, and extreme-stiffness robustness in one solver, not dominance on any single axis.

---

## How they compose

```
tcat-fit          declared in the hub
  ├── spoke: forward solve, stiff, differentiable .... cqbax    (JAX, MIT)
  └── spoke: parameter estimation / NLP ............. pounce   (Rust, EPL-2.0)

tcat-design       declared in the hub
  └── spoke: D/A/E-optimal, identifiability,
      model discrimination ......................... discopt + discopt-doe
```

The seam is clean, which is the useful part: `cqbax` supplies `f` and `∇f` through a stiff constrained solve, `pounce` optimises over them, and `discopt-doe` consumes the resulting Fisher information or ensemble to design the next experiment.

And nothing in the contract has to change to accommodate any of them. Which back-end ran is a **hashed parameter** recorded in provenance (`solver=cqbax`, `criterion=d-optimal`), which is exactly what the criterion-as-a-named-argument design was for — swapping one produces a new artifact rather than a code change. Two spokes implementing `tcat-fit` differently is an allowed and comparable state, not a conflict.

## Why the hub still depends on none of them

The spoke framing answers most of what used to be a list of hesitations: a spoke carries its own dependencies, its own license, and its own CI, so JAX's stack and EPL-2.0's terms stay inside the spoke that chose them.

Two things still need answering before either becomes a spoke anyone else can install:

1. **`cqbax` is private.** A spoke nobody can `pip install` cannot be a dependency of a reproducible pipeline, and it cannot be cited in a publication until it is public or archived with a DOI. Ask Gusmão about visibility and a Zenodo deposit. Note also: there is a private `cspax` with the same description — confirm which is canonical.
2. **`discopt-doe` declares no license.** No license means no permission to use, strictly read. `discopt` and `pounce` are EPL-2.0, so this is likely an oversight and a one-line fix upstream — but it needs asking before anything depends on the plugin. The DMSP names third-party license incompatibility as a legitimate reason to deviate from open release, so it is much better found now than at submission.

On **EPL-2.0 alongside our MIT**: a weak file-level copyleft, used through published APIs, in a spoke that is not part of the hub. That does not change the license of anything else, and both packages ship on PyPI expressly to be used that way. Worth a line in the release checklist rather than a discovery at submission, and worth a real answer from GT's side rather than mine.

## Questions these raise

| Question | Ask |
|---|---|
| Is `cqbax` or `cspax` the canonical repository, and will it be public or DOI-archived? | Gusmão |
| Can `discopt-doe` get a license declared? | Kitchin |
| Should MBDoE be re-scoped from "implement" to "wrap `discopt-doe` as a spoke"? | Medford / Kitchin |
| Does `discopt`'s identifiability analysis meet what milestone M9 needs, or does it need profile likelihood on top? | Medford / Kitchin |
| Which of `cqbax` and `pounce` owns the optimisation loop when both are in play — JAX-side optimiser over cqbax gradients, or pounce driving cqbax as a function evaluator? | Medford / Kitchin / Gusmão |

The last one is a genuine architectural fork and is worth settling before either stub body is written, since it decides whether the fitting loop lives in JAX or in Rust.
