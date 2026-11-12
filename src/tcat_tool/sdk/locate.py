"""A manifest entry's location -> local bytes. The seam, not an implementation.

Three address spaces, three seams, and conflating any two of them is how this
gets hard to change later:

* ``ManifestEntry.resolve`` maps a repository-relative PATH to a file. It is
  path-only on purpose -- the data standard describes data and does not move it.
* ``ArtifactStore`` maps an ARTIFACT ID to a directory. ``store/__init__.py``
  asks callers to resist adding methods, and it is right: every method added is
  one every future backend must implement.
* This module maps a LOCATION -- a scheme-tagged ``uri`` -- to verified bytes.

Resolvers are discovered through the ``tcat_tool.resolvers`` entry-point group
and are NEVER imported by name from a tool. That is load-bearing rather than
tidiness: ``identity.import_closure`` is a static AST scan that sees lazy,
inside-a-function imports too, so naming a resolver package anywhere in a tool's
source folds a REST client's source digest into that tool's identity and
re-hashes every artifact it ever minted on a retry-backoff change.

Which is only sound because fetching cannot change an output. ``fetch_entry``
verifies ``sha256`` AND ``size_bytes`` against the entry before returning, so a
resolver either produces exactly the declared bytes or raises. Transport is not
computation -- the same argument that lets ``git clone`` over ssh and https
produce one tree.

The gate lives HERE, in the shared helper, and in no resolver. A rule that each
implementation is trusted to apply is a rule that is one implementation away
from not applying, and this particular rule is the only thing standing between a
relocated dataset and a silently different analysis. It matters more here than
the usual belt-and-braces argument would suggest: the platform this was written
against verifies its own checksums in BLAKE3, so a server's assurance is not
even in our units.
"""

from __future__ import annotations

import hashlib
import os
import shutil
import uuid
from pathlib import Path, PurePosixPath
from typing import Protocol, runtime_checkable

ENTRY_POINT_GROUP = "tcat_tool.resolvers"
_CHUNK = 1 << 20


class ResolverError(RuntimeError):
    """A location could not be turned into bytes."""


class ChecksumMismatch(ResolverError):
    """Fetched bytes are not the bytes the manifest describes."""


@runtime_checkable
class LocationResolver(Protocol):
    """One scheme's route from a uri to a local file."""

    scheme: str  # without "://", e.g. "dataerai"

    def fetch(self, uri: str, *, dest: Path, sha256: str = "") -> Path:
        """Write the bytes ``uri`` names into ``dest`` and return the path.

        ``sha256`` is an ADDRESS HINT, not a verification input. A resolver may
        use it to find the bytes when the uri's own identifiers have gone stale
        -- a platform migration renumbering its assets, say -- which is what lets
        a locator committed to git outlive the deployment it was written against.

        MUST NOT verify the checksum: ``fetch_entry`` does that for every
        resolver, so that no resolver can forget to, and so that a resolver
        handed a hint cannot mistake having the hint for having checked it.

        MUST NOT interpret ``format``, ``media_type`` or ``compression``. The
        checksum is over the STORED bytes, so any transform on the way in makes
        it fail for a reason that has nothing to do with the bytes being wrong.
        """
        ...


_registered: dict[str, LocationResolver] = {}


def register(resolver: LocationResolver) -> None:
    """Register a resolver in-process, for tests and notebooks.

    Entry points are the production route. This exists so the hub's own test
    suite can exercise the gate without a network, an optional dependency, or
    an installed adapter.
    """
    _registered[resolver.scheme] = resolver


def _entry_points():
    from importlib.metadata import entry_points

    return entry_points(group=ENTRY_POINT_GROUP)


def resolver_names() -> set[str]:
    """Which schemes are resolvable, WITHOUT importing any of their code.

    An entry point's name is the scheme it serves, and the name is readable
    from installed metadata. So the common paths -- reporting what is
    available, and deciding whether a scheme is handled -- need not run a
    single line of a third party's module.
    """
    return {ep.name for ep in _entry_points()} | set(_registered)


def resolver_for(scheme: str) -> LocationResolver | None:
    """Load ONLY the resolver for this scheme, or None.

    `ep.load()` imports the declaring module and `()` instantiates the class,
    so loading every entry point in order to use one means every installed
    package advertising this group runs its module-level code -- including
    resolvers for schemes this process will never touch. Installing a package
    should not be the same act as running it. Registrations win over entry
    points, as they always did, so a test or a notebook can still override.
    """
    if scheme in _registered:
        return _registered[scheme]
    for ep in _entry_points():
        if ep.name != scheme:
            continue
        try:
            return ep.load()()
        except Exception as exc:  # name the plugin: the failure is not ours
            raise ResolverError(
                f"resolver entry point {ep.name!r} failed to load: {exc}"
            ) from exc
    return None


def resolvers() -> dict[str, LocationResolver]:
    """Every resolver visible to this process: entry points plus registrations.

    This LOADS every one of them, so prefer `resolver_for`/`resolver_names`.
    Kept because listing the live objects is genuinely what a caller sometimes
    wants, and because it is the honest way to say what the eager cost is.
    """
    found: dict[str, LocationResolver] = {}
    for name in resolver_names():
        resolver = resolver_for(name)
        if resolver is not None:
            found[name] = resolver
    return found


def scheme_of(uri: str) -> str:
    head, sep, _ = uri.partition("://")
    if not sep or not head:
        raise ResolverError(f"not a scheme-tagged uri: {uri!r}")
    return head


def filename_for(entry) -> str:
    """The name this file should have inside an artifact, whatever its location.

    An artifact must look the same regardless of where its bytes came from. The
    fetch cache is content-addressed, so a fetched file arrives named by its
    digest; copying that into an artifact would give a `uri`-form run a different
    directory listing from a `path`-form run of the same data, and anything
    downstream matching on a filename would break for one and not the other.
    Caught exactly that way: two ingests of one dataset produced identical ids
    and different file names.

    path form is its basename. For a scheme-tagged location, a `?file=` query
    parameter wins -- it is what the locator carries when one content version
    holds several files -- and otherwise the last non-empty path segment.
    """
    from urllib.parse import parse_qs, unquote, urlsplit

    local = getattr(entry, "path", None)
    if local:
        return PurePosixPath(local).name
    location = getattr(entry, "uri", None) or getattr(entry, "url", None)
    if not location:
        raise ResolverError("entry has no location, so it has no filename")
    parts = urlsplit(location)
    named = parse_qs(parts.query).get("file")
    if named and named[0]:
        return PurePosixPath(unquote(named[0])).name
    tail = PurePosixPath(unquote(parts.path)).name
    if not tail:
        raise ResolverError(
            f"cannot tell what to call the file at {location!r}: no ?file= and no "
            "final path segment. Add ?file=<name> to the locator."
        )
    return tail


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(_CHUNK), b""):
            h.update(chunk)
    return h.hexdigest()


#: Cached files whose sha256 this process has already confirmed, keyed by path,
#: size and modification time, so a pipeline that reads one file many times
#: hashes it once -- and a file rewritten in between is hashed again.
_VERIFIED: set[tuple[str, str, int, int]] = set()


def _cached_and_verified(cached: Path, entry) -> bool:
    """True when the cached file holds exactly the bytes the entry declares.

    A size check alone is not a checksum gate: a cache file truncated and padded,
    or overwritten in place by another tool, keeps its size and would be served as
    verified. A mismatched file is removed, so the caller fetches again.
    """
    try:
        st = cached.stat()
    except OSError:
        return False
    if st.st_size != entry.size_bytes:
        return False
    key = (str(cached), entry.sha256, st.st_size, st.st_mtime_ns)
    if key in _VERIFIED:
        return True
    if sha256_file(cached) == entry.sha256:
        _VERIFIED.add(key)
        return True
    cached.unlink(missing_ok=True)
    return False


def fetch_entry(entry, *, cache: Path) -> Path:
    """A manifest entry -> a verified local file. The only supported route.

    ``entry`` is a ``tcat_data.ManifestEntry`` (or anything with the same
    ``path`` / ``uri`` / ``sha256`` / ``size_bytes`` attributes).

    Cached by checksum, because the checksum is the content address: two records
    pointing at the same bytes fetch once. A cache hit is re-verified by sha256
    (once per process per file), so a damaged cache is refetched rather than
    served. The commit is a rename, matching the
    atomicity argument in ``store/local.py`` -- a killed fetch must not leave a
    half-file under a name that says it is verified.
    """
    if getattr(entry, "path", None) is not None:
        raise ResolverError(
            "path-form entries are resolved by ManifestEntry.resolve(repo_root), "
            "which needs no resolver and no network"
        )
    uri = getattr(entry, "uri", None)
    if uri is None:
        for legacy in ("url", "lfs_oid"):
            if getattr(entry, legacy, None) is not None:
                raise NotImplementedError(
                    f"{legacy}-form entries have no resolver yet; this helper "
                    "handles uri-form. Register one, or use a uri."
                )
        raise ResolverError("entry has no location")

    cached = cache / entry.sha256
    if _cached_and_verified(cached, entry):
        return cached

    scheme = scheme_of(uri)
    available = resolver_names()
    if scheme not in available:
        raise ResolverError(
            f"no resolver registered for scheme {scheme!r} (uri {uri!r}); "
            f"available: {sorted(available) or 'none'}. Install the adapter for "
            "this scheme, or fetch the bytes another way -- the checksum in the "
            "entry is what proves they are the right ones."
        )

    resolver = resolver_for(scheme)
    if resolver is None:  # named in metadata but gone at load time
        raise ResolverError(
            f"resolver for scheme {scheme!r} is advertised but could not be loaded"
        )

    cache.mkdir(parents=True, exist_ok=True)
    staging = cache / f".incoming-{uuid.uuid4().hex}"
    staging.mkdir()
    try:
        got = resolver.fetch(uri, dest=staging, sha256=entry.sha256)
        size = got.stat().st_size
        if size != entry.size_bytes:
            raise ChecksumMismatch(
                f"{uri} returned {size} bytes, manifest declares {entry.size_bytes}"
            )
        digest = sha256_file(got)
        if digest != entry.sha256:
            raise ChecksumMismatch(
                f"{uri} returned bytes with sha256 {digest}, manifest declares "
                f"{entry.sha256}. These are not the bytes the record describes."
            )
        os.replace(got, cached)
        st = cached.stat()
        _VERIFIED.add((str(cached), entry.sha256, st.st_size, st.st_mtime_ns))
        return cached
    finally:
        shutil.rmtree(staging, ignore_errors=True)
