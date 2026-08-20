# Affiliated back-end tools

Three existing packages from project-affiliated groups are expected to sit **behind** the `tcat-*` CLI tools rather than beside them. Recording them now, before any of the stub bodies are written, because they change what those bodies should be: each one covers a piece the infrastructure spec treated as green-field.

Nothing here is a dependency yet. `tcat-analysis` 0.1.0 has no reference to any of them in `pyproject.toml`, deliberately — see [Not yet dependencies](#not-yet-dependencies).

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
tcat-fit
  ├── forward solve, stiff, differentiable ......... cqbax        (JAX, MIT)
  ├── parameter estimation / NLP .................. pounce       (Rust, EPL-2.0)
  └── ensemble (Laplace needs curvature) .......... pounce post-optimal sensitivity

tcat-design  (not yet a tool)
  └── criteria: D/A/E-optimal, identifiability,
      model discrimination ........................ discopt + discopt-doe
```

The seam is clean, which is the useful part: `cqbax` supplies `f` and `∇f` through a stiff constrained solve, `pounce` optimises over them, and `discopt-doe` consumes the resulting Fisher information or ensemble to design the next experiment. Nothing in the tcat contract has to change to accommodate any of them — a back-end is a `parameters` entry (`solver=cqbax`, `nlp=pounce`, `criterion=d-optimal`) recorded in provenance, which is exactly what the criterion-as-a-named-argument design was for. Swapping a back-end produces a new artifact, not a code change.

## Not yet dependencies

Deliberately. Reasons, in order of how much they matter:

1. **Nothing here has a body to integrate into yet.** Adding a dependency before there is code that calls it means pinning a version against nothing and inheriting an install burden for three institutions in exchange for no capability.
2. **`cqbax` is private.** A dependency on a private repository breaks `pip install` for anyone without access, including CI. It also cannot be cited in a publication until it is public or archived with a DOI. Worth resolving early: ask Gusmão about visibility and a Zenodo deposit.
3. **`discopt-doe` declares no license.** No license means no permission to use, strictly read. `discopt` and `pounce` themselves are EPL-2.0, so this is likely an oversight rather than a decision, and it is a one-line fix upstream — but it needs asking before the plugin lands in a dependency list. The project DMSP names "code incorporates third-party components with incompatible licenses" as a legitimate reason to deviate from open release, so getting this straight early avoids a release-time problem.
4. **EPL-2.0 alongside our MIT.** `pounce` and `discopt` are EPL-2.0, a weak file-level copyleft. Using them through their published APIs does not change the license of our code, and both ship on PyPI expressly to be used that way. Still worth a note in the release checklist rather than a discovery at submission, and worth a real answer from GT's side rather than mine.
5. **JAX pulls in a substantial stack.** `cqbax` requires `jax`, `jaxlib`, `diffrax`, and `equinox`. That belongs in an optional extra (`pip install tcat-analysis[fit]`) so a lab that only ingests and validates data does not inherit it — the same reasoning that keeps `tcat-data-standard`'s dependencies to `jsonschema` alone.

## Questions these raise

| Question | Ask |
|---|---|
| Is `cqbax` or `cspax` the canonical repository, and will it be public or DOI-archived? | Gusmão |
| Can `discopt-doe` get a license declared? | Kitchin |
| Should MBDoE be re-scoped from "implement" to "integrate against `discopt-doe`"? | Medford / Kitchin |
| Does `discopt`'s identifiability analysis meet what milestone M9 needs, or does it need profile likelihood on top? | Medford / Kitchin |
| Which of `cqbax` and `pounce` owns the optimisation loop when both are in play — JAX-side optimiser over cqbax gradients, or pounce driving cqbax as a function evaluator? | Medford / Kitchin / Gusmão |

The last one is a genuine architectural fork and is worth settling before either stub body is written, since it decides whether the fitting loop lives in JAX or in Rust.
