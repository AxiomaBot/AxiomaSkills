"""Pin the things this repo would otherwise keep in more than one place.

Four kinds of duplication are unavoidable here and one is not:

* `templates/` holds what the project manager's `setup` skill copies into a
  consuming project, and this repo dogfoods the same guard from `scripts/`.
  Two copies, no check between them, and they drift the moment either is
  edited by hand -- a drifted guard being worse than none, since the version
  CI proves green is not the version consumers are handed.
* A role reads only its own plugin's files (README, "Roles and teams"), so a
  role whose skills read the tier table ships its own copy of the project
  manager's `reference/models.md`, held byte for byte equal to the source by
  the same test as the guard; so does `agentic-workflow`, for `auto-chunk`.
  The programmer also ships its own `scripts/plan_issues.py` and
  `reference/issues.md`, held the same way. Both plugins keep the script at
  the same path, so the copy of `issues.md` needs no rewriting.
* `fixture/` is a real consuming project, so it legitimately holds its own
  copy of what `setup` wrote into it -- the two fixed sections of
  `templates/agents-sections.md` that never vary by project (`## Weak spots`
  in full; `## Release model`'s three floor bullets, everything but the
  project's own deploy-trigger line). Pinned, not
  eliminated. This is also where the fixture's own `## Release model` bullet
  drifted from the template by one clause before this file existed to catch
  it -- exactly the failure mode these tests are for.
* A rule two skills state, each in its own words, is pinned by the one fact
  that must not drift: the chunk size rule's rough guide, in the
  programmer's `plan` and the project manager's `roadmap detail`, and the
  `Build model:` line the layout check requires of the chunk file the
  programmer's template writes.
* Prose *about* the tier table is not duplication anyone needs.
  `reference/models.md` is its single source; the skills and the README point
  at it, and the fixture deliberately has no copy, because a project without
  one is the case the shipped table exists for.
  `test_the_tier_table_lives_only_in_its_source_and_pinned_copies` is what
  keeps any other copy from growing back.
"""

import importlib.util
import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PLUGIN = REPO / "plugins" / "project-manager"
MODELS_REFERENCE = PLUGIN / "reference" / "models.md"

# The one row distinctive enough to find a stray copy of the table by.
TABLE_FINGERPRINT = "| security review | everyday | frontier |"

# Each plugin's own copy of the tier table, held equal to the source below.
TABLE_COPIES = (
    "plugins/agentic-workflow/reference/models.md",
    "plugins/programmer/reference/models.md",
    "plugins/reviewer/reference/models.md",
)

# Where the tier table may legitimately appear: its source and those copies.
TABLE_HOMES = {"plugins/project-manager/reference/models.md", *TABLE_COPIES}

AGENTS_SECTIONS_TEMPLATE = PLUGIN / "templates" / "agents-sections.md"
FIXTURE_AGENTS = REPO / "fixture" / "AGENTS.md"

# The one line in templates/agents-sections.md's `## Release model` that is
# meant to differ per project (how *this* project actually ships).
PLACEHOLDER_BULLET = re.compile(r"^-\s*<.*>\s*$")


def _fenced_markdown_body(text: str) -> str:
    """The content of the first ```markdown ... ``` fence in ``text``.

    ``templates/agents-sections.md`` is prose *about* the skeleton followed by
    one fence holding the skeleton itself -- the fence is what a project's
    ``AGENTS.md`` is built from, so it is the only part worth comparing
    against.
    """
    start = text.index("```markdown\n") + len("```markdown\n")
    end = text.index("\n```", start)
    return text[start:end]


def _load_workflow_check():
    script = PLUGIN / "scripts" / "workflow_check.py"
    spec = importlib.util.spec_from_file_location("workflow_check_copies", script)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def _table_tiers(text: str) -> tuple[str, ...]:
    """The first column of every data row of the `Tier` table, in order."""
    tiers: list[str] = []
    in_tiers = False
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("|"):
            in_tiers = False
            continue
        first = line.strip("|").split("|")[0].strip()
        if first.lower() == "tier":
            in_tiers = True
            continue
        if in_tiers and not set(first) <= {"-", ":", " "}:
            tiers.append(first.lower())
    return tuple(tiers)


# --- files kept in two places on purpose ---


@pytest.mark.parametrize(
    ("ours", "shipped"),
    [
        (
            "scripts/check_committed_permission_grants.py",
            "plugins/project-manager/templates/check_committed_permission_grants.py",
        ),
        *(("plugins/project-manager/reference/models.md", c) for c in TABLE_COPIES),
        (
            "plugins/project-manager/scripts/plan_issues.py",
            "plugins/programmer/scripts/plan_issues.py",
        ),
        (
            "plugins/project-manager/reference/issues.md",
            "plugins/programmer/reference/issues.md",
        ),
    ],
)
def test_each_copy_is_byte_for_byte_its_source(ours: str, shipped: str):
    run, ship = REPO / ours, REPO / shipped
    assert run.exists(), f"{ours} is missing"
    assert ship.exists(), f"{shipped} is missing"
    assert run.read_bytes() == ship.read_bytes(), (
        f"{ours} and {shipped} have drifted; apply the edit to both"
    )


# --- the tier table has exactly one source ---


def test_the_fixture_has_no_table_of_its_own():
    """`fixture/` is a project that never tuned its models.

    So it has no `## Models` anywhere, and the shipped table is the one in
    effect -- the path every project with no setup of its own takes. A copy
    creeping back into `AGENTS.md`, or the old one into `CLAUDE.md`, would
    stop the fixture exercising that path.
    """
    wc = _load_workflow_check()
    for name in ("AGENTS.md", "CLAUDE.md"):
        text = (REPO / "fixture" / name).read_text(encoding="utf-8")
        assert "models" not in wc.sections(text, 2), (
            f"fixture/{name} has a `## Models` section; the fixture uses the "
            "shipped reference/models.md, so it should have none"
        )


def test_the_layout_check_parses_the_tiers_the_table_defines():
    """Renaming a tier is one table edit plus `TIERS` -- this names it."""
    wc = _load_workflow_check()
    table_tiers = _table_tiers(MODELS_REFERENCE.read_text(encoding="utf-8"))
    assert table_tiers, "no tier rows found in reference/models.md"
    assert tuple(t.lower() for t in wc.TIERS) == table_tiers, (
        "workflow_check.TIERS and reference/models.md disagree about the "
        "tiers; a tier renamed in one must be renamed in the other"
    )


def test_the_order_line_is_the_capabilities_the_check_knows():
    """The prose order line and `CAPABILITIES` say the same thing."""
    wc = _load_workflow_check()
    text = MODELS_REFERENCE.read_text(encoding="utf-8")
    order_match = re.search(r"weakest first:\s*([^.\n]+)", text)
    assert order_match, "reference/models.md has no `weakest first:` order line"
    order = tuple(m.strip() for m in order_match.group(1).split("<"))
    assert order == wc.CAPABILITIES, (
        f"reference/models.md orders the capabilities {order}, "
        f"workflow_check.CAPABILITIES {wc.CAPABILITIES}; change both together"
    )


def test_the_shipped_table_passes_the_check_a_project_table_does():
    """The floors are the method, so the single source must itself be sane:
    every tier and capability row, floors under recommendations, efforts on
    the scale, no model mapped twice."""
    wc = _load_workflow_check()
    section = wc.sections(MODELS_REFERENCE.read_text(encoding="utf-8"), 2)["models"]
    models = wc.read_models(section)
    assert models.problems == []
    assert models.tiers and set(models.tiers) == set(wc.TIERS)
    assert models.providers and set(models.providers) == set(wc.CAPABILITIES)


def test_the_tier_table_lives_only_in_its_source_and_pinned_copies():
    """No other copy grows back into a skill, an agent, or the README."""
    strays = sorted(
        str(path.relative_to(REPO))
        for path in REPO.rglob("*.md")
        if ".git" not in path.parts
        and TABLE_FINGERPRINT in path.read_text(encoding="utf-8")
        and str(path.relative_to(REPO)) not in TABLE_HOMES
    )
    assert not strays, (
        f"the tier table is reproduced in {strays}; reference/models.md is its "
        "single source — point at it instead of restating it, or, for a role "
        "whose skills read it, list the role's copy in TABLE_COPIES"
    )


# --- one rule, stated in two roles' skills ---

PLAN_SKILL = REPO / "plugins" / "programmer" / "skills" / "plan" / "SKILL.md"
ROADMAP_SKILL = PLUGIN / "skills" / "roadmap" / "SKILL.md"
CHUNK_TEMPLATE = REPO / "plugins" / "programmer" / "templates" / "chunk.md"
SIZE_GUIDE = re.compile(r"as\s+a\s+rough\s+guide,\s+about\s+([\d,]+)\s+added\s+lines")
"""The guide alone, as each skill states it. ``\\s+`` only lets the phrase wrap
at a line break; nothing bridges from elsewhere in the file to the number."""


def test_the_chunk_size_rule_gives_one_guide_in_both_skills():
    """`roadmap detail` cuts a chunk to fit one complete review, and
    `programmer:plan` refuses one that has outgrown it. Two statements of one
    rule: the rough guide in both must be the same number, or a chunk the
    roadmap cut is one the plan sends back. Each states it exactly once, so
    a second, different number in the same file cannot hide behind the first."""
    guides = {}
    for path in (PLAN_SKILL, ROADMAP_SKILL):
        rel = path.relative_to(REPO)
        found = SIZE_GUIDE.findall(path.read_text(encoding="utf-8"))
        assert found, f"{rel} no longer states the size guide"
        assert len(found) == 1, f"{rel} states the size guide {len(found)} times"
        guides[str(rel)] = found[0]
    assert len(set(guides.values())) == 1, (
        f"the chunk size guide differs: {guides}; change both together"
    )


def test_a_chunk_file_from_the_programmers_template_passes_the_check(
    tmp_path: Path,
):
    """The programmer owns the chunk template and the project manager's check
    reads the files written from it. The check enforces no heading of a chunk
    file, only its name and its `Build model:` line, so this writes the
    template as a chunk file and holds it to exactly what the check reads."""
    wc = _load_workflow_check()
    template = CHUNK_TEMPLATE.read_text(encoding="utf-8")
    assert wc.BUILD_MODEL.search(template), (
        "plugins/programmer/templates/chunk.md has lost the `Build model:` line "
        "the layout check requires of every chunk file"
    )
    folder = tmp_path / "docs" / "features" / "alpha"
    (folder / "chunks").mkdir(parents=True)
    (folder / "chunks" / "1-first.md").write_text(template, encoding="utf-8")
    report = wc.Report()
    wc.check_chunks(report, "## Chunks\n### 1 — First\n- [ ] a task\n", folder)
    assert report.findings == []


# --- fixture/AGENTS.md's fixed sections are pinned to their template ---


def test_the_weak_spots_section_is_pinned_to_its_template():
    """`## Weak spots` never varies by project -- it is entirely boilerplate."""
    wc = _load_workflow_check()
    template_body = _fenced_markdown_body(
        AGENTS_SECTIONS_TEMPLATE.read_text(encoding="utf-8")
    )
    template_text = wc.sections(template_body, 2)["weak spots"].strip()
    fixture_text = wc.sections(FIXTURE_AGENTS.read_text(encoding="utf-8"), 2)[
        "weak spots"
    ].strip()
    assert fixture_text == template_text, (
        "fixture/AGENTS.md's `## Weak spots` has drifted from "
        "templates/agents-sections.md; this section carries no project-specific "
        "content, so it should never differ"
    )


def test_the_release_model_floor_rules_are_pinned_to_their_template():
    """The three floor rules under `## Release model` never vary by project --
    only the closing "how this project actually ships" bullet does.
    """
    wc = _load_workflow_check()
    template_body = _fenced_markdown_body(
        AGENTS_SECTIONS_TEMPLATE.read_text(encoding="utf-8")
    )
    template_lines = wc.sections(template_body, 2)["release model"].splitlines()
    placeholder_idx = next(
        i
        for i, line in enumerate(template_lines)
        if PLACEHOLDER_BULLET.match(line.strip())
    )
    assert placeholder_idx > 0, (
        "templates/agents-sections.md's `## Release model` has no placeholder "
        "bullet to exclude -- this test's assumptions no longer hold"
    )
    fixed = "\n".join(template_lines[:placeholder_idx]).strip()

    fixture_text = wc.sections(FIXTURE_AGENTS.read_text(encoding="utf-8"), 2)[
        "release model"
    ].strip()
    assert fixture_text.startswith(fixed), (
        "fixture/AGENTS.md's `## Release model` floor rules (everything but "
        "the project's own deploy-trigger bullet) have drifted from "
        "templates/agents-sections.md"
    )
    # The checkpoint-before-release rule was removed on purpose; `startswith`
    # alone would let it come back after the fixed bullets.
    for text in (template_body, fixture_text):
        assert "only gate before a release" not in text


# This repo runs the gitleaks job it ships to consumers, from its own
# workflow, so the parts that decide what is scanned with what are held equal.
OWN_GUARDS = REPO / ".github" / "workflows" / "pr-guards.yml"
SHIPPED_GUARDS = PLUGIN / "templates" / "pr-guards.yml"
GITLEAKS_LINES = re.compile(
    r"^\s*(GITLEAKS_VERSION:.*|GITLEAKS_SHA256:.*|curl .*gitleaks.*"
    r"|echo .*sha256sum.*|gitleaks detect.*)$",
    re.M,
)


def test_the_secret_scan_we_run_is_the_one_we_ship():
    ours = [m.strip() for m in GITLEAKS_LINES.findall(OWN_GUARDS.read_text())]
    shipped = [m.strip() for m in GITLEAKS_LINES.findall(SHIPPED_GUARDS.read_text())]
    assert len(shipped) == 5, shipped
    assert ours == shipped, (
        "the gitleaks version, checksum, download or scan in "
        ".github/workflows/pr-guards.yml has drifted from "
        "templates/pr-guards.yml; change both together"
    )
