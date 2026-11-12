"""What identifies the code a tool ran: derived from the source, not remembered.

Until 2026-09-08 a tool's identity was ``<spoke>@<version>`` with the version
hand-maintained per spoke. That failed both ways in one week -- too rarely
(edited source at an unbumped version minted ids claiming to be the committed
code's) and too often (0.1.0 -> 0.10.2 in five days, three numbers never
committed) -- while ``tcat-spoke fingerprint`` was already computing the truth
and using it only to check the human. Two concurrent sessions in one working
tree then forked a store 30-to-1 under one version string. Identity that is a
property of the SOURCE dissolves all three.

A :class:`ToolIdentity` is the tool's own package digest combined with the
digest of every ``tcat-*`` library it declares, each computed by
:func:`tcat_data.spoke.normalised_source_digest` -- the one implementation,
shared with the fingerprint CLI, so a builder, a tool and CI can never disagree
about what "the source" is. The digest ignores docstrings and comments, is
independent of where a package sits on disk, and moves on any code change in
the closure. ``CONTRACT.md`` section on identity is normative; this is the
implementation it points at.
"""

from __future__ import annotations

import hashlib
import importlib
import re
import inspect
import importlib.util
import sys
from dataclasses import dataclass, field
from pathlib import Path


def package_dir(package: str) -> Path:
    """Where an importable package's source lives, without importing it."""
    try:
        spec = importlib.util.find_spec(package)
    except (ImportError, ValueError, AttributeError):
        # `__main__` of a script or a `python -c` program has `__spec__ = None`,
        # and find_spec raises ValueError for it rather than returning None.
        spec = None
    if spec is None or not spec.submodule_search_locations:
        raise LookupError(
            f"{package!r} is not an importable package. A Tool's `libraries` are IMPORT "
            f"names (tcat_kinetics), not distribution names (tcat-kinetics)."
        )
    return Path(next(iter(spec.submodule_search_locations)))


def _file_digest(path: Path) -> str:
    """The normalised digest of a single source file, for tools that are not packages.
    The same text normalisation as a package's digest, so it too is independent of
    the interpreter (an `ast.dump` form was not: 3.11 and 3.12 disagreed)."""
    from tcat_data.spoke import normalised_source_text

    h = hashlib.sha256(); h.update(path.name.encode()); h.update(b"\0")
    h.update(normalised_source_text(path.read_bytes()))
    return h.hexdigest()


def _repo_of(path: Path) -> Path | None:
    """The git repository containing `path`, or None (a wheel)."""
    for candidate in (path, *path.parents):
        if (candidate / ".git").exists():
            return candidate
    return None


def installed_commit(package: str, location: Path) -> str | None:
    """The commit a NON-editable VCS install recorded for `package`, or None.

    pip and uv write PEP 610's `direct_url.json` for `pip install git+URL@<sha>`,
    with the resolved commit in `vcs_info.commit_id`. The installed source is then
    exactly that commit, so the code behind a result is recoverable without a
    `.git` directory (#27). Read only when the distribution's copy of the package
    is the one at `location`: a dist-info shadowed by a path entry says nothing
    about the code that ran. An editable install is never read here -- its tree
    is found by `_repo_of`, and only git can say whether that tree is dirty."""
    import json
    from importlib import metadata

    for dist_name in metadata.packages_distributions().get(package, ()):
        try:
            dist = metadata.distribution(dist_name)
            raw = dist.read_text("direct_url.json")
        except metadata.PackageNotFoundError:
            continue
        if not raw:
            continue
        try:
            info = json.loads(raw)
        except ValueError:
            continue
        commit = (info.get("vcs_info") or {}).get("commit_id") or ""
        if (info.get("vcs_info") or {}).get("vcs") != "git" or (info.get("dir_info") or {}).get("editable"):
            continue
        if not re.fullmatch(r"[0-9a-f]{40}", commit):
            continue
        try:
            if Path(dist.locate_file(package)).resolve() != Path(location).resolve():
                continue
        except OSError:
            continue
        return commit[:7]
    return None


#: Package data a release build writes into each package it builds: the commit the
#: wheel was built from and whether that package's source was dirty. JSON, never
#: Python, so it does not enter the package's source digest. Written by the
#: build hook in each repository's ``setup.py``; absent from an editable install,
#: whose ``.git`` is read directly instead.
BUILD_RECORD = "_tcat_build.json"


def build_record(location: Path) -> dict | None:
    """The build record shipped beside a package's source, or None.

    Only a well-formed record counts: a 40-hex ``commit`` and a boolean ``dirty``.
    """
    import json

    path = Path(location) / BUILD_RECORD
    if not path.is_file():
        return None
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(record, dict) or not re.fullmatch(r"[0-9a-f]{40}", str(record.get("commit", ""))):
        return None
    if not isinstance(record.get("dirty"), bool):
        return None
    return record


def recorded_commit(package: str, location: Path) -> str | None:
    """The commit a non-editable install carries: PEP 610's (a ``git+URL@sha``
    install) or the build record's (a wheel built by the build hook). ``dirty``
    when the build record says the package's source was dirty at build time."""
    commit = installed_commit(package, location)
    if commit:
        return commit
    record = build_record(location)
    if record is None:
        return None
    return "dirty" if record["dirty"] else record["commit"][:7]


@dataclass(frozen=True)
class ToolIdentity:
    """The code that ran, as a digest, and where it came from."""

    #: import name of the tool's own package
    package: str
    #: the tool's own normalised digest
    own_digest: str
    #: (import name, contract version, normalised digest) per declared library
    libraries: tuple[tuple[str, str, str], ...] = field(default_factory=tuple)
    #: package directory, or the single defining file for a non-package tool
    _own_location: Path = field(default_factory=Path.cwd, repr=False, compare=False)

    @classmethod
    def of(cls, tool) -> "ToolIdentity":
        """Compute a tool's identity from the package that defines its `run`."""
        from tcat_data.spoke import normalised_source_digest, package_version

        # The defining module, recorded by Tool.__post_init__ from the constructing
        # frame; the same for a stub and for its implementation, which is what lets
        # a stub plan the id a real run would mint. `run.__module__` is the fallback
        # for a Tool constructed some other way.
        module, filename = getattr(tool, "_defined_in", (None, None))
        if not module and tool.run is not None:
            module = getattr(tool.run, "__module__", None)
            filename = inspect.getsourcefile(tool.run)
        if not module:
            raise ValueError(f"{tool.name}: cannot locate the module defining it")
        package = module.split(".")[0]
        location: Path
        try:
            location = package_dir(package)
            own, _ = normalised_source_digest(location)
        except LookupError:
            # Not an installed package: a script, a sandbox tool, a test module, or
            # a `python -c` string. The digest is then of the ONE file that defines
            # the tool, which is exactly the code that runs; with no file at all
            # (a -c string) only the name is left, and such a tool mints nothing a
            # store keeps.
            if filename and Path(filename).is_file():
                location = Path(filename)
                own = _file_digest(location)
            else:
                location = Path.cwd()
                own = hashlib.sha256(f"unlocated:{tool.name}:{tool.version}".encode()).hexdigest()
        libs = []
        for name in tool.libraries:
            d = package_dir(name)
            digest, _ = normalised_source_digest(d)
            libs.append((name, package_version(d) or "unknown", digest))
        return cls(package=package, own_digest=own, libraries=tuple(sorted(libs)),
                   _own_location=location)

    @property
    def digest(self) -> str:
        """The combined digest that enters the artifact id: own source plus each
        declared library, name-tagged and sorted, so a library change re-hashes
        exactly the tools that list it."""
        h = hashlib.sha256()
        h.update(f"{self.package}:{self.own_digest}\n".encode())
        for name, version, digest in self.libraries:
            h.update(f"{name}@{version}:{digest}\n".encode())
        return h.hexdigest()

    def libraries_record(self) -> list[dict[str, str]]:
        """What provenance records under `tool.libraries`."""
        return [{"name": n, "version": v, "digest": d} for n, v, d in self.libraries]

    def repositories(self) -> dict[str, Path | None]:
        """Package -> repository root (None for a wheel), for the tool and its libraries."""
        out = {self.package: _repo_of(self._own_location)}
        for name, _, _ in self.libraries:
            out[name] = _repo_of(package_dir(name))
        return out

    def _locations(self) -> dict[str, Path]:
        out = {self.package: self._own_location}
        for name, _, _ in self.libraries:
            out[name] = package_dir(name)
        return out

    def git_sha(self) -> str:
        """The TOOL's repository's short sha, or `dirty` if the tool's own PACKAGE
        has uncommitted changes, or -- with no repository -- the commit the install
        recorded (PEP 610 for `git+https://...@<sha>`, or the build record a wheel
        carries), or `unknown` (an install that recorded nothing)."""
        from ..version import git_sha

        repo = self.repositories()[self.package]
        if repo is None:
            return recorded_commit(self.package, self._own_location) or "unknown"
        return git_sha(str(repo), paths=(str(self._own_location),))

    def dirty_repositories(self) -> list[str]:
        """Every package in the closure whose SOURCE has uncommitted changes.

        Scoped to the package directories, not the repositories: the sha exists so
        the code behind a result can be recovered, and a modified notebook or
        README elsewhere in the repository changes nothing it is there to recover.
        (The first version counted the whole tree, and a notebook builder that
        wrote its own tracked exhibit refused to build the next one.) An install
        with no repository is dirty only when its build record says its source
        was dirty when the wheel was built. The hub is deliberately NOT consulted
        -- its version is no longer in the hash, and a dirty hub refusing every
        spoke's builds was the wrong granularity."""
        from ..version import git_sha

        repos = self.repositories()
        dirty = []
        for pkg, loc in self._locations().items():
            if repos[pkg] is not None:
                if git_sha(str(repos[pkg]), paths=(str(loc),)) == "dirty":
                    dirty.append(pkg)
            elif recorded_commit(pkg, loc) == "dirty":
                dirty.append(pkg)
        return sorted(dirty)


def import_closure(package: str, *, ignore: tuple[str, ...] = ("tcat_tool", "tcat_data")) -> set[str]:
    """The tcat-* packages a package's source imports, by reading the source.

    For a spoke's own test that its Tool declares every library it uses::

        assert import_closure("tcat_fit") - {"tcat_fit"} <= set(FIT.libraries)

    A STATIC scan (AST of every module in the package), not a runtime walk of
    ``sys.modules``: the runtime walk sees whatever else the process has loaded
    -- in a test session that is every other tool -- and misses a lazy import
    that only runs at call time. The AST sees exactly this package's imports,
    lazy ones included, and nothing else. Relative imports are this package by
    definition and are not reported.
    """
    import ast

    root = package_dir(package)
    found: set[str] = set()
    for path in sorted(root.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        try:
            tree = ast.parse(path.read_bytes())
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                found.update(a.name.split(".")[0] for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                found.add(node.module.split(".")[0])
    return {m for m in found if m.startswith("tcat_") and m not in ignore}


_IDENTITY_RE = re.compile(r"\b(\d+\.\d+\.\d+\+[0-9a-f]{8})\b")


def command_identity(command: str) -> str | None:
    """What `<command> --version` says the INSTALLED code is, as `<version>+<digest8>`.

    None when the command does not answer in the contract's form: not installed, a
    stand-in, or a tool from before contract 0.2.0. Lives here rather than in the
    diagram tool that first needed it, because "ask a command what it is" is the
    identity rule read from the outside, and three callers now want it -- the
    diagram's replay, `tcat-campaign`'s lockfile, and any campaign checking its
    own toolchain.
    """
    import subprocess

    try:
        done = subprocess.run([command, "--version"], capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    found = _IDENTITY_RE.search(done.stdout + done.stderr)
    return found.group(1) if found else None
