# tcat-analysis

**The integration layer.** Turns validated datasets into concentrations, fits, uncertainty ensembles, and designed experiments — with provenance recorded on every run.

> **Status: draft, 0.1.0.** The infrastructure works and is tested end to end (150 tests). The three scientific tool bodies are stubs waiting on real instrument data; their CLIs, id computation, and `--dry-run` all work. Run `python -m tcat_analysis.status` for a mechanical inventory of what is real and what is not.

Where [`tcat-data-standard`](https://github.com/TransientCatalysis/tcat-data-standard) is small and stable, this is expected to change constantly — it is where scientific judgement lives, and judgement gets revised.

**The dependency rule has no exceptions: this depends on the data standard, never the reverse.** If a feature here seems to need a schema change there, that is evidence the schema is wrong, not that the boundary should be crossed.

---

## Install

```bash
pip install git+https://github.com/TransientCatalysis/tcat-analysis.git
pip install "tcat-analysis[fit]"     # adds numpy/scipy for the fitting path
```

Development:

```bash
git clone https://github.com/TransientCatalysis/tcat-analysis.git
cd tcat-analysis && pip install -e ".[dev,fit]"
pytest
```

## See it work

```bash
python examples/worked_example.py
```

Runs the whole pipeline on synthetic data using the **real** contract, store, provenance writer, and chain printer, with toy tool bodies. It prints this, which is the thing the design was aiming at:

```
fit-prbs-co-ox-synthetic-001-2026-08-20-a0d650  (tcat-fit v0.1.0)
│     method = 'laplace'
│     model = 'lh-two-site'
└── conc-prbs-co-ox-synthetic-001-2026-08-20-205111  (tcat-calibrate v0.1.0)
    │     interpolation = 'hold_constant'
    ├── canon-prbs-co-ox-synthetic-001-2026-08-20-c971bd  (tcat-ingest v0.1.0)
    │   │     dataset_id = 'prbs-co-ox-synthetic-001'
    │   │     source_sha256 = ['424b4b9ceb4e…']
    └── cal-msq1-synthetic-2026-08-20-ea4132  (tcat-calibrate v0.1.0)
```

If that chain is complete and readable, provenance was actually recorded rather than merely intended, and any artifact in the store can be explained. It also demonstrates deterministic ids, free caching, and a staleness query that names exactly which artifacts a revised calibration invalidates.

## The tool contract

```
tcat-<verb> [--in ARTIFACT_ID ...] [--param KEY=VALUE ...] [--dry-run] [--durable|--ephemeral]
```

```bash
RAW=$(tcat-ingest --manifest manifests/prbs-run-014.json)
CONC=$(tcat-calibrate --in "$RAW" --in cal-msq1-2026-09-01-a3f91c --param interpolation=hold_constant)
FIT=$(tcat-fit --in "$CONC" --param model=reduced-mkm --param method=bootstrap)
tcat-provenance --in "$FIT" --format tree
```

Four properties, each with a reason:

**Inputs are artifact ids, never file paths.** A path is meaningful on one machine and says nothing about what produced the bytes. An id is meaningful everywhere and is a claim about provenance.

**stdout carries exactly one artifact id.** That is what makes `$(...)` work. Progress goes to stderr. There is a test asserting stdout purity rather than a comment asking people to be careful, because one stray `print` in a solver breaks every pipeline downstream.

**Pipe references, not payloads.** Stiff solver runs and fitting ensembles are far too slow and too large for real Unix piping. Bytes live in the store; only ids move through pipes.

**Caching is free, and therefore load-bearing.** The id is a hash of inputs, tool version, and parameters, so if it already exists the tool prints it and exits. Agents can speculatively re-run whole pipelines and pay only for what changed.

`--dry-run` computes the id without doing the work, so a pipeline can be planned, cache-checked, and staged for before anything expensive is scheduled. It is also the one mode that works on a stub.

## The tools

| Tool | Status | Consumes → emits |
|---|---|---|
| `tcat-ingest` | **stub body** | manifest path → canonical artifact. Validates against the pinned schema and **refuses to emit** on failure. |
| `tcat-calibrate` | **stub body** | canonical signal id + calibration id → derived concentrations, citing both |
| `tcat-fit` | **stub body** | concentration id + model + method → uncertainty ensemble |
| `tcat-provenance` | working | an id → the chain back to raw; `--reverse` for what a revision makes stale |
| `tcat-store` | working | list, stat, path, sweep, and `gc --ephemeral` |

Each stub names what it is blocked on when you run it. That is the useful output: it is a work item, not a dead end.

## The ideas worth knowing

**A raw ion current and a derived concentration are different quantities.** The sensor model between them is a separate, versioned, cited artifact. When someone finds an m/z 44 artifact eighteen months from now, you swap one calibration id and re-derive every affected trace — and `tcat-provenance --reverse` tells you exactly which downstream fits went stale. A converter that returns concentrations has destroyed that.

**Calibrations are time-indexed even with one entry.** A fixed calibration is the degenerate case of a drifting one. Code written against the general shape needs no change the day someone hands you a before/after bracket; code written against the single-entry case grows a branch, and that branch is what breaks.

**Store the sample, not the summary.** A covariance matrix is a derived summary — Gaussian summaries discard exactly the correlation structure that drives experimental design. Even a maximum-likelihood fit emits its point estimate plus a Laplace or bootstrap ensemble in the same shape a sampler would use, so design consumes one shape regardless of provenance and there is no need for two design pathways. `method` and `method_family` keep the distinction honest.

**Durability is marked at creation.** `ephemeral` for solver checkpoints and intermediate residuals — garbage-collectable, never synced. `durable` for fits, processed datasets, calibrations. Without this the project ships gigabytes of scratch between institutions.

**A killed solver never poisons the cache.** Long runs write into a staging directory and commit by atomic rename, so an artifact either does not exist or is complete. Without that guarantee the cache eventually serves a truncated result under a valid id, silently — the worst failure available here.

**The design criterion is a named argument, not a code path.** Swapping D-optimal for expected information gain produces a new artifact rather than a code change, so designs from different criteria are comparable against the same posterior.

## Layout

| Path | |
|---|---|
| `src/tcat_analysis/contract.py` | the tool contract. Get it right once; the rest is copying. |
| `src/tcat_analysis/store/` | the four-method store interface, and a local content-addressed implementation |
| `src/tcat_analysis/provenance.py` | record building, validation, writing, chain walking |
| `src/tcat_analysis/sensors/` | signal → state variable. `interpolation` works; the three models are stubs. |
| `src/tcat_analysis/uncertainty/` | the ensemble container works; the methods are stubs |
| `src/tcat_analysis/models/` | the graded palette, data-driven to physics-based. All stubs, all registered. |
| `src/tcat_analysis/doe/` | candidates and design space work; criteria are stubs |
| **[`AFFILIATED-TOOLS.md`](AFFILIATED-TOOLS.md)** | `pounce`, `discopt`, `cqbax` — the back-ends expected to sit behind the stubs |
| **[`PROMOTION.md`](PROMOTION.md)** | how code gets in. One expensive gate, and a free playground. |

## Configuration

| Variable | |
|---|---|
| `TCAT_STORE` | artifact store root (default `~/.tcat/store`). One variable points a whole pipeline at scratch. |
| `TCAT_SITE` | site name recorded in provenance, e.g. `gt-pace`, `psu-rioux`, `bnl` |

## Contributing

Read [`PROMOTION.md`](PROMOTION.md) first. The short version: the spiking zone is unconstrained, promotion is the single gate, and sensor models clear a higher bar because everything downstream depends on them.

## Licensing

MIT for the Python source ([`LICENSE`](LICENSE)); CC-BY-4.0 for documentation and examples ([`LICENSE-DOCS`](LICENSE-DOCS)). Per the project DMSP.

## Acknowledgment

DOE Genesis Mission, DE-FOA-0003612, *Transient Kinetics and Spectroscopy for Agentic Digital Twins to Upgrade Domestic Alkane Feedstocks into Value-Added Chemicals* (Phase I).
