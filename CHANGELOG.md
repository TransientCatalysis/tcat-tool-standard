# Changelog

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
the branch is gone. SPEC-DELTAS 36–38.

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
| `tcat-analysis` | what a valid **tool** is | **code** |

### Added

- **[`CONTRACT.md`](CONTRACT.md)** — the normative tool contract, in the same `[FIXED]`/`[ADAPTABLE]` form as the data hub's `STANDARD.md`.
- **Tool declarations** (`declarations/tools/*.tool.json`) — one machine-readable declaration per tool: inputs in order, output kind, every parameter with an explicit `hashed` flag, agentic guidance, and which spokes implement it. Seven declarations: `tcat-ingest`, `tcat-calibrate`, `tcat-fit`, `tcat-design`, `tcat-report`, `tcat-provenance`, `tcat-store`.
- **Capability registries** (`declarations/capabilities/*.json`) — seven registries holding the names that get **hashed into artifact ids**: models, design criteria, interpolation rules, uncertainty methods, sensor models, converters, protocols. This is where the former Python stubs went, and it is a better place for them: a declaration says what is missing to anyone who asks, including an agent, whereas a stub only says "not implemented" to whoever runs it. `tcat-tools roadmap` reads them all as a work list.
- **`tcat-conform`** — a black-box conformance checker. It runs a command and inspects behaviour: stdout purity, id determinism, whether a changed hashed parameter changes the id, whether `--dry-run` writes anything, whether a path is rejected where an id belongs. It never imports the tool, so a Rust or MATLAB command is checked exactly like a Python one.
- **`tcat-tools`** — `list`, `show`, `capabilities`, `check`, `roadmap`.
- **`tcat_analysis.sdk`** — the former hub modules, relabelled as an *optional* reference implementation. A tool conforms by behaviour; the SDK just makes the fiddly parts free.
- **Conformance test fixtures** — `tests/fixtures/conforming_tool.py` must pass and `tests/fixtures/broken_tool.py` must fail on each of five violations seen in real scientific CLIs. A checker that passes a broken tool is worse than no checker.

### Moved out

Sensor-model, model, uncertainty-method, and design-criterion implementations, plus the `tcat-ingest`/`tcat-calibrate`/`tcat-fit` stub bodies. They belong in analysis spokes; see [`tcat-analysis-spoke-template`](https://github.com/TransientCatalysis/tcat-analysis-spoke-template), which shows three routes in — sandbox, wrapping, greenfield.

The five science tools are also no longer `[project.scripts]` entry points of this package. Installing the hub must not shadow a spoke's real implementation with a stub that always fails.

### Changed

- `agent.typical_pipeline` became `agent.runs_after` / `agent.runs_before`. A single list could not express direction, and direction is the only thing an agent needs it for.
- The declaration data directory is `declarations/`, not `contract/`. A data directory named `contract` beside the package resolves as an empty namespace package, so a stale `from tcat_analysis.contract import Tool` succeeded and then failed obscurely at the attribute rather than clearly at the import.
- Dependencies: `numpy`/`scipy` gone. The hub has no numerics and should not grow any — two pure-Python dependencies means a login node, a CI runner, and a data-producing lab can all read the contract without a build toolchain.
- `AFFILIATED-TOOLS.md` reframed: `pounce`, `discopt`, and `cqbax` are **candidate spokes**, not back-ends to vendor. A back-end would make the hub inherit their licenses and install burdens; a spoke keeps both where they belong. The wrapping route exists largely for them.
- `PROMOTION.md`: the gate moved. Promotion is no longer "get code into the hub" but "declare an interface here and point it at a spoke that conforms". Smaller, cheaper, and still the only gate.

### Removed

`tcat_analysis.status` — it read the Python stubs to report what worked, and there are no stubs left. `tcat-tools list` and `tcat-tools roadmap` replace it, reading the declarations.

### Fixed during development

- The new advisory checks were briefly inserted into both `_structural_errors` and `_advisory_checks`, because the anchor appeared in each — so an empty `limitations` field failed validation instead of warning. Caught by the errors-versus-warnings tests.
- `test_declarations.py` initially applied one minimum-length rule to every unhashed-parameter justification, which failed `tcat-provenance` and `tcat-store` for saying "No artifact is committed." — a complete argument. The rule now scales with whether the tool commits anything, and two genuinely thin `blocked_on` reasons in the uncertainty registry were rewritten rather than the bar lowered.
- The spoke template's `pyproject.toml` used `email = "REPLACE"`, which is not a valid email and made the template fail to build. A template you must fix before you can try it is a template people abandon at step one; placeholders are now valid.

## 0.1.0 — 2026-08-20

First scaffold. The tool contract, content-addressed store with atomic commit, provenance and chain walking, calibration interpolation, the uncertainty-ensemble container, candidate construction, `tcat-provenance`, `tcat-store`, and a worked example — plus Python stubs for the science, which 0.2.0 replaced with declarations.
