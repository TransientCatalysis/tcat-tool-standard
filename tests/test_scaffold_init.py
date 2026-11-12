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
                     _answers(tmp_path, spoke_id="demo-fitter", kind="analysis", name="Demo fitter",
                              implements="tcat-fit")])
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


def test_a_new_tool_spoke_carries_every_file_the_org_security_gate_checks(tmp_path):
    """A new spoke used to fail its first `security` run: the gate checks five
    generated files and the skeleton carried none of them. A tool spoke has a
    pyproject, so its dependabot configuration carries the pip entry too."""
    from tcat_data import org_files

    root = tmp_path / "demo-fitter"
    assert tcat_spoke(["init", str(root), "--kind", "tool", "--answers",
                       _answers(tmp_path, spoke_id="demo-fitter", implements="tcat-fit")]) == 0
    for rel in ("AGENTS.md", "CLAUDE.md", "SECURITY.md", ".github/dependabot.yml",
                ".github/workflows/dependabot-automerge.yml"):
        assert (root / rel).is_file(), rel
    assert "package-ecosystem: pip" in (root / ".github" / "dependabot.yml").read_text()
    assert org_files.drifted(root.resolve()) == []
    assert not (root / "_tcat-spoke.json.template").exists()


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
    assert "github.com/TransientCatalysis/tcat-tool-standard" in conform
    assert "HUB_TOKEN" not in conform, "both standards are public: CI needs no credential"


def test_a_tool_of_ones_own_is_named_for_itself_and_checked_against_its_local_declaration(tmp_path):
    """The usual case outside the collaboration: no hub tool is implemented, so the
    command takes its own `tcat-` name (no doubled prefix), and the tests and CI
    check it with `tcat-conform --declaration` against declarations/<command>.tool.json,
    which init writes and which validates against the hub's tool schema."""
    from tcat_tool.declare import validate_declaration

    root = tmp_path / "tcat-echem-fit"
    rc = tcat_spoke(["init", str(root), "--kind", "tool", "--owner", "jdoe", "--answers",
                     _answers(tmp_path, spoke_id="tcat-echem-fit", name="Chronoamperometry fits")])
    assert rc == 0
    assert (root / "src" / "tcat_echem_fit" / "tool.py").is_file()
    assert 'tcat-echem-fit = "tcat_echem_fit.tool:main"' in (root / "pyproject.toml").read_text()
    assert 'name="tcat-echem-fit",' in (root / "src" / "tcat_echem_fit" / "tool.py").read_text()
    declaration = json.loads((root / "declarations" / "tcat-echem-fit.tool.json").read_text())
    assert declaration["name"] == "tcat-echem-fit" and not validate_declaration(declaration)
    assert "DECLARED_AS = None" in (root / "tests" / "test_conformance.py").read_text()
    ci = (root / ".github" / "workflows" / "conform.yml").read_text()
    assert "tcat-conform tcat-echem-fit --declaration declarations/tcat-echem-fit.tool.json" in ci
    assert "--as tcat-fit" not in ci
    assert "[SPOKE NAME]" not in (root / "src" / "tcat_echem_fit" / "__init__.py").read_text()
    assert 'spoke="tcat-echem-fit"' in (root / "src" / "tcat_echem_fit" / "tool.py").read_text()
    here = (root / "START-HERE.md").read_text()
    assert "--as <hub-tool>" in here, "init must not rewrite the other case's example"


def test_a_competing_implementation_of_a_hub_tool_carries_no_local_declaration(tmp_path):
    root = tmp_path / "fast-fit"
    assert tcat_spoke(["init", str(root), "--kind", "tool", "--answers",
                       _answers(tmp_path, spoke_id="fast-fit", implements="tcat-fit")]) == 0
    assert not (root / "declarations").exists()
    assert "tcat-conform tcat-fit-fast-fit --as tcat-fit" in (root / ".github" / "workflows" / "conform.yml").read_text()
