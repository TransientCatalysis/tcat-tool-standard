"""Every stub must say what it is and what it is blocked on.

A repository this full of stubs is only useful if the stubs are legible. A stub
that raises a bare NotImplementedError tells a collaborator nothing; a stub that
names the missing file, the missing decision, or the person to ask is a work item.

These tests are cheap and they enforce that property mechanically, so a stub
added later cannot quietly be a dead end.
"""

from __future__ import annotations

import pytest

from tcat_analysis.doe import CRITERIA
from tcat_analysis.models import MODEL_REGISTRY
from tcat_analysis.sensors import SENSOR_MODELS
from tcat_analysis.tools import calibrate, fit, ingest


@pytest.mark.parametrize("name,model", sorted(SENSOR_MODELS.items()))
def test_sensor_model_stubs_explain_themselves(name, model):
    with pytest.raises(NotImplementedError) as exc:
        model.apply(None, {}, when="2026-09-01T00:00:00Z")
    message = str(exc.value)
    assert "stub" in message
    assert "Blocked on" in message
    assert model.blocked_on in message
    assert len(model.blocked_on) > 30, "a one-word reason is not a work item"


@pytest.mark.parametrize("name,model", sorted(SENSOR_MODELS.items()))
def test_sensor_models_declare_the_quantity_they_change(name, model):
    """A sensor model changes the QUANTITY; a converter changes the container. If
    a model cannot say which quantity it produces, it is one or the other and
    nobody knows which."""
    assert model.quantity_in != "unknown"
    assert model.quantity_out != "unknown"
    assert model.quantity_in != model.quantity_out


@pytest.mark.parametrize("name,spec", sorted(MODEL_REGISTRY.items()))
def test_model_stubs_explain_themselves(name, spec):
    with pytest.raises(NotImplementedError, match="Blocked on"):
        spec.fit()
    assert spec.description
    assert spec.family in {"data_driven", "sparse_regression", "microkinetic", "generated"}
    assert len(spec.blocked_on) > 30


def test_the_palette_spans_data_driven_to_physics_based():
    """The premise of the GT thrust. A palette with only one end cannot serve both
    sub-objective 1a (prediction) and 1b (mechanism)."""
    families = {spec.family for spec in MODEL_REGISTRY.values()}
    assert "data_driven" in families
    assert "microkinetic" in families
    assert any(spec.interpretable for spec in MODEL_REGISTRY.values())
    assert any(not spec.interpretable for spec in MODEL_REGISTRY.values())


@pytest.mark.parametrize("name,spec", sorted(CRITERIA.items()))
def test_criterion_stubs_explain_themselves(name, spec):
    assert spec.description
    assert len(spec.blocked_on) > 30


@pytest.mark.parametrize("module", [ingest, calibrate, fit])
def test_tool_stubs_have_a_working_cli_and_a_stated_reason(module, capsys, tmp_path):
    tool = module.TOOL
    assert tool.run is None, "if a body was written, remove it from this test"
    assert len(tool.stub_reason) > 40, "a stub reason is a work item, not a shrug"

    parser = tool.build_parser()
    assert parser.prog == tool.name

    # The help text must render -- a stub with a broken parser is worse than none.
    with pytest.raises(SystemExit):
        tool.main(["--help"])
    assert tool.name in capsys.readouterr().out


def test_the_staged_store_stub_names_the_open_question():
    """It is blocked on one specific unanswered question, and saying which is the
    difference between a placeholder and a decision record."""
    from tcat_analysis.store import StagedStore

    with pytest.raises(NotImplementedError) as exc:
        StagedStore("/tmp/nowhere")
    assert "outbound network access" in str(exc.value)


def test_the_uncertainty_method_stubs_name_their_blockers():
    from tcat_analysis.uncertainty import bootstrap_ensemble, covariance, laplace_ensemble

    for fn in (laplace_ensemble, bootstrap_ensemble):
        with pytest.raises(NotImplementedError, match="[Bb]locked on"):
            fn()

    with pytest.raises(NotImplementedError, match="stub"):
        covariance(None)


def test_the_trace_ai_report_stub_points_at_the_enforcement_split():
    from tcat_analysis.report import trace_ai

    with pytest.raises(NotImplementedError, match="enforcement.md"):
        trace_ai.generate(None, [])


def test_converter_stubs_in_the_data_standard_also_explain_themselves():
    """Checked from here because these are what tcat-ingest is blocked on, and the
    two repositories should not be able to disagree about that."""
    from pathlib import Path

    from tcat_standard.converters import registry

    assert registry, "the converter registry should not be empty"
    for name, converter in registry.items():
        with pytest.raises(NotImplementedError) as exc:
            converter.convert(Path("x"), Path("y"))
        assert "Blocked on" in str(exc.value)
        assert len(converter.blocked_on) > 30
