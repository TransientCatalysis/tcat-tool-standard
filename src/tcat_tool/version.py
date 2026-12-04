"""Tool version and code identity.

Both go into the provenance record. Only one goes into the artifact hash, and the
distinction is deliberate -- see :func:`git_sha`.
"""

from __future__ import annotations

import functools
import subprocess
from pathlib import Path

# 0.2.0 (2026-08-29): the implicit-step rework -- converged damped Newton with
# no in-loop projection (solver ids renamed -ift -> -damped downstream) changes
# every integrator's output under unchanged parameters, so every fresh artifact
# must hash differently from the pre-audit ones. Bumping the tool version here
# is the one lever that moves ALL of them at once.
# 0.3.0 (2026-09-02): a tool's SPOKE and its own VERSION are hashed into every
#                     artifact id. Two spokes implementing one declared tool no
#                     longer collide, and a fix inside a spoke now invalidates
#                     its cached artifacts instead of being silently reused.
#                     Breaking: every Tool must declare `spoke` and `version`,
#                     and every artifact id in the project changed.
# 0.2.1 (2026-08-30): the derivative audit reaches the JOINT fitters
# (campaign.fit_joint gains the winner restart + audited covariance;
# JointFitResult carries jacobian_source/derivative_audit on both paths).
# 0.4.0 (2026-09-08): identity derives from the SOURCE. `tool_version` is
#                     `<version>+<digest8>`, the digest over the tool package's
#                     normalised AST plus every library it declares; `Tool` gains
#                     `libraries`; provenance gains `source_digest`/`libraries`
#                     and records the TOOL's repository sha, not the hub's; the
#                     SDK's `tool_version` has no default. Contract 0.2.0.
#                     Breaking: every artifact id changed, and any Tool that does
#                     not declare its libraries has an incomplete identity.
# 0.4.1 (2026-09-08): `git_sha` narrows "dirty" to the paths asked about, and the
#                     identity asks about the tool's and its libraries' PACKAGE
#                     directories -- uncommitted code makes an artifact ephemeral;
#                     a modified notebook or README elsewhere in the repo does not.
# 0.7.0 (2026-11-12): cache hits verified against the plan; --force and durable
#                     requests recompute under the hit's id; owner records keep a
#                     sweep off live runs; untracked modules count as dirty; wheels
#                     carry a build record; dead SDK modules and StagedStore removed.
__version__ = "0.7.0"


@functools.lru_cache(maxsize=None)
def git_sha(repo: str | Path | None = None, paths: tuple[str, ...] = ()) -> str:
    """Short git sha of a repository, or ``dirty``, or ``unknown``.

    With no argument, the analysis HUB. Since 2026-09-08 the SDK passes the TOOL's
    own package directory (git resolves the repository from any subdirectory), so
    provenance records the commit of the code that ran rather than of the hub,
    which could not see the spoke at all. Cached per (repository, paths).

    ``paths`` narrows what counts as dirty. The sha is recorded so the CODE behind
    a result can be recovered, so uncommitted code under the tool's package --
    a modified tracked file, or an untracked ``*.py`` file -- makes the record
    ``dirty`` -- and a modified notebook, README or fixture elsewhere in
    the repository does not: it changes nothing the sha is there to recover. The
    first version counted the whole tree, and a notebook builder that wrote its own
    tracked exhibit then refused to build the next one.

    Recorded in provenance, deliberately NOT hashed into artifact ids. Hashing it
    would mean every commit -- including a docstring fix -- invalidated every
    cached artifact, which makes the cache useless and pushes people to work
    around it. The tool version is the promise; the sha is the audit trail.

    ``dirty`` is the honest answer for a working-tree run. It is also what
    disqualifies an artifact from promotion: a result whose code cannot be
    recovered is a result nobody else can reproduce.
    """
    root = Path(repo) if repo else Path(__file__).resolve().parent

    def _git(*args: str) -> str | None:
        try:
            out = subprocess.run(
                ["git", *args],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=5,
                check=True,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        return out.stdout.strip()

    sha = _git("rev-parse", "--short=7", "HEAD")
    if not sha:
        # Not a checkout: a wheel. Its build record, when the build wrote one,
        # says which commit it was built from and whether that was clean.
        from .sdk.identity import build_record

        record = build_record(root) if root.is_dir() else None
        if record is None:
            return "unknown"
        return "dirty" if record["dirty"] else record["commit"][:7]

    status = _git("status", "--porcelain", "--untracked-files=all", "--", *paths)
    if status is None:
        return "unknown"
    if any(is_dirty_status_line(line) for line in status.splitlines()):
        return "dirty"
    return sha


def is_dirty_status_line(line: str) -> bool:
    """Whether one ``git status --porcelain`` line makes the code unrecoverable.

    Any change to a tracked file does. An UNTRACKED file does only when it is
    Python source: a new module that the package imports is code the commit does
    not contain, and it ran (a new ``helpers.py`` minted durable artifacts while
    untracked status was not consulted at all). An untracked notebook, data file
    or log changes nothing the sha is there to recover. Ignored files never
    appear in the output, so ``__pycache__`` is not a concern.
    """
    if not line.strip():
        return False
    if line.startswith("??"):
        return line[3:].strip().strip('"').endswith(".py")
    return True
