# Changelog

## 0.1.0 — 2026-08-20

First scaffold. The infrastructure is real and tested; the science is stubbed.

### Working

- **The tool contract** (`contract.py`): argument shape, stdout carrying exactly one
  artifact id, progress to stderr, `--dry-run`, `--durable`/`--ephemeral`, cache
  short-circuit, atomic commit. 36 tests.
- **Artifact ids** (`ids.py`), delegating the hash rule to `tcat-data-standard` —
  content addressing is only site-independent if the canonicalisation rule is
  shared, so it belongs in the artifact all three institutions pin.
- **The store** (`store/`): the four-method interface, and a local
  content-addressed implementation that commits by atomic rename. A killed write
  leaves scratch, never an artifact.
- **Provenance** (`provenance.py`): records built, validated against the data
  standard, and written inside the artifact directory so payload and record commit
  in one rename. Plus chain walking, with a cycle guard for hand-edited records.
- **Calibration interpolation** (`sensors/interpolation.py`): `hold_constant` and
  `linear` over time-indexed entries, with the single-entry case going through the
  general path unbranched.
- **Uncertainty ensembles** (`uncertainty/ensemble.py`): sample-not-summary
  container with a validated round-trip and a checksum on the sample file.
- **Candidates** (`doe/protocols.py`): construction, validation against the data
  standard's protocol schema, per-protocol design space, grid enumeration.
- **`tcat-provenance`** and **`tcat-store`**.
- **`examples/worked_example.py`**: the full pipeline on synthetic data through the
  real machinery with toy bodies. Prints the chain back to raw including the
  calibration, demonstrates zero-recomputation re-runs, and answers "what went
  stale" after a calibration revision. Covered by `tests/test_worked_example.py`.

### Stubs, each naming what it is blocked on

`tcat-ingest`, `tcat-calibrate`, `tcat-fit` (CLI, ids, and `--dry-run` all work);
the three sensor models; the six-entry model palette; `laplace`, `bootstrap`,
`summarize`; the five design criteria; the TRACE-AI report generator;
`StagedStore`. `tests/test_stubs_are_honest.py` enforces that each says what it
needs, with a minimum length on the reason.

### Decisions worth flagging for reviewers

- **The git sha is recorded but not hashed.** Hashing it would mean every commit,
  including a docstring fix, invalidated every cached artifact — which makes the
  cache useless and pushes people to work around it. The tool version is the
  promise; the sha is the audit trail. `dirty` is a permitted value and is what
  disqualifies an artifact from promotion.
- **`--resume-from` is excluded from the hash.** A fit resumed from hour six and
  one run straight through are the same computation and must land on the same id.
- **Provenance lives inside the artifact directory**, not beside it, so the payload
  and its record are committed in a single atomic rename. `store.exists()` requires
  the record, so an artifact without provenance does not exist.
- **`stat()` returns a list of sites**, not one, because the design is multiple
  stores that agree on names rather than one central store.

### Fixed during development

- `_collect_inputs` read stdin whenever stdin was not a tty, on the theory that a
  pipe implies piped input. That hangs: every non-interactive invocation — CI,
  cron, a Makefile, a subprocess — has a non-tty stdin, so a tool with no piped
  input blocked forever waiting for EOF. Stdin is now read only for an explicit
  `--in -`. Regression test:
  `test_a_non_interactive_run_does_not_block_on_stdin`.

### Affiliated back-ends

`pounce`, `discopt` (+ `discopt-doe`), and `cqbax` are documented in
[`AFFILIATED-TOOLS.md`](AFFILIATED-TOOLS.md) and recorded in the model and criterion
registries via a `backend` field, so the mapping lives in code rather than only in
prose. **None is a dependency yet** — there is no body to integrate them into,
`cqbax` is private, and `discopt-doe` declares no license.

The notable finding: `discopt-doe` already implements D/A/E-optimality,
identifiability, and model discrimination, which reframes `doe/criteria.py` as
integration work rather than implementation work.
