"""Installing a package must not be the same act as running it.

`ep.load()` imports the declaring module and `()` instantiates the class, so
discovering resolvers by loading all of them meant every installed package
advertising this entry-point group ran its module-level code -- including
resolvers for schemes the process would never touch. The checksum gate already
stops a rogue resolver changing any bytes; this is about it not getting to run
at all.
"""

from __future__ import annotations

import pytest

from tcat_tool.sdk import locate


class _Spy:
    """An entry point that records whether anything asked it to load."""

    def __init__(self, name: str, scheme: str | None = None):
        self.name = name
        self.loaded = False
        self._scheme = scheme or name

    def load(self):
        self.loaded = True
        scheme = self._scheme

        class _Resolver:
            def __init__(self) -> None:
                self.scheme = scheme

            def fetch(self, uri, *, dest, sha256=""):  # pragma: no cover
                raise AssertionError("not called in these tests")

        return _Resolver


@pytest.fixture
def spies(monkeypatch):
    wanted, other = _Spy("wanted"), _Spy("other")
    monkeypatch.setattr(locate, "_entry_points", lambda: [wanted, other])
    monkeypatch.setattr(locate, "_registered", {})
    return wanted, other


def test_listing_schemes_loads_nothing(spies):
    wanted, other = spies
    assert locate.resolver_names() == {"wanted", "other"}
    assert not wanted.loaded and not other.loaded


def test_only_the_matching_resolver_is_loaded(spies):
    wanted, other = spies
    assert locate.resolver_for("wanted") is not None
    assert wanted.loaded
    assert not other.loaded, "an unrelated plugin was imported"


def test_an_unknown_scheme_loads_nothing(spies):
    wanted, other = spies
    assert locate.resolver_for("nobody") is None
    assert not wanted.loaded and not other.loaded


def test_a_registration_wins_without_touching_entry_points(spies, monkeypatch):
    wanted, other = spies
    sentinel = object()
    monkeypatch.setattr(locate, "_registered", {"wanted": sentinel})
    assert locate.resolver_for("wanted") is sentinel
    assert not wanted.loaded


def test_a_broken_plugin_names_itself(monkeypatch):
    class _Broken:
        name = "broken"

        def load(self):
            raise RuntimeError("no numpy on this node")

    monkeypatch.setattr(locate, "_entry_points", lambda: [_Broken()])
    monkeypatch.setattr(locate, "_registered", {})
    with pytest.raises(locate.ResolverError, match="broken"):
        locate.resolver_for("broken")


def test_resolvers_still_returns_live_objects(spies):
    """The eager helper is kept, and must still behave."""
    wanted, other = spies
    got = locate.resolvers()
    assert set(got) == {"wanted", "other"}
    assert wanted.loaded and other.loaded
