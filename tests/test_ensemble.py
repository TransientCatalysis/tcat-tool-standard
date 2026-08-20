"""Uncertainty ensembles: sample, not summary."""

from __future__ import annotations

import pytest

from tcat_analysis.uncertainty import Ensemble, EnsembleError, METHOD_FAMILIES


def _ens(**overrides) -> Ensemble:
    kwargs = dict(
        method="laplace",
        parameter_names=["log10_k_ads", "log10_k_des", "log10_k_rxn"],
        parameter_units=["log10(1/(Pa s))", "log10(1/s)", "log10(1/s)"],
        parameter_transform="log10",
        point_estimate=[-3.2, -1.7, 0.4],
        samples=[[-3.2, -1.7, 0.4], [-3.1, -1.8, 0.5], [-3.3, -1.6, 0.3]],
    )
    kwargs.update(overrides)
    return Ensemble(**kwargs)


# ---- the shape --------------------------------------------------------


def test_a_frequentist_and_a_bayesian_fit_share_one_shape():
    """Which is why experiment design needs only one pathway rather than two."""
    laplace = _ens(method="laplace")
    hmc = _ens(method="nuts", convergence={"r_hat_max": 1.01, "ess_min": 820})
    assert laplace.parameter_names == hmc.parameter_names
    assert type(laplace) is type(hmc)


def test_method_family_is_derived_not_asserted():
    assert _ens(method="laplace").method_family == "asymptotic"
    assert _ens(method="bootstrap").method_family == "resampled"
    assert _ens(method="nuts").method_family == "sampled"
    assert _ens(method="point_estimate").method_family == "point"


def test_only_sampled_families_count_as_a_posterior():
    """The check a consumer makes before treating an ensemble as a posterior. A
    Laplace ensemble is useful for design and is not this."""
    assert not _ens(method="laplace").is_posterior_sample
    assert not _ens(method="bootstrap").is_posterior_sample
    assert _ens(method="hmc").is_posterior_sample


def test_an_undeclared_method_is_refused_with_the_known_list():
    with pytest.raises(EnsembleError, match="hmc"):
        _ens(method="my_custom_sampler")


def test_every_registered_method_has_a_family():
    assert all(METHOD_FAMILIES.values())
    assert set(METHOD_FAMILIES.values()) <= {"point", "asymptotic", "resampled", "sampled"}


# ---- internal consistency --------------------------------------------


def test_point_estimate_length_must_match():
    with pytest.raises(EnsembleError, match="point_estimate has 2"):
        _ens(point_estimate=[-3.2, -1.7])


def test_units_length_must_match():
    with pytest.raises(EnsembleError, match="parameter_units"):
        _ens(parameter_units=["log10(1/s)"])


def test_a_ragged_sample_row_is_refused():
    with pytest.raises(EnsembleError, match="sample row 1"):
        _ens(samples=[[-3.2, -1.7, 0.4], [-3.1, -1.8]])


def test_a_parameterless_ensemble_is_refused():
    with pytest.raises(EnsembleError, match="at least one parameter"):
        _ens(parameter_names=[], point_estimate=[], samples=[])


def test_the_log_transform_must_be_declared_from_a_known_set():
    """Kinetic parameters are routinely fit in log space; leaving that implicit is
    a reliable way to be wrong by orders of magnitude."""
    with pytest.raises(EnsembleError, match="parameter_transform"):
        _ens(parameter_transform="log")


# ---- persistence ------------------------------------------------------


def test_write_produces_a_document_that_validates(tmp_path):
    from tcat_standard import validate_uncertainty_ensemble
    import json

    path = _ens().write(tmp_path)
    document = json.loads(path.read_text(encoding="utf-8"))
    assert validate_uncertainty_ensemble(document).ok


def test_samples_are_referenced_indirectly_with_a_checksum(tmp_path):
    """The same indirection every other byte-bearing thing uses -- an HMC run's
    samples will not stay small enough to inline."""
    import json

    document = json.loads(_ens().write(tmp_path).read_text(encoding="utf-8"))
    entry = document["samples"]
    assert entry["path"] == "samples.csv"
    assert len(entry["sha256"]) == 64
    assert entry["rows"] == 3


def test_round_trip(tmp_path):
    original = _ens()
    original.write(tmp_path)
    restored = Ensemble.read(tmp_path)
    assert restored.parameter_names == original.parameter_names
    assert restored.method == original.method
    assert restored.parameter_transform == original.parameter_transform
    assert restored.n_samples == original.n_samples
    assert restored.samples == [list(r) for r in original.samples]


def test_reading_detects_samples_changed_after_the_fact(tmp_path):
    """Which is exactly what the checksum is for."""
    _ens().write(tmp_path)
    (tmp_path / "samples.csv").write_text(
        "log10_k_ads,log10_k_des,log10_k_rxn\n0,0,0\n", encoding="utf-8"
    )
    with pytest.raises(EnsembleError, match="checksum"):
        Ensemble.read(tmp_path)


def test_reading_detects_a_reordered_header(tmp_path):
    """Column order is what fixes each parameter's meaning."""
    _ens().write(tmp_path)
    rows = (tmp_path / "samples.csv").read_text(encoding="utf-8").splitlines()
    rows[0] = "log10_k_rxn,log10_k_des,log10_k_ads"
    (tmp_path / "samples.csv").write_text("\n".join(rows) + "\n", encoding="utf-8")

    # Rewrite the document's checksum so the header check is what trips, not the
    # checksum check -- otherwise this test would pass for the wrong reason.
    import json
    from tcat_standard import sha256_file

    doc_path = tmp_path / "ensemble.json"
    doc = json.loads(doc_path.read_text())
    doc["samples"]["sha256"] = sha256_file(tmp_path / "samples.csv")
    doc["samples"]["size_bytes"] = (tmp_path / "samples.csv").stat().st_size
    doc_path.write_text(json.dumps(doc))

    with pytest.raises(EnsembleError, match="header"):
        Ensemble.read(tmp_path)


def test_a_summary_is_referenced_from_the_ensemble_not_the_reverse(tmp_path):
    """Direction of the arrow. Storing a covariance and discarding the sample
    throws away the correlation structure design needs, unrecoverably."""
    import json

    ens = _ens(extensions={})
    ens.write(tmp_path)
    document = json.loads((tmp_path / "ensemble.json").read_text())
    assert "summary_ref" not in document or document["summary_ref"].startswith("art://")
    assert "samples" in document, "the sample is the primary record"
