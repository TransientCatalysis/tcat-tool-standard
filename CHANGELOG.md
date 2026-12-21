# Changelog

## 0.16.0 — contract, 2026-12-21

Decided by the PI 2026-12-21. Minor: one new accepted `solver` value on the bed paths. Nothing
minted under 0.15.0 changes identity by this contract; the tcat-fit code change below re-hashes
tcat-fit through its source digest, as every code change does.

**`tcat-fit` `solver=backward-euler-gated-20x20`** (bed paths). The marching bed with its node-local
surface Newton solve stopped at convergence (at most 20 projected + 20 polish iterations, exit
tolerances 1e-10 / 1e-14) instead of a fixed 6 + 6. tcat-kinetics has carried the step since 0.4.0
(`axial.SURFACE_STEPS`, tcat-kinetics#7); tcat-fit could not select it. `bed_start=carrier` is
implemented under it. NOT the default.

**Every trial step of a bed fit is gated on the certificate** (tcat-fit; behaviour, not surface).
The bed fitters gated only each start's endpoint. On the 2026-12-19 Pd seven-temperature joint bed
fit the search walked from a start whose every run certified at 1e-8 into a region where the three
hottest runs' surface solves had not converged (certificates ~1e6): those trajectories fit about 3%
better than any solution there (fragile 35), and the only start was refused at its endpoint after
3 h. A trial point whose trajectory fails the certificate now returns a non-finite residual, which
the trust region treats as a failed step -- the rule the gradientless joint fitter has applied since
2026-09-30. At the failing point both `backward-euler-gated-20x20` (worst 8.5e-8, about 3x per run)
and `backward-euler-damped` at half the step (about 2x) certified all seven runs.

## 0.15.0 — contract, 2026-12-18

Decided by the PI 2026-12-18. Breaking for one value only: `bed_start=feed`, published hours
earlier in 0.14.0, is withdrawn and its name reserved (refused by name). `clean`, the default, is
unchanged, so nothing minted without `bed_start` changes identity.

**`tcat-fit` `bed_start=carrier`** replaces `feed`. The bed starts from the run's DECLARED carrier
stream (`carrier_mol_frac`, the reactor fed with the injector shut) at every node, over the
equilibrium surface under it: the Boltzmann coverages of the reversible steps under the carrier's
gases (CatMAP's standard initial guess; exact when the carrier drives no net reaction, as O2 in He
does for CO oxidation), polished by a projected backward-Euler hold that cannot leave the simplex.
The start's residual over one transit, and any distance outside the simplex, join the certificate.
Why `feed` was withdrawn: it read the first RECONSTRUCTED inlet row. On five of seven measured Pd
temperatures that row carries 16-122 ppm CO from the tracer shift, under which a uniform bed is no
steady state, and its unprojected hold could converge to a root outside the simplex (O2* -7e-6,
O* 1.000008). Found by Gabriel Gusmão's independent replay (TransientCatalysis/examples#1).
Implemented in tcat-kinetics 0.5.0 (`boltzmann.equilibrium_guess`,
`build_operators(carrier_mol_frac=)`) and tcat-fit 0.6.0.

## 0.14.0 — contract, 2026-12-18

Decided by the PI 2026-12-18. Minor: one new hashed parameter whose default is what every bed fit
already computed. Nothing minted under 0.13.0 changes identity.

**`tcat-fit` `bed_start`** (`clean` | `feed`, bed paths only). `clean`, the default, starts the
bed empty with a bare surface and switches the inlet on. `feed` starts from the first inlet row at
every node over the steady surface under it, the state a reactor that has been running on its
feed opens a recording from; the start's residual joins the certificate, so a reactive first row
is refused. Why: on tcat-kinetics#7's sweep of 19 measured Pd and Ru traces at a 0.75 ms step,
the clean start's first front into an empty tube was where the bed's certificate failures and
negative states lived. **Correction (0.15.0):** the claim that all 38 cases (two stencils)
certified from the feed came from a prototype whose start certificate omitted the gas-source term;
on the code as merged, 11 of 19 traces certified. `feed` is withdrawn in 0.15.0. Implemented in tcat-kinetics 0.4.0
(`compile_axial_integrator(bed_start=)`) and tcat-fit 0.5.0; refused under the error-controlled
bed, the simultaneous transcription and plugin solvers.

## 0.13.0 — contract, 2026-12-18

Decided by the PI 2026-12-18. Minor: one new hashed parameter, absent by default. Nothing minted
under 0.12.0 changes identity.

**`tcat-reduce` `max_candidates`.** How many proposed limits each `limit-ladder` rung refits,
least sensitive first. It was a constant of the method (4), so a limit ranked fifth or below was
never refitted: on a Pd/SiO2 CO-oxidation ladder `equilibrate(3)`, the quasi-equilibrium under
discussion with circx (TransientCatalysis/examples#1), ranked seventh of nine proposed moves and
was never tried. Hashed, because it decides which limits are tested; absent means 4 and is not
hashed. A value below 1 or not a whole number is refused.

## Unreleased — scaffold only, 2026-12-17

The tool skeleton's declaration said `contract_version` 0.6.0 through six contract versions, and
every spoke made from it inherited the stale value (the four XAS tools claimed 0.6.0 while CI conformed
them against 0.12.0). It now says the current contract, and
`test_the_tool_skeletons_declaration_claims_the_current_contract` fails until a contract bump moves it
too. No contract change and no artifact identity changes.

## 0.12.0 — contract, 2026-12-15

Decided by the PI 2026-12-15 (review of TransientCatalysis/examples#1, the circx axial
example). Minor: one new family of accepted `solver` values on the bed paths. Nothing minted
under 0.11.0 changes identity.

**`tcat-fit` `solver=plugin:<name>`.** A bed solver from an installed package, declared in the
entry-point group `tcat_fit.axial_solvers` with the built-in compiler signature. Until now the
only way in was writing into `tcat_fit.axial_fit.AXIAL_SOLVERS`, an internal table, which
minted under a bare name that said nothing about the code behind it (two installs of
different code, one artifact id: fragile 2). The value is hashed and reported as
`plugin:<name>@<version>+<digest8>`, the tool identity's source digest over the plugin package
and its declared libraries; a pinned value refuses on code it does not match. Plugin names
stay out of the `solvers` registry (fragile 12); the `plugin:` prefix keeps the namespaces
apart.

## 0.11.0 — contract, 2026-12-15

Decided by the PI 2026-12-15 (the coox-axial PR #1 review). Minor: one new hashed parameter,
absent by default, and one more anchor the joint bed fit accepts. Nothing minted under 0.10.0
changes identity.

**`tcat-fit` `bounds`.** Joint paths only. A JSON object mapping a parameter name of the joint
model to `[lower, upper]`, e.g. `{"dH_O*": [-250, -120]}`: a physical prior passed at fit time
instead of written into a shared specification (PI: energy bounds are passed, not hard-coded).
It may only NARROW the specification's box, and is refused by name when it widens it, names no
parameter, names `log10_scale`, or is not a finite lower < upper. Hashed in one spelling; the
report records each passed box beside the specification's (`bounds_passed`). Measured reason:
a catalyst's differential joint TST fit leaves atomic-O binding undetermined (Pd: dH_O* drifted
to -19 kJ/mol, k_-3 ~ 1e16 /s), and no bed step size certifies a trajectory there.

**`tcat-fit` joint bed anchor.** A joint TST bed fit accepts a joint TST fit report as its
anchor and copies the energies by NAME (it refused one through 0.10.0), so one catalyst's
differential joint fit seeds its bed fit across temperatures.

## Package 0.7.0 — SDK and checker, 2026-11-12

The package that ships contract 0.10.0 (`declarations/VERSION`); the contract-visible items
are listed under 0.10.0 below, by the PI's ruling to fold every change since 0.9.0 into one
version. The declaration-schema additions are optional or relax a requirement
(`conformance.fixture`, an implementation's `defaults`, `utility: true` with no `prefix` or
`durability_default`), so a 0.9.0 declaration that only updates its `contract_version` stays
valid.

**Non-minting utilities.** `declare.is_utility`; `tcat-conform` runs a utility's own checks
(`--version`, `--help` documenting `--store` and `--in`, a bad flag or path exits non-zero with
nothing on stdout) instead of the artifact checks it cannot pass; `tcat-tools check` skips its
prefix; `tcat-tools list` shows `(utility)`. `tcat-provenance`, `tcat-store` and `tcat-diagram`
are declared so.

**The cache serves a hit only when it is the planned computation.**
- `--force` recomputes under the identity-equal hit's id and replaces it. It used to commit
  under today's id while every later plain call kept serving the older, pre-force payload.
- A hit's provenance (tool name, inputs, parameters, tool version, source digest) is compared
  with the plan; a mismatch raises `CacheCollision` naming the fields, in a run and in
  `--dry-run`. The short hash is 24 bits, so collisions are expected at a few thousand
  artifacts of one tool and name.
- A durable request does not reuse an ephemeral hit or one made by dirty code; it recomputes
  under the hit's id.
- `autonomy_level` is read from `TCAT_AUTONOMY_LEVEL` (A0-A5, default A1; refused by name off
  the scale), recorded and never hashed.
- `Tool(known_parameters=...)` refuses an undeclared `--param` key by name: opt-in, a
  collection of names or `"declaration"` (`declare.parameter_names`). `CONTRACT.md` section 2
  states the rule.

**Durability.** An untracked `*.py` file under a package makes it dirty. A wheel built by the
new `setup.py` build hook carries `_tcat_build.json` (commit, dirty), which the SDK reads when
there is no repository, so a clean wheel install mints durable artifacts and a wheel built from
a dirty tree is dirty. Editable installs are unchanged.

**Store.** `staging()` writes an owner record (pid, host, start) beside each staging
directory; `sweep_incoming()` never removes a live owner's directory, removes a dead owner's,
and leaves an unattributable one until it is a week old, returning a `SweepReport`.
`tcat-store sweep` prints each skip with its reason (`--min-age-hours`). `fetch_entry`
re-verifies sha256 on a cache hit, once per process per file, and refetches a damaged file.

**`tcat-conform`** probes every hashed parameter of a probeable type (an enum tries each other
option); a probe must change the id or be refused naming the parameter. A declaration may carry
`conformance.fixture` (argv with `{fixture}`, inline files) or the caller passes
`--fixture-dir`, so a path-input tool's dry-run, determinism and parameter checks run instead of
being skipped. `tcat-tools roadmap` lists `declared` and `prototype` entries by status.

**Removed** (no tool imported them): `sdk.sensors`, `sdk.protocols`, `sdk.interpolation`,
`store.StagedStore`, and the `tools.diagram.command_identity` re-export (use
`sdk.identity.command_identity`). The `interpolation-rules` and `protocols` registries keep
every value and now name real implementations. **New public API**: `sdk.provenance.reverse_dependents`
(was the provenance tool's private helper) and `sdk.short_name` (the name-segment canonicaliser
tools copied).

**Packaging.** Version single-sourced from `tcat_tool.version.__version__`; licence the SPDX
expression `MIT`; `tcat-data-standard>=0.11`; classifiers for 3.11-3.13. The tool skeleton
ships the same `setup.py` and lists `_tcat_build.json` as package data.

## 0.10.0 — contract, 2026-11-12

**Breaking.** Everything contract-visible that changed since 0.9.0, across the hub and every
public tool, folded into one version ahead of the public release (decided by the PI
2026-11-11 and 2026-11-12). Artifact ids of every tool change: each tool's source moved, and
for most the hashed surface did too. Items marked **(breaking)** change what an existing call
computes or refuse a call that used to run; the rest are additive. Implementing spokes'
contract versions: `tcat-design` 0.3.0, `tcat-fit` 0.2.0, `tcat-kinetics` 0.2.0, and 0.2.0 for
`tcat-ingest`, `tcat-calibrate-ms`, `tcat-calibrate-ir`, `tcat-peaks-ir`, `tcat-spectra`,
`tcat-spec`, `tcat-report`, `tcat-profile` and `tcat-reduce`.

**Rules of the contract (`CONTRACT.md` section 2).**
- A tool refuses, by name, a `--param` key it does not read (**breaking** for a call that
  passed one). Every minting tool now does: through the SDK's `Tool(known_parameters=...)`, or
  its own documented equivalent (`tcat-design` at planning, `tcat-ingest`, which reads no
  `--param` at all, `tcat-fit` per path: a declared parameter the dispatched path does not read
  is refused too).
- A parameter read from a file is hashed by its content, never its path.
- **Non-minting utilities.** A declaration may set `utility: true`: a command that reads the
  contract's records and commits no artifact (`tcat-provenance`, `tcat-store`,
  `tcat-diagram`). It has no `prefix`, no `durability_default` and no hashed parameter (the
  schema enforces the last); `tcat-tools check` does not ask for the tool contract from it, and
  `tcat-conform` checks only what applies (`--version`, `--help`, a bad flag or a path where an
  id belongs exits non-zero with nothing on stdout, stdin not read).
- **Conformance fixtures.** A declaration may carry `conformance.fixture` (argv with
  `{fixture}`, inline files), so a path-input tool's dry-run, determinism and hashed-parameter
  checks run instead of being skipped; `tcat-ingest`, `tcat-spec` and `tcat-report` carry one.
  An implementation entry may state its own `defaults`, and `tcat-conform` never probes a value
  equal to the implementation's default (the MS and IR calibrations default `sensor_model`
  differently). `tcat-conform` probes every hashed parameter of a probeable type.

**`tcat-design`.**
- **(breaking)** `bounds` is a rig table the campaign supplies, declared `object` with no
  default, passed as a JSON file path, as the object, or as `generic-example` (every number
  invented), and hashed by its validated, normalised content. The former names
  `prototype-2026-08-25` (the old default) and `rioux-2026-10-08` are refused with how to pass
  a file; a run with no table is refused. The table carries the pressure, flow and co-feed the
  code used to hard-code.
- **(breaking)** `dt` is removed: candidates are integrated with the fit's own solver, time
  step and observed species. The per-temperature design scores only the fitted temperatures,
  each against its own run's posterior, on the fit's free set; two constants that are one
  degree of freedom are designed on as their identifiable combination (`log10(k1/k_1)`)
  instead of pinning one. Each block's prior box takes the scale box the fit recorded.
- Report fields: `blocks` (free, held with reasons, combinations, Ds targets, `prior_box`),
  `forward_model` (`solver`, `dt_s`, `observed_species`, `observed_species_from`),
  `temperature_grid`, `n_candidates_in_grid`, `refusals`. Declared defaults now stated:
  `criterion=ds-optimal`, `protocol=prbs`, `n_candidates=240`.

**`tcat-fit`.**
- **(breaking)** Removed: `seed` and `resume_from` (declared, never read). `method` other than
  `laplace`, `rtol` off `kvaerno5-diffrax`, and every parameter the dispatched path does not
  read are refused by name.
- New hashed parameters: `scale` (`fitted`, the default and canonicalised away, in a box of
  fixed width centred on the record's physical site-count scale where the record states one;
  `physical`; or a log10 value); and declared at last, as the code already read them:
  `channels`, `dt`, `multistart`, `max_nfev`, `element_s`, `ncp`, `window_s`, `nlp_backend`.
  `model` defaults to `microkinetic`; `start` names its four values.
- **(breaking)** One start rule on every path (the seeds, then draws within one decade of the
  centre in log10, clipped to the box; per-temperature starts used to be uniform over the box).
  Every start is gated on the integrator certificate on every path, the bed included; a fit
  with no admissible start is refused. `identifiable` also requires that the parameter is not
  beyond the linearization.
- **(breaking, bed)** A specification that names no `outlet` gets the conservative
  `convective` closure (the reference's `psu` closure must be named; `velocity` still defaults
  to `psu-variable`, the reference's treatment, with `frozen` the alternative).
- Solvers: `linear-cn-damped` and `qss-gas-damped` are refused (code removed; names reserved
  in the registry); `backward-euler-damped-6x6` is refused by the tool and kept in the library;
  `kvaerno3-diffrax-rtol1e-3` and `collocation-simultaneous` are `prototype` (experimental).
  `kvaerno5-diffrax`'s certificate is 0 or +inf.
- Inputs: one classifier (`tcat_kinetics.data.classify_fit_inputs`) sorts a fit's inputs into
  data and seeds for the fitter, `tcat-profile` and `tcat-reduce` alike.
- Report fields: per run `scale_policy` (with the box searched), `starts`, `observed_species`,
  `multistart_total`/`multistart_refused`, `solver` and `channels` read from the fit; at the
  top level `observed_species` (a list, as the joint report always wrote it); the ensemble's
  `sampled`/`not_sampled` and `ridges` (a pair that is one degree of freedom is held along its
  ridge direction and its determined combination is drawn, rather than both parameters held). The solution geometry treats a numerically null column (norm below
  sqrt(eps) of the largest) as null rather than free, and reports flat directions in a reduced
  basis, one pivot parameter each: a dead column had inflated the rank and read as every flat
  direction at once.

**`tcat-ingest`.**
- **(breaking)** `--converter` is required (`ms-csv` used to be the silent default);
  `ir-spectra` is accepted, with structural checks of the container; a manifest that is not
  the canonical layer is refused. New hashed parameter `manifest`: the document's content
  minus its free-text notes and file locations. Every `--param` key is refused.

**`tcat-calibrate`.**
- **(breaking, IR)** The default `baseline` is `joint-spline` (was `rubberband`). A band
  specification is read by parameter NAME (`mu_/h_/w_<tag>`); a stated height bound is a cap;
  an empty or inverted box is refused by name; the reference calibration must record the
  reference spectrum's sha256.
- **(breaking, MS)** `interpolation` is read: only `hold_constant` on a single calibration
  entry; any other value, and a multi-entry calibration, is refused (the rule had been hashed
  and ignored). A raw-layer or derived signal is refused. Both implementations write a derived
  record whose provenance is the artifact's own id, validated before commit.
- `interpolation-rules`: `hold_constant` is `prototype`, `linear` is `declared`.

**`tcat-peaks`.**
- New hashed parameter `prominence_reference` (`median`, default; `max`, kept by name: on
  synthetic data with a shoulder near a fifth of the main band's height and a weak band under
  a tenth, it missed both).
- **(breaking for a default call)** `count` defaults to `bic` (was `prominence`).
  The sweep over the count stops once BIC has risen at a declared number of consecutive k
  past its best (recorded as `extensions.band_count.sweep`), and each gas comparison fits only
  the wavenumbers that species' envelope can reach (recorded per test as `window_cm1`): on a
  noisy 27-anchor movie the two together took discovery from about 10 minutes to under 2.
- **(breaking)** A band far from every neighbour takes the lone-band WIDTH box: the fwhm
  ceiling is `fwhm_ceiling` times min(spacing, the lone-band spacing), recorded as
  `extensions.bounds_rule.width_spacing` and per band as `width_spacing_cm1`. A lone anchor's
  boxes come from the lone-band spacing; heights carry no bounds in the specification; two
  anchors sharing a name are refused; the specification records no host and no clock.

**`tcat-reduce`.** The emitted model-spec is the last ACCEPTED child; new report fields
`child_verdict`, `child_rung`, `accepted_rungs`. A guarded refit is judged by the scoring
gate. Every refit runs under the parent fit's `scale` policy.

**`tcat-profile`.** **(breaking)** `restarts` is removed (only best-of-two was implemented).
The walk's box for the scale is the one the fit recorded. New report field `ended_because`
per walked constant and side.

**`tcat-spec`.** `extensions` is hashed (minus its own `artifact_id` stamp); every `--param`
is refused.

**`tcat-report`** (`prototype`). New hashed parameter `publication`: the whole publication
document (only its id was hashed); a cited artifact absent from the store is refused.

**Registries.** `uncertainty-methods`: `profile_likelihood` is `prototype`, implemented by
`tcat-profile`. `laplace_marginalized` and `models`' deprecated `co-ox-5step` read "not
publicly implemented". `circx` is credited as an affiliated back-end that is not yet public.
Declared-but-unimplemented values stay as the public roadmap.

**Why 0.10.0 and not 1.0.0.** By `COLLABORATION.md` section 5 several items are the **major**
row (accepted values and defaults removed, parameters removed, defaults changed). The one
earlier breaking change (0.2.0, identity from source) was numbered as a minor of the 0.x
series and marked "Breaking"; the PI chose the same here and chose to fold every change since
0.9.0 into this one version.

## Unreleased — SDK, 2026-11-02

**A `git+https://...@<sha>` install mints durable again** (#27). Since contract 0.7.0 a tool
with git sha `unknown` mints ephemeral, and the warning told users to install from a
`git+https` URL, which never has a `.git` directory, so following the advice still gave
ephemeral artifacts. `ToolIdentity.git_sha` now reads PEP 610's `direct_url.json` for a
NON-editable VCS install and records `vcs_info.commit_id` (short form). This applies only when
that distribution's copy of the package is the one that ran. Editable installs are still read
through git, because only git can say whether a tree is dirty. No contract change and no
artifact id moves: the sha is recorded and never hashed. The stale inline comment in
`_durability` is corrected.

## 0.9.0 — contract, 2026-10-17

Decided by the PI 2026-10-17 (walltime lever 2). Minor: one new accepted value in the
`solvers` registry. The default solver does not change, so nothing minted under 0.8.0
changes identity.

**`sdirk2-gated-20x40`.** The same SDIRK2 scheme, Newton caps and backward-Euler retake rule
as `sdirk2-damped-20x40`, but each stage's two Newton phases stop once they have converged:
the projected phase at max|f| <= 1e-10 and the polish at max|f| <= 1e-14. The capped solver
runs all 20 + 40 iterations every stage, and the integration time is linear in that count.
Measured on a joint transition-state-theory fit of real PRBS data: residual and Jacobian
evaluations several times cheaper and the whole joint fit several times faster, in the same basin. It stops earlier, so it is a different
computation under its own hashed name, and the two tolerances are constants of that name.
Implemented in tcat-kinetics (`integrate._phase`, every mechanism path); the axial bed's
surface solve is not gated yet.

## Unreleased — declaration prose, 2026-10-14

`tcat-fit`'s `start_time` / `end_time` are no longer "differential reactor only". tcat-fit#22
honours them on the axial bed, with the same meaning:
- only stamps in the window are scored;
- the bed is integrated from a clean bed 5 s earlier, with the inlet reconstructed over the
  whole record before it is cut.

`collocation-simultaneous` still refuses them. No parameter, value or kind changes, and
nothing minted changes identity: an axial fit that passed either parameter was refused
before, so no artifact carries one. Whether accepting a previously refused value on a new
path warrants a patch bump of the contract is left to the PI (tcat-reduce#13).

## 0.8.0 — contract, 2026-10-12

Decided by the PI 2026-10-12 (tcat-campaign-coox#28; route 1 of the design note on
tcat-campaign-coox#37); the bump awaits approval. Minor: an optional input role and a declared
payload file. Nothing minted under 0.7.0 changes identity.

**A parent that is not an optimum can be refitted from where the ladder found that out.** Since
tcat-reduce#11 a rung stops `parent-not-optimal` when a reachable child fits better than the
parent. The point to refit from is now written into the reduce artifact as `parent-seed.json`
(joint: `parameters`/`theta`; per temperature: `runs[]` with `temperature_K`, `constants`,
`log10_k`, `log10_scale`; plus `seed_of`, the spec_id it seeds, and `from_rung`), and
`tcat-fit` accepts that artifact as a new optional `parent_seed` input. The refit's provenance
then names the rung that found the point. A hashed `start_point` parameter was the alternative
and was rejected: the point's origin would not be an input, so the lineage would be lost.

The lockfile audit (`seed_kinds`) cannot tell this role from `model_spec` by kind, since both
accept `model-spec`, so it walks the reduce artifact as evidence. That is stricter than a seed
needs and harmless (the rung ran on the pinned toolchain); a position-aware audit would make it a
true seed and lives in tcat-campaign-standard.

## 0.7.0 — contract, 2026-10-12

Decided by the PI 2026-10-11 on #16, #17, #18 and #22; the bump awaits approval. Minor:
a declared property, recorded fields, a hashed parameter with a no-op default, and a registry
value. Nothing minted under 0.6.0 changes identity. Needs tcat-data-standard schema 0.9.0
(its PR #14), which carries the provenance fields.

**What an id promises is declared** (#22, stage 1). `output.determinism` on every tool:
`deterministic` (the default: one id, one set of bytes) or `stochastic` (one id, one
computation, realizations told apart by the payload's `content_sha256`). The SDK records both;
`LocalStore.put` refuses a deterministic id arriving with different bytes
(`ArtifactCollision`) and files a stochastic one's new bytes under
`<id>/realizations/<digest>/`. Why: one joint fit was minted as one id on two
CPU architectures with different parameters, and a collection would have put two results under
one identity. The architecture never enters the id (a cache keyed on the machine is a cache for
one person); stage 2, flagging a run stochastic from its robustness checks, follows once
`tcat-fit` reports them.

**Provenance stops naming the machine** (#17): `arch` (`platform.machine()`) replaces `host`,
which a VPN hostname had reached. **And can be traced** (#16): `tool.package_digest` is the
tool's own digest, the one `.tcat-fingerprint.json` indexes; `source_digest` is a combination
the index never sees.

**`git_sha: unknown` mints ephemeral** (#18), as `dirty` does. PROMOTION.md promised that only
committed code mints durable; a tree installed without git metadata is as unrecoverable as a
dirty one. A release wheel passes its sha through `git_sha_value`.

**`tcat-fit`'s `jitter_probe`** (hashed, default 0): k extra descents from the optimum with a
~1e-10 relative jitter; any change in rank, active bounds or a verdict marks the run
machine-sensitive. **`converters` gains `csv`**, a pass-through implemented by `tcat-ingest`
(tcat-ingest#9).

## 0.6.0 — contract, 2026-10-09

Approved by the PI (`custom` 2026-10-08; `tcat-design`, PR #20, 2026-10-09). Minor: accepted
values and a hashed parameter added. Every declaration now targets 0.6.0, and `CONTRACT.md`'s
version lines and history table are current again (they had stayed at 0.4.0; #19).

`protocols`: `custom`, for data standard schema 0.8.0's custom protocol (a perturbation no
named protocol describes: a potential step or sweep, impedance, a cooling profile). Its design
space is the programmed schedule of each driven input. Minor: it adds an accepted value to a
hashed registry.

`tcat-conform --declaration PATH`: check a tool the hub does not declare against a LOCAL
declaration in the hub's format, kept in the tool's own repository. For spokes outside the
collaboration (another domain, a one-way user), which use the contract without sending a
declaration to the hub. The file is validated against the hub's tool schema (so the name still
takes the `tcat-` prefix) and may not claim a hub tool's name. Tooling, not contract.

`tcat-design` (tcat-tool-standard#14): the declaration now lists what the implementing
spoke has hashed since Stage 2 and what it added on 2026-10-08. Hashed: `bounds` (a named
design-bounds table; new accepted value `rioux-2026-10-08`, the rig as its operators described it),
`seed`, `dt`, and the new `rig_temperature_k` (the rig's current temperature; with it the
ranking is information per wall-clock hour). Unhashed by design and now declared as such:
`design_budget_s`. Minor per COLLABORATION section 5 (a new hashed parameter and a new
accepted value).

## Unreleased — scaffold only

The tool skeleton's `conform.yml` explains the outside-the-org case: a spoke in a personal
account (`tcat-spoke init --kind tool --owner`) needs a REPOSITORY secret `TCAT_HUB_TOKEN`,
and the missing-token error says so. No source change; no identity moves.

## Unreleased — SDK, not contract

`provenance.build_record` fills `environment.packages` on durable records: every
installed distribution with a module imported in the minting process, by version
(`provenance.loaded_packages`). The field has been in every provenance schema since
0.1.0 and was never populated. Recorded, not hashed, so no artifact id moves: identity
covers our source, and a jax or scipy release could otherwise change a number under an
unchanged id with nothing in the record to say so.

## 0.5.0 — contract, 2026-10-04

Approved by the PI 2026-10-04 (COLLABORATION section 5). Minor: one accepted value added.
`sensor-models`: `ms-relative-closure`, an internal-standard MS chain (relative response
factors, closure normalisation), for instrument exports that log no analyser pressure.
Every declaration now targets 0.5.0. `tcat-calibrate-ms` implements it, and now dispatches
on `sensor_model` instead of hashing it unread.

## 0.4.0 — contract, 2026-09-30

Approved by the PI 2026-09-30 (COLLABORATION section 5). Minor: every change adds a
name or a parameter. `solvers`: `sdirk2-damped-20x40` (the gradientless default since
2026-09-29) and `kvaerno3-diffrax-rtol1e-3`. `tcat-fit`: hashed `start_time` / `end_time`
(replacing the never-released `pulses`). `reduction-methods`: `limit-ladder` (five moves, own-
direction proposal, reachability; `tcat-reduce`). Every declaration now targets 0.4.0.

Added 2026-10-01, same release: an input role may declare `seed: true` (schema), and
`tcat-fit`'s `anchor` does (and is now marked `optional`, as its description always said). A
seed is an initial guess: recorded in provenance and required to be present, but a lockfile
audit neither holds it to the pinned code nor walks its ancestry (PI: initial guesses need to
be recorded, not reproduced). `declare.seed_kinds` / `is_seed` recover the role from the
input's kind; `tcat-diagram`'s lockfile check uses `diagram.evidence_ids`.

`tcat-profile` moves from declared to prototype (2026-10-01), implemented by the new
[`tcat-profile`](https://github.com/TransientCatalysis/tcat-profile) spoke: a hashed `run`
parameter (a walk is per run), and its input role accepts `uncertainty-ensemble`, the kind a
fit actually emits.

## Unreleased — declarations only, 2026-09-28

Latest (evening): `limit-ladder` has **four moves and no irreversible one**. `irreversible(i)`
(k_-i -> 0) was removed rather than made opt-in: it sets one K_i -> inf and breaks the cycle
constraint thermodynamic closure enforces, and an unconstrained per-temperature fit cannot
see the violation. Three extensions recorded in the same entry: the Briggs-Haldane `qss`
takes a REVERSIBLE consumer (the merged step's reverse is k_-p k_-j / k_j, detailed balance on
the numerator, so no irreversibility is assumed); `equilibrate` acts on a closure-constrained
step (K derived, `constraint.equilibrated: true`, only the forward goes); and the same moves
act on a JOINT thermodynamic fit in the physical parameter space (an equilibrated step drops
its (prefactor, barrier) pair with nothing added; a Q carries an (dH_Q, dS_Q) pair; the child
is refitted jointly, warm from the parent by lineage). `tcat-reduce`'s `blocked_on` shrinks to
`mbam` and the bed. Text only; no version bump.

Later the same day: `limit-ladder`'s entry describes five moves. `qss` (Briggs-Haldane: an
intermediate's consumers loaded together with the same sign) and `lump` (an equilibrated step's
K and its consumer's k with opposite signs) are the cross-step limits; both need the data
standard's schema 0.6.0 structured `rate_law` (its own pull request; approved by the PI
2026-09-30). The registry name does not change: the procedure's family is
the same and the source digest already re-hashes the tool.

No version bump, for the 2026-09-20 reason: the runtime never reads these files, so nothing
minted before this commit changes identity.

- **`reduction-methods` gains `limit-ladder`** (status `prototype`, implemented by
  [`tcat-reduce`](https://github.com/TransientCatalysis/tcat-reduce), conformance checked
  2026-09-28, 18/18). Boundary limits proposed from the fit's flat directions -- k_i and k_-i
  loaded together: quasi-EQUILIBRATE the step (one free `K{i}` in place of two; species pooling
  when the step joins two adsorbates); k_-i alone: make it IRREVERSIBLE; k_j alone on an
  irreversible consumer of a one-producer intermediate: MERGE the two steps -- each refitted
  warm from the parent's optimum and gated by the F-form likelihood ratio at the effective
  sample size (Maiwald et al. 2016's classification; Transtrum & Qiu's limit property; Radulescu
  et al.'s pooling). No geodesic and no second derivatives, which is why it runs today and
  `mbam` does not. The level, candidate cap and scoring multistart are constants of the name.
- **`tcat-reduce`: `declared` -> `prototype`**, `tcat-reduce` registered under `implementations`
  with four stages. `step_tolerance`'s description now says a non-geodesic method REFUSES it
  rather than hashing a value it ignores; the output description names the
  evidence each method records; `blocked_on` lists what remains (mbam, the bed, joint fits,
  closure beside an equilibrated step), each with its follow-up.
- Two facts recorded here because the declarations cannot carry them. `equilibrated` in the
  model-spec schema was parsed by `tcat-kinetics` but integrated FORWARD-ONLY until this date;
  it is now an index-1 DAE inside the gradientless backward-Euler step under the same solver
  name, with both goldens bit-identical for specs without such steps, and every other integrator
  refuses by step name. And the first measured reduction (a CO-oxidation fit's
  flattest direction, spanning two steps) was REJECTED at a residual ratio far above the
  threshold: a direction spanning two steps is read step by step, and the refit says
  what the reading costs, which is the gate working rather than failing.

## 0.3.0 -- the IR chain arrives, 2026-09-22

**Contract minor bump**, because the surface a caller can invoke grew (COLLABORATION.md section 5):
`tcat-calibrate` gained an optional input role and eleven hashed parameters, and a declared tool was
added. Nothing already minted changes meaning -- every new parameter is canonicalised away where it
does not apply, so an MS calibration hashes exactly what it hashed under 0.2.0.

- **`tcat-calibrate` takes an optional `model` input (`model-spec`)**, routed by document kind,
  `max` inputs 4 -> 5. The band list a spectroscopic implementation fits to each frame is a
  HYPOTHESIS about the sample -- which bands exist, roughly where -- and the framework's rule is that
  hypotheses are model-spec artifacts, never parameters or registry names: a discovered
  list and a literature list are then `--in <spec>` apart and can never collide on one id. The MS
  implementation takes none and refuses one.
- **Eleven IR parameters declared on `tcat-calibrate`**, each saying which `sensor_model` reads it
  and stating that an implementation canonicalises it away elsewhere: `baseline` (+ `_lambda`, `_p`,
  `_iterations`, `_bases`), `solver` (`slsqp-reference` | `trf-jax`), `warm_start`, `stride`,
  `frames`, `window_cm1`, `sensitivity`. All hashed. The solver name is hashed because two solvers
  are two computations, and that was measured to matter: the two solvers disagree on overlapped-band areas by tens of
  per cent where SLSQP stops early on a flat valley.
- **`tcat-peaks` is declared and implemented** (prefix `band`): a 2-D absorbance dataset in, a band
  model-spec out. A new declaration because the output KIND differs (lever 4). Named `peaks`, not
  `discover` -- `discover` is reserved in spirit for mechanism discovery, which the model-spec
  schema's own example derivation already names. Its first implementation is `tcat-peaks-ir`.
- **New hashed capability registry `peak-methods`**, holding `pca-saliency` (G. L. Sly, PSU, 2026),
  status `available`.
- **`sensor-models`**: `ir-absorbance` and `ir-band-area` added as `available`; `ir-coverage` stays
  `declared` with its `blocked_on` narrowed to extinction coefficients and band assignments -- the
  export-format half of the old blocker is answered.
- **`converters`**: `ir-spectra` `declared` -> `available`, on the `ms-csv` precedent (the name
  refers to the converter the IR data spoke runs).
- `tcat-calibrate-ir` registered under `implementations` with its five stages; conformance checked
  2026-09-22. Both new spokes declare the library `tcat-spectra`.

Two facts recorded here because the declarations cannot carry them. The first Zarr in the framework:
the IR canonical and absorbance layers are `(frames x wavenumber)` arrays in one ZipStore file each,
channels keyed by array name as `dataset.schema.json` always allowed and nothing had ever used. And
the standard's advisory "rung `working` with no date" on a spoke manifest asks for a field
(`entered_at`) that `spoke_maturity` refuses -- a validator advising an edit its own schema rejects,
noted for the data standard rather than fixed here.

## Unreleased — declarations only, 2026-09-23

Again no version bump, for the reason the 2026-09-20 entry gives. Four parameters and two stages
are added to the IR declarations so that the IR chain's rigor pass can be conformed against them;
the runtime never reads these files, so nothing minted before this commit changes identity.

- **`tcat-calibrate` gains `weighting` (`none` | `noise`, default `noise`), `noise_frames`
  (`lo:hi`, ir-absorbance only) and `gas_temperature` (`resolved` | `fit` | kelvin, default
  `resolved`)**, and a `noise model` stage. `noise` whitens the residual with the absorbance
  container's per-wavenumber sigma and its AR(1) correlation length, so the fit is a
  maximum-likelihood fit and each band area carries a conditional standard error rather than a
  post-hoc residual scale. `gas_temperature` exists because the gas above the bed has ONE
  temperature for the run: estimated per frame, a buried CO envelope ran to its temperature ceiling and
  served as a pedestal under the surface bands while the isolated CO2 envelope read a physical
  value in the same frames; `resolved` estimates T once from the most isolated species over sampled frames and
  holds it everywhere.
- **`tcat-calibrate` also gains `smoothness`** (number, default 0, canonicalised away at 0): a
  second-difference penalty coupling the frames' parameter trajectories, needing
  `weighting=noise`. Measured on consecutive frames of a real export: a moderate weight cut the
  area-trace roughness severalfold for a negligible rise in the data chi-square.
- **`tcat-calibrate` gains `lineshape`** (`spec` | `pseudo-voigt` | `free-eta` | `split`, default
  `spec`): the band profile family, hashed. Added because the linear-CO band on Pd particles is
  asymmetric and a symmetric pseudo-Voigt at fixed eta left chi-square per point far above one on the
  high-coverage frames of a measured export; a split profile is the mildest general remedy and a
  free per-band eta the other. `gas_temperature=resolved` now holds the instrument line width
  with the temperature, both from the resolved species.
- **`tcat-peaks` gains `segments`** (`auto` | integer, default `auto`) and its `gas` rule becomes
  a BIC decision rather than a position test. Measured on a real export: the position rule
  absorbed a narrow surface carbonyl into the much wider gas-CO P branch
  because it sat a few cm-1 from the branch maximum, and the fit then used the template as a pedestal
  (chi-square per point fell severalfold on a post-switch frame once the band was allowed). Regime
  discovery exists so a species present in one regime only is not outvoted by the whole run; a
  regime anchor earns its band by BIC on that regime's frames, because a relative prominence floor
  otherwise admits a quiet regime's noise peaks (measured).
- **`tcat-peaks` gains `gas` (`auto` | `none` | comma list, default `auto`) and `count`
  (`prominence` | `bic`, default `prominence`)**, and a `gas species and band count` stage. An
  anchor at a P or R branch maximum is a wing of one species, not a band of its own, so it leaves
  the band list for `extensions.gas_species`; `bic` turns the band count into a model comparison.

## Unreleased — declarations only, 2026-09-20

**No version bump, deliberately.** `tcat_tool/version.py` is hub source, so `__version__` is a
re-hash lever whether or not anyone means it as one: bumping it was measured to move the hub's
source digest (037a9e2b -> d678e2c9) and therefore the identities of the three tools implemented
here -- `tcat-diagram`, `tcat-provenance`, `tcat-store` -- whose behaviour these declarations do
not touch. Minting new ids for an identical computation is the churn content addressing exists to
prevent, so the version waits for a change that earns it. The six science tools were unaffected
either way: their digests are over their own packages, and the hub version is reported beside
them rather than hashed into them (measured, both before and after).

- **`tcat-reduce` is declared** (status `declared`, prefix `red`): a model-spec in, a model-spec
  out. Every other tool moves an analysis along the pipeline; this one moves sideways at the model
  layer and hands the result back to `tcat-fit`. It exists because reducing a mechanism and holding
  parameters fixed are different operations and the framework could only express the second: the
  estimability machinery RANKS and HOLDS, so the model keeps every parameter and the held ones bias
  whatever stays free, while a reduction REMOVES, by evaluating a limit of the parent that is itself
  a valid model. A pipeline offering only the first keeps reporting conditional intervals on
  parameters the experiment cannot see.
- **New hashed capability registry `reduction-methods`**, holding `mbam` (Transtrum & Qiu 2014).
  One name on purpose: the graph-based family (DRG, DRGEP, CSP, lumping) belongs there and waits on
  the same catalyst down-select `models.reduced-mkm` waits on, and a registry name nobody can act on
  is a promise rather than a plan.
- Neither is implemented, and both say what blocks them. For `mbam` it is second-order derivatives
  this tree cannot yet certify — the geodesic's metric is the fit covariance, and where the geodesic
  stops IS the answer, so an error there does not widen a band, it removes the wrong parameter and
  returns a different mechanism with no error anywhere — plus a symbolic boundary-limit step that
  published applications leave to a human.
- **Nothing re-hashes.** Verified by measurement, not argument: the six implemented tools print
  byte-identical identities before and after. A registry name enters an id only when a tool reads
  it, and no tool reads this one yet — which is exactly why reserving the name now is free and
  agreeing it later across three institutions would not be.
- The model-spec schema needed no change: `derived_from` and `derivation` have carried this
  lineage since 0.2.0, with "DRC-reduced at 500 K" as one of their own examples. What was missing
  was the tool that writes them.

## 0.6.1 — 2026-09-09

- `command_identity` moves from the diagram tool to `tcat_tool.sdk.identity`, where three callers can reach it without importing a tool. Re-exported from `tools.diagram` for compatibility.
- `tcat-diagram`'s declaration now leads with what it is mostly for: rendering a CAMPAIGN from the records that prove it, with the lockfile audited beside the lineage. The single-artifact and schema modes are described as the narrower ones they are.

## 0.6.0 — 2026-09-09

- **The tool-spoke skeleton ships here** (`tcat_tool/scaffold/tool`, materialised by `tcat-spoke init --kind tool`); `tcat-tool-spoke-template` is retired.
- **The tutorials moved to `tcat-campaign-standard`**, where they run on the notebook kit every campaign uses and can describe the whole stack; `examples/` here is gone, with the toy tools and their tests.

## 0.5.2 — 2026-09-09

`build_record` without a `git_sha_value` records the sha of the SDK's own package directory,
not of the whole hub tree. A notebook builder's uncommitted file had marked a hand-seeded
calibration `dirty` while every tool in the same run recorded clean — the wrong granularity,
in the SDK's default.

## 0.5.1 — 2026-09-09

The single-file identity digest uses the data standard's text normaliser (0.5.1), so a
script tool's identity is interpreter-independent like a package's. Found by CI: the hub's
own fingerprint check passed on 3.11 and failed on 3.12 because `ast.dump` differs between
them — the same source, two digests, two identities. Every digest moves once.

## 0.5.0 — 2026-09-09

**The repository is `tcat-tool-standard` and the package is `tcat_tool`** (were `tcat-analysis` / `tcat_analysis`). "Analysis" named a hub that implements no analysis; the three standards now read data / tool / campaign (`ARCHITECTURE.md`, "Names"). Console scripts (`tcat-tools`, `tcat-conform`, `tcat-provenance`, `tcat-diagram`, `tcat-store`) and contract 0.2.0 are unchanged; import paths and the dependency name `tcat-tool-standard` are the whole change. The spoke template is `tcat-tool-spoke-template`. Every tool's identity digest moves once, because its source imports the SDK by name — the one re-hash Stage 2 opens with, after which extraction moves directories and no id.

## 0.4.3 — 2026-09-09

`tcat-tools show` no longer crashes on a declaration that omits the optional `inputs.max`
(tcat-solve, tcat-profile). Found by CI on the 0.4.2 push: `check` accepted what `show`
could not render, and nothing local ran `show`. Now every declaration is rendered in both
forms by a test.

## 0.4.2 — 2026-09-08

`tcat-diagram` catches up with contract 0.2.0 and the campaign lockfile.

- **The block face shows the identity the id hashed** — `<version>+<digest8>` — with the
  spoke after it; and each block carries the tool's declared `libraries` (name, version,
  digest), so a reader can see *which* library moved a digest rather than only that it moved.
  `--check` compares `libraries` like every other field.
- **A campaign diagram draws the record's lockfile** (`campaign.spokes` pins, schema 0.3.0)
  and embeds it; rendering reports any member whose recorded code is not the pinned code, and
  `--check` fails on it by artifact and by pin against the STORE's records — so a store
  re-minted under other code fails even when every block still agrees with its own record.
  Library pins are checked against `tool.libraries`. A record that pins no tool is not blamed.
- **`--replay --execute` asks each command `--version` first** and tells the two meanings of a
  moved hash apart: under a *different* installed identity the re-mint is identity working
  (noted, consumers rebased, no failure); under the *same* identity a moved hash means
  something the tool reads is not hashed, or the tool is nondeterministic, and
  the replay now says exactly that instead of "the diagram no longer describes this pipeline".

## 0.4.1 — 2026-09-08

`git_sha` narrows "dirty" to the paths asked about, and the identity asks about the
tool's and its libraries' **package directories**. Uncommitted code makes an artifact
ephemeral; a modified notebook, README or fixture elsewhere in the repository does
not, because it changes nothing the sha is recorded to recover. Found when a
notebook builder wrote its own tracked exhibit and the next build in the same tree
was refused for it.

## 0.4.0 — 2026-09-08 · contract 0.2.0

**A tool's identity derives from its source. The version is the contract.**

`tool_version`, the string every artifact id hashes, is now `<version>+<digest8>`:
the tool's **contract version** — a human-maintained semver bumped only when the
invocable surface changes — plus the first eight hex of a digest computed at run
time over the tool package's source with docstrings and comments stripped, combined
with the same digest of every `tcat-*` library the tool declares in `Tool.libraries`.

Why. The hand-maintained spoke version failed both ways in one week: too rarely
(edited source at an unbumped version minted ids claiming to be the committed code's)
and too often (0.1.0 → 0.10.2 in five days, three numbers never committed) — while
`tcat-spoke fingerprint` was already computing the truth and using it only to check
the human. Two sessions in one working tree then forked a store 30-to-1 under one
version string, and four notebooks were built against three source states stamped
alike. Identity that is a property of the source dissolves all three: a code change
re-hashes exactly the tools whose closure includes it, a comment edit re-hashes
nothing, two trees with different source cannot mint one id, and nobody bumps a
version for a bug fix.

What changed, and what breaks:

- `Tool` gains `libraries: tuple[str, ...]` — the import names of the `tcat-*`
  libraries whose source is part of this tool's identity. Declared, not discovered
  (a runtime import walk sees whatever else the process loaded and misses lazy
  imports); `sdk.identity.import_closure` measures the actual closure so a spoke
  can assert declared ⊇ measured. **A Tool that omits a library it imports has an
  incomplete identity.**
- `Tool.tool_version` is `<version>+<digest8>`; `Tool.identity` (`sdk.identity.ToolIdentity`)
  exposes the digest, the per-library record and the repositories involved. The
  spoke is no longer in the hashed string — the digest already distinguishes two
  implementations of one declared tool.
- The identity is taken over the module where the `Tool` is **defined**, captured
  at construction, so a stub (`run=None`) plans the same id its implementation
  mints and `--dry-run` still stages a pipeline.
- Provenance records `tool.source_digest` and `tool.libraries` (schema 0.3.0), and
  `tool.git_sha` is the **tool's own** repository's sha, not the analysis hub's —
  which could not see the spoke at all, so a spoke running edited source used to
  mint `durable` on the strength of the hub being clean. `durable` now requires
  the tool's repository and each library's to be clean; a wheel is not dirty.
- `sdk.provenance.build_record` and `sdk.ids.artifact_id` **require** `tool_version`;
  defaulting it to the hub's version was the pre-0.3.0 bug for any direct caller.
- `tcat-diagram` rebuilds the hashed `tool_version` from `version` + `source_digest`.
- Declarations move to contract **0.2.0**. New: a `solvers` capability registry (the
  hashed `solver` values had never been in one), and `tcat-solve` and `tcat-profile`
  declared with `status: declared` and a `blocked_on`.

**Every artifact id in the project changed.** Old artifacts stay valid and stay
explainable; their provenance names what they were.


## 0.3.0 — 2026-09-02

**A tool's identity is `spoke@version`, and both halves are hashed.**

Until this release `tool_version` defaulted to the *hub's* version and
`Tool.spoke` was documented "informational, never identity". Two consequences,
both of the class `CONTRACT.md` calls the worst available — wrong bytes under a
correct-looking id, with no error anywhere:

- a fix inside a spoke changed nothing the hash could see, so a warm store
  returned the pre-fix artifact. This is why corrected numbers only appeared
  against a fresh store.
- two spokes implementing one declared tool minted **identical** ids, which
  `CONTRACT.md` §10 explicitly promised could not happen.

`Tool` now **requires** `spoke` and `version` — required rather than defaulted,
because a default silently restores both bugs for anything that forgets — and
`tool_version` is `<spoke>@<version>`. The data standard's normative rule is
untouched; it always hashed `tool_version`, and this only makes the value
specific. Provenance keeps `tool.version` a plain semver with `tool.spoke`
beside it, which also corrects a spoke tool that had been stamping the hub's
version there.

**Breaking: every artifact id in the project changed, and every `Tool` must
declare both fields.**

Enforced rather than trusted: `tcat-spoke fingerprint` records which shipped
source produced which version, and `--check` fails in CI when `src/` changed
and `__version__` did not. As of this release the hub runs that check on
itself — it has shipped source like any spoke, and its own 0.1.0 → 0.3.0 walk
was gated by nothing.


### Also in 0.3.0 — the uncertainty-conditioning declarations

Written on branch `axial-reworked`, fast-forwarded onto `main` 2026-09-01;
the branch is gone.

- `tcat-fit` declares hashed `weighting` (`unweighted`/`range`/`declared_noise_model`;
  NO canonicalised default — today's behavior differs by path, so absence means
  "what this path has always done" and every existing id keeps its meaning) and
  hashed `marginalize` (sorted-canonical nuisance set, `none` removed), plus an
  optional kind-routed `nuisance` input role for the rank-q calibration
  sensitivity — routed like `anchor`, so the positional contract is unchanged.
- `tcat-calibrate`'s obligation corrected: calibration uncertainty is a RANK-q
  systematic (GLS `Sigma = Sigma_iid + J_phi Sigma_phi J_phi^T`), never folded
  into a per-point sigma — the earlier prescription was the wrong shape and no
  implementation ever met it.
- `uncertainty-methods` registry: `laplace_marginalized` (the
  V_cond <= V_marg <= V_env bracket, with the Lambda->infinity bit-identity as
  the absence guarantee) and `posterior_mixture` (weights from REFITS, never
  from residuals at shared parameters); `profile_likelihood`'s note gains the
  two threshold corrections (F-form for estimated sigma; effective n = n/tau)
  without which a profile reads ~sqrt(tau) too tight.
- `ds-optimal` notes record two new USES, no new criterion: robust design over
  theta with phi marginalized, and Ds over the NUISANCE subset to rank
  auxiliary measurements.
- SDK `Ensemble` carries `conditioning`/`parameter_roles`/`approximation`/
  `nuisance_budget`/`components` end to end.


## 0.2.0 — 2026-08-20

**The analysis hub is now a contract repository, not a code repository.**

The first draft put implementations in the hub — sensor models, a model palette, uncertainty methods, design criteria — as Python stubs. That was the wrong shape. The hub should be exactly what the data hub is: a definition of a contract, with the thing being contracted about held elsewhere. A hub that accumulates implementations becomes the place everyone edits, and then it stops being stable enough for three institutions to build against.

| | Defines | Spokes hold |
|---|---|---|
| `tcat-data-standard` | what a valid **dataset** is | **data** |
| `tcat-tool-standard` | what a valid **tool** is | **code** |

### Added

- **[`CONTRACT.md`](CONTRACT.md)** — the normative tool contract, in the same `[FIXED]`/`[ADAPTABLE]` form as the data hub's `STANDARD.md`.
- **Tool declarations** (`declarations/tools/*.tool.json`) — one machine-readable declaration per tool: inputs in order, output kind, every parameter with an explicit `hashed` flag, agentic guidance, and which spokes implement it. Seven declarations: `tcat-ingest`, `tcat-calibrate`, `tcat-fit`, `tcat-design`, `tcat-report`, `tcat-provenance`, `tcat-store`.
- **Capability registries** (`declarations/capabilities/*.json`) — seven registries holding the names that get **hashed into artifact ids**: models, design criteria, interpolation rules, uncertainty methods, sensor models, converters, protocols. This is where the former Python stubs went, and it is a better place for them: a declaration says what is missing to anyone who asks, including an agent, whereas a stub only says "not implemented" to whoever runs it. `tcat-tools roadmap` reads them all as a work list.
- **`tcat-conform`** — a black-box conformance checker. It runs a command and inspects behaviour: stdout purity, id determinism, whether a changed hashed parameter changes the id, whether `--dry-run` writes anything, whether a path is rejected where an id belongs. It never imports the tool, so a Rust or MATLAB command is checked exactly like a Python one.
- **`tcat-tools`** — `list`, `show`, `capabilities`, `check`, `roadmap`.
- **`tcat_tool.sdk`** — the former hub modules, relabelled as an *optional* reference implementation. A tool conforms by behaviour; the SDK just makes the fiddly parts free.
- **Conformance test fixtures** — `tests/fixtures/conforming_tool.py` must pass and `tests/fixtures/broken_tool.py` must fail on each of five violations seen in real scientific CLIs. A checker that passes a broken tool is worse than no checker.

### Moved out

Sensor-model, model, uncertainty-method, and design-criterion implementations, plus the `tcat-ingest`/`tcat-calibrate`/`tcat-fit` stub bodies. They belong in analysis spokes; see [`tcat-tool-spoke-template`](https://github.com/TransientCatalysis/tcat-tool-spoke-template), which shows three routes in — sandbox, wrapping, greenfield.

The five science tools are also no longer `[project.scripts]` entry points of this package. Installing the hub must not shadow a spoke's real implementation with a stub that always fails.

### Changed

- `agent.typical_pipeline` became `agent.runs_after` / `agent.runs_before`. A single list could not express direction, and direction is the only thing an agent needs it for.
- The declaration data directory is `declarations/`, not `contract/`. A data directory named `contract` beside the package resolves as an empty namespace package, so a stale `from tcat_tool.contract import Tool` succeeded and then failed obscurely at the attribute rather than clearly at the import.
- Dependencies: `numpy`/`scipy` gone. The hub has no numerics and should not grow any — two pure-Python dependencies means a login node, a CI runner, and a data-producing lab can all read the contract without a build toolchain.
- `AFFILIATED-TOOLS.md` reframed: `pounce`, `discopt`, and `circx` are **candidate spokes**, not back-ends to vendor. A back-end would make the hub inherit their licenses and install burdens; a spoke keeps both where they belong. The wrapping route exists largely for them.
- `PROMOTION.md`: the gate moved. Promotion is no longer "get code into the hub" but "declare an interface here and point it at a spoke that conforms". Smaller, cheaper, and still the only gate.

### Removed

`tcat_tool.status` — it read the Python stubs to report what worked, and there are no stubs left. `tcat-tools list` and `tcat-tools roadmap` replace it, reading the declarations.

### Fixed during development

- The new advisory checks were briefly inserted into both `_structural_errors` and `_advisory_checks`, because the anchor appeared in each — so an empty `limitations` field failed validation instead of warning. Caught by the errors-versus-warnings tests.
- `test_declarations.py` initially applied one minimum-length rule to every unhashed-parameter justification, which failed `tcat-provenance` and `tcat-store` for saying "No artifact is committed." — a complete argument. The rule now scales with whether the tool commits anything, and two genuinely thin `blocked_on` reasons in the uncertainty registry were rewritten rather than the bar lowered.
- The spoke template's `pyproject.toml` used `email = "REPLACE"`, which is not a valid email and made the template fail to build. A template you must fix before you can try it is a template people abandon at step one; placeholders are now valid.

## 0.1.0 — 2026-08-20

First scaffold. The tool contract, content-addressed store with atomic commit, provenance and chain walking, calibration interpolation, the uncertainty-ensemble container, candidate construction, `tcat-provenance`, `tcat-store`, and a worked example — plus Python stubs for the science, which 0.2.0 replaced with declarations.
