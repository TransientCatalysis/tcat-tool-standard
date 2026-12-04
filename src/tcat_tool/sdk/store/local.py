"""A local content-addressed directory. The only working store in 0.1.0.

Layout::

    <root>/
      <prefix>/<artifact-id>/            payload files
      <prefix>/<artifact-id>/provenance.json
      <prefix>/<artifact-id>/realizations/<digest>/   further realizations of a STOCHASTIC
                                                      artifact (contract 0.7.0), each with its
                                                      own provenance.json; get() returns the first
      .incoming/<uuid>/                  in-flight writes, never visible as an artifact
      .incoming/<uuid>.owner             who is writing it (pid, host, start time)

Sharded by the id's tool prefix so a listing stays browsable -- ``ls fit/`` shows
the fits. The prefix carries no authority; it is for humans.

Atomicity
---------
A write goes into ``.incoming/<uuid>/`` and is committed by renaming that
directory into place. ``rename(2)`` on one filesystem is atomic, so an artifact
directory either does not exist or is complete: there is no window in which
``exists()`` returns True for a half-written result.

This is the property that makes speculative re-running safe. Without it, a solver
killed at hour six leaves a truncated artifact under a valid id, every downstream
consumer reads it, and nothing anywhere reports a problem -- the worst failure
mode this design has, because it is silent and it propagates.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

from tcat_data.ids import parse_artifact_id

from .meta import ArtifactMeta

PROVENANCE_FILENAME = "provenance.json"
REALIZATIONS = "realizations"


class ArtifactCollision(ValueError):
    """One id, two different payloads, and the id promised there would be one."""


def payload_digest(directory: str | Path) -> str:
    """sha256 over an artifact's payload: every file but the provenance record,
    by relative path and bytes. What `content_sha256` records, and what tells two
    realizations of a stochastic artifact apart."""
    import hashlib

    root = Path(directory)
    h = hashlib.sha256()
    for f in sorted(p for p in root.rglob("*") if p.is_file()):
        rel = f.relative_to(root)
        if rel.name == PROVENANCE_FILENAME or rel.parts[0] == REALIZATIONS:
            continue
        h.update(str(rel).encode()); h.update(b"\0")
        h.update(f.read_bytes()); h.update(b"\0")
    return h.hexdigest()
INCOMING = ".incoming"

#: Suffix of the owner record written beside each staging directory. Beside it,
#: never inside: whatever is inside is committed as the artifact's payload.
OWNER_SUFFIX = ".owner"

#: How old an in-flight write with no live owner must be before a sweep removes
#: it. A staging directory with an owner record is judged by that record (a live
#: process on this host keeps it); this threshold decides only the cases the
#: record cannot -- no record (a write by an older SDK, or a crash between mkdir
#: and the record), or an owner on ANOTHER host sharing the store, whose process
#: this host cannot see. A run can legitimately stage for many hours, so the
#: threshold is a week rather than a day: sweeping a live multi-day run destroys
#: it, whereas leaving an abandoned directory a few more days costs only disk.
SWEEP_MIN_AGE_S = 7 * 24 * 3600


def _pid_alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


@dataclass
class SweepReport:
    """What a sweep removed and what it left, with the reason for each skip."""

    removed: list[str] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)


#: Environment variable naming the store root, so tools do not each invent a flag.
STORE_ENV = "TCAT_STORE"

#: Fallback root when the environment variable is unset.
DEFAULT_STORE = Path.home() / ".tcat" / "store"


class LocalStore:
    """Content-addressed storage in a local directory."""

    def __init__(self, root: str | Path | None = None, *, site: str | None = None):
        self.root = Path(root or os.environ.get(STORE_ENV) or DEFAULT_STORE).expanduser()
        self.site = site or os.environ.get("TCAT_SITE") or "local"
        self.root.mkdir(parents=True, exist_ok=True)

    def __repr__(self) -> str:
        return f"LocalStore({str(self.root)!r}, site={self.site!r})"

    # -- addressing -------------------------------------------------------

    def path_for(self, artifact_id: str) -> Path:
        """Where an artifact lives, whether or not it exists.

        Parsing the id here means a malformed id fails at the store boundary with
        a clear message, rather than creating a stray directory named after a typo.
        """
        parsed = parse_artifact_id(artifact_id)
        return self.root / parsed.tool / str(parsed)

    # -- the four contract methods ---------------------------------------

    def exists(self, artifact_id: str) -> bool:
        """True only for a committed artifact.

        Requires the provenance record to be present as well as the directory. An
        artifact with no provenance is not a valid artifact, and treating it as
        one would let a hand-created directory masquerade as a computed result.
        """
        target = self.path_for(artifact_id)
        return target.is_dir() and (target / PROVENANCE_FILENAME).is_file()

    def get(self, artifact_id: str) -> Path:
        """Return the local path, raising if the artifact is not here.

        No fetching in 0.1.0. When a remote backend lands, this is where a pull
        goes -- which is why callers get a path rather than reaching into the
        store's layout themselves.
        """
        if not self.exists(artifact_id):
            raise KeyError(
                f"{artifact_id} is not in the store at {self.root}. "
                "This store cannot fetch from other sites yet; stage it in, or set "
                f"{STORE_ENV} to a store that holds it."
            )
        return self.path_for(artifact_id)

    def put(self, path: Path, artifact_id: str, *, durability: str,
            replace: bool = False) -> None:
        """Commit a directory of bytes under an id, atomically.

        ``path`` is moved, not copied, when it is already on the store's
        filesystem -- so committing a large solver output does not duplicate it.
        """
        if durability not in ("durable", "ephemeral"):
            raise ValueError(
                f"durability must be 'durable' or 'ephemeral', got {durability!r}. "
                "It is marked at creation and never inferred later."
            )
        source = Path(path)
        if not source.is_dir():
            raise NotADirectoryError(
                f"artifacts are directories, not single files; got {source}. "
                "Wrap a lone file in a directory so the provenance record can sit "
                "beside it and be committed in the same atomic rename."
            )
        if not (source / PROVENANCE_FILENAME).is_file():
            raise FileNotFoundError(
                f"{source} has no {PROVENANCE_FILENAME}; every tool writes one on "
                "every run, so its absence means the tool did not finish"
            )

        target = self.path_for(artifact_id)
        retired = None
        if target.exists():
            if not replace:
                # Content addressing means an identical id is an identical
                # computation, so identical bytes are a cache hit, not a
                # conflict: re-writing would be pointless work and a window in
                # which the artifact does not exist. DIFFERENT bytes under one id
                # (contract 0.7.0, tcat-tool-standard#22) are what the id's
                # determinism class decides: a deterministic artifact has found a
                # defect (code or environment moved without the id noticing) and
                # is refused; a stochastic one gains a realization, kept beside
                # the first under realizations/<content digest>.
                incoming, committed = payload_digest(source), payload_digest(target)
                if incoming == committed:
                    return
                try:
                    kind = json.loads((target / PROVENANCE_FILENAME).read_text(encoding="utf-8")
                                      ).get("determinism", "deterministic")
                except (OSError, json.JSONDecodeError):
                    kind = "deterministic"
                if kind != "stochastic":
                    raise ArtifactCollision(
                        f"{artifact_id} is already committed with different bytes "
                        f"(payload {committed[:12]} here, {incoming[:12]} incoming) and it is "
                        "deterministic: one id must mean one result. Either the code or the "
                        "environment changed without the id noticing, or the tool should "
                        "declare itself stochastic. Nothing was written."
                    )
                slot = target / REALIZATIONS / incoming[:12]
                if slot.exists():
                    return
                slot.parent.mkdir(parents=True, exist_ok=True)
                try:
                    os.rename(source, slot)
                except OSError:
                    shutil.copytree(source, slot)
                return
            # A forced recompute must land, or --force recomputes and then
            # silently keeps the stale payload -- 13 minutes of solver time
            # discarded with no error, which is how this branch got written.
            # The old payload is renamed aside first so exists() never sees a
            # half-state, and removed only once the new rename is in place.
            retired = target.parent / f".{target.name}.replaced"
            shutil.rmtree(retired, ignore_errors=True)
            os.rename(target, retired)

        target.parent.mkdir(parents=True, exist_ok=True)
        try:
            try:
                os.rename(source, target)
            except OSError:
                # Different filesystem: copy into a sibling staging dir, then
                # rename, so the commit is still atomic even though the
                # transfer is not.
                with self.staging() as staging:
                    tmp = staging / target.name
                    shutil.copytree(source, tmp)
                    os.rename(tmp, target)
        except BaseException:
            if retired is not None and not target.exists():
                os.rename(retired, target)
            raise
        if retired is not None:
            shutil.rmtree(retired, ignore_errors=True)

    def stat(self, artifact_id: str) -> ArtifactMeta:
        target = self.get(artifact_id)
        files = [p for p in target.rglob("*") if p.is_file()]
        provenance = None
        prov_path = target / PROVENANCE_FILENAME
        if prov_path.is_file():
            try:
                provenance = json.loads(prov_path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                provenance = None
        return ArtifactMeta(
            artifact_id=artifact_id,
            size_bytes=sum(p.stat().st_size for p in files),
            n_files=len(files),
            sites=[self.site],
            provenance=provenance,
        )

    # -- beyond the Protocol ----------------------------------------------
    # Deliberately not part of ArtifactStore. Nothing that takes an
    # ArtifactStore may call these; they exist for the CLI and for maintenance.

    def _incoming(self) -> Path:
        return self.root / INCOMING / uuid.uuid4().hex

    @contextmanager
    def staging(self) -> Iterator[Path]:
        """A scratch directory for a run in progress.

        Lives under the store root so the final commit is a same-filesystem
        rename. Removed on failure, so a killed run leaves scratch behind at
        worst -- never an artifact. An owner record (pid, host, start time) is
        written BESIDE it for its lifetime, so ``sweep_incoming`` can tell a live
        run's scratch from an abandoned one.
        """
        tmp = self._incoming()
        tmp.mkdir(parents=True, exist_ok=True)
        owner = tmp.with_name(tmp.name + OWNER_SUFFIX)
        owner.write_text(json.dumps({"pid": os.getpid(), "host": socket.gethostname(),
                                     "started": time.time()}), encoding="utf-8")
        try:
            yield tmp
        finally:
            if tmp.exists():
                shutil.rmtree(tmp, ignore_errors=True)
            owner.unlink(missing_ok=True)

    def iter_ids(self, prefix: str | None = None) -> Iterator[str]:
        """Every committed artifact id, optionally filtered by tool prefix."""
        roots = [self.root / prefix] if prefix else [
            p for p in self.root.iterdir() if p.is_dir() and p.name != INCOMING
        ]
        for shard in roots:
            if not shard.is_dir():
                continue
            for candidate in sorted(shard.iterdir()):
                if candidate.is_dir() and (candidate / PROVENANCE_FILENAME).is_file():
                    yield candidate.name

    def provenance(self, artifact_id: str) -> dict:
        """The provenance record for one artifact."""
        return json.loads(
            (self.get(artifact_id) / PROVENANCE_FILENAME).read_text(encoding="utf-8")
        )

    def sweep_incoming(self, *, min_age_s: float = SWEEP_MIN_AGE_S,
                       now: float | None = None) -> SweepReport:
        """Remove abandoned in-flight writes; never a live one.

        Nothing under ``.incoming/`` is an artifact, but a directory there may be
        a run still writing its payload: removing it makes that run fail at its
        commit after hours of work. So a directory is removed only when its
        owner record names a process on THIS host that no longer exists, or when
        it is older than ``min_age_s`` and no live owner on this host claims it
        (no owner record, or an owner on another host). Everything else is
        skipped and reported with its reason.
        """
        report = SweepReport()
        base = self.root / INCOMING
        if not base.is_dir():
            return report
        now = time.time() if now is None else now
        host = socket.gethostname()
        for entry in sorted(base.iterdir()):
            if entry.name.endswith(OWNER_SUFFIX):
                if not entry.with_name(entry.name[: -len(OWNER_SUFFIX)]).exists():
                    entry.unlink(missing_ok=True)  # the run finished between listings
                continue
            owner_path = entry.with_name(entry.name + OWNER_SUFFIX)
            owner = None
            if owner_path.is_file():
                try:
                    owner = json.loads(owner_path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    owner = None
            started = (owner or {}).get("started")
            try:
                age = now - (float(started) if started is not None else entry.stat().st_mtime)
            except (OSError, TypeError, ValueError):
                age = 0.0
            reason = None
            if owner and owner.get("host") == host and isinstance(owner.get("pid"), int):
                if _pid_alive(owner["pid"]):
                    reason = f"live: process {owner['pid']} on this host is still running"
            elif age < min_age_s:
                who = (f"owned by host {owner.get('host')!r}, whose processes this host "
                       "cannot see" if owner else "no owner record")
                reason = f"{who}; {age / 3600:.1f} h old, under the {min_age_s / 3600:.0f} h threshold"
            if reason:
                report.skipped.append((entry.name, reason))
                continue
            if entry.is_dir():
                shutil.rmtree(entry, ignore_errors=True)
            else:
                entry.unlink(missing_ok=True)
            owner_path.unlink(missing_ok=True)
            report.removed.append(entry.name)
        return report
