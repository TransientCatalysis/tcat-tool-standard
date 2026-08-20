"""Tool version and code identity.

Both go into the provenance record. Only one goes into the artifact hash, and the
distinction is deliberate -- see :func:`git_sha`.
"""

from __future__ import annotations

import functools
import subprocess
from pathlib import Path

__version__ = "0.1.0"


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
