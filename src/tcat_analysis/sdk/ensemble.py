"""Parameter uncertainty as a sample. WORKING (container and validation).

The rule: **store the sample, not the summary.**

A covariance matrix is a derived summary artifact, not the primary record.
Gaussian summaries discard exactly the correlation structure that drives
experimental design -- and design is the point of Phase II, so discarding it now
would mean re-fitting everything later to get it back.

The corollary that makes this work in practice: **frequentist output declares
itself as a sampling representation too.** A maximum-likelihood fit emits its
point estimate plus a bootstrap or Laplace-approximated ensemble in the same
format a sampler would use. Design then consumes one shape regardless of how the
fit was done, and there is no need for two design pathways -- which is the kind of
duplication that starts as a small special case and ends as two divergent
codebases.

``method`` and ``method_family`` keep it honest. An asymptotic Laplace
approximation and a sampled HMC posterior are both usable, and they are not the
same thing; a consumer that must not confuse them branches on ``method_family``.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Sequence

from tcat_standard import CURRENT_SCHEMA_VERSION, ManifestEntry
from tcat_standard.validate import validate_or_raise

#: Known methods and the family each belongs to. The family is the honest coarse
#: label; the method is the specific claim. Adding a method here is how a new
#: fitting approach becomes describable without a schema change.
METHOD_FAMILIES: dict[str, str] = {
    "point_estimate": "point",
    "laplace": "asymptotic",
    "fisher_information": "asymptotic",
    "profile_likelihood": "asymptotic",
    "bootstrap": "resampled",
    "jackknife": "resampled",
    "hmc": "sampled",
    "nuts": "sampled",
    "ensemble_mcmc": "sampled",
    "smc": "sampled",
    "variational": "asymptotic",
    "laplace_marginalized": "asymptotic",
    "posterior_mixture": "sampled",
}

SAMPLES_FILENAME = "samples.csv"
ENSEMBLE_FILENAME = "ensemble.json"


class EnsembleError(ValueError):
    """The ensemble is internally inconsistent."""


@dataclass
class Ensemble:
    """A parameter-uncertainty ensemble, in memory.

    ``samples`` is a sequence of rows, each the same length as
    ``parameter_names``. Held as plain lists rather than an array so this module
    has no numpy dependency -- the container is a contract, not a compute kernel.
    """

    method: str
    parameter_names: list[str]
    point_estimate: list[float]
    samples: list[Sequence[float]]
    parameter_units: list[str] | None = None
    parameter_transform: str = "none"
    log_density: list[float] | None = None
    identifiability: dict[str, Any] | None = None
    convergence: dict[str, Any] | None = None
    #: What the spread conditions on (DRAFT 2026-08 schema block). None means
    #: absent, and absence MEANS conditional -- the pre-existing silent meaning,
    #: now readable. See the uncertainty-ensemble schema for the field's shape.
    conditioning: dict[str, Any] | None = None
    #: Role per parameter ('interest' | 'nuisance' | 'derived'), parallel to
    #: parameter_names. None means all-interest, the pre-existing meaning.
    parameter_roles: list[str] | None = None
    #: Shape assumption behind the spread ('quadratic' | 'profiled' |
    #: 'sampled' | 'none'), orthogonal to method_family.
    approximation: str | None = None
    #: Ranked per-nuisance interval decomposition -- the costed ask list.
    nuisance_budget: list[dict[str, Any]] | None = None
    #: Component ensembles and weights, for method='posterior_mixture'.
    components: list[dict[str, Any]] | None = None
    notes: str | None = None
    extensions: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        n = len(self.parameter_names)
        if n == 0:
            raise EnsembleError("an ensemble needs at least one parameter")
        if len(self.point_estimate) != n:
            raise EnsembleError(
                f"point_estimate has {len(self.point_estimate)} values but there are "
                f"{n} parameters"
            )
        if self.parameter_units is not None and len(self.parameter_units) != n:
            raise EnsembleError(
                f"parameter_units has {len(self.parameter_units)} entries but there "
                f"are {n} parameters"
            )
        for i, row in enumerate(self.samples):
            if len(row) != n:
                raise EnsembleError(
                    f"sample row {i} has {len(row)} values but there are {n} parameters"
                )
        if self.parameter_transform not in ("none", "log10", "ln", "mixed"):
            raise EnsembleError(
                f"unknown parameter_transform {self.parameter_transform!r}. Kinetic "
                "parameters are routinely fit in log space; leaving that implicit is a "
                "reliable way to be wrong by orders of magnitude. 'mixed' means "
                "per-parameter -- read parameter_units."
            )
        if self.parameter_roles is not None:
            if len(self.parameter_roles) != n:
                raise EnsembleError(
                    f"parameter_roles has {len(self.parameter_roles)} entries but "
                    f"there are {n} parameters"
                )
            bad = sorted({r for r in self.parameter_roles}
                         - {"interest", "nuisance", "derived"})
            if bad:
                raise EnsembleError(
                    f"unknown parameter role(s) {bad}; roles are interest, "
                    "nuisance, derived"
                )
        if self.method == "posterior_mixture" and not self.components:
            raise EnsembleError(
                "a posterior_mixture must name its components: the samples are "
                "a weighted resample, and the components block is what makes "
                "the resample reproducible"
            )
        if self.method not in METHOD_FAMILIES:
            raise EnsembleError(
                f"unknown method {self.method!r}. Known: "
                + ", ".join(sorted(METHOD_FAMILIES))
                + ". Add it to METHOD_FAMILIES with its family rather than passing an "
                "undeclared name -- the family is what stops an asymptotic "
                "approximation being read as a sampled posterior."
            )

    @property
    def method_family(self) -> str:
        return METHOD_FAMILIES[self.method]

    @property
    def n_samples(self) -> int:
        return len(self.samples)

    @property
    def is_posterior_sample(self) -> bool:
        """True only for genuinely sampled families.

        The check a consumer should make before treating an ensemble as a
        posterior. A Laplace ensemble is useful for design and is not this.
        """
        return self.method_family == "sampled"

    # -- serialisation ----------------------------------------------------

    def write(self, directory: str | Path) -> Path:
        """Write the ensemble document and its sample array into a directory.

        The samples go into their own CSV, referenced by a manifest entry with a
        checksum -- the same indirection every other byte-bearing thing uses, for
        the same reason: an HMC run's samples will not stay small enough to inline.
        """
        directory = Path(directory)
        directory.mkdir(parents=True, exist_ok=True)

        samples_path = directory / SAMPLES_FILENAME
        with open(samples_path, "w", newline="", encoding="utf-8") as fh:
            writer = csv.writer(fh)
            writer.writerow(self.parameter_names)
            writer.writerows(self.samples)

        entry = ManifestEntry.from_file(samples_path, repo_root=directory, format="csv")

        document: dict[str, Any] = {
            "schema_version": CURRENT_SCHEMA_VERSION,
            "method": self.method,
            "method_family": self.method_family,
            "parameter_names": list(self.parameter_names),
            "parameter_transform": self.parameter_transform,
            "n_samples": self.n_samples,
            "point_estimate": list(self.point_estimate),
            "samples": entry.to_dict(),
        }
        if self.parameter_units:
            document["parameter_units"] = list(self.parameter_units)
        if self.identifiability:
            document["identifiability"] = self.identifiability
        if self.convergence:
            document["convergence"] = self.convergence
        if self.conditioning:
            document["conditioning"] = self.conditioning
        if self.parameter_roles:
            document["parameter_roles"] = list(self.parameter_roles)
        if self.approximation:
            document["approximation"] = self.approximation
        if self.nuisance_budget:
            document["nuisance_budget"] = self.nuisance_budget
        if self.components:
            document["components"] = self.components
        if self.notes:
            document["notes"] = self.notes
        if self.extensions:
            document["extensions"] = self.extensions

        if self.log_density is not None:
            density_path = directory / "log_density.csv"
            with open(density_path, "w", newline="", encoding="utf-8") as fh:
                writer = csv.writer(fh)
                writer.writerow(["log_density"])
                writer.writerows([[v] for v in self.log_density])
            document["log_density"] = ManifestEntry.from_file(
                density_path, repo_root=directory, format="csv"
            ).to_dict()

        # Validated against the data standard before writing, so an invalid
        # ensemble never reaches the store.
        validate_or_raise(document, "uncertainty-ensemble")

        import json

        path = directory / ENSEMBLE_FILENAME
        path.write_text(json.dumps(document, indent=2) + "\n", encoding="utf-8")
        return path

    @classmethod
    def read(cls, directory: str | Path) -> "Ensemble":
        """Read an ensemble back, resolving the sample array through its manifest entry."""
        import json

        directory = Path(directory)
        document = json.loads((directory / ENSEMBLE_FILENAME).read_text(encoding="utf-8"))
        entry = ManifestEntry.from_dict(document["samples"])
        if not entry.verify(directory):
            raise EnsembleError(
                f"sample file checksum does not match the ensemble document in "
                f"{directory}: the samples changed after the document was written"
            )

        with open(entry.resolve(directory), newline="", encoding="utf-8") as fh:
            reader = csv.reader(fh)
            header = next(reader)
            rows = [[float(v) for v in row] for row in reader]

        if header != document["parameter_names"]:
            raise EnsembleError(
                "sample CSV header does not match parameter_names; the column order "
                "that fixes each parameter's meaning has drifted"
            )

        return cls(
            method=document["method"],
            parameter_names=document["parameter_names"],
            point_estimate=document["point_estimate"],
            samples=rows,
            parameter_units=document.get("parameter_units"),
            parameter_transform=document.get("parameter_transform", "none"),
            identifiability=document.get("identifiability"),
            convergence=document.get("convergence"),
            conditioning=document.get("conditioning"),
            parameter_roles=document.get("parameter_roles"),
            approximation=document.get("approximation"),
            nuisance_budget=document.get("nuisance_budget"),
            components=document.get("components"),
            notes=document.get("notes"),
            extensions=document.get("extensions", {}),
        )
