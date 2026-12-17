"""What the tool skeleton's workflows and guides may say.

Every repository made by `tcat-spoke init --kind tool` inherits these files, so a
floating action tag or an instruction that only made sense while the toolchain
was private is copied into every new spoke.
"""

from __future__ import annotations

import re

from tcat_tool import scaffold_dir

#: The org's own gate, called as a reusable workflow, tracks main on purpose (the
#: workflow file says why); every other `uses:` names a commit.
ORG_GATE = "TransientCatalysis/.github/.github/workflows/security.yml@main"


def test_every_action_in_the_tool_skeletons_workflows_is_pinned_to_a_commit():
    workflows = sorted((scaffold_dir() / "dot-github" / "workflows").glob("*.yml"))
    unpinned = [f"{wf.name}: {ref}" for wf in workflows
                for ref in re.findall(r"^\s*(?:-\s*)?uses:\s*(\S+)", wf.read_text(encoding="utf-8"), re.M)
                if ref != ORG_GATE and not re.fullmatch(r"[\w.-]+/[\w./-]+@[0-9a-f]{40}", ref)]
    assert workflows and unpinned == []


def test_the_tool_skeleton_tells_nobody_to_make_it_private_or_find_a_token():
    """Both standards are public: a token is needed only for a private dependency.
    And init writes a new directory; there is no template repository."""
    banned = re.compile(r"--private|Team plan|TCAT_HUB_TOKEN|The hub is PRIVATE|This is a template|"
                        r"IS_TEMPLATE|template repository|check inverts")
    hits = [f"{p.name}:{n}: {line.strip()}"
            for p in scaffold_dir().rglob("*") if p.is_file()
            for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
            if banned.search(line)]
    assert hits == []


def test_the_tool_skeletons_declaration_claims_the_current_contract():
    """A new spoke's declaration is copied from the skeleton and kept, so a stale value here
    is inherited by every spoke made after it: the XAS tools were born claiming 0.6.0 and
    conformed against 0.12.0 for weeks. A contract bump moves this value in the same commit."""
    import json

    from tcat_tool import declare

    decl = json.loads((scaffold_dir() / "declarations" / "tcat-fit-example.tool.json").read_text())
    current = (declare.CONTRACT_ROOT / "VERSION").read_text().strip()
    assert decl["contract_version"] == current, (
        f"scaffold declaration says contract {decl['contract_version']}, the contract is "
        f"{current}: set it in src/tcat_tool/scaffold/tool/declarations/tcat-fit-example.tool.json")
