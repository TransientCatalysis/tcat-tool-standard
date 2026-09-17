"""The fetch gate: a resolver either produces the declared bytes or raises.

Every test here uses a fake in-process resolver. The hub must never reach a
network, import an adapter, or need an optional dependency to prove its own
rules -- and the rule being proved is the one that stands between a relocated
dataset and a silently different analysis.
"""

import hashlib

import pytest
from tcat_data import ManifestEntry

from tcat_tool.sdk.locate import (
    ChecksumMismatch, ResolverError, fetch_entry, register, resolvers,
)

PAYLOAD = b"time_s,co2\n0,0.0\n1,0.5\n"
SHA = hashlib.sha256(PAYLOAD).hexdigest()
URI = "fake://host/thing?file=run.csv"


class FakeResolver:
    """Writes whatever it is told to. The point is that the GATE catches it."""

    scheme = "fake"

    def __init__(self, payload=PAYLOAD, filename="run.csv"):
        self.payload, self.filename, self.calls = payload, filename, 0

    def fetch(self, uri, *, dest):
        self.calls += 1
        target = dest / self.filename
        target.write_bytes(self.payload)
        return target


def _entry(**kw):
    base = dict(sha256=SHA, size_bytes=len(PAYLOAD), format="csv", uri=URI)
    return ManifestEntry(**{**base, **kw})


def test_a_resolver_is_reachable_by_scheme_once_registered():
    register(FakeResolver())
    assert "fake" in resolvers()


def test_verified_bytes_are_returned_and_cached_by_checksum(tmp_path):
    register(FakeResolver())
    got = fetch_entry(_entry(), cache=tmp_path)
    assert got.read_bytes() == PAYLOAD
    assert got.name == SHA, "the cache is content-addressed, so the name is the digest"


def test_a_second_fetch_of_the_same_bytes_does_not_call_the_resolver(tmp_path):
    """Two records pointing at the same bytes must fetch once. The checksum IS
    the content address, so the cache can key on it safely."""
    fake = FakeResolver()
    register(fake)
    fetch_entry(_entry(), cache=tmp_path)
    fetch_entry(_entry(), cache=tmp_path)
    assert fake.calls == 1


def test_wrong_bytes_are_refused_however_plausible_they_look(tmp_path):
    """The whole design rests on this. A resolver that returned the wrong bytes
    under a correct-looking id would mint an artifact whose identity says one
    thing and whose content says another -- and nothing downstream would notice,
    because the location is not part of the artifact id."""
    register(FakeResolver(payload=b"time_s,co2\n0,0.0\n1,0.6\n"))
    with pytest.raises(ChecksumMismatch) as exc:
        fetch_entry(_entry(), cache=tmp_path)
    assert SHA in str(exc.value), "the message must name the digest that was expected"


def test_a_size_mismatch_is_refused_before_the_digest_is_computed(tmp_path):
    """Cheaper, and it catches a truncated transfer with a message that says so
    rather than a checksum failure that sends the reader hunting for corruption."""
    register(FakeResolver(payload=PAYLOAD + b"extra"))
    with pytest.raises(ChecksumMismatch, match="bytes, manifest declares"):
        fetch_entry(_entry(), cache=tmp_path)


def test_refused_bytes_do_not_survive_in_the_cache(tmp_path):
    """A killed or refused fetch must leave nothing behind that a later run
    could mistake for verified content -- the same argument LocalStore makes for
    committing by rename."""
    register(FakeResolver(payload=b"wrong"))
    with pytest.raises(ChecksumMismatch):
        fetch_entry(_entry(), cache=tmp_path)
    assert not (tmp_path / SHA).exists()
    assert not list(tmp_path.glob(".incoming-*")), "staging was not cleaned up"


def test_an_unknown_scheme_names_what_is_available(tmp_path):
    with pytest.raises(ResolverError, match="no resolver registered"):
        fetch_entry(_entry(uri="nosuch://h/x?file=y"), cache=tmp_path)


def test_a_path_form_entry_is_sent_back_to_the_data_standard(tmp_path):
    """path-form needs no resolver and no network. Routing it here would make
    every local read depend on an installed adapter."""
    with pytest.raises(ResolverError, match="ManifestEntry.resolve"):
        fetch_entry(_entry(uri=None, path="canonical/run.csv"), cache=tmp_path)


def test_a_url_form_entry_says_what_is_missing_rather_than_failing_vaguely(tmp_path):
    with pytest.raises(NotImplementedError, match="url-form"):
        fetch_entry(_entry(uri=None, url="https://example.com/run.csv"), cache=tmp_path)
