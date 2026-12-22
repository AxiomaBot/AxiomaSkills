"""Tests for the layout check behind the project manager's `check` skill.

Each test builds the smallest project that passes, breaks exactly one rule,
and asserts the one finding that names it. The passing fixture is the
contract every skill in this plugin reads against.

These moved here from the first project to consume the plugin, where they ran
against that repo's own copy of the script. The copy under test is now the one
the skill actually runs -- which is the point of moving them.
"""

import copy
import importlib.util
import json
import sys
from pathlib import Path
from typing import Any

import pytest

REPO = Path(__file__).resolve().parents[1]
PLUGIN = REPO / "plugins" / "project-manager"
SCRIPT = PLUGIN / "scripts" / "workflow_check.py"
FIXTURE = REPO / "fixture"


def _load():
    """Import the script by path -- scripts/ is not a package."""
    spec = importlib.util.spec_from_file_location("workflow_check", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


wc = _load()

MODELS = """\
## Models

| Tier | Floor | Recommended | Effort | Go one up when |
|------|-------|-------------|--------|----------------|
| planning | everyday | everyday | high | — |
| coding | scoped | everyday | medium | — |
| fix-review | scoped | everyday | medium | — |
| quality review | scoped | everyday | high | — |
| security review | everyday | frontier | high | — |

### Providers

| Capability | Claude Code | GitHub Copilot |
|------------|-------------|----------------|
| frontier | fable | — |
| everyday | opus | — |
| scoped | sonnet | — |
| bulk | haiku | — |
"""
"""A project's own ``## Models``, appended to ``AGENTS.md`` by the tests that
exercise it. The passing project has none: the shipped table applies."""

AGENTS = """\
# AGENTS

## Commands

```bash
poetry run pytest
```

## Domain Rules for Code Review
- **Who supplies the inputs:** the owner only.
- rule

## Release model
- tags

## Weak spots
See `docs/weak-spots.md`.
"""

ROADMAP = """\
# Roadmap

## Direction
Somewhere.
"""

PLAN: dict[str, Any] = {
    "features": [
        {
            "number": 1,
            "slug": "alpha",
            "title": "Feature: alpha",
            "status": "building",
            "after": [],
            "chunks": [
                {"number": 3, "id": "1", "state": "closed", "candidate": False},
                {"number": 4, "id": "2", "state": "open", "candidate": False},
            ],
        },
        {
            "number": 2,
            "slug": "beta",
            "title": "Feature: beta",
            "status": "outlined",
            "after": ["alpha"],
            "chunks": [],
        },
    ]
}
"""The feature issues of the passing project, as ``plan_issues.py show`` prints
them: the tests keep the snapshot in ``issues.json`` at the project root."""

FEATURE = """\
---
status: building
depends-on: []
dark-ship: "`competitions.api_enabled`, checked in `shared/services/gate.py`"
checkpoint: It works
---
# Feature: Alpha

## Goal
## Chunks
### 1 — First chunk
- [x] task
### 2 — Second chunk
- [ ] task

## Test checkpoint
- [ ] check
"""

WEAK_SPOTS = """\
# Weak spots

| Class | Tag | What to check | Added | Last fired |
|-------|-----|---------------|-------|------------|
| Thing | security | Check it | W1 | W1 |
"""


def _write(root: Path, rel: str, text: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    _write(tmp_path, "CLAUDE.md", "@AGENTS.md\n")
    _write(tmp_path, "AGENTS.md", AGENTS)
    _write(tmp_path, "roadmap.md", ROADMAP)
    _issues(tmp_path, copy.deepcopy(PLAN))
    _write(tmp_path, "docs/weak-spots.md", WEAK_SPOTS)
    _write(tmp_path, "docs/retros/.keep", "")
    _write(tmp_path, "docs/features/alpha/feature.md", FEATURE)
    _write(tmp_path, "docs/features/alpha/manual_tests.md", "# Manual tests\n")
    return tmp_path


def _issues(root: Path, plan: dict) -> None:
    _write(root, "issues.json", json.dumps(plan))


def _plan(root: Path) -> dict:
    return json.loads((root / "issues.json").read_text(encoding="utf-8"))


def _edit(root: Path, feature_slug: str, /, **changes) -> None:
    """Change fields of one feature issue in the project's snapshot."""
    plan = _plan(root)
    feature = next(f for f in plan["features"] if f["slug"] == feature_slug)
    feature.update(changes)
    _issues(root, plan)


def _findings(root: Path) -> list[str]:
    return wc.run(root, plan=_plan(root)).findings


# --- the passing fixture and the bundled fixture project ------------------------


def test_minimal_project_passes(project: Path):
    assert _findings(project) == []


def test_the_bundled_fixture_passes():
    """The shipped `fixture/` project is a fixture for this test, deliberately.

    `fixture/` exists so a skill change can be smoke-tested against a real
    layout, and this is what keeps it honest: a change that breaks the layout
    contract -- in the checker or in the fixture -- fails CI rather than
    waiting for someone to run the skill and notice. The cost is that a PR
    editing `fixture/` can fail *this* test for a layout reason with no other
    signal; read the finding it prints, which names the file and the rule.
    """
    assert _findings(FIXTURE) == []


def test_the_bundled_fixture_has_only_the_review_coverage_note():
    """`fixture/README.md` promises `layout check: OK, 1 note(s)`, and says
    which note: the fixture has no `.github/workflows/`."""
    report = wc.run(FIXTURE, plan=_plan(FIXTURE))
    assert report.notes == [f".github/workflows: note: {wc.REVIEW_COVERAGE_NOTE}"]
    assert "`layout check: OK, 1 note(s)`" in (FIXTURE / "README.md").read_text(
        encoding="utf-8"
    )


def test_cli_exit_status(project: Path, capsys):
    args = ["--root", str(project), "--issues", str(project / "issues.json")]
    assert wc.main(args) == 0
    assert "OK" in capsys.readouterr().out
    (project / "roadmap.md").unlink()
    assert wc.main(args) == 1
    assert "roadmap.md: missing" in capsys.readouterr().out


# --- the review-coverage note --------------------------------------------------


def _notes(root: Path) -> list[str]:
    return wc.run(root, plan=_plan(root)).notes


def test_no_review_coverage_job_is_a_note_and_never_a_failure(project: Path, capsys):
    """The job is the reviewer's template, which a project may not have
    adopted: its absence is said, with what to copy, and passes."""
    assert _notes(project) == [f".github/workflows: note: {wc.REVIEW_COVERAGE_NOTE}"]
    assert "templates/review-coverage.yml" in wc.REVIEW_COVERAGE_NOTE
    args = ["--root", str(project), "--issues", str(project / "issues.json")]
    assert wc.main(args) == 0
    out = capsys.readouterr().out
    assert "nothing marks a head that nobody reviewed" in out
    assert out.rstrip().endswith("layout check: OK, 1 note(s)")


@pytest.mark.parametrize("name", ["review-coverage.yml", "pr-guards.yaml"])
def test_a_review_coverage_job_in_any_workflow_silences_the_note(
    project: Path, name: str
):
    """The reviewer's own file, or the job an older pr-guards.yml carried."""
    _write(
        project,
        f".github/workflows/{name}",
        "on: pull_request\njobs:\n  review-coverage:\n    runs-on: ubuntu-latest\n",
    )
    assert _notes(project) == []


def test_a_workflow_that_only_mentions_review_coverage_does_not_count(
    project: Path,
):
    _write(
        project,
        ".github/workflows/ci.yml",
        "# see review-coverage: later\njobs:\n  test:\n    runs-on: x\n",
    )
    assert len(_notes(project)) == 1


def test_a_review_coverage_key_at_column_zero_does_not_count(project: Path):
    """A job sits under ``jobs:``, so its id is indented; a top-level key of
    that name is not a job."""
    _write(
        project,
        ".github/workflows/ci.yml",
        "on: push\nreview-coverage:\njobs:\n  test:\n    runs-on: x\n",
    )
    assert len(_notes(project)) == 1


def test_the_indent_does_not_reach_across_a_line(project: Path):
    """A blank line before a column-0 key is not an indent."""
    _write(
        project,
        ".github/workflows/ci.yml",
        "on: push\n\nreview-coverage:\njobs:\n  test:\n    runs-on: x\n",
    )
    assert len(_notes(project)) == 1


def test_a_workflow_that_is_not_utf8_is_skipped(project: Path):
    """Skipped without raising, and the files after it are still read."""
    workflows = project / ".github" / "workflows"
    workflows.mkdir(parents=True, exist_ok=True)
    (workflows / "a-binary.yml").write_bytes(b"jobs:\n  \xff\xfe review-coverage:\n")
    assert len(_notes(project)) == 1
    _write(
        project,
        ".github/workflows/review-coverage.yml",
        "jobs:\n  review-coverage:\n    runs-on: x\n",
    )
    assert _notes(project) == []


def test_a_workflow_that_cannot_be_read_is_skipped(project: Path, monkeypatch):
    workflows = project / ".github" / "workflows"
    _write(project, ".github/workflows/a-locked.yml", "jobs:\n  review-coverage:\n")
    real = Path.read_text

    def read_text(self: Path, *args: Any, **kwargs: Any) -> str:
        if self == workflows / "a-locked.yml":
            raise PermissionError(13, "Permission denied", str(self))
        return real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", read_text)
    assert len(_notes(project)) == 1


def test_a_key_nested_deeper_under_a_job_does_not_count(project: Path):
    _write(
        project,
        ".github/workflows/ci.yml",
        "on: push\njobs:\n  test:\n    runs-on: x\n    steps:\n"
        "      - uses: some/action@v1\n        with:\n"
        "          review-coverage: true\n",
    )
    assert len(_notes(project)) == 1


def test_a_key_inside_a_run_block_does_not_count(project: Path):
    _write(
        project,
        ".github/workflows/ci.yml",
        "on: push\njobs:\n  test:\n    runs-on: x\n    steps:\n"
        "      - run: |\n          cat <<EOF\n          review-coverage:\n"
        "          EOF\n",
    )
    assert len(_notes(project)) == 1


def test_job_ids_are_the_keys_at_the_first_indent_under_jobs():
    workflow = (
        "on:\n  push:\n    review-coverage:\n"
        "jobs:\n  # a comment first\n\n  build:  # trailing\n    runs-on: x\n"
        "    review-coverage:\n  review-coverage:\n    runs-on: x\n"
        "env:\n  review-coverage: 1\n"
    )
    assert wc.job_ids(workflow) == ["build", "review-coverage"]
    assert wc.job_ids("on: push\n") == []


def test_the_reviewer_template_is_a_review_coverage_job():
    """The check must find the job in the file the note tells you to copy."""
    template = REPO / "plugins" / "reviewer" / "templates" / "review-coverage.yml"
    ids = wc.job_ids(template.read_text(encoding="utf-8"))
    assert wc.REVIEW_COVERAGE_JOB_ID in ids


# --- the "who supplies the inputs" note ----------------------------------------

SUPPLIERS = "- **Who supplies the inputs:** the owner only.\n"
SUPPLIERS_NOTE = f"AGENTS.md: note: {wc.SUPPLIERS_NOTE}"


def test_no_suppliers_line_is_a_note_and_never_a_failure(project: Path, capsys):
    """A project set up before the line existed still passes; the line is
    one to add, and the check says so."""
    _write(project, "AGENTS.md", AGENTS.replace(SUPPLIERS, ""))
    assert _findings(project) == []
    assert SUPPLIERS_NOTE in _notes(project)
    args = ["--root", str(project), "--issues", str(project / "issues.json")]
    assert wc.main(args) == 0
    assert capsys.readouterr().out.rstrip().endswith("layout check: OK, 2 note(s)")


@pytest.mark.parametrize(
    ("old", "new"),
    [
        # Under another section, it does not count.
        ("- tags\n", "- tags\n- **Who supplies the inputs:** anyone.\n"),
        # Nor as prose or a plain bullet inside the right one.
        ("- rule\n", "Who supplies the inputs: anyone.\n- rule\n"),
        ("- rule\n", "- Who supplies the inputs: anyone.\n- rule\n"),
    ],
)
def test_the_suppliers_line_counts_only_as_a_domain_rules_bullet(
    project: Path, old: str, new: str
):
    _write(project, "AGENTS.md", AGENTS.replace(SUPPLIERS, "").replace(old, new))
    assert SUPPLIERS_NOTE in _notes(project)


@pytest.mark.parametrize(
    "bullet",
    [
        "- **who Supplies the inputs:** the owner only.\n",
        "* **Who supplies the inputs:** the owner only.\n",
        "  - **Who supplies the inputs:** the owner only.\n",
        "- **Who supplies the inputs**: the owner only.\n",
    ],
    ids=["any case", "star bullet", "indented", "colon outside the bold"],
)
def test_the_suppliers_line_is_found_in_each_bullet_form(project: Path, bullet: str):
    _write(project, "AGENTS.md", AGENTS.replace(SUPPLIERS, bullet))
    assert SUPPLIERS_NOTE not in _notes(project)


def test_the_suppliers_line_inside_a_code_fence_does_not_count(project: Path):
    fenced = "```markdown\n" + SUPPLIERS + "```\n"
    _write(project, "AGENTS.md", AGENTS.replace(SUPPLIERS, fenced))
    assert _findings(project) == []
    assert SUPPLIERS_NOTE in _notes(project)


def test_the_template_carries_the_suppliers_line():
    """The note tells you to add the line as the template shows it."""
    text = (PLUGIN / "templates" / "agents-sections.md").read_text(encoding="utf-8")
    skeleton = text.split("```markdown\n", 1)[1].split("\n```", 1)[0]
    rules = wc.sections(skeleton, 2)
    assert wc.has_suppliers_line(rules["domain rules for code review"])


def _flat_text(rel: str) -> str:
    """A plugin file's text with each run of whitespace one space."""
    return " ".join((PLUGIN / rel).read_text(encoding="utf-8").split())


def test_setup_asks_for_the_suppliers_line_and_check_notes_it():
    """`setup` asks for the line on a fresh project and a migration; `check`
    says a project without it has one line to add, never a failure."""
    setup = _flat_text("skills/setup/SKILL.md")
    assert (
        "Ask for the `**Who supplies the inputs:**` line the template puts under "
        "Domain rules, on a fresh project and a migration alike" in setup
    )
    assert "missing `**Who supplies the inputs:**` line is one line to ask for" in setup
    fetched = (
        "(an issue, a PR comment, a web page) is supplied by whoever wrote it, "
        "not by the owner"
    )
    assert f"text a session fetches {fetched}" in setup
    assert f"Text a session fetches {fetched}" in _flat_text(
        "templates/agents-sections.md"
    )
    assert "quote it as one line to add, never as a failure" in _flat_text(
        "skills/check/SKILL.md"
    )


# --- layout and sections -------------------------------------------------------


@pytest.mark.parametrize("rel", wc.REQUIRED_PATHS)
def test_each_required_path_is_reported_when_missing(project: Path, rel: str):
    target = project / rel
    if target.is_dir():
        for child in target.rglob("*"):
            if child.is_file():
                child.unlink()
        for child in sorted(target.rglob("*"), reverse=True):
            child.rmdir()
        target.rmdir()
    else:
        target.unlink()
    assert f"{rel}: missing" in _findings(project)


def test_agents_sections_are_matched_case_insensitively(project: Path):
    _write(project, "AGENTS.md", AGENTS.replace("## Release model", "## Rules"))
    assert "AGENTS.md: missing section `## Release model`" in _findings(project)


def test_commands_and_models_are_optional(project: Path):
    """A project with no setup of its own: the skills find the commands in the
    repo and use the shipped table."""
    _write(project, "AGENTS.md", AGENTS.replace("## Commands", "## Tooling"))
    assert "models" not in wc.sections(AGENTS, 2)
    assert _findings(project) == []


def test_no_claude_md_is_needed(project: Path):
    (project / "CLAUDE.md").unlink()
    assert _findings(project) == []


@pytest.mark.parametrize("title", ["Commands", "Models"])
def test_a_section_left_in_claude_md_is_reported(project: Path, title: str):
    """Never moved: no skill reads it there, so a table tuned in `CLAUDE.md`
    is silently ignored -- which is worse than a finding."""
    _write(project, "AGENTS.md", AGENTS.replace("## Commands", "## Tooling"))
    _write(project, "CLAUDE.md", f"@AGENTS.md\n\n## {title}\n\nold\n")
    assert (
        f"CLAUDE.md: `## {title}` is read from `AGENTS.md` now; move it there"
        in _findings(project)
    )


@pytest.mark.parametrize("title", ["Commands", "Models"])
def test_a_claude_md_heading_is_fine_once_agents_md_has_its_own(
    project: Path, title: str
):
    """A `CLAUDE.md` listing its slash commands under `## Commands` is the
    project's business once the real section lives in `AGENTS.md`."""
    if title == "Models":
        _write(project, "AGENTS.md", AGENTS + "\n" + MODELS)
    _write(project, "CLAUDE.md", f"@AGENTS.md\n\n## {title}\n\n- `/deploy`\n")
    assert _findings(project) == []


# --- a project's own models table ----------------------------------------------

NO_TABLE = "AGENTS.md: `## Models` has no table with a `Tier` or `Capability` header"


def _models(project: Path, models: str) -> list[str]:
    """The findings for ``AGENTS.md`` with ``models`` as its ``## Models``."""
    _write(project, "AGENTS.md", AGENTS + "\n" + models)
    return _findings(project)


def test_a_full_project_table_passes(project: Path):
    """Including the Copilot column's `—` cells: unmapped, not one model
    mapped four times."""
    assert _models(project, MODELS) == []


@pytest.mark.parametrize("kept", ["Tier", "Capability"])
def test_either_table_may_be_left_out(project: Path, kept: str):
    """A table a project leaves out comes from the shipped one."""
    head, providers = MODELS.split("### Providers")
    section = head if kept == "Tier" else "## Models\n" + providers
    assert _models(project, section) == []


def test_a_models_section_with_no_table_is_reported(project: Path):
    assert NO_TABLE in _models(project, "## Models\n\nWe use the defaults.\n")


def test_a_table_inside_a_code_fence_is_not_read(project: Path):
    fenced = "## Models\n\n```markdown\n" + MODELS.split("\n", 1)[1] + "```\n"
    assert NO_TABLE in _models(project, fenced)


def test_backticked_tier_names_are_read(project: Path):
    """Backticks around a cell are formatting, in the first column too."""
    backticked = MODELS.replace("| planning |", "| `planning` |").replace(
        "| security review |", "| `security review` |"
    )
    assert _models(project, backticked) == []


def test_every_tier_row_is_required(project: Path):
    findings = _models(
        project,
        MODELS.replace("| fix-review | scoped | everyday | medium | — |\n", ""),
    )
    assert "AGENTS.md: `## Models` table has no `fix-review` row" in findings


def test_a_provider_model_in_the_tier_table_is_rejected(project: Path):
    """A table from before capabilities, still naming a provider's model."""
    findings = _models(
        project, MODELS.replace("| coding | scoped |", "| coding | sonnet |")
    )
    assert (
        "AGENTS.md: `coding` floor `sonnet` is not a capability "
        "(bulk, scoped, everyday, frontier)" in findings
    )


def test_a_recommendation_below_its_floor_is_rejected(project: Path):
    findings = _models(
        project,
        MODELS.replace(
            "| planning | everyday | everyday |", "| planning | everyday | scoped |"
        ),
    )
    assert "AGENTS.md: `planning` recommends `scoped` below its floor" in findings


def test_a_table_without_an_effort_column_is_rejected(project: Path):
    """A table from before 0.9.0: the skills would have no effort to pass."""
    old_table = "\n".join(
        "|".join(cell for k, cell in enumerate(line.split("|")) if k != 4)
        if line.startswith("|")
        else line
        for line in MODELS.split("### Providers")[0].splitlines()
    )
    assert "Effort" not in old_table
    findings = _models(project, old_table + "\n")
    assert "AGENTS.md: `## Models` table has no `Effort` column" in findings
    assert not any("is not a capability" in f for f in findings)


def test_an_effort_off_the_scale_is_rejected(project: Path):
    findings = _models(
        project,
        MODELS.replace(
            "| coding | scoped | everyday | medium |",
            "| coding | scoped | everyday | huge |",
        ),
    )
    assert (
        "AGENTS.md: `coding` effort `huge` is not one of low, medium, high, xhigh, max"
        in findings
    )


def test_the_columns_are_read_by_header_not_position(project: Path):
    """Reordering the columns moves no value into the wrong check."""
    tiers, providers = MODELS.split("### Providers")
    reordered = "\n".join(
        "|".join([cells[0], cells[1], cells[4], cells[2], cells[3], *cells[5:]])
        if line.startswith("|") and len(cells := line.split("|")) >= 6
        else line
        for line in tiers.splitlines()
    )
    assert "| Tier | Effort | Floor |" in reordered
    assert _models(project, reordered + "\n### Providers" + providers) == []


def test_every_capability_row_is_required(project: Path):
    findings = _models(project, MODELS.replace("| bulk | haiku | — |\n", ""))
    assert "AGENTS.md: `## Models` Capability table has no `bulk` row" in findings


def test_a_row_that_is_not_a_capability_is_rejected(project: Path):
    findings = _models(project, MODELS.replace("| bulk | haiku |", "| cheap | haiku |"))
    assert (
        "AGENTS.md: `## Models` Capability table has a `cheap` row, which is not "
        "a capability (bulk, scoped, everyday, frontier)" in findings
    )


def test_a_capability_table_with_no_provider_is_rejected(project: Path):
    section = "## Models\n\n| Capability |\n|---|\n" + "".join(
        f"| {c} |\n" for c in wc.CAPABILITIES
    )
    assert "AGENTS.md: `## Models` Capability table names no provider" in _models(
        project, section
    )


def test_a_model_mapped_to_two_capabilities_is_rejected(project: Path):
    """A skill maps the session's model back to a capability to compare it
    with a floor; a model in two rows makes that ambiguous."""
    findings = _models(
        project, MODELS.replace("| frontier | fable |", "| frontier | opus |")
    )
    assert (
        "AGENTS.md: `Claude Code` maps `opus` to both `everyday` and `frontier`"
        in findings
    )


# --- roadmap.md ----------------------------------------------------------------


def test_roadmap_needs_a_direction_section(project: Path):
    _write(project, "roadmap.md", "# Roadmap\n\nSomewhere.\n")
    assert "roadmap.md: missing section `## Direction`" in _findings(project)


@pytest.mark.parametrize("title", ["Features", "Done", "Backlog"])
def test_a_roadmap_that_still_indexes_the_work_is_reported(project: Path, title: str):
    """Two indexes drift; the one in the file is the one that has to go."""
    _write(project, "roadmap.md", ROADMAP + f"\n## {title}\n- something\n")
    assert any(
        f.startswith(f"roadmap.md: still has a `## {title}` section")
        for f in _findings(project)
    )


# --- the feature issues --------------------------------------------------------


def test_unknown_status_is_rejected(project: Path):
    _edit(project, "beta", status="soon")
    assert "issue #2: `beta` has unknown status `soon`" in _findings(project)
    _edit(project, "beta", status="")
    assert "issue #2: `beta` has no `status:` label" in _findings(project)
    _edit(project, "beta", status="idea+outlined")
    assert "issue #2: `beta` has unknown status `idea+outlined`" in _findings(project)


def test_a_feature_issue_title_must_carry_a_slug(project: Path):
    _edit(project, "beta", slug="", title="The second one")
    assert "issue #2: title `The second one` is not `Feature: <slug>`" in _findings(
        project
    )


def test_two_feature_issues_for_one_slug_are_reported(project: Path):
    plan = _plan(project)
    plan["features"].append(dict(plan["features"][0], number=7))
    _issues(project, plan)
    assert "issue #7: a second feature issue for `alpha`" in _findings(project)


def test_a_planned_feature_needs_its_folder(project: Path):
    _edit(project, "beta", status="planned")
    assert "issue #2: `beta` is `planned` but has no folder" in _findings(project)


def test_an_outlined_feature_must_not_have_a_folder(project: Path):
    _edit(project, "alpha", status="outlined", chunks=[])
    findings = _findings(project)
    assert "issue #1: `alpha` is `outlined` but has a folder" in findings


def test_a_done_feature_may_have_no_folder(project: Path):
    """A phase that closed before the project had folders is done with none."""
    _edit(project, "beta", status="done")
    assert _findings(project) == []


def test_folder_without_a_feature_issue_is_reported(project: Path):
    _write(project, "docs/features/gamma/feature.md", FEATURE)
    _write(project, "docs/features/gamma/manual_tests.md", "")
    assert (
        "docs/features/gamma/feature.md: no feature issue is titled "
        "`Feature: gamma`" in _findings(project)
    )


def test_status_must_agree_between_issue_and_file(project: Path):
    _edit(project, "alpha", status="built")
    assert (
        "docs/features/alpha/feature.md: status `building` disagrees with its "
        "issue's `built`" in _findings(project)
    )


def test_the_file_may_be_ahead_by_the_chunks_its_checkout_ticks(project: Path):
    # A chunk's branch ticks its boxes and moves the file to `built`; the
    # issue still reads `building` until the merge closes the chunk's issue.
    landing = FEATURE.replace("- [ ] task", "- [x] task").replace(
        "status: building", "status: built"
    )
    _write(project, "docs/features/alpha/feature.md", landing)
    assert _findings(project) == []
    # Ahead by more than that is still a disagreement.
    _write(project, "docs/features/alpha/feature.md", landing.replace("built", "done"))
    assert (
        "docs/features/alpha/feature.md: status `done` disagrees with its "
        "issue's `building`" in _findings(project)
    )
    # And with nothing ticked beyond what merged, the file may not run ahead.
    _write(
        project,
        "docs/features/alpha/feature.md",
        FEATURE.replace("status: building", "status: built"),
    )
    assert (
        "docs/features/alpha/feature.md: status `built` disagrees with its "
        "issue's `building`" in _findings(project)
    )


def test_a_reopened_feature_agrees_once_its_new_chunk_has_an_issue(project: Path):
    # A signed-off feature takes one more chunk: `handoff` reopens the issue
    # and the branch's file says `built`, every box ticked.
    built = FEATURE.replace("- [ ] task", "- [x] task").replace(
        "status: building", "status: built"
    )
    _write(project, "docs/features/alpha/feature.md", built)
    closed = {"number": 3, "id": "1", "state": "closed", "candidate": False}
    _edit(
        project,
        "alpha",
        chunks=[closed, {"number": 4, "id": "2", "state": "open", "candidate": False}],
    )
    assert _findings(project) == []
    # Reopened with no issue for the chunk that is landing: nothing explains
    # the file being ahead, so it is reported.
    _edit(project, "alpha", status="planned", chunks=[])
    assert (
        "docs/features/alpha/feature.md: status `built` disagrees with its "
        "issue's `planned`" in _findings(project)
    )


def test_building_and_built_are_never_labels(project: Path):
    _edit(project, "alpha", label="building")
    assert (
        "issue #1: `alpha` carries the label `status:building`; `building` is "
        "read from the chunk issues, so the label stays `status:planned`"
        in _findings(project)
    )
    _edit(project, "alpha", label="planned")
    assert _findings(project) == []


def test_a_closed_feature_issue_reads_as_done(project: Path):
    _edit(project, "alpha", status="done", chunks=[])
    assert (
        "docs/features/alpha/feature.md: status `building` disagrees with its "
        "issue's `done`" in _findings(project)
    )
    done = FEATURE.replace("status: building", "status: done")
    _write(project, "docs/features/alpha/feature.md", done)
    assert _findings(project) == []


def test_blocked_by_links_must_not_form_a_cycle(project: Path):
    _edit(project, "alpha", after=["beta/1"])
    assert (
        "issues: blocked-by links between features form a cycle: "
        "`alpha` → `beta` → `alpha`" in _findings(project)
    )


# --- the chunk issues ----------------------------------------------------------


def test_an_unbuilt_chunk_needs_a_chunk_issue(project: Path):
    """Chunk 1 is ticked, so only chunk 2 is still owed an issue."""
    _edit(project, "alpha", chunks=[])
    assert _findings(project) == ["issue #1: `alpha` chunk `2` has no chunk issue"]


def test_a_candidate_chunk_issue_is_reported_once_the_feature_is_planned(
    project: Path,
):
    chunks = copy.deepcopy(PLAN["features"][0]["chunks"])
    chunks[1]["candidate"] = True
    _edit(project, "alpha", chunks=chunks)
    assert (
        "issue #1: chunk issue #4 is still a `candidate` while `alpha` is `building`"
        in _findings(project)
    )


def test_an_open_chunk_issue_must_name_a_chunk_heading(project: Path):
    chunks = copy.deepcopy(PLAN["features"][0]["chunks"])
    chunks.append({"number": 8, "id": "9", "state": "open", "candidate": False})
    _edit(project, "alpha", chunks=chunks)
    assert (
        "issue #1: chunk issue #8 names chunk `9`, which feature.md has no "
        "heading for" in _findings(project)
    )


def test_an_outlined_feature_may_keep_candidate_chunks(project: Path):
    _edit(
        project,
        "beta",
        chunks=[{"number": 8, "id": "1", "state": "open", "candidate": True}],
    )
    assert _findings(project) == []


def test_a_done_feature_has_no_open_chunk_issue(project: Path):
    done = FEATURE.replace("status: building", "status: done")
    _write(project, "docs/features/alpha/feature.md", done)
    _edit(project, "alpha", status="done")
    assert _findings(project) == [
        "issue #1: `alpha` is done but chunk issue #4 is open"
    ]


# --- reading the issues --------------------------------------------------------


def test_offline_skips_the_issue_rules_and_says_so(project: Path, capsys):
    _write(project, "docs/features/gamma/feature.md", FEATURE)
    _write(project, "docs/features/gamma/manual_tests.md", "")
    assert wc.main(["--root", str(project), "--offline"]) == 0
    assert "offline: the GitHub issues were not checked" in capsys.readouterr().out


def test_issues_that_cannot_be_read_are_a_finding(project: Path, capsys, monkeypatch):
    """Never a silent pass: without --offline, no issues means no OK."""
    issues = wc._load_plan_issues()

    def unreachable(root, issues_file=None):
        raise issues.PlanError("GET issues: no network")

    monkeypatch.setattr(issues, "load", unreachable)
    assert wc.main(["--root", str(project)]) == 1
    assert "issues: could not be read: GET issues: no network" in (
        capsys.readouterr().out
    )


def test_a_bad_snapshot_file_is_a_finding(project: Path, capsys):
    _write(project, "issues.json", "[]")
    args = ["--root", str(project), "--issues", str(project / "issues.json")]
    assert wc.main(args) == 1
    assert "not a plan snapshot" in capsys.readouterr().out


# --- feature.md ----------------------------------------------------------------


def test_missing_frontmatter_and_keys(project: Path):
    _write(project, "docs/features/alpha/feature.md", FEATURE.split("---\n", 2)[2])
    findings = _findings(project)
    assert "docs/features/alpha/feature.md: no frontmatter block" in findings
    for key in wc.FRONTMATTER_KEYS:
        assert f"docs/features/alpha/feature.md: frontmatter lacks `{key}`" in findings


def test_required_sections_and_chunk_headings(project: Path):
    no_checkpoint = FEATURE.replace("## Test checkpoint", "## Later")
    _write(project, "docs/features/alpha/feature.md", no_checkpoint)
    assert "docs/features/alpha/feature.md: missing section `## Test checkpoint`" in (
        _findings(project)
    )
    no_chunks = FEATURE.replace("### 1 — First chunk", "First chunk").replace(
        "### 2 — Second chunk", "Second chunk"
    )
    _write(project, "docs/features/alpha/feature.md", no_chunks)
    assert (
        "docs/features/alpha/feature.md: `## Chunks` has no `### <n> — <name>` heading"
        in _findings(project)
    )


def test_manual_tests_required_once_building(project: Path):
    (project / "docs/features/alpha/manual_tests.md").unlink()
    assert "docs/features/alpha/manual_tests.md: missing while `building`" in _findings(
        project
    )
    planned = FEATURE.replace("status: building", "status: planned")
    _write(project, "docs/features/alpha/feature.md", planned)
    _edit(project, "alpha", status="planned")
    assert _findings(project) == []


@pytest.mark.parametrize(
    "line",
    [
        'dark-ship: "the nav link is hidden"',
        'dark-ship: "`web/templates/base.html` hides the menu entry"',
        'dark-ship: "`_nav.html` and `_lineups.html` only"',
        "dark-ship: ",
        # Free prose is rejected however server-side it sounds: this one is
        # pure UI concealment, and no wording test separates it from a real
        # gate described in words.
        "dark-ship: the page is not linked anywhere in the interface",
        "dark-ship: a route guard in the fixtures router refuses opted-out callers",
        # Backticks around a prose word are not a reference: this is UI
        # concealment that would otherwise pass on the word `hidden` alone.
        "dark-ship: the page is `hidden` from the menu",
        'dark-ship: "the `nav entry` is not rendered"',
        'dark-ship: "`base.html hides the link`"',
    ],
)
def test_ui_only_dark_ship_is_rejected(project: Path, line: str):
    old = (
        'dark-ship: "`competitions.api_enabled`, checked in `shared/services/gate.py`"'
    )
    _write(project, "docs/features/alpha/feature.md", FEATURE.replace(old, line))
    assert (
        "docs/features/alpha/feature.md: `dark-ship` names no server-side "
        "enforcement point" in _findings(project)
    )


@pytest.mark.parametrize(
    "line",
    [
        'dark-ship: "`competitions.api_enabled`, checked in the service layer; '
        'the template `_nav.html` only mirrors it"',
        "dark-ship: feature branch",
        "dark-ship: `is_api_enabled` guards every read in the service layer",
        "dark-ship: checked in `shared/services/fixtures.py` before any write",
    ],
)
def test_server_side_dark_ship_is_accepted(project: Path, line: str):
    old = (
        'dark-ship: "`competitions.api_enabled`, checked in `shared/services/gate.py`"'
    )
    _write(project, "docs/features/alpha/feature.md", FEATURE.replace(old, line))
    assert _findings(project) == []


# --- depends-on ----------------------------------------------------------------


def _with_dependency(project: Path, entry: str) -> None:
    text = FEATURE.replace("depends-on: []", f"depends-on:\n  - {entry}")
    _write(project, "docs/features/alpha/feature.md", text)


def test_depends_on_must_name_feature_and_chunk(project: Path):
    _with_dependency(project, "alpha")
    assert (
        "docs/features/alpha/feature.md: depends-on `alpha` is not `<feature>/<chunk>`"
        in _findings(project)
    )


def test_depends_on_unknown_feature_or_chunk(project: Path):
    _with_dependency(project, "zeta/1 (on main)")
    assert (
        "docs/features/alpha/feature.md: depends-on `zeta/1 (on main)` names a "
        "feature with no folder" in _findings(project)
    )
    _with_dependency(project, "alpha/9")
    assert (
        "docs/features/alpha/feature.md: depends-on `alpha/9` names a chunk that "
        "does not exist" in _findings(project)
    )


def test_depends_on_existing_chunk_passes(project: Path):
    _with_dependency(project, "alpha/1 (on main)")
    assert _findings(project) == []


# --- weak spots ----------------------------------------------------------------


def test_weak_spot_cap(project: Path):
    rows = "".join(f"| C{i} | correctness | x | W1 | W1 |\n" for i in range(31))
    _write(project, "docs/weak-spots.md", WEAK_SPOTS + rows)
    assert "docs/weak-spots.md: 32 entries, cap is 30" in _findings(project)


def test_weak_spot_columns(project: Path):
    _write(project, "docs/weak-spots.md", WEAK_SPOTS.replace("Last fired", "Seen"))
    assert any(
        f.startswith("docs/weak-spots.md: table columns") for f in _findings(project)
    )


# --- regressions from the PR #133 review ---------------------------------------


def test_headings_inside_a_fenced_block_are_not_sections(project: Path):
    """A feature file quoting its own template must not gain phantom chunks."""
    fenced = FEATURE.replace(
        "## Test checkpoint",
        "## Notes\n\n```markdown\n## Chunks\n### 9 — not a real chunk\n```\n\n"
        "## Test checkpoint",
    )
    _write(project, "docs/features/alpha/feature.md", fenced)
    assert _findings(project) == []
    assert wc.chunk_numbers(fenced) == ["1", "2"]


def test_frontmatter_needs_a_closing_delimiter(project: Path):
    unterminated = FEATURE.replace(
        "checkpoint: It works\n---\n", "checkpoint: It works\n"
    )
    _write(project, "docs/features/alpha/feature.md", unterminated)
    assert "docs/features/alpha/feature.md: no frontmatter block" in _findings(project)


def test_frontmatter_reads_a_multi_line_list(project: Path):
    text = FEATURE.replace("depends-on: []", "depends-on:\n  - alpha/1\n  - alpha/2")
    meta = wc.frontmatter(text)
    assert meta is not None
    assert wc.list_items(meta["depends-on"]) == ["alpha/1", "alpha/2"]


def test_a_malformed_weak_spot_row_is_reported_not_counted(project: Path):
    _write(project, "docs/weak-spots.md", WEAK_SPOTS + "| Two | correctness |\n")
    assert "docs/weak-spots.md: row 2 has 2 cells, expected 5" in _findings(project)


# --- regressions from the PR #133 round-2 review --------------------------------


def test_a_feature_folder_without_a_feature_file(project: Path):
    (project / "docs/features/gamma").mkdir(parents=True)
    assert "docs/features/gamma/feature.md: missing" in _findings(project)


def test_unterminated_frontmatter_does_not_swallow_a_body_rule(project: Path):
    """The body's horizontal rule must not be read as the block's close."""
    text = FEATURE.replace("checkpoint: It works\n---\n", "checkpoint: It works\n")
    text += "\nSome prose about the feature.\n\n---\n\nMore prose.\n"
    assert wc.frontmatter(text) is None
    _write(project, "docs/features/alpha/feature.md", text)
    assert "docs/features/alpha/feature.md: no frontmatter block" in _findings(project)


def test_headings_inside_a_tilde_fence_are_not_sections():
    text = "## One\n\n~~~markdown\n## Two\n~~~\n\nbody\n"
    assert list(wc.sections(text, 2)) == ["one"]


# --- regressions from the PR #133 round-3 review --------------------------------


def test_frontmatter_allows_blank_lines_and_comments(project: Path):
    """Cosmetic YAML must not read as "no frontmatter" plus four missing keys."""
    text = FEATURE.replace(
        "status: building\n",
        "# which stage this feature is at\nstatus: building\n\n",
    )
    meta = wc.frontmatter(text)
    assert meta is not None
    assert meta["status"] == "building"
    _write(project, "docs/features/alpha/feature.md", text)
    assert _findings(project) == []


def test_an_unclosed_fence_is_reported_not_silently_passed(project: Path):
    """Without this, every heading after the fence vanishes and the file passes."""
    _write(
        project, "docs/features/alpha/feature.md", FEATURE + "\n```markdown\nstray\n"
    )
    findings = _findings(project)
    assert (
        "docs/features/alpha/feature.md: a code fence is opened and never closed"
        in findings
    )
    assert not wc.fences_balanced("```\nopen\n")
    assert wc.fences_balanced("```\nclosed\n```\n")


def test_list_items_reads_the_inline_form():
    assert wc.list_items("[alpha/1, beta/2]") == ["alpha/1", "beta/2"]
    assert wc.list_items("['alpha/1']") == ["alpha/1"]
    assert wc.list_items("[]") == []


# --- regressions from the PR #133 round-4 review --------------------------------


def test_a_fence_closes_only_on_its_own_marker(project: Path):
    """A ~~~ block quoting a ``` example is balanced, not an imbalance.

    Counting fence lines by parity called those broken, and since the live
    repo is a fixture here that failed the suite on unrelated docs edits.
    """
    assert wc.fences_balanced("~~~markdown\n```bash\nx\n```\n~~~\n")
    assert wc.fences_balanced("```markdown\n~~~\n```\n")
    assert not wc.fences_balanced("~~~markdown\n```bash\nx\n```\n")
    nested = FEATURE.replace(
        "## Test checkpoint",
        "## Notes\n\n~~~markdown\n```bash\nrun it\n```\n~~~\n\n## Test checkpoint",
    )
    _write(project, "docs/features/alpha/feature.md", nested)
    assert _findings(project) == []


def test_a_status_a_folder_cannot_hold_is_reported(project: Path):
    _write(
        project,
        "docs/features/alpha/feature.md",
        FEATURE.replace("status: building", "status: outlined"),
    )
    assert (
        "docs/features/alpha/feature.md: status `outlined` is not one a feature "
        "folder can hold" in _findings(project)
    )


def test_missing_frontmatter_does_not_also_claim_a_status_disagreement(project: Path):
    """One cause, one finding set -- no phantom empty-status comparison."""
    _write(project, "docs/features/alpha/feature.md", FEATURE.split("---\n", 2)[2])
    findings = _findings(project)
    assert "docs/features/alpha/feature.md: no frontmatter block" in findings
    assert not any("disagrees with its issue" in f for f in findings)


def test_an_indented_comment_is_not_read_as_a_list_item(project: Path):
    text = FEATURE.replace("depends-on: []", "depends-on:\n  # none yet\n  - alpha/1")
    meta = wc.frontmatter(text)
    assert meta is not None
    assert wc.list_items(meta["depends-on"]) == ["alpha/1"]
    _write(project, "docs/features/alpha/feature.md", text)
    assert _findings(project) == []


# --- regressions from the PR #133 round-5 review --------------------------------


def test_a_chunk_file_must_name_a_real_chunk(project: Path):
    _write(
        project, "docs/features/alpha/chunks/1-first.md", "Build model: sonnet — x\n"
    )
    assert _findings(project) == []
    _write(
        project, "docs/features/alpha/chunks/9-ghost.md", "Build model: sonnet — x\n"
    )
    assert (
        "docs/features/alpha/chunks/9-ghost.md: names chunk `9`, which feature.md "
        "has no heading for" in _findings(project)
    )


def test_a_chunk_file_must_carry_a_build_model_line(project: Path):
    """`/build` hard-gates on this line, so a file missing it stops the build."""
    _write(project, "docs/features/alpha/chunks/1-first.md", "# Chunk 1\n\nno model\n")
    assert (
        "docs/features/alpha/chunks/1-first.md: has no `Build model:` line"
        in _findings(project)
    )


def test_the_fixture_has_a_chunk_file_the_check_actually_reads():
    """Guards the check above against silently skipping the fixture tree.

    Globbed rather than pinned to one feature slug: the fixture is allowed to
    grow features, and this test should keep asserting the same property
    instead of breaking on a rename.
    """
    chunks = sorted((FIXTURE / "docs" / "features").glob("*/chunks/*.md"))
    assert chunks, (
        "no chunk file in fixture/ — test_the_bundled_fixture_passes "
        "would not exercise the Build model check"
    )
    assert all(wc.BUILD_MODEL.search(p.read_text(encoding="utf-8")) for p in chunks)


@pytest.mark.parametrize(
    "rel", ["roadmap.md", "AGENTS.md", "CLAUDE.md", "docs/weak-spots.md"]
)
def test_check_fences_covers_every_parsed_file(project: Path, rel: str):
    path = project / rel
    path.write_text(
        path.read_text(encoding="utf-8") + "\n```markdown\nstray\n", encoding="utf-8"
    )
    assert f"{rel}: a code fence is opened and never closed" in _findings(project)


# --- regressions from the PR #133 round-6 review --------------------------------


def test_a_malformed_frontmatter_line_names_itself(project: Path):
    """One bad line should not read as "no frontmatter" plus four missing keys."""
    _write(
        project,
        "docs/features/alpha/feature.md",
        FEATURE.replace("dark-ship:", "dark ship:"),
    )
    findings = _findings(project)
    assert (
        "docs/features/alpha/feature.md: frontmatter line is not `key: value`: "
        '`dark ship: "`competitions.api_enabled`, checked in '
        '`shared/services/gate.py`"`' in findings
    )
    assert not any("no frontmatter block" in f for f in findings)
    assert not any("frontmatter lacks" in f for f in findings)


@pytest.mark.parametrize(
    "ref,ok",
    [
        ("competitions.api_enabled", True),
        ("shared/services/gate.py", True),
        ("is_api_enabled", True),
        ("render_gate()", True),
        ("e.g.", False),
        ("hidden", False),
        (".", False),
        ("_", False),
    ],
)
def test_code_reference_needs_alphanumerics_around_its_separator(ref: str, ok: bool):
    assert bool(wc.CODE_REFERENCE.match(ref)) is ok


def test_a_malformed_frontmatter_line_does_not_hide_the_other_findings(project: Path):
    """One typo must not suppress the body and chunk-file checks for a feature.

    Bailing out on the frontmatter meant fixing the typo surfaced a second
    wave of findings on the next run, which is the silent skip the module
    docstring calls this script's worst failure mode.
    """
    broken = FEATURE.replace("dark-ship:", "dark ship:").replace(
        "## Test checkpoint", "## Later"
    )
    _write(project, "docs/features/alpha/feature.md", broken)
    _write(project, "docs/features/alpha/chunks/9-ghost.md", "no model line\n")
    findings = _findings(project)
    assert any("frontmatter line is not `key: value`" in f for f in findings)
    assert "docs/features/alpha/feature.md: missing section `## Test checkpoint`" in (
        findings
    )
    assert (
        "docs/features/alpha/chunks/9-ghost.md: names chunk `9`, which feature.md "
        "has no heading for" in findings
    )
    assert (
        "docs/features/alpha/chunks/9-ghost.md: has no `Build model:` line" in findings
    )
    # Still one cause, one finding: no phantom missing-key noise.
    assert not any("frontmatter lacks" in f for f in findings)
    assert not any("no frontmatter block" in f for f in findings)


# --- follow-up to PR #133: two bugs its final review found ----------------------


def test_a_feature_folder_whose_name_contains_a_dot_is_matched(project: Path):
    """End to end: a dotted folder is matched to its feature issue by slug."""
    _write(project, "docs/features/v1.2-alpha/feature.md", FEATURE)
    _write(project, "docs/features/v1.2-alpha/manual_tests.md", "")
    plan = _plan(project)
    plan["features"].append(
        dict(
            plan["features"][0],
            number=9,
            slug="v1.2-alpha",
            title="Feature: v1.2-alpha",
        )
    )
    _issues(project, plan)
    assert _findings(project) == []


def test_an_unreadable_file_is_a_finding_not_a_traceback(project: Path):
    """The contract is a `<file>: <what>` line, including for bad bytes."""
    (project / "docs/features/alpha/feature.md").write_bytes(b"---\nstatus: \xff\xfe\n")
    findings = _findings(project)
    assert (
        "docs/features/alpha/feature.md: cannot be read (UnicodeDecodeError)"
        in findings
    )


@pytest.mark.parametrize(
    "rel",
    ["roadmap.md", "AGENTS.md", "CLAUDE.md", "docs/weak-spots.md"],
)
def test_every_fixed_path_reports_bad_bytes_rather_than_raising(
    project: Path, rel: str
):
    (project / rel).write_bytes(b"\xff\xfe not utf-8\n")
    findings = _findings(project)
    message = f"{rel}: cannot be read (UnicodeDecodeError)"
    assert message in findings
    # One cause, one finding: AGENTS.md is read by the fence, section and
    # model checks, so without de-duplication this reported three times.
    assert findings.count(message) == 1


def test_an_unreadable_chunk_file_is_a_finding(project: Path):
    _write(
        project, "docs/features/alpha/chunks/1-first.md", "Build model: sonnet — x\n"
    )
    (project / "docs/features/alpha/chunks/1-first.md").write_bytes(b"\xff\xfe\n")
    assert (
        "docs/features/alpha/chunks/1-first.md: cannot be read (UnicodeDecodeError)"
        in _findings(project)
    )


def test_the_whole_run_survives_an_unreadable_file(project: Path):
    """One bad file must not stop the other checks from reporting."""
    (project / "AGENTS.md").write_bytes(b"\xff\xfe\n")
    _write(
        project,
        "docs/features/alpha/feature.md",
        FEATURE.replace("## Chunks", "## Bits"),
    )
    findings = _findings(project)
    assert "AGENTS.md: cannot be read (UnicodeDecodeError)" in findings
    assert "docs/features/alpha/feature.md: missing section `## Chunks`" in findings


def test_a_file_that_cannot_be_opened_is_reported_too(project: Path):
    """The OSError arm, not just the decode arm: a directory where a file goes."""
    path = project / "docs/features/alpha/feature.md"
    path.unlink()
    path.mkdir()
    assert any(
        f.startswith("docs/features/alpha/feature.md: cannot be read (")
        and "Error" in f
        for f in _findings(project)
    )


def test_an_unreadable_chunk_file_reports_only_that(project: Path):
    """No phantom `Build model:` finding on a file nobody could read."""
    _write(project, "docs/features/alpha/chunks/1-first.md", "placeholder\n")
    (project / "docs/features/alpha/chunks/1-first.md").write_bytes(b"\xff\xfe\n")
    findings = _findings(project)
    assert (
        "docs/features/alpha/chunks/1-first.md: cannot be read (UnicodeDecodeError)"
        in findings
    )
    assert not any("has no `Build model:` line" in f for f in findings)


def test_a_dependency_whose_feature_file_is_unreadable_is_named_accurately(
    project: Path,
):
    """Not "no folder" — the folder exists, and that finding points elsewhere."""
    _write(project, "docs/features/beta/feature.md", FEATURE)
    _write(project, "docs/features/beta/manual_tests.md", "")
    _edit(project, "beta", status="building", chunks=PLAN["features"][0]["chunks"])
    _write(
        project,
        "docs/features/alpha/feature.md",
        FEATURE.replace("depends-on: []", "depends-on:\n  - beta/1"),
    )
    assert _findings(project) == []
    (project / "docs/features/beta/feature.md").write_bytes(b"\xff\xfe\n")
    findings = _findings(project)
    assert (
        "docs/features/alpha/feature.md: depends-on `beta/1` names a feature that "
        "could not be read" in findings
    )
    assert not any("names a feature with no folder" in f for f in findings)
