# tcat-tool-standard

**tcat** stands for **Traceable Campaigns, Artifacts and Tools** (born from transient catalysis). This is its standard for tools: what a valid tool is.

> ### New here?
>
> **Never seen this before?** Start with
> [`tcat-campaign-standard/examples/tutorial_01_the_pipeline.ipynb`](https://github.com/TransientCatalysis/tcat-campaign-standard/blob/main/examples/tutorial_01_the_pipeline.ipynb)
> — twenty minutes, runs on your laptop with synthetic data and no credentials,
> and ends by breaking a calibration on purpose so you can watch the system name
> every result that just went stale. That is the argument for all of this.
>
> **Have code that works and want it callable?** Run
> `tcat-spoke init --kind tool <new-dir>` and open the **`START-HERE.md`** it writes. It leads with the question that actually
> matters — *should you connect anything yet?* — because an unconnected sandbox
> is often the right answer, and connecting before the interface is obvious
> means guessing it.
>
> **Have data instead?** That is the other side: `tcat-spoke init --kind data <new-dir>`.
>
> **Outside the collaboration, or in another domain?** Read
> [`tcat-campaign-standard/OUTSIDE-USE.md`](https://github.com/TransientCatalysis/tcat-campaign-standard/blob/main/OUTSIDE-USE.md):
> the whole path, data to tool to campaign, in your own account.
>
> **Working out how the project runs?**
> [`COLLABORATION.md`](https://github.com/TransientCatalysis/.github/blob/main/COLLABORATION.md).
>
> `CONTRACT.md` below is the rulebook — a reference, not a tutorial.

**The analysis hub. Contracts, not implementations.**

Deliberately symmetric with the data hub:

| | Defines | Spokes hold |
|---|---|---|
| [`tcat-data-standard`](https://github.com/TransientCatalysis/tcat-data-standard) | what a valid **dataset** is | **data** |
| **`tcat-tool-standard`** | what a valid **tool** is | **code** |

Neither hub holds the thing it contracts about. That is the point: a hub that accumulated implementations would become the place everyone edits, and then it stops being stable enough for three institutions to build against — which is the only thing a hub is for.

> **Status:** in use. The contract version is `tcat-tools --version` (and `CONTRACT.md`'s history); nine tool spokes conform to it. If a declared interface looks wrong, open an issue.

---

**Start with [`ARCHITECTURE.md`](ARCHITECTURE.md)** for the map -- tools, libraries, campaigns, and where identity lives -- and [`CONTRACT.md`](CONTRACT.md) for what a tool must do.

## Install

```bash
pip install git+https://github.com/TransientCatalysis/tcat-tool-standard.git
```

Two pure-Python dependencies and no numerics, on purpose: a login node, a CI runner, and a data-producing lab should all be able to read the contract without a build toolchain. A spoke that needs `numpy` declares it itself.

## What is a tool?

```bash
tcat-tools list                  # what exists, and what implements it
tcat-tools show tcat-fit         # the full declared interface
tcat-tools show tcat-fit --json  # the same, for an agent
tcat-tools capabilities models   # the names that get hashed into artifact ids
tcat-tools roadmap               # what is blocked, and on what
tcat-tools check                 # validate every declaration (CI runs this)
```

`tcat-tools show` is the specification a spoke builds against: inputs in order, output kind, which parameters are hashed, and — under `FOR AN AGENT` — when the tool should and should not be used.

## Does my tool conform?

```bash
tcat-conform my-fitter --as tcat-fit
```

```
DOES NOT CONFORM  ./my-fitter  (contract 0.10.0, declared as tcat-fit)
  PASS  --dry-run exits 0
  FAIL  stdout carries exactly one line
          got 2 line(s): ['starting up, reading inputs...', 'fit-x-2026-01-01-769c69']
          Everything human-facing belongs on stderr. One stray print breaks every
          pipeline that captures this with $(...).
  FAIL  --dry-run is deterministic
  FAIL  --dry-run commits no artifact
  10/16 checks passed, 6 required failure(s)
```

**Black-box by design.** It runs the command and inspects behaviour — it never imports your code — so a Rust, MATLAB, or Julia implementation is checked exactly like a Python one. The SDK is a convenience, not the contract.

## The contract in one paragraph

A tool conforms if it prints **exactly one artifact id on stdout and nothing else**, sends progress to stderr, computes **deterministic ids** over its hashed parameters, supports **`--dry-run`** (compute the id, do no work), commits **atomically**, and writes a **provenance record**. [`CONTRACT.md`](CONTRACT.md) is the normative version, with the reason behind each clause.

The rule worth reading twice: **every parameter that affects the output must enter the artifact id.** One that does not makes the cache serve a stale artifact under an id that looks correct — silently, forever, at every institution. Nothing else here fails as badly, because nothing else fails without an error.

## The tools

| Tool | Status | Implemented in | Consumes → emits |
|---|---|---|---|
| `tcat-ingest` | conforming | `tcat-ingest` | manifest path → canonical dataset; refuses to emit if it does not validate |
| `tcat-calibrate` | conforming | `tcat-calibrate-ms`, `tcat-calibrate-ir` | canonical signal + calibration → derived trace, citing both |
| `tcat-peaks` | conforming | `tcat-peaks-ir` | spectra → the bands they can support |
| `tcat-spec` | conforming | `tcat-spec` | a model specification file → a `model-spec` artifact |
| `tcat-fit` | conforming | `tcat-fit` | model-spec + concentrations → uncertainty ensemble |
| `tcat-profile` | prototype | `tcat-profile` | a fit → profile-likelihood bounds |
| `tcat-reduce` | prototype | `tcat-reduce` | model-spec + fit → the reduced mechanism the data supports |
| `tcat-design` | conforming | `tcat-design` | ensemble + rig table → ranked candidate protocols |
| `tcat-report` | prototype | `tcat-report` | publication → TRACE-AI checklist |
| `tcat-solve` | declared | -- | model-spec + driving channels → a trajectory at fixed parameters |
| `tcat-provenance` | conforming | here | an id → its chain back to raw; `--reverse` for what a revision makes stale |
| `tcat-store` | conforming | here | list, stat, path, `sweep`, `gc --ephemeral` |
| `tcat-diagram` | conforming | here | a study or an artifact's lineage → a draw.io diagram derived from the records |

`tcat-tools list --long` prints this table from the declarations, which are the source of truth.
The last three are implemented here because they are infrastructure rather than science -- they
read the contract's own records, and every institution needs the same answer from them. The rest
are declared here and implemented in spokes, and are deliberately **not** entry points of this
package: installing the hub must not shadow a spoke's real implementation.

## Writing a spoke

Start with `tcat-spoke init --kind tool <new-dir>` (the skeleton ships with this standard). Three routes, all legitimate:

| Route | When | Effort |
|---|---|---|
| **Sandbox** | Code that is not connected yet. No CLI, no contract, no review. | none |
| **Wrapping** | An existing CLI, library, or MATLAB script plus a thin adapter. | hours |
| **Greenfield** | New code built to the shape from the start. | hours |

**Starting in the sandbox is not a lesser option.** Connecting before the interface is obvious means guessing it, and a guessed interface is expensive because it looks finished.

## Layout

| Path | |
|---|---|
| **[`CONTRACT.md`](CONTRACT.md)** | **The rulebook.** Start here. `[FIXED]` and `[ADAPTABLE]` sections, like the data hub's `STANDARD.md`. |
| `src/tcat_tool/declarations/tools/` | one declaration per tool: interface, hashed parameters, agent guidance, implementations |
| `src/tcat_tool/declarations/capabilities/` | the names that get hashed — models, criteria, interpolation rules, converters, protocols, uncertainty methods, sensor models |
| `src/tcat_tool/conform.py` | the conformance checker |
| `src/tcat_tool/sdk/` | **optional** reference implementation: `Tool`, the store, provenance, ids, the ensemble container, calibration interpolation |
| **[`PROMOTION.md`](PROMOTION.md)** | how a spoke gets connected. One gate, and a free playground. |
| **[`AFFILIATED-TOOLS.md`](AFFILIATED-TOOLS.md)** | `pounce`, `discopt`, `circx` — candidate spokes |

## See it work

```bash
tcat-spoke init --kind tool <dir>   # the skeleton this standard ships
```

Runs the whole pipeline on synthetic data using the **real** contract, store, provenance writer, and chain printer, with toy tool bodies. It prints the chain back to raw including the calibration, demonstrates that re-running recomputes nothing, and answers "what went stale" after a calibration revision.

## The ideas worth knowing

**A raw ion current and a derived concentration are different quantities.** The sensor model between them is a separate, versioned, cited artifact. When someone finds an m/z 44 artifact eighteen months from now, you swap one calibration id and `tcat-provenance --reverse` names exactly which downstream fits went stale.

**Calibrations are time-indexed even with one entry.** A fixed calibration is the degenerate case of a drifting one. Code that branches on entry count grows exactly the branch that breaks when a before/after bracket arrives.

**Store the sample, not the summary.** Even a maximum-likelihood fit emits its point estimate plus an ensemble in the same shape a sampler would use, so experiment design consumes one shape regardless of how the fit was done. A covariance matrix is a derived summary; Gaussian summaries discard the correlation structure design needs.

**The design criterion is a named argument, not a code path.** Swapping D-optimal for expected information gain produces a new artifact rather than a code change, so designs from different criteria are comparable against the same posterior.

**A killed solver never poisons the cache.** Long runs commit by atomic rename, so an artifact either does not exist or is complete. Without that the cache eventually serves a truncated result under a valid id — silently.

## Configuration

| Variable | |
|---|---|
| `TCAT_STORE` | artifact store root (default `~/.tcat/store`). One variable points a whole pipeline at scratch. |
| `TCAT_SITE` | site name recorded in provenance, e.g. `my-cluster`, `my-lab` |

## Licensing

MIT for the Python source ([`LICENSE`](LICENSE)); CC-BY-4.0 for documentation, the contract text, and the declarations ([`LICENSE-DOCS`](LICENSE-DOCS)). Per the project DMSP.

## Acknowledgment

Supported by the U.S. Department of Energy, Genesis Mission, award DE-SC0026638.
