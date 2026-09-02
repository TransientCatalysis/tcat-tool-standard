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
__version__ = "0.3.0"


@functools.lru_cache(maxsize=1)
def git_sha(repo: str | Path | None = None) -> str:
    """Short git sha of the analysis hub, or ``dirty``, or ``unknown``.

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
        return "unknown"

    status = _git("status", "--porcelain", "--untracked-files=no")
    if status:
        return "dirty"
    return sha
