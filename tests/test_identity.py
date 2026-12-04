"""The identity digest has four properties, and each is load-bearing (CONTRACT.md,
"Identity derives from the source"). A change that breaks one silently changes what
an artifact id means, which is the worst failure this contract knows, so each is
pinned -- in both directions where a direction can be wrong.
"""

from __future__ import annotations

import json as _json
import shutil
from pathlib import Path

import pytest

from tcat_data.spoke import normalised_source_digest

from tcat_tool.sdk.contract import Tool


def _package(tmp_path: Path, name: str = "tcat_probe") -> Path:
    pkg = tmp_path / "src" / name
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text('"""A probe."""\n__version__ = "0.1.0"\n')
    (pkg / "science.py").write_text(
        '"""The science."""\n\n# a comment\ndef rate(k):\n    """Doc."""\n    return k * 2\n')
    return pkg


def test_a_docstring_or_comment_edit_does_not_move_the_digest(tmp_path):
    """Prose is not behaviour. A rule that re-hashed every artifact on a typo
    would be switched off within a week, and then it would catch nothing."""
    pkg = _package(tmp_path)
    before, _ = normalised_source_digest(pkg)
    s = pkg / "science.py"
    s.write_text(s.read_text().replace('"""Doc."""', '"""A much longer docstring."""')
                 .replace("# a comment", "# a different comment\n# and another") + "\n# trailing\n")
    after, _ = normalised_source_digest(pkg)
    assert after == before


def test_a_code_edit_moves_the_digest(tmp_path):
    """The counter-case. Behaviour is behaviour."""
    pkg = _package(tmp_path)
    before, _ = normalised_source_digest(pkg)
    s = pkg / "science.py"
    s.write_text(s.read_text().replace("return k * 2", "return k * 3"))
    assert normalised_source_digest(pkg)[0] != before


def test_the_digest_survives_relocation_and_a_directory_rename(tmp_path):
    """Extraction to a separate repository is a directory move, so it must leave
    every artifact id where it is. The package NAME is carried separately as the
    tool's name, so even the directory name is not part of the digest."""
    pkg = _package(tmp_path)
    d0, _ = normalised_source_digest(pkg)
    moved = tmp_path / "elsewhere" / "repo" / "src" / "tcat_probe"
    shutil.copytree(pkg, moved)
    renamed = tmp_path / "renamed" / "other_name"
    shutil.copytree(pkg, renamed)
    assert normalised_source_digest(moved)[0] == d0
    assert normalised_source_digest(renamed)[0] == d0


def test_a_file_that_does_not_parse_still_counts(tmp_path):
    """Skipping it would let a broken module change behaviour without changing
    identity -- the one failure this exists to prevent."""
    pkg = _package(tmp_path)
    d0, _ = normalised_source_digest(pkg)
    (pkg / "broken.py").write_text("def (:\n")
    assert normalised_source_digest(pkg)[0] != d0


def _tool(**overrides) -> Tool:
    def run(ctx):
        (ctx.workdir / "out").write_text("x")

    kw = dict(name="tcat-probe", prefix="probe", help="h", run=run,
              spoke="tcat-analysis-test", version="0.1.0")
    kw.update(overrides)
    return Tool(**kw)


def test_identity_is_version_plus_eight_hex():
    tool = _tool()
    version, _, digest = tool.tool_version.partition("+")
    assert version == "0.1.0" and len(digest) == 8 and int(digest, 16) >= 0


def test_a_stub_plans_the_id_its_implementation_mints():
    """`--dry-run` stages pipelines with declared-but-unimplemented tools, so a
    Tool with run=None defined beside its implementation must carry the same
    identity. The identity is therefore taken over the DEFINING module, not run."""
    assert _tool().tool_version == _tool(run=None, stub_reason="test double").tool_version


def test_an_undeclared_library_is_a_lookup_error_not_a_silent_omission(tmp_path):
    """A name that is not an importable package cannot be part of the identity,
    and saying nothing would leave the id looking complete."""
    with pytest.raises(LookupError):
        _tool(libraries=("tcat_definitely_not_installed",)).identity


def test_the_record_carries_the_digest_and_the_tools_own_sha(tmp_path):
    """What provenance says: the contract version as `version`, the digest beside
    it, and the sha of the repository the TOOL lives in."""
    from tcat_tool.sdk import provenance as prov

    tool = _tool()
    record = prov.build_record(
        artifact_id="probe-x-2026-09-08-000000", tool_name=tool.name, inputs=[],
        parameters={}, durability="ephemeral", tool_version=tool.version,
        spoke=tool.spoke, source_digest=tool.identity.digest,
        libraries=tool.identity.libraries_record(), git_sha_value=tool.identity.git_sha(),
    )
    assert record["tool"]["version"] == "0.1.0"
    assert record["tool"]["source_digest"] == tool.identity.digest
    assert record["tool"]["git_sha"] in ("dirty", "unknown") or len(record["tool"]["git_sha"]) == 7
    assert "libraries" not in record["tool"], "an empty list is not recorded"


def test_dirt_outside_the_package_does_not_make_the_tool_dirty(tmp_path):
    """A notebook builder writes its own tracked exhibit; the next build in the
    same tree must not be refused for it. Dirty means uncommitted CODE."""
    import subprocess

    repo = tmp_path / "repo"
    (repo / "src" / "tcat_probe").mkdir(parents=True)
    (repo / "src" / "tcat_probe" / "__init__.py").write_text('__version__ = "0.1.0"\n')
    (repo / "examples").mkdir()
    (repo / "examples" / "exhibit.ipynb").write_text("{}")
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "x"], cwd=repo, check=True)
    from tcat_tool.version import git_sha

    (repo / "examples" / "exhibit.ipynb").write_text('{"executed": true}')
    assert git_sha(str(repo)) == "dirty", "the whole tree IS dirty"
    assert git_sha(str(repo), paths=(str(repo / "src" / "tcat_probe"),)) != "dirty", "but the code is not"
    (repo / "src" / "tcat_probe" / "science.py").write_text("x = 1\n")
    subprocess.run(["git", "add", "src/tcat_probe/science.py"], cwd=repo, check=True)
    (repo / "src" / "tcat_probe" / "science.py").write_text("x = 2\n")
    # `git_sha` is cached per (repo, paths) for the life of a process -- a tool
    # process mints once, so that is safe -- and this test asks the same question
    # twice with a different answer, so it clears the cache between them.
    git_sha.cache_clear()
    assert git_sha(str(repo), paths=(str(repo / "src" / "tcat_probe"),)) == "dirty", "and now it is"


def test_an_untracked_python_module_in_the_package_makes_the_tool_dirty(tmp_path):
    """A new module the package imports is code the commit does not contain. With
    untracked files not consulted, it minted durable artifacts. An untracked
    non-Python file (a log, a notebook output) still does not count."""
    import subprocess

    repo = tmp_path / "repo"
    pkg = repo / "src" / "tcat_probe"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text('__version__ = "0.1.0"\n')
    subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "add", "-A"], cwd=repo, check=True)
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", "commit", "-q", "-m", "x"], cwd=repo, check=True)
    from tcat_tool.version import git_sha

    git_sha.cache_clear()
    (pkg / "notes.txt").write_text("scratch\n")
    assert git_sha(str(repo), paths=(str(pkg),)) != "dirty", "an untracked text file is not code"
    git_sha.cache_clear()
    (pkg / "sub").mkdir()
    (pkg / "sub" / "helpers.py").write_text("x = 1\n")
    assert git_sha(str(repo), paths=(str(pkg),)) == "dirty"
    git_sha.cache_clear()


def test_a_record_without_a_tool_records_the_sdk_package_sha_not_the_tree(tmp_path):
    """A hand-seeded deposit is written by the SDK; its sha is the SDK's. The
    whole-tree default marked one `dirty` for a builder's uncommitted file."""
    from tcat_tool.sdk import provenance as prov
    from tcat_tool.version import git_sha
    import tcat_tool

    record = prov.build_record(artifact_id="cal-seed-2026-09-09-000000", tool_name="tcat-calibrate",
                               inputs=[], parameters={}, durability="durable", tool_version="0.1.0")
    expected = git_sha(paths=(str(Path(tcat_tool.__file__).resolve().parent),))
    assert record["tool"]["git_sha"] == expected


def _fake_install(root, url_info: dict, name="pep610probe"):
    """A package plus a dist-info carrying PEP 610's direct_url.json, as pip writes it."""
    import json as _json

    (root / name).mkdir()
    (root / name / "__init__.py").write_text("X = 1\n")
    di = root / f"{name}-0.1.0.dist-info"
    di.mkdir()
    (di / "METADATA").write_text(f"Metadata-Version: 2.1\nName: {name}\nVersion: 0.1.0\n")
    (di / "top_level.txt").write_text(name + "\n")
    (di / "direct_url.json").write_text(_json.dumps(url_info))
    return root / name


_COMMIT = "37be20595329c4ac4818c76c731d516295c1c7f1"


def _installed(tmp_path, monkeypatch, info):
    import importlib as _il

    from tcat_tool.sdk import identity as I

    loc = _fake_install(tmp_path, info)
    monkeypatch.syspath_prepend(str(tmp_path))
    _il.invalidate_caches()
    return I.installed_commit("pep610probe", loc)


def test_a_git_url_install_recovers_its_commit_from_pep_610(tmp_path, monkeypatch):
    """#27: `pip install git+https://...@<sha>` has no .git, but pip recorded the commit."""
    info = {"url": "https://github.com/TransientCatalysis/tcat-spec.git",
            "vcs_info": {"vcs": "git", "commit_id": _COMMIT}}
    assert _installed(tmp_path, monkeypatch, info) == _COMMIT[:7]


def test_an_editable_install_is_never_read_from_pep_610(tmp_path, monkeypatch):
    """An editable tree can be dirty, and only git can tell: `_repo_of` handles it."""
    info = {"url": "file:///somewhere", "dir_info": {"editable": True},
            "vcs_info": {"vcs": "git", "commit_id": _COMMIT}}
    assert _installed(tmp_path, monkeypatch, info) is None


def test_a_local_directory_install_records_no_commit(tmp_path, monkeypatch):
    assert _installed(tmp_path, monkeypatch, {"url": "file:///somewhere", "dir_info": {}}) is None


def test_a_dist_info_for_a_shadowed_copy_says_nothing_about_the_code_that_ran(tmp_path, monkeypatch):
    import importlib as _il

    from tcat_tool.sdk import identity as I

    _fake_install(tmp_path, {"url": "u", "vcs_info": {"vcs": "git", "commit_id": _COMMIT}})
    monkeypatch.syspath_prepend(str(tmp_path))
    _il.invalidate_caches()
    elsewhere = tmp_path / "elsewhere" / "pep610probe"
    elsewhere.mkdir(parents=True)
    assert I.installed_commit("pep610probe", elsewhere) is None


# ---- a wheel built by the build hook carries its commit as package data ----

def _wheel_like_identity(tmp_path, record):
    """A package directory outside any repository, as a wheel install leaves it."""
    from tcat_tool.sdk.identity import BUILD_RECORD, ToolIdentity

    pkg = tmp_path / "site" / "tcat_wheelprobe"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text("X = 1\n")
    if record is not None:
        (pkg / BUILD_RECORD).write_text(_json.dumps(record))
    return ToolIdentity(package="tcat_wheelprobe", own_digest="0" * 64, _own_location=pkg)


def test_a_wheel_with_a_clean_build_record_reports_its_commit_and_mints_durable(tmp_path):
    """Without the record a wheel install was `unknown`, so every artifact it minted
    was ephemeral however clean the commit it was built from."""
    ident = _wheel_like_identity(tmp_path, {"commit": _COMMIT, "dirty": False})
    assert ident.git_sha() == _COMMIT[:7]
    assert ident.dirty_repositories() == []


def test_a_wheel_built_from_a_dirty_tree_is_dirty(tmp_path):
    ident = _wheel_like_identity(tmp_path, {"commit": _COMMIT, "dirty": True})
    assert ident.git_sha() == "dirty"
    assert ident.dirty_repositories() == ["tcat_wheelprobe"]


@pytest.mark.parametrize("record", [None, {"commit": "abc", "dirty": False},
                                    {"commit": _COMMIT}, ["not", "an", "object"]])
def test_a_wheel_with_no_or_a_malformed_build_record_is_unknown(tmp_path, record):
    assert _wheel_like_identity(tmp_path, record).git_sha() == "unknown"


def test_the_build_record_is_not_part_of_the_source_digest(tmp_path):
    from tcat_data.spoke import normalised_source_digest
    from tcat_tool.sdk.identity import BUILD_RECORD

    ident = _wheel_like_identity(tmp_path, None)
    before, _ = normalised_source_digest(ident._own_location)
    (ident._own_location / BUILD_RECORD).write_text(_json.dumps({"commit": _COMMIT, "dirty": False}))
    after, _ = normalised_source_digest(ident._own_location)
    assert before == after


def test_the_sdk_sha_of_a_wheel_install_comes_from_its_build_record(tmp_path):
    """A record written without a tool stamps the SDK's own sha; installed from a
    wheel, that used to be `unknown`."""
    from tcat_tool.sdk.identity import BUILD_RECORD
    from tcat_tool.version import git_sha

    pkg = tmp_path / "site" / "tcat_tool_copy"
    pkg.mkdir(parents=True)
    (pkg / BUILD_RECORD).write_text(_json.dumps({"commit": _COMMIT, "dirty": False}))
    git_sha.cache_clear()
    assert git_sha(str(pkg)) == _COMMIT[:7]
    git_sha.cache_clear()
