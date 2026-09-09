"""`tcat-tools` must be able to render every declaration `tcat-tools check` accepts.

`check` validated tcat-solve and tcat-profile (which omit the optional
`inputs.max`) while `show` crashed on them with KeyError -- found by CI, on the
push, because the local routine ran `check` and never `show`. A declaration the
CLI cannot render is unusable to the agent the CLI exists for, so the two must
agree, and this test is where they are made to.
"""

from __future__ import annotations

import pytest

from tcat_analysis import declare
from tcat_analysis.cli import tools_main


@pytest.mark.parametrize("name", sorted(declare.tools()))
def test_every_declared_tool_renders_in_both_forms(name, capsys):
    assert tools_main(["show", name]) == 0
    assert name in capsys.readouterr().out
    assert tools_main(["show", name, "--json"]) == 0
    assert f'"name": "{name}"' in capsys.readouterr().out


@pytest.mark.parametrize("argv", [["list"], ["list", "--long"], ["capabilities"], ["roadmap"]])
def test_the_summary_views_render(argv, capsys):
    assert tools_main(argv) == 0
    assert capsys.readouterr().out.strip()
