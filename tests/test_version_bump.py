"""Tests for the version-bump check.

Each test builds a small repository with a `main` branch holding one or two
plugins, branches off, makes a change, and runs the check against `main`.
"""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
CHECK = REPO / "scripts" / "check_version_bump.py"

# Skipped without git on a developer's machine, but never in CI: there a
# missing git must fail these tests, not leave the check with no coverage and
# the run green (the same reason ci.yml insists on jq).
pytestmark = pytest.mark.skipif(
    not shutil.which("git") and not os.environ.get("CI"),
    reason="the check shells out to git",
)


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


def _write(repo: Path, rel: str, text: str) -> None:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def _manifest(repo: Path, name: str, version: str) -> None:
    _write(
        repo,
        f"plugins/{name}/.claude-plugin/plugin.json",
        json.dumps({"name": name, "version": version}),
    )


def _commit(repo: Path, message: str) -> None:
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", message)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    _git(tmp_path, "init", "-q", "-b", "main")
    _git(tmp_path, "config", "user.email", "test@example.com")
    _git(tmp_path, "config", "user.name", "test")
    # Independent of the machine's global config, where signing may be on.
    _git(tmp_path, "config", "commit.gpgsign", "false")
    _manifest(tmp_path, "alpha", "1.2.3")
    _write(tmp_path, "plugins/alpha/skills/a/SKILL.md", "a\n")
    _manifest(tmp_path, "beta", "0.1.0")
    _write(tmp_path, "plugins/beta/agents/b.md", "b\n")
    _write(tmp_path, "README.md", "readme\n")
    _commit(tmp_path, "base")
    _git(tmp_path, "checkout", "-q", "-b", "feature")
    return tmp_path


def _run(repo: Path) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CHECK), "main"], cwd=repo, capture_output=True, text=True
    )


def test_a_change_outside_plugins_needs_no_bump(repo: Path):
    _write(repo, "README.md", "changed\n")
    _commit(repo, "docs")
    assert _run(repo).returncode == 0


def test_a_plugin_change_without_a_bump_fails_by_name(repo: Path):
    _write(repo, "plugins/alpha/skills/a/SKILL.md", "changed\n")
    _commit(repo, "edit alpha")
    result = _run(repo)
    assert result.returncode == 1
    assert "`alpha` changed but its version is 1.2.3" in result.stdout
    assert "beta" not in result.stdout


def test_a_plugin_change_with_a_bump_passes(repo: Path):
    _write(repo, "plugins/alpha/skills/a/SKILL.md", "changed\n")
    _manifest(repo, "alpha", "1.2.4")
    _commit(repo, "edit alpha")
    assert _run(repo).returncode == 0


def test_each_changed_plugin_needs_its_own_bump(repo: Path):
    _write(repo, "plugins/alpha/skills/a/SKILL.md", "changed\n")
    _write(repo, "plugins/beta/agents/b.md", "changed\n")
    _manifest(repo, "alpha", "1.3.0")
    _commit(repo, "edit both")
    result = _run(repo)
    assert result.returncode == 1
    assert "`beta`" in result.stdout
    assert "`alpha`" not in result.stdout


def test_a_version_that_goes_down_fails(repo: Path):
    _write(repo, "plugins/alpha/skills/a/SKILL.md", "changed\n")
    _manifest(repo, "alpha", "1.2.2")
    _commit(repo, "edit alpha")
    result = _run(repo)
    assert result.returncode == 1
    assert "`alpha` version 1.2.2 is lower than 1.2.3" in result.stdout


def test_versions_compare_as_numbers_not_strings(repo: Path):
    _write(repo, "plugins/alpha/skills/a/SKILL.md", "changed\n")
    _manifest(repo, "alpha", "1.10.0")
    _commit(repo, "edit alpha")
    assert _run(repo).returncode == 0


def test_a_new_plugin_passes(repo: Path):
    _manifest(repo, "gamma", "0.1.0")
    _write(repo, "plugins/gamma/agents/g.md", "g\n")
    _commit(repo, "add gamma")
    assert _run(repo).returncode == 0


def test_a_removed_plugin_passes(repo: Path):
    shutil.rmtree(repo / "plugins" / "beta")
    _commit(repo, "remove beta")
    assert _run(repo).returncode == 0


def test_commits_on_the_base_after_branching_are_not_counted(repo: Path):
    _git(repo, "checkout", "-q", "main")
    _write(repo, "plugins/alpha/skills/a/SKILL.md", "on main\n")
    _manifest(repo, "alpha", "1.3.0")
    _commit(repo, "main moves on")
    _git(repo, "checkout", "-q", "feature")
    _write(repo, "README.md", "feature\n")
    _commit(repo, "docs")
    assert _run(repo).returncode == 0


def test_a_manifest_without_a_version_fails_closed(repo: Path):
    _write(repo, "plugins/alpha/skills/a/SKILL.md", "changed\n")
    _write(repo, "plugins/alpha/.claude-plugin/plugin.json", '{"name": "alpha"}')
    _commit(repo, "drop version")
    result = _run(repo)
    assert result.returncode == 2
    assert "has no string `version`" in result.stderr


def _land_on_main(repo: Path, rel: str, text: str, version: str) -> None:
    """Another PR merges into main after this branch left it."""
    _git(repo, "checkout", "-q", "main")
    _write(repo, rel, text)
    _manifest(repo, "alpha", version)
    _commit(repo, "another PR")
    _git(repo, "checkout", "-q", "feature")


def test_a_bump_already_taken_on_main_fails(repo: Path):
    """Two PRs both bump 1.2.3 to 1.2.4; the second must not pass once the
    first has merged, or its change lands under a version already shipped."""
    _write(repo, "plugins/alpha/skills/a/SKILL.md", "this PR\n")
    _manifest(repo, "alpha", "1.2.4")
    _commit(repo, "edit alpha")
    _land_on_main(repo, "plugins/alpha/skills/other/SKILL.md", "x\n", "1.2.4")
    result = _run(repo)
    assert result.returncode == 1
    assert "its version is 1.2.4, the same as on main now" in result.stdout


def test_a_bump_below_main_now_fails(repo: Path):
    _write(repo, "plugins/alpha/skills/a/SKILL.md", "this PR\n")
    _manifest(repo, "alpha", "1.2.4")
    _commit(repo, "edit alpha")
    _land_on_main(repo, "plugins/alpha/skills/other/SKILL.md", "x\n", "1.3.0")
    result = _run(repo)
    assert result.returncode == 1
    assert "version 1.2.4 is lower than 1.3.0, the version on main now" in (
        result.stdout
    )


def test_a_bump_past_main_now_passes(repo: Path):
    _write(repo, "plugins/alpha/skills/a/SKILL.md", "this PR\n")
    _manifest(repo, "alpha", "1.2.5")
    _commit(repo, "edit alpha")
    _land_on_main(repo, "plugins/alpha/skills/other/SKILL.md", "x\n", "1.2.4")
    assert _run(repo).returncode == 0


def test_moving_a_file_out_of_a_plugin_needs_that_plugins_bump(repo: Path):
    (repo / "plugins/beta/agents").mkdir(parents=True, exist_ok=True)
    _git(repo, "mv", "plugins/alpha/skills/a/SKILL.md", "plugins/beta/agents/a.md")
    _manifest(repo, "beta", "0.2.0")
    _commit(repo, "move a file from alpha to beta")
    result = _run(repo)
    assert result.returncode == 1
    assert "`alpha` changed" in result.stdout
    assert "`beta`" not in result.stdout


def test_moving_a_file_out_of_plugins_needs_a_bump(repo: Path):
    _git(repo, "mv", "plugins/alpha/skills/a/SKILL.md", "notes.md")
    _commit(repo, "move a file out of alpha")
    result = _run(repo)
    assert result.returncode == 1
    assert "`alpha` changed" in result.stdout


def test_deleting_the_manifest_of_a_plugin_that_stays_fails(repo: Path):
    (repo / "plugins/alpha/.claude-plugin/plugin.json").unlink()
    _commit(repo, "drop alpha's manifest")
    result = _run(repo)
    assert result.returncode == 1
    assert "deleted while the rest of `alpha` stays" in result.stdout


def test_a_manifest_that_is_not_json_fails_closed(repo: Path):
    _write(repo, "plugins/alpha/skills/a/SKILL.md", "changed\n")
    _write(repo, "plugins/alpha/.claude-plugin/plugin.json", "{not json")
    _commit(repo, "break the manifest")
    result = _run(repo)
    assert result.returncode == 2
    assert "is not valid JSON" in result.stderr


def test_a_non_semver_version_passes_if_it_changes(repo: Path):
    _write(repo, "plugins/alpha/skills/a/SKILL.md", "changed\n")
    _manifest(repo, "alpha", "2026.12-preview")
    _commit(repo, "edit alpha")
    assert _run(repo).returncode == 0


def _run_args(repo: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(CHECK), *args], cwd=repo, capture_output=True, text=True
    )


def test_no_base_ref_is_a_usage_error(repo: Path):
    result = _run_args(repo)
    assert result.returncode == 2
    assert "Usage: check_version_bump.py BASE_REF" in result.stderr


def test_an_unknown_base_ref_is_an_error_not_a_pass(repo: Path):
    result = _run_args(repo, "no-such-branch")
    assert result.returncode == 2
    assert "error: git" in result.stderr


def test_a_manifest_that_is_not_utf8_fails_closed(repo: Path):
    _write(repo, "plugins/alpha/skills/a/SKILL.md", "changed\n")
    (repo / "plugins/alpha/.claude-plugin/plugin.json").write_bytes(b"\xff\xfe{}")
    _commit(repo, "break the manifest")
    result = _run(repo)
    assert result.returncode == 2
    assert "is not UTF-8" in result.stderr
    assert "Traceback" not in result.stderr


def test_a_branch_that_merged_main_in_is_judged_on_its_own_change(repo: Path):
    """The normal "update branch" flow: main's change to alpha is not this
    branch's, so only beta, which this branch changed, needs a bump."""
    _write(repo, "plugins/beta/agents/b.md", "this PR\n")
    _manifest(repo, "beta", "0.2.0")
    _commit(repo, "edit beta")
    _land_on_main(repo, "plugins/alpha/skills/other/SKILL.md", "x\n", "1.3.0")
    _git(repo, "merge", "-q", "--no-edit", "main")
    assert _run(repo).returncode == 0


def test_a_merged_in_main_that_took_this_version_fails(repo: Path):
    _write(repo, "plugins/alpha/skills/a/SKILL.md", "this PR\n")
    _manifest(repo, "alpha", "1.2.4")
    _commit(repo, "edit alpha")
    _land_on_main(repo, "plugins/alpha/skills/other/SKILL.md", "x\n", "1.2.4")
    _git(repo, "merge", "-q", "--no-edit", "main")
    result = _run(repo)
    assert result.returncode == 1
    assert "its version is 1.2.4" in result.stdout


def test_the_tip_clash_says_how_to_fix_it(repo: Path):
    _write(repo, "plugins/alpha/skills/a/SKILL.md", "this PR\n")
    _manifest(repo, "alpha", "1.2.4")
    _commit(repo, "edit alpha")
    _land_on_main(repo, "plugins/alpha/skills/other/SKILL.md", "x\n", "1.2.4")
    assert "merge main into this branch and bump past its version" in (
        _run(repo).stdout
    )


def test_a_plugin_removed_on_main_is_held_only_to_the_merge_base(repo: Path):
    """alpha has a manifest where this branch left main, and none on main now.
    Only the merge base has a version to compare with, and it is bumped."""
    _write(repo, "plugins/alpha/skills/a/SKILL.md", "this PR\n")
    _manifest(repo, "alpha", "1.2.4")
    _commit(repo, "edit alpha")
    _git(repo, "checkout", "-q", "main")
    shutil.rmtree(repo / "plugins" / "alpha")
    _commit(repo, "remove alpha on main")
    _git(repo, "checkout", "-q", "feature")
    assert _run(repo).returncode == 0
