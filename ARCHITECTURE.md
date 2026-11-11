# Architecture: tools, libraries, campaigns

*Adopted 2026-09-08 (PI), after two weeks of running the first version against real data
with several agents working concurrently. This document says what the pieces are, where
identity lives, and why the boundaries fall where they do. `CONTRACT.md` is normative for a
tool; this is the map.*

## One sentence

**Tools mint artifacts; libraries compute; campaigns combine data spokes and tool spokes to
do science — and identity belongs to the tool.**

## Four kinds of repository

| kind | holds | identity | example |
|---|---|---|---|
| **hub** (2) | the data schemas; the tool contract and declarations | its own semver | `tcat-data-standard`, `tcat-tool-standard` |
| **data spoke** | data, manifests, instrument converters | per record (checksums) | `tcat-data-synth-coox` |
| **tool spoke** | *one* CLI, one importable package, one owner | `<name>@<semver>+<digest>` | `tcat-fit`, `tcat-calibrate-ms` |
| **library** | code several tools import; mints nothing | `<name>@<semver>+<digest>`, folded into each tool's digest | `tcat-kinetics` |
| **campaign** | a study: data spokes × tool spokes → artifacts. Specs, pipelines, notebooks, the campaign record, the store's registry entries. **No tool implementations.** | pins the identities it ran with | `tcat-campaign-synth-coox` |

A **spoke is a CLI.** The earlier design put six tools in one spoke (the original CO-oxidation campaign) with one
version, and a fix to the fitter re-hashed every calibration artifact in every store because the
spoke's number moved. A fitting CLI is used across projects and has to be one thing with one
version; a calibration chain is one instrument's and belongs to that instrument's lab. Neither
fact survives a spoke that holds both.

## Growing: four levers, cheapest first

A new instrument, a new criterion, a new method — each is one of four moves, and picking the
wrong one is what makes a project either monolithic or unnavigable. **The declaration is an
interface; the repository is an ownership boundary; the registry is a vocabulary; the library is
where shared computation goes.** Growth belongs in the last three. Ask, in order:

**1. Does it change what goes in or what comes out?** If not, it is a **capability value**, not a
new tool. `--param criterion=ds-optimal` and `--param criterion=max-discrimination` are two
design methods on one interface, and `design-criteria` already names six with four implemented.
The cost is not zero — the value is hashed into every artifact id, so a registry entry is
reviewed (`COLLABORATION.md` section 5), and one name meaning two things in two implementations
is the collision the registry exists to prevent — but it is the cheapest lever by a wide margin.

**2. Does it change who is answerable?** Then it is a **second implementation of the same
declared tool**: another repository, same interface. `tcat-calibrate-ms` is already named for
this — the declared tool is `tcat-calibrate`, and the MS chain is one implementation of it. IR
calibration is `tcat-calibrate-ir`, owned by whoever owns the IR bench. Nothing downstream has to
care: both emit the same artifact kind, so a fit consumes either — while the two implementations
have different identities, so their artifacts can never be silently mixed and a comparison
between them is a legitimate experiment rather than a confusion (`CONTRACT.md`, "Two spokes may
implement the same declared tool"). **Ownership, not technology, is the signal.** "Who reviews a
change to this?" is the question that does not scale inside one repository.

**3. Is the same computation appearing in two implementations?** Then it belongs in a **library**
— `tcat-kinetics` is the first — and the tools stay thin CLIs over it. This, not more declared
tools, is what prevents a monolith: an implementation grows without bound only when the maths has
nowhere else to live. One cost to know in advance, because the identity rule bites here: moving
code between a tool and a library moves the tool's digest (it covers the package AND each
declared library, so both halves change), which re-hashes that tool's artifacts. Moving a whole
package between repositories does not. Extraction is therefore cheap early and dearer later.

**4. Only if the interface itself differs** — different input kinds, an input count outside the
declared range, or a different output artifact kind — is it a **new declared tool**. In-tree
precedent: `tcat-solve` and `tcat-fit` integrate the same mechanism, but one emits a trajectory
and the other a fitted model, so they are two declarations. Reaching for this lever first is the
failure the ordering exists to prevent: it splits into two names a comparison that should have
been one parameter, and every consumer then has to know which to call.

Worked against the cases that prompted this (PI, 2026-09-09):

| Arriving | Lever | Why |
|---|---|---|
| IR calibration | **2** — `tcat-calibrate-ir` | Same interface: instrument signal + sensor model → concentrations. Different bench, different owner. |
| Another lab's MS chain | **2** if that lab reviews it; **1** (`sensor_model=`) if we do | Ownership decides, not the chemistry. |
| A discrimination design | **1** — `criterion=max-discrimination` | Already in the registry, and a campaign notebook mints it beside a Ds design from the same CLI. |
| …that needs a second posterior | **1**, still | `tcat-design` declares an optional `competitor` input: the interface anticipated it, and 1–3 inputs is within range. |
| A criterion consuming a mechanism rather than a posterior | **4** | Different input KIND. That is an interface change, and pretending otherwise makes the declaration lie. |
| Six criteria at 600 lines each | **3** | The tool is not the problem; the maths having nowhere to live is. |

**What a tool EMITS is not the same question as which artifact KIND it emits, and only the
second is an interface change.** Checked against schema 0.3.0 on 2026-09-09 rather than
reasoned about: `channel.quantity` is a required FREE STRING, so a calibration that emits
`surface_coverage` or `active_site_concentration` instead of `mole_fraction` validates today,
unchanged — same `dataset`/`derived` output, same declaration, lever **2**. IR, XAS or a
DRIFTS bench each emitting their own state quantity is therefore an implementation each, not a
declaration each. Lever 4 is for a different artifact KIND — a tool that emits a `model` where
this one emits a `dataset`.

One place the framework IS closed, and it is worth knowing before a new modality arrives:
`dataset.measurement_type` is an enum of eight (`prbs_kinetics`, `ms`, `ir_gas`, `ir_transient`,
`xas_mes`, `steady_state`, `characterization`, `computational`) with no escape hatch, so `raman`,
`drifts` and `tpd` are refused at validation. `calibration.kind` has the same shape but does carry
`other`. Relaxing it is a schema change and therefore the PI's call (`COLLABORATION.md` section 5);
it is recorded as an open item rather than assumed.

The reason declarations stay few is that they are what three institutions build against. The
reason implementations may be many is that a bench, a lab and a student are different owners.
Conflating the two produces either one tool nobody can review or forty interfaces nobody can
learn.

## Where the code is, and why

Measured from the import graph on 2026-09-08 before the split (27 modules), then enforced by it:

```
tcat-solve   tcat-fit   tcat-design   tcat-profile   tcat-calibrate-ms   tcat-spec  tcat-report  tcat-ingest
     └──────────┴──────────┴──────────────┴──────── tcat-kinetics ──────────┴───────────┘          │
        mechanism · integrate · axial · adaptive · transport · inlet · thermo · thermo_model · waveform · data
                                                   │
                                        tcat-tool-standard SDK → tcat-data-standard
```

**`tcat-kinetics` is the forward model, and it is one library, not one repo per solver.** It
holds the mechanism compiler, the three *integrators* (fixed-step damped Newton; the
axially-dispersed bed's Strang split; the error-controlled Kvaerno5 bed), gas thermochemistry
and the closure algebra, the thermodynamic joint parameterisation, forcing synthesis, and the
artifact-to-`Run` bridge. It returns trajectories, never constants. The integrators share
operators *on purpose* — `adaptive` takes `axial.transport_matrix` verbatim so the two beds are
one discretisation, and matched-settings validation is sharp only because of it — so splitting
them would either duplicate operators (destroying that property) or create a dependency chain
that is the single library with extra ceremony. There is no identity to gain below the
mechanism compiler either: a change there invalidates every solver anyway. The integrator
*choice* is a hashed parameter of the tools above, with its own capability registry.

**Tools talk to each other only through artifacts.** `tcat-design` reads a fit's *report
artifact* — geometry, covariance — never fit code. Where two tools appeared to share code, the
shared piece turned out to belong in the library: the closure algebra was in the fitter and
the collocation transcription needed it; a run object and a resampler were in the fitter and
the *calibration* tool's import closure therefore included the whole fitter, so a calibration
would have re-hashed on every fitter fix. Both moved down, and the closures are now:

| tool | packages it loads |
|---|---|
| `tcat-spec`, `tcat-ingest`, `tcat-report`, `tcat-calibrate-ms` | kinetics only |
| `tcat-fit` | kinetics only |
| `tcat-design` | kinetics, and **one dataclass from `tcat-fit`** — a debt: the posterior shape it rebuilds from a report belongs in kinetics as a `Posterior` that both produce and consume |

**The simultaneous collocation transcription is an estimation method, not an integrator.** It
constructs a `FitResult`, applies pins and decides identifiability -- it returns constants -- so
it lives with the fitter (`tcat_fit/simultaneous.py`) even though it is selected through
`tcat-fit`'s `solver` parameter; the `solvers` registry keeps the two families apart. That parameter name now
conflates an integrator choice with an estimation method; recorded as a smell to be fixed with
a separate hashed `method`.

**Instrument-specific code is a tool spoke owned by the instrument's lab.** `tcat-calibrate-ms`
is the quadrupole mass-spectrometer sensor model; PROMOTION.md's rule that the instrument owner
reviews sensor models becomes repository ownership (CODEOWNERS). Data-specific conversion —
one lab's spreadsheet format — stays in the data spoke beside the data.

## Identity

A tool's identity is **`<name>@<semver>+<digest8>`**, and the id of every artifact it mints
hashes that string.

- **The semver is the contract version**, bumped by a human only when the *invocable surface*
  changes: a new hashed parameter, a new accepted value, a renamed artifact kind. Rare and
  meaningful. Patch/minor/major carry meaning because they no longer carry mechanism.
- **The digest is automatic**: over the tool's own package source with docstrings and comments
  stripped (an AST-normalised hash), *plus the installed digest of every `tcat-*` library it
  imports.* A code change re-hashes exactly the tools whose closure includes it; a comment
  edit re-hashes nothing; a fix in kinetics re-hashes fit, design, solve and profile — which is
  correct, their outputs changed. Nobody bumps anything for a bug fix, ever again.
- **The digest is over (module name, normalised AST) pairs, not paths**, so moving a package to
  its own repository leaves every artifact id where it is -- measured: relocation and a
  directory rename leave it unchanged, a docstring edit leaves it unchanged, a code edit moves
  it (`tests/test_identity.py`). This is why the packages were laid out under their future
  names *before* extraction.
- The identity is taken over the module where the `Tool` is **defined**, so a stub
  (`run=None`) plans the same id its implementation mints and `--dry-run` stages pipelines.
- `.tcat-fingerprint.json` is the **index** from a digest back to a commit, per package; CI
  fails when it is stale. It no longer gates identity -- the source does.
- `durable` requires the digest to correspond to a **committed** tree of the tool's own
  repository and of each library it imports. The previous rule read the analysis hub's tree
  and could not see the spoke at all.

What this replaced, and why: one hand-maintained number per spoke failed in both directions in
one week — too rarely (edited source at an unbumped version minted ids claiming to be the
committed code's) and too often (0.1.0 → 0.10.2 in five days, three numbers never committed) —
while `tcat-spoke fingerprint` was already computing the truth and using it only to check the
human. Two concurrent sessions in one working tree then forked a store at 30-to-1 and built four
notebooks against three source states under one version string. Identity that is a property of
the *source* rather than of a human's memory dissolves all three.

## Campaigns

A campaign is where science happens and where nothing is implemented. Its record (the
`campaign` document kind) pins the exact tool identities the study ran with — a lockfile — so
"which code produced this study" is answerable without walking every artifact. The five
CO-oxidation notebooks, the reference-reproduction chain, the model-specs and the pipelines are a
campaign; what remained of the original CO-oxidation repository after its tools were extracted
was the first one. `tcat-campaign-synth-coox` is the public example of one.

**Diagrams are the lockfile's audit.** `tcat-diagram --campaign <record>` draws the study's
whole lineage from provenance and draws the pins beside it; `--check` fails, by artifact and by
pin, when the store's recorded code is not the pinned code (tool pins against `tool.version` +
`tool.source_digest`, library pins against `tool.libraries`); `--replay --execute` asks each
installed command `--version` and distinguishes a re-mint under changed code (identity working)
from a moved hash under the same code (a hash-completeness hole). Every block carries the
identity the id hashed and the libraries that fold into it, so the picture answers "which code"
without opening a record.

## Staging

1. **Done 2026-09-08 in place** (`tcat-tool-standard` 0.4.0 / contract 0.2.0, schema 0.3.0): packages laid out under their future names inside one
   distribution; `tools.py` cut by call graph into one `cli.py` per tool; `campaign.py` cut into
   its model, fit and design halves; the kinetics↔fitter couplings broken; per-tool identity
   with automatic digests; spec bodies hashed minus a prose allowlist; `solvers.json`;
   `tcat-solve` and `tcat-profile` declared. One re-hash.
2. **Done 2026-09-09.** The renames (`tcat-tool-standard`/`tcat_tool`, `tcat_data`;
   one re-hash), then extraction with `git filter-repo` so each repository keeps the history
   of its modules: `tcat-kinetics` and the six tool repositories, each with CI, manifest,
   CODEOWNERS, CITATION and the bare command name. A second, smaller re-hash came with it,
   because each tool now stamps its own repository as its spoke and that literal is in
   the AST. Fifteen repositories where there were eight.
3. **Done 2026-09-09.** The residue is the original CO-oxidation campaign; its `campaign.json` is its
   manifest and lockfile (seven identities pinned, `tcat-campaign check` in CI);
   `tcat-campaign-standard` (`CAMPAIGN.md`, the notebook kit, the claim register, the check)
   was seeded from the campaign's kit; the campaign skeleton ships in the campaign standard (`tcat-campaign init`). Later the same
   day the three template repositories were folded into their standards as package-data
   skeletons (`tcat-spoke init --kind ...`) and archived, and the tutorials moved to the campaign
   standard. Fourteen repositories. Remaining from the picture: the slides.

## Names, and the picture (decided 2026-09-08, PI)

Three hubs, one per kind of thing that has a standard, named the same way:

| today | becomes | package | defines |
|---|---|---|---|
| `tcat-data-standard` | `tcat-data-standard` | `tcat_data` → `tcat_data` | what a valid **record** is (every document kind, `campaign` included) |
| `tcat-tool-standard` | `tcat-tool-standard` | `tcat_tool` → `tcat_tool` | what a valid **tool** is: contract, declarations, SDK, `tcat-conform` |
| — | `tcat-campaign-standard` | `tcat_campaign` | what a valid **study** is: layout, the lockfile rule, the notebook kit and claim register (seeded from the first campaign's own kit), a `tcat-campaign check` |

"Analysis" was ambiguous — it named a hub that implements no analysis — and the data/tool/campaign
triple reads without explanation. `tcat-index` stays as the DMSP's research database (the
registry campaigns deposit into) but leaves the framework picture: it is a service beside the
framework, not one of its kinds.

**Sequencing.** The repository renames are free (GitHub redirects). The PACKAGE renames are not: a
tool's digest is over its AST, `from tcat_tool.sdk ...` included, so renaming the hub package
moves every tool's identity — one re-hash. Do both renames together as the FIRST step of Stage 2,
announced, before any extraction, so that Stage 2's promise ("directory moves; ids unchanged")
holds from then on. `tcat-campaign-standard` was seeded at Stage 3 from the kit (2026-09-09), once a second
campaign was in sight to share it.

**The picture, twice, and all three copies are canonical here.** The first is the IDEA -- what
goes on a slide, and what the landing page and tutorial 2 show. The second is the MECHANICS, for
somebody wiring it up. The mermaid and the ASCII drawing are TWINS and must be changed together;
the ASCII one exists because notebooks and terminals do not render mermaid.

The idea got lost once: a single drawing carried seven boxes, nine arrows and seven nested
frames, and read as a machine rather than as a shape (PI, 2026-09-09). The layout of the mermaid
version is also load-bearing and was checked against a renderer rather than assumed -- an earlier
attempt to draw all three standards across the top put the campaign standard beside the spokes
and the campaign off-centre, because dagre ranks a node by its longest path and will not be
talked out of it. If you edit it, render it and look.

### The idea

```mermaid
flowchart TB
    DS["<b>tcat-data-standard</b><br/><i>what a valid record is</i>"]
    TS["<b>tcat-tool-standard</b><br/><i>what a valid tool is</i>"]
    D["<b>data spokes</b><br/>your measurements<br/>any granularity you work in"]
    T["<b>tool spokes</b><br/>your methods<br/>one CLI each, over shared libraries"]
    C(["<b>campaigns</b> — data × tools → science<br/><i>tcat-campaign-standard says what a valid study is;</i><br/><i>campaign.json pins the tools this one ran</i>"])
    DS -.-> D
    TS -.-> T
    D ==> C
    T ==> C
    classDef standard fill:#E8EEF7,stroke:#41618F,color:#101010
    classDef spoke fill:#EAF4EA,stroke:#47804A,color:#101010
    classDef campaign fill:#FBF1DF,stroke:#A97C22,color:#101010
    class DS,TS standard
    class D,T spoke
    class C campaign
```

The same drawing for a terminal, a slide, or a notebook:

```
       tcat-data-standard                          tcat-tool-standard
         a valid RECORD                               a valid TOOL
                │                                           │
                ▼                                           ▼
           data spokes                                 tool spokes
       your measurements,                             your methods,
         any granularity                              one CLI each
                │                                           │
                └───────────────► campaigns ◄───────────────┘
                           data × tools → science
                       campaign.json pins what it ran
```

*Dotted: the standard each side conforms to. Solid: measurements and methods meeting in a study.*

**The top row is the part that must not move.** A standard per kind of thing, and **none of them
holds the thing itself** — the data standard holds no data, the tool standard holds no tools, the
campaign standard holds no science. A standard that accumulated what it defines would become the
place everyone edits, and then it is no longer something three institutions can build against.

**The bottom row is the part that is yours.** A data spoke is any repository whose records
validate, at whatever granularity you actually work in; a tool spoke is one CLI over shared
libraries. Nobody has to agree on how you work — only on what a valid record and a valid tool
look like. **Standardisation where it buys interoperability, freedom everywhere else**, and the
diagram is symmetric because the two sides genuinely are: same pattern, one standard and many
spokes, on data and on methods alike.

**Campaigns are where the two halves meet, and that join is the point: it decouples methods from
science.** A method is written once, in its own repository, and reused by every campaign that
wants it; a campaign swaps a method — or a dataset — without touching either. What a campaign
adds is the record of which was combined with which: `campaign.json` pins the exact identity of
every tool it ran, so a study stays reproducible without the tools having to be frozen.

Off this picture deliberately, because it is the idea rather than the wiring: **libraries** (code
several tools import, minting nothing, folded into each tool's identity), the content-addressed
**store** the artifacts land in, and **`tcat-index`**, the registry that records who has what. They are mechanics, and they are below.

### The mechanics

```mermaid
flowchart LR
  subgraph standards [three standards]
    DS["tcat-data-standard<br/>what a valid record is"]
    TS["tcat-tool-standard<br/>what a valid tool is"]
    CS["tcat-campaign-standard<br/>what a valid study is"]
  end
  subgraph D [data spokes]
    d1["tcat-data-synth-coox"]
  end
  subgraph L [libraries]
    k["tcat-kinetics"]
  end
  subgraph T [tool spokes — one CLI each]
    t1["tcat-fit"]; t2["tcat-design"]; t3["tcat-calibrate-ms"]; t4["tcat-spec · tcat-ingest · tcat-report"]
  end
  subgraph C [campaigns — data × tools → science]
    c1["tcat-campaign-synth-coox<br/>specs · pipelines · notebooks · lockfile"]
  end
  DS -. governs .-> D
  TS -. governs .-> T
  CS -. governs .-> C
  L --> T
  D --> C
  T --> C
  C --> A[("artifacts + provenance<br/>(content-addressed store)")]
  A -. deposited in .-> I["tcat-index<br/>the research database"]
```

Identity flows left to right: a library's digest folds into each tool that declares it; a tool's
`name@semver+digest8` is what a campaign pins; an artifact's id hashes the tool identity, its
inputs and its hashed parameters. Nothing to the right of a box can change without the change
showing in that box's identity.
