"""Tests for the version-bump check.

Each test builds a small repository with a `main` branch holding one or two
plugins, branches off, makes a change, and runs the check against `main`.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
CHECK = REPO / "scripts" / "check_version_bump.py"

pytestmark = pytest.mark.skipif(
    not shutil.which("git"), reason="the check shells out to git"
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
        ["python3", str(CHECK), "main"], cwd=repo, capture_output=True, text=True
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
    assert "`alpha` changed but its version is still 1.2.3" in result.stdout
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
    assert "version went down, 1.2.3 -> 1.2.2" in result.stdout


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
    assert result.returncode != 0
    assert "has no string `version`" in result.stderr
