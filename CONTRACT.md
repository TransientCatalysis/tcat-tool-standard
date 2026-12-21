# tcat Tool Contract

<!-- VERSION: 0.16.0 -->
<!-- MAINTAINER: A. J. Medford (Georgia Tech) -->
<!-- LAST_REVIEWED: 2026-08-20 -->
<!--
  The rulebook for what counts as a valid TOOL in the TransientCatalysis
  collaboration. Counterpart to tcat-data-standard/STANDARD.md, which is the
  rulebook for what counts as a valid DATASET.

  Sections are tagged [FIXED] or [ADAPTABLE].
    [FIXED]      cannot be overridden by a spoke. Changing one is a major bump.
    [ADAPTABLE]  a default. A spoke may diverge, in writing, in its own README.

  To propose a change: open a PR. See CONTRIBUTING.md.
-->

**Contract version:** 0.16.0
**Status:** draft for team review. No tool has been implemented against it yet, which is the moment it is cheapest to argue about.

---

## Identity

Two hubs, deliberately symmetric:

| | Defines | Holds | Spokes hold |
|---|---|---|---|
| `tcat-data-standard` | what a valid **dataset** is | schema, validator | **data** |
| `tcat-tool-standard` | what a valid **tool** is | contract, declarations, conformance checker | **code** |

Neither hub holds the thing it contracts about. That is the point, not a limitation: a hub that accumulated implementations would become the place everyone edits, and then it stops being stable enough for three institutions to build against — which is the only thing a hub is for.

So this repository contains no science. It contains the contract, a machine-readable declaration per tool, registries of the names that get hashed into artifact ids, a checker that tells you whether a real command obeys the contract, and an optional Python SDK.

---

## [FIXED] 1. The shape

```
tcat-<verb> [--in ARTIFACT_ID ...] [--param KEY=VALUE ...] [--dry-run]
            [--durable|--ephemeral] [--store DIR] [--force]
```

Four properties, each with a reason. These are the contract; everything else is convenience.

### Inputs are artifact ids, never file paths

A path is meaningful on one machine and says nothing about what produced the bytes. An id is meaningful everywhere and is a claim about provenance.

**One exception:** `tcat-ingest` takes `--manifest PATH`, because it sits at the raw boundary and minting the first id is what it does. A tool declaring a `path` input must say why in its declaration, and `tcat-conform` reports any other tool that accepts one.

### stdout carries exactly one artifact id and nothing else

That is what makes `FIT=$(tcat-fit ...)` work. Every human-facing word goes to stderr.

A single stray `print` in a solver breaks every pipeline downstream, which is why `tcat-conform` tests this rather than the contract asking people to be careful.

### Pipe references, not payloads

Stiff solver runs and fitting ensembles are far too slow and too large for real Unix piping. Bytes live in the store; only ids move through pipes.

### Caching is free, and therefore load-bearing

The id is a hash of inputs, tool version, and parameters, so a tool whose id already exists in the store prints it and exits. Agents can speculatively re-run whole pipelines and pay only for what changed.

This only works if §5's atomic-commit guarantee holds. Without it the cache eventually serves a truncated result under an id that looks correct.

**A hit is verified before it is served.** The store finds a hit by the id's prefix, name and short hash; the date segment is unhashed, so the same computation on a later day hits the id first minted. The short hash is 24 bits, so two different computations sharing one is likely across a few thousand artifacts of one tool and name. The hit's provenance (tool name, inputs, parameters, tool version and source digest) is therefore compared with the plan, and a mismatch is refused by name rather than served. A **durable** request never reuses an ephemeral hit or one made by uncommitted code: it recomputes under the hit's id. `--force` likewise recomputes under the hit's id, replacing it, so that later plain calls serve the forced payload.

---

## [FIXED] 2. Hashed parameters

**Every parameter that affects the output enters the artifact id.**

A parameter that changes the output and is *not* hashed makes the cache serve a stale artifact under an id that looks correct — silently, forever, at every institution. **Nothing else in this design fails as badly**, because nothing else fails without an error.

The exceptions are narrow, and a declaration must state which applies:

1. The parameter genuinely cannot affect the output — a verbosity flag.
2. Two calls differing only in it are the **same computation**. A wall-clock ceiling that makes a tool REFUSE rather than truncate is the case (`tcat-design`'s `design_budget_s`): a run either produces the whole result or nothing, so two budgets that both complete produce byte-identical output and must land on the same id. A resume-from-checkpoint pointer is the other classic case.

**A tool refuses, by name, a `--param` key it does not read.** Accepted silently, a typo (`--param solvr=radau`) enters the hash, mints a new id for an unchanged computation, and runs the default it meant to change. The reference SDK implements the refusal as `Tool(known_parameters=...)`: a collection of names, or `"declaration"` for every parameter the tool's hub declaration lists (`tcat_tool.declare.parameter_names`).

**A non-minting utility is declared as one** (`utility: true`). A command that reads the contract's records and commits no artifact -- `tcat-provenance`, `tcat-store`, `tcat-diagram` -- prints what it documents and never an artifact id, so it has no prefix, no durability default and no hashed parameter, and the artifact rules above do not apply to it. What does apply: it answers `--version` and `--help`, it exits non-zero with nothing on stdout when a flag or input is bad, and it never reads stdin unasked. `tcat-conform` checks exactly that.

**A parameter read from a file is hashed by its content, never its path**: the path means something on one machine only, so one file at two paths must mint one id and an edited file must mint another.

The tool's git sha is **recorded in provenance but not hashed**. Hashing it would mean every commit — including a docstring fix — invalidated every cached artifact, which makes the cache useless and pushes people to work around it. The version is the promise; the sha is the audit trail. `dirty` is a permitted value and is what disqualifies an artifact from promotion.

The canonical hash rule lives in **`tcat_data.ids`**, in the data hub. That is deliberate: content addressing is only site-independent if the canonicalisation rule is shared, and if each site canonicalised parameters slightly differently the same computation would yield two ids and the cross-site cache would never hit.

---

## [FIXED] 3. `--dry-run`

Compute the id the call *would* produce, print it, exit. Do no work and write nothing.

This is what makes a pipeline plannable: ids can be computed and staged for before anything expensive is scheduled. It is also the one mode that works on a tool with no implementation, which is why a `declared` tool is still useful.

A tool whose `--dry-run` differs from its real run cannot be used to plan, and `tcat-conform` checks the two agree.

---

## [FIXED] 4. Durability, marked at creation

- **`ephemeral`** — solver checkpoints, intermediate residuals. Garbage-collectable, never synced between institutions, never registered.
- **`durable`** — fitted parameters, processed datasets, calibrations. Pushed to the shared store.

Marked at creation and never inferred later. Without this the project ships gigabytes of solver scratch between institutions.

---

## [FIXED] 5. Atomic commit

Long runs write to a provisional location and are committed into the store **only on success**, by an atomic rename.

A killed solver must never poison the cache with a partial artifact under a valid id. That failure is silent and it propagates, which makes it the worst one available here — every downstream consumer reads the truncated result, content addressing insists it is exactly what it claims to be, and nothing anywhere reports a problem.

An implementation must write only into its working directory. Writing into the store directly defeats this.

---

## [FIXED] 6. Provenance on every run

Every tool writes a provenance record, in the shape the data hub defines, on every run — including runs in the spiking zone.

Tools **stamp their own** version, git sha, and the data-schema version they validated against. The `autonomy_level` (the TRACE-AI scale, A0-A5) is read from `TCAT_AUTONOMY_LEVEL`, which a supervising process sets; unset means A1, a value off the scale is refused, and it is never hashed: the same computation started by a person or an agent is one computation. Nothing is manually logged, because manual logging is the first thing to rot, and a record that is sometimes accurate is worse than none since it invites trust it has not earned.

The record lives inside the artifact directory rather than beside it, so payload and record commit in one atomic rename. An artifact that exists without provenance is not a state this design permits.

---

## [FIXED] 7. Declarations

Every SHARED tool has a machine-readable declaration in this repository: what it consumes in what order, what it emits, what its parameters mean and which are hashed, guidance for an agent choosing between tools, and which spokes implement it. A tool outside the collaboration -- another domain, a one-way user -- keeps its declaration, in the same format, in its own repository, and is checked with `tcat-conform <command> --declaration <file>`; it is held to the same schema and to the contract, and its hashed parameter values are its own rather than registry names (`tcat-campaign-standard/OUTSIDE-USE.md`).

The declaration is authored and reviewed **in the hub**, because it is an interface three institutions build against. The implementation lives wherever suits.

```bash
tcat-tools list                 # what exists, and its status
tcat-tools show tcat-fit        # the full interface
tcat-tools show tcat-fit --json # the same, for an agent
tcat-tools roadmap              # what is blocked, and on what
```

**`status: declared` is a legitimate state.** An interface agreed before anyone writes code is the cheapest time to argue about it, and a declared tool with no implementation still supports `--dry-run` planning. A declared tool must say what it is `blocked_on`, specifically enough to be a work item.

### The agent block is not decoration

The analysis layer of this project is an agent selecting tools, and an agent chooses by reading declarations. Every declaration must say **when not to use** the tool and roughly what it costs. A declaration that omits the negative case is a declaration that gets its tool used wrongly.

---

## [FIXED] 8. Capability registries

Anything whose **value is hashed into an artifact id** belongs to the hub: model *family* names, design-criterion names, interpolation rules, converter names, protocol names, uncertainty-method names.

**A registry is for a shared vocabulary, not for a research object.** The test is whether the set is few, stable, and means the same thing at every institution. `laplace`, `hold_constant`, `d-optimal` pass it. A specific *mechanism* fails it in every respect: mechanisms are combinatorially many, they are generated automatically by discovery and reduction, and comparing competing ones is the science rather than an occasional event. Putting one in a registry means a pull request per hypothesis, which makes the central activity of this project the most expensive thing in it.

So mechanisms are **`model-spec` artifacts**, content-addressed like any other, and `tcat-fit` takes one as input 0. Content addressing supplies exactly what the registry was protecting -- two specifications differing anywhere hash differently, so they cannot collide on one id, and no coordination is needed to guarantee it. Switching mechanism is `--in <other spec id>`; comparing two is running the fit twice.

That is the same call the data standard already made for calibrations, for the same reasons: revised independently, depended on by many results, and revision has to be able to say what went stale. If you are about to add a registry name, ask whether the thing is a method everyone shares or an object under study. The second one is an artifact.

`--param model=microkinetic` becomes part of an artifact's identity. If two spokes independently mint one name for different procedures, two computations collide on a single id and the store serves the wrong bytes with **no error anywhere**.

Consequences:

- Adding a name is a PR against `declarations/capabilities/`. Small, and the one piece of process here that is not optional.
- **Renaming or removing a name is breaking.** Every artifact that recorded it must keep meaning what it meant. Entries are append-only in practice, with `status: deprecated` and a `superseded_by` rather than deletion.

A registry is simultaneously the contract and the roadmap: an entry with no implementation says what is missing and who could supply it, which is more useful than a code stub because an agent can read it.

---

## [FIXED] 9. Conformance is checked, not claimed

```bash
tcat-conform my-tool --as tcat-fit
```

The checker runs the command and inspects behaviour: exit codes, what lands on stdout versus stderr, whether two identical calls agree, whether a changed hashed parameter changes the id, whether `--dry-run` writes anything, whether a path is rejected where an id belongs.

**Every** hashed parameter of a probeable type (string, integer, number, boolean, enum) is probed. A probe must either change the id or be refused with a message that names the parameter (an unimplemented value, or a key the tool derives itself); accepting the value and minting the same id fails. A tool that takes a PATH input cannot be given one the checker invents, so its declaration names a fixture under `conformance.fixture`: `argv` appended to every dry run, with `{fixture}` replaced by a directory holding the files, written from inline `files` or supplied by `tcat-conform --fixture-dir`. Without one, its dry-run checks are skipped and the report says so.

**Black-box on purpose.** It never imports the tool, so a Rust, MATLAB, or Julia command is checked exactly like a Python one. The SDK is a convenience, not the contract.

A spoke declaring itself `conforming` without passing this has made a claim someone will discover is false while building a pipeline on it — a worse moment than now.

---

## [ADAPTABLE] 10. Spokes: any shape, any state

**An analysis spoke is any repository whose code implements a declared interface** — or intends to eventually.

Three routes in, all legitimate:

| Route | Status | When |
|---|---|---|
| **Sandbox** | `sandbox` | Code that is not connected yet. No CLI, no contract, no review. |
| **Wrapping** | `wrapping` | An existing CLI, library, or script with a thin conforming adapter. |
| **Greenfield** | `conforming` | New code built to the shape from the start. |

Starting in the sandbox is not a lesser option. **Connecting before the interface is obvious means guessing it**, and a guessed interface is expensive precisely because it looks finished. A notebook that reveals a method works is worth more than a conforming tool that does the wrong thing.

Granularity is yours: per method, per back-end, per student, per lab, or a monorepo. Nothing joins on a spoke's name.

**Two spokes may implement the same declared tool** — and when a new instrument, criterion or method arrives, which of the four levers it is (a capability value, a second implementation, a library, or a new declaration) is decided in `ARCHITECTURE.md`, "Growing: four levers, cheapest first". **Two spokes may implement the same declared tool.** That is fine and sometimes desirable — comparing two implementations of one interface is a legitimate experiment, and their outputs stay distinguishable because **the implementation's identity is hashed**: a tool declares `spoke` and `version`, and the pair goes into every artifact id it mints.

> Until 2026-09-02 this paragraph was **false as implemented**. The hash carried the declared name and the *hub's* version, so two spokes implementing `tcat-fit` produced the same id for the same inputs — and, worse, a fix inside a spoke changed nothing the hash could see, so a warm store returned the pre-fix artifact under an id that looked correct. Both are fixed, and the fix re-hashed every artifact in the project.

### Identity derives from the source; the version is the contract

Every artifact id hashes the tool's `tool_version`, and since contract 0.2.0 that
string is **`<version>+<digest8>`**:

- **`version`** is the tool's CONTRACT version, a semver a human bumps only when
  the surface a caller can invoke changes -- a new hashed parameter, a new accepted
  value, a renamed artifact kind. It is declared per tool (`Tool.version`), not per
  spoke: a spoke may ship several tools at different versions.
- **`digest8`** is the first eight hex of a sha256 computed at run time over the
  tool's own package source with docstrings and comments stripped (an AST-normalised
  hash over (module name, AST) pairs), combined with the same digest of every
  `tcat-*` library the tool declares in `Tool.libraries`. It is independent of where
  a package sits on disk, so extracting a package to its own repository moves no id.

Consequences, each of which used to be a rule somebody had to remember:

- a code change re-hashes exactly the tools whose closure includes it, and nothing
  else; a library fix re-hashes every tool that declares the library, which is
  correct -- their outputs changed;
- a docstring or comment edit re-hashes nothing;
- two working trees with different source cannot mint one id, so two sessions
  cannot fork a store under one version string;
- **nobody bumps a version for a bug fix.**

Why it changed. The hand-maintained spoke version failed both ways in one week --
too rarely (edited source at an unbumped version minted ids claiming to be the
committed code's) and too often (0.1.0 to 0.10.2 in five days, three numbers never
committed) -- while `tcat-spoke fingerprint` was already computing the truth and
using it only to check the human. An agent asked to fix a solver fixes the solver
and does not think about artifact identity; now it does not have to.

**What a tool must do.** Declare its libraries: `Tool.libraries` is authoritative
for the digest (a runtime import walk misses lazy imports and sees whatever else the
process loaded), and the spoke's tests assert the declaration covers the measured
closure (`sdk.identity.import_closure`). A library imported and not declared is a
behaviour change that never reaches the id -- the worst failure this contract knows.

**What provenance records.** `tool.version` (the contract semver), `tool.source_digest`
(the full digest), `tool.libraries` (each library's name, version and digest as
installed), `tool.spoke`, and `tool.git_sha` of the TOOL's repository -- not the
analysis hub's, which cannot see the spoke. `durable` requires the tool's repository
and each library's to be clean.

**`.tcat-fingerprint.json` is an index, not a gate on identity.** It records every
shipped package's version and digest at each commit, so a digest found in
provenance can be traced to a commit (`git log -S<digest8> -- .tcat-fingerprint.json`).
CI fails when it is stale, because an index with a gap cannot answer that question.
Re-run `tcat-spoke fingerprint` in any commit that touches `src/`.

**The honest limit:** the digest covers `src/` of the tool and its declared
libraries. A behaviour change arriving through an undeclared dependency, a data
file, or a compiled extension does not move it. It is a floor under the
easy-to-miss cases, not a substitute for thinking.

### Keep the science out of the shell

Recommended, not required: put the actual work in a module that imports nothing from the SDK, and keep the contract in a thin shell around it. Science that only runs through a CLI cannot be called from a notebook, cannot be unit-tested without a store, and cannot be reused by the next tool.

---

## [ADAPTABLE] 11. Naming

| Thing | Pattern | Example |
|---|---|---|
| Declared tool | `tcat-<verb>` | `tcat-fit` |
| Artifact prefix | short noun or verb, unique across tools | `fit`, `conc`, `canon` |
| Spoke command | `<tool>-<spoke>` | `tcat-fit-circx` |
| Capability entry | lowercase, hyphens or underscores | `microkinetic`, `hold_constant` |

A spoke command should **not** claim the bare declared name. Two installed spokes would fight over it and which one won would depend on install order. `tcat-conform --as` is how a differently-named command says which declaration it implements.

---

## [ADAPTABLE] 12. Open questions

| Question | Who |
|---|---|
| Do each site's compute nodes have outbound network access? Decides whether artifacts can be pulled mid-job or must be staged in advance. | Each computing site |
| Should MBDoE be re-scoped from implementation to integration against `discopt-doe`? Its license needs declaring either way. | Maintainer / discopt author |
| Will `circx` be public or DOI-archived? | Solver author |
| When both are in play, does the optimisation loop live in JAX over `circx` gradients, or in Rust with `pounce` driving `circx` as a function evaluator? | Maintainer / tool authors |

That last one is a genuine architectural fork and is worth settling before either `tcat-fit` implementation is written. See [`AFFILIATED-TOOLS.md`](AFFILIATED-TOOLS.md).

---

## Changelog

| Version | Date | Change |
|---|---|---|
| 0.16.0 | 2026-12-21 | Minor. `tcat-fit`: `solver=backward-euler-gated-20x20` on the bed paths (the surface Newton solve run to convergence, at most 20 + 20, instead of a fixed 6 + 6; `bed_start=carrier` implemented under it); and every trial step of a bed fit, not only each start's endpoint, is gated on the certificate. Nothing minted under 0.15.0 changes identity by the contract. |
| 0.15.0 | 2026-12-18 | Breaking for one value. `tcat-fit`: `bed_start=feed` withdrawn (name reserved, refused) and replaced by `carrier`: the run's declared carrier stream over its equilibrium (Boltzmann) surface, polished by a projected hold; the start's residual and any distance outside the simplex join the certificate. `clean` unchanged, so no id minted without `bed_start` changes. |
| 0.14.0 | 2026-12-18 | Minor. `tcat-fit`: `bed_start` (`clean` default, `feed`) on the bed paths: start the integration from the first inlet row over its steady surface instead of an empty bed. Hashed when passed, `clean` canonicalised away, so no existing id changes. |
| 0.13.0 | 2026-12-18 | Minor. `tcat-reduce`: `max_candidates` (integer, hashed, at least 1): how many proposed limits each `limit-ladder` rung refits, least sensitive first. Absent means 4, the value the method used as a constant, and is not hashed, so no existing id changes. |
| 0.12.0 | 2026-12-15 | Minor. `tcat-fit`: `solver=plugin:<name>` on the bed paths (an installed package's solver via the `tcat_fit.axial_solvers` entry-point group), hashed and reported pinned to the plugin's version and source digest. No existing id changes. |
| 0.11.0 | 2026-12-15 | Minor. `tcat-fit`: `bounds` (joint paths; a name-keyed box that may only narrow the specification's, hashed, reported as `bounds_passed`); the joint TST bed fit takes a joint TST fit as its anchor, copied by name. No existing id changes. |
| 0.10.0 | 2026-11-12 | **Breaking; every change since 0.9.0, folded into one version (PI, 2026-11-11/12).** Rules: an unread `--param` key is refused by name (every minting tool); a parameter read from a file is hashed by content; `utility: true` marks a non-minting utility (`tcat-provenance`, `tcat-store`, `tcat-diagram`: no prefix, no hashed parameter, conform checks only what applies); `conformance.fixture` and an implementation's `defaults` (`tcat-ingest`, `tcat-spec`, `tcat-report` carry fixtures). `tcat-design`: `bounds` is a content-hashed rig table with no default (the two built-in names refused), `dt` removed (the fit's forward model is used), identifiable combinations instead of pins. `tcat-fit`: `seed`, `resume_from` removed; `scale` added; `channels`, `dt`, `multistart`, `max_nfev`, `element_s`, `ncp`, `window_s`, `nlp_backend` declared; one gated start rule; a bed spec with no `outlet` gets `convective`; `linear-cn-damped`, `qss-gas-damped` refused (names reserved); per-run `observed_species`, `scale_policy`, `starts`. `tcat-ingest`: `--converter` required, `ir-spectra` accepted, `manifest` hashed. `tcat-calibrate`: IR default baseline `joint-spline`; MS `interpolation` read (`hold_constant`, one entry). `tcat-peaks`: `prominence_reference` added; `count` defaults to `bic`; a far band takes the lone-band width box. `tcat-profile`: `restarts` removed. `tcat-report`: `publication` hashed. `tcat-spec`: `extensions` hashed. Registries: `profile_likelihood` prototype; `hold_constant` prototype, `linear` declared; `kvaerno3-diffrax-rtol1e-3`, `collocation-simultaneous` prototype. Every tool's artifact ids change. Full list: CHANGELOG.md. |
| 0.9.0 | 2026-10-17 | **Additive.** `solvers` gains `sdirk2-gated-20x40`: `sdirk2-damped-20x40` with each Newton phase stopped at convergence (exits at 1e-10 projected and 1e-14 polish, constants of the name; caps and retake rule unchanged). A new accepted value of `tcat-fit`'s hashed `solver`; the default is unchanged, so nothing minted under 0.8.0 changes identity. Decided by the PI 2026-10-17. |
| 0.8.0 | 2026-10-12 | **Additive.** `tcat-fit` gains an optional `parent_seed` input: a `tcat-reduce` artifact whose rung stopped `parent-not-optimal` carries `parent-seed.json` (the parent pushed to the edge of its box along the limit, in the shape of a fit report's anchor, with `seed_of` naming the specification it seeds), and the fit starts there, so the parent refit's provenance cites the rung that found the point. `tcat-reduce`'s output declares the document. No hashed parameter changes; nothing minted under 0.7.0 changes identity. Decided by the PI 2026-10-12 (tcat-campaign-coox#28, route 1 of #37); the bump awaits approval. |
| 0.7.0 | 2026-10-12 | **Additive.** What an id PROMISES is now declared: `output.determinism` (`deterministic`, the default, or `stochastic`) on every tool, recorded in provenance with the payload's `content_sha256`; a store refuses a deterministic id arriving with different bytes and keeps a stochastic one's realizations side by side (`LocalStore.put`). Provenance records `arch` and `tool.package_digest` and no longer records `host` (data standard schema 0.9.0; a VPN hostname had reached a synced record, and the tool's own digest is what the fingerprint index can trace). `git_sha: unknown` mints ephemeral, as `dirty` does. `tcat-fit` gains the hashed `jitter_probe` (k extra descents from the optimum; a change in rank, active bounds or a verdict marks the run stochastic; 0 by default, so nothing minted under 0.6.0 changes identity). `converters` gains `csv`, a pass-through implemented by `tcat-ingest`. The CPU architecture never enters an id, by PI rule: a cache keyed on the machine is a cache for one person. Decided by the PI 2026-10-11 (#16, #17, #18, #22); the bump awaits approval. |
| 0.6.0 | 2026-10-09 | **Additive.** `protocols` gains `custom` (data standard schema 0.8.0: a perturbation no named protocol describes; its design space is each driven input's programmed schedule). `tcat-design` declares what it hashes: `bounds` (new accepted value `rioux-2026-10-08`, a rig envelope as its operators described it), `seed`, `dt` and the new `rig_temperature_k`; `design_budget_s` is declared unhashed. Nothing minted under 0.5.0 changes identity. Approved by the PI 2026-10-08/09. |
| 0.5.0 | 2026-10-04 | **Additive.** `sensor-models` gains `ms-relative-closure` (an internal-standard MS chain for runs that log no analyser pressure), implemented by `tcat-calibrate-ms`. Approved by the PI 2026-10-04. |
| 0.4.0 | 2026-09-30 | **Additive.** `solvers` gains `sdirk2-damped-20x40` (the gradientless default; `backward-euler-damped-20x20` stays by name) and `kvaerno3-diffrax-rtol1e-3`; `tcat-fit` gains the hashed `start_time`/`end_time` (a scored window on the record's clock); `reduction-methods` gains `limit-ladder`, implemented by `tcat-reduce`. An input role may be a `seed` (an initial guess: recorded, not audited against a lockfile); `tcat-fit`'s anchor is one. Nothing minted under 0.3.0 changes identity. Approved by the PI 2026-09-30. |
| 0.3.0 | 2026-09-22 | **Additive.** The IR chain: `tcat-calibrate` gains an optional input role and eleven hashed parameters (canonicalised away where they do not apply, so an MS calibration hashes as under 0.2.0); `tcat-peaks` is declared. |
| 0.2.0 | 2026-09-08 | **Identity derives from the source.** `tool_version` is `<version>+<digest8>`: the tool's contract version plus an automatic AST-normalised digest of its package and every library it declares in the new `Tool.libraries`. The spoke leaves the hashed string; provenance gains `source_digest` and `libraries` (schema 0.3.0) and records the tool's own repository sha. `sdk.provenance.build_record` and `sdk.ids.artifact_id` require `tool_version`. A `solvers` registry holds the hashed solver names, which had never been in one; `tcat-solve` and `tcat-profile` are declared. Breaking: every artifact id changed. |
| 0.1.0 | 2026-08-20 | Initial contract. Restructured the analysis hub from a code repository into a contract repository, symmetric with the data hub: it now holds the contract, one machine-readable declaration per tool, seven capability registries whose entries are the names hashed into artifact ids, a black-box conformance checker, and an optional reference SDK. Implementations moved out to analysis spokes, which may be sandboxes, wrappers, or greenfield tools in any language. The former Python stub modules for sensor models, the model palette, uncertainty methods, and design criteria became capability-registry entries — more useful than stubs, because a declaration says what is missing to anyone who asks, including an agent, whereas a stub only says "not implemented" to whoever runs it. |
