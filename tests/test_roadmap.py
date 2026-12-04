"""`tcat-tools roadmap` lists unfinished work by STATUS, never by a leftover field.

A `blocked_on` sentence survives on an entry after its blocker is gone (an
available design criterion kept one saying both blockers were satisfied), and a
roadmap keyed on the field counted that finished entry as blocked work.
"""

from __future__ import annotations

import json

from tcat_tool import cli


def _fake_declarations(monkeypatch):
    tools = {
        "tcat-done": {"name": "tcat-done", "status": "conforming",
                      "blocked_on": "a blocker that was resolved long ago and never deleted"},
        "tcat-todo": {"name": "tcat-todo", "status": "declared",
                      "blocked_on": "a document kind the data standard does not define yet"},
    }
    capabilities = {
        "criteria": {"entries": [
            {"name": "finished", "status": "available",
             "blocked_on": "both blockers are satisfied; kept as history"},
            {"name": "retired", "status": "deprecated",
             "blocked_on": "an answer that will never be needed now"},
            {"name": "half-done", "status": "prototype"},
            {"name": "reserved", "status": "declared",
             "blocked_on": "an implementation nobody has written yet"},
        ]},
    }
    monkeypatch.setattr(cli, "tools", lambda: tools)
    monkeypatch.setattr(cli, "capabilities", lambda: capabilities)


def test_a_finished_entry_with_a_leftover_blocked_on_is_not_on_the_roadmap(monkeypatch, capsys):
    _fake_declarations(monkeypatch)
    assert cli.tools_main(["roadmap", "--json"]) == 0
    names = {item["name"] for item in json.loads(capsys.readouterr().out)}
    assert "tcat-done" not in names
    assert "finished" not in names
    assert "retired" not in names


def test_declared_and_prototype_entries_are_on_the_roadmap_with_their_status(monkeypatch, capsys):
    _fake_declarations(monkeypatch)
    assert cli.tools_main(["roadmap", "--json"]) == 0
    items = {item["name"]: item for item in json.loads(capsys.readouterr().out)}
    assert set(items) == {"tcat-todo", "half-done", "reserved"}
    assert items["half-done"]["status"] == "prototype"
    assert items["reserved"]["blocked_on"].startswith("an implementation")


def test_no_shipped_entry_outside_the_roadmap_still_carries_a_blocked_on():
    """The registries this hub owns hold no stale blocker text."""
    from tcat_tool import declare

    for registry, doc in declare.capabilities().items():
        for entry in doc["entries"]:
            if entry["status"] not in cli.ROADMAP_STATUSES:
                assert "blocked_on" not in entry, f"{registry}.{entry['name']}"
