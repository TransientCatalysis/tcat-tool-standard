from __future__ import annotations

import json
from pathlib import Path

import pytest

from tcat_data.spoke_cli import main as tcat_spoke

STEWARDS = [{"name": "A Maintainer", "institution": "Example University", "role": "data_steward",
             "github": "a-maintainer", "orcid": "0000-0002-1825-0097"},
            {"name": "An Instrument Owner", "institution": "Example University", "role": "instrument_owner",
             "github": "an-instrument-owner", "orcid": "0000-0002-1825-0098"}]


def _answers(tmp_path, **fields):
    a = {"standard_version": "0.3.0", "stewards": STEWARDS, "maturity": {"rung": "sandbox"}, **fields}
    p = tmp_path / "answers.json"; p.write_text(json.dumps(a)); return str(p)


def test_init_materialises_the_tool_skeleton_renamed_after_the_spoke(tmp_path):
    """`tcat-spoke init --kind tool`: the skeleton this standard ships, the example
    package renamed, the command suffixed, the fingerprint recorded."""
    root = tmp_path / "demo-fitter"
    rc = tcat_spoke(["init", str(root), "--kind", "tool", "--answers",
                     _answers(tmp_path, spoke_id="demo-fitter", kind="analysis", name="Demo fitter")])
    assert rc == 0
    assert (root / "src" / "tcat_demo_fitter" / "tool.py").is_file() and not (root / "src" / "tcat_spoke_example").exists()
    py = (root / "pyproject.toml").read_text()
    assert 'name = "demo-fitter"' in py and 'tcat-fit-demo-fitter = "tcat_demo_fitter.tool:main"' in py
    assert (root / ".tcat-fingerprint.json").is_file() and (root / ".github" / "workflows" / "conform.yml").is_file()
    assert (root / "sandbox" / "explore.py").is_file() and not list(root.rglob("*.tmpl"))
    from tcat_data.spoke import check
    left = {str(f) for f in check(root)}
    # What a newcomer is meant to finish: the two REPLACE markers in the tool body
    # and its wrapper. Nothing structural.
    assert all("tool.py" in f or "wrap.py" in f for f in left), left
    assert "tcat-spoke init --kind tool" in (root / "START-HERE.md").read_text()


def test_the_skeleton_is_not_an_implementation_of_the_hub():
    """Stored with a .tmpl suffix so the hub's own no-implementations test, which
    scans *.py for Tool(, cannot mistake the example tool for hub code."""
    from tcat_tool import scaffold_dir
    root = scaffold_dir()
    assert not list(root.rglob("*.py")), "skeleton Python must be stored as .tmpl"
    assert any("Tool(" in p.read_text(encoding="utf-8") for p in root.rglob("*.tmpl")), "the skeleton does define a Tool -- as a template"


def test_a_tool_spoke_in_a_personal_account_is_its_owners(tmp_path):
    """A new-domain tool written in a student's own account: copyright and url are
    theirs, the hub links and the CI install still point at the org."""
    root = tmp_path / "pbe-fit"
    rc = tcat_spoke(["init", str(root), "--kind", "tool", "--owner", "jdoe", "--answers",
                     _answers(tmp_path, spoke_id="pbe-fit", kind="analysis", name="Population-balance fits")])
    assert rc == 0
    licence = (root / "LICENSE").read_text()
    assert "TransientCatalysis collaboration" not in licence and "A Maintainer" in licence
    pyproject = (root / "pyproject.toml").read_text()
    assert "https://github.com/jdoe/pbe-fit" in pyproject
    assert "github.com/TransientCatalysis/tcat-tool-standard" in pyproject
    assert 'repository-code: "https://github.com/jdoe/pbe-fit"' in (root / "CITATION.cff").read_text()
    conform = (root / ".github" / "workflows" / "conform.yml").read_text()
    assert "github.com/TransientCatalysis/tcat-tool-standard" in conform and "REPOSITORY" in conform
