"""Structure checks on what the plugins ship: the skill and agent files.

The skills and agents are the product, and they name each other in prose: "run
the `plan` skill", `/agentic-workflow:pr-review`, "Spawn `quality-reviewer`",
`${CLAUDE_PLUGIN_ROOT}/templates/models.md`. A broken name is silent at
runtime: the model looks for the skill, finds none, and improvises. So every
such name is checked here, and a rename that misses one of them fails by name.

Deterministic, no model: these read the files as text. Whether a skill
triggers on the right prompt is behaviour, and belongs to the local evals.

Five checks:

* every SKILL.md and agent file has frontmatter that parses, with its
  required fields, a name that matches its directory or file, and a
  description within the length limit;
* every file a skill or agent names under the plugin root exists;
* every skill, agent or slash command named in another file's text exists;
* every relative Markdown link resolves;
* the report headers that `fix-review`, `retro` and the review-coverage job
  read are pinned in one place.
"""

from __future__ import annotations

import re
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PLUGINS = REPO / "plugins"

# Claude Code's limits for a skill or agent: a name of lowercase letters,
# digits and hyphens, and a description it truncates past this length.
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
NAME_MAX = 64
DESCRIPTION_MAX = 1024


def _tracked(*patterns: str) -> list[Path]:
    """Tracked files only: an untracked scratch file is nobody's contract."""
    out = subprocess.run(
        ["git", "ls-files", "-z", "--", *patterns],
        cwd=REPO,
        check=True,
        capture_output=True,
        text=True,
    ).stdout
    return sorted(REPO / p for p in out.split("\0") if p)


def _rel(path: Path) -> str:
    return path.relative_to(REPO).as_posix()


# --- the inventory -------------------------------------------------------------


def _plugin_dirs() -> list[Path]:
    return sorted(p.parent.parent for p in PLUGINS.glob("*/.claude-plugin/plugin.json"))


def _skill_files() -> list[Path]:
    """Every plugin's skills, and this repo's own (`.claude/skills/`)."""
    return [p for p in _tracked("*SKILL.md") if p.name == "SKILL.md"]


def _agent_files() -> list[Path]:
    return [p for p in _tracked("plugins/*/agents/*.md")]


def _skills_by_plugin() -> dict[str, set[str]]:
    """Skill names per plugin; `.claude/skills/` is listed under ``""``."""
    skills: dict[str, set[str]] = {}
    for path in _skill_files():
        rel = path.relative_to(REPO).parts
        plugin = rel[1] if rel[0] == "plugins" else ""
        skills.setdefault(plugin, set()).add(path.parent.name)
    return skills


def _agents_by_plugin() -> dict[str, set[str]]:
    agents: dict[str, set[str]] = {}
    for path in _agent_files():
        agents.setdefault(path.parts[-3], set()).add(path.stem)
    return agents


def _all_skills() -> set[str]:
    return set().union(*_skills_by_plugin().values())


def _all_agents() -> set[str]:
    return set().union(*_agents_by_plugin().values())


def _prose_files() -> list[Path]:
    """Where skills, agents and commands are named: everything that ships,
    this repo's own skills, and the root README."""
    return [
        *_tracked("plugins/**/*.md"),
        *_tracked(".claude/**/*.md"),
        REPO / "README.md",
    ]


def test_the_inventory_is_not_empty():
    """Guards every other test here against passing on nothing."""
    assert _skill_files()
    assert _agent_files()
    assert _skills_by_plugin().get("agentic-workflow")


# --- 1. frontmatter ------------------------------------------------------------


@dataclass
class Frontmatter:
    fields: dict[str, str]
    errors: list[str]


FIELD_RE = re.compile(r"^([A-Za-z][A-Za-z0-9_-]*):(?:\s+(.*))?$")


def _parse_frontmatter(text: str) -> Frontmatter:
    """The YAML subset these files use: one ``key: value`` per line.

    Stdlib only, so no YAML parser: anything outside that subset (a block
    scalar, a list, a nested map, a duplicate key) is reported rather than
    guessed at, which keeps the files readable by every tool that reads them.
    """
    lines = text.split("\n")
    if not lines or lines[0].rstrip() != "---":
        return Frontmatter({}, ["does not open with a `---` frontmatter line"])
    try:
        end = next(i for i, line in enumerate(lines[1:], 1) if line.rstrip() == "---")
    except StopIteration:
        return Frontmatter({}, ["frontmatter has no closing `---` line"])
    fields: dict[str, str] = {}
    errors: list[str] = []
    for n, line in enumerate(lines[1:end], 2):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        match = FIELD_RE.match(line)
        if not match:
            errors.append(f"line {n} is not `key: value`: {line!r}")
            continue
        key, value = match.group(1), (match.group(2) or "").strip()
        if value in {"|", ">", "|-", ">-"}:
            errors.append(f"line {n}: `{key}` is a block scalar; keep it on one line")
            continue
        if key in fields:
            errors.append(f"line {n}: `{key}` is given twice")
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        fields[key] = value
    return Frontmatter(fields, errors)


def _check_name_and_description(fm: Frontmatter, expected_name: str) -> list[str]:
    errors = list(fm.errors)
    description = fm.fields.get("description", "")
    if not description:
        errors.append("no `description`")
    elif len(description) > DESCRIPTION_MAX:
        errors.append(
            f"`description` is {len(description)} characters, over {DESCRIPTION_MAX}"
        )
    name = fm.fields.get("name")
    if name is not None and name != expected_name:
        errors.append(f"`name: {name}` does not match `{expected_name}`")
    if not NAME_RE.match(expected_name) or len(expected_name) > NAME_MAX:
        errors.append(
            f"`{expected_name}` is not a valid name (lowercase letters, digits "
            f"and single hyphens, at most {NAME_MAX} characters)"
        )
    return errors


@pytest.mark.parametrize("path", _skill_files(), ids=_rel)
def test_skill_frontmatter(path: Path):
    """A skill's name is its directory; `name:` is optional but must agree."""
    fm = _parse_frontmatter(path.read_text())
    errors = _check_name_and_description(fm, path.parent.name)
    assert not errors, f"{_rel(path)}: " + "; ".join(errors)


@pytest.mark.parametrize("path", _agent_files(), ids=_rel)
def test_agent_frontmatter(path: Path):
    """An agent is addressed by `name:`, so it is required, and must be the
    file's own name, or a search for the file finds the wrong agent."""
    fm = _parse_frontmatter(path.read_text())
    errors = _check_name_and_description(fm, path.stem)
    if "name" not in fm.fields:
        errors.append("no `name`")
    assert not errors, f"{_rel(path)}: " + "; ".join(errors)


def test_the_frontmatter_parser_rejects_what_it_cannot_read():
    assert _parse_frontmatter("no frontmatter").errors
    assert _parse_frontmatter("---\nname: x\n").errors
    assert _parse_frontmatter("---\ndescription: >\n  folded\n---\n").errors
    assert _parse_frontmatter("---\nname: a\nname: b\n---\n").errors
    ok = _parse_frontmatter('---\nname: a\ndescription: "b: c"\n---\nbody\n')
    assert ok.errors == [] and ok.fields == {"name": "a", "description": "b: c"}


# --- 2. files named under the plugin root --------------------------------------

PLUGIN_ROOT_RE = re.compile(r"\$\{CLAUDE_PLUGIN_ROOT\}/([A-Za-z0-9_./-]*)")

# A backticked path inside a plugin's own files that starts with one of the
# plugin's own top-level directories. `scripts/...` is not among them: in
# these files it nearly always means the consuming project's scripts/.
PLUGIN_RELATIVE_RE = re.compile(
    r"`((?:skills|templates|reference|agents)/[A-Za-z0-9_./-]+)`"
)


def _plugin_of(path: Path) -> Path | None:
    parts = path.relative_to(REPO).parts
    return PLUGINS / parts[1] if parts[0] == "plugins" else None


def _plugin_paths_named(path: Path) -> list[str]:
    text = path.read_text()
    found = PLUGIN_ROOT_RE.findall(text) + PLUGIN_RELATIVE_RE.findall(text)
    return sorted({p.rstrip(".") for p in found if p})


@pytest.mark.parametrize(
    "path", [p for p in _tracked("plugins/**/*.md") if _plugin_of(p)], ids=_rel
)
def test_every_file_named_under_the_plugin_root_exists(path: Path):
    """`${CLAUDE_PLUGIN_ROOT}/x` and a backticked `templates/x` in a plugin's
    files are paths in that plugin; a skill that runs one that moved fails at
    the step that needs it, in someone else's project."""
    plugin = _plugin_of(path)
    assert plugin is not None
    missing = [p for p in _plugin_paths_named(path) if not (plugin / p).exists()]
    assert not missing, f"{_rel(path)} names files {plugin.name} lacks: {missing}"


def test_the_plugin_path_scan_finds_the_paths_it_should():
    """The scan has to see the forms the files actually use, or the test
    above passes on nothing."""
    pr_review = PLUGINS / "agentic-workflow" / "skills" / "pr-review" / "SKILL.md"
    assert "skills/pr-review/scripts/review_context.py" in _plugin_paths_named(
        pr_review
    )


# --- 3. skills, agents and commands named in text ------------------------------

# Names that are not this repo's to define, with the reason. Anything else a
# file names as a skill, agent or command must exist.
EXTERNAL_SKILLS = {
    # build/SKILL.md: "the project's `verify` skill if it has one".
    "verify": "the consuming project's own skill, if it has one",
}
BUILTIN_COMMANDS = {
    "code-review": "a Claude Code built-in",
    "reload-plugins": "a Claude Code built-in",
}

# `/agentic-workflow:plan`: the plugin and the skill must both exist.
QUALIFIED_RE = re.compile(r"(?<![\w/.-])/([a-z0-9-]+):([a-z0-9-]+)\b")
# "the `plan` skill", "`handoff` skills": a skill by its bare name.
SKILL_PROSE_RE = re.compile(r"`([a-z0-9-]+)` skills?\b")
# "`/plan`": the short form of a skill's slash command.
SHORT_COMMAND_RE = re.compile(r"`/([a-z0-9-]+)(?:\s[^`]*)?`")
# "the `writer` subagent", "Spawn `quality-reviewer` and `security-reviewer`",
# `subagent_type: writer`: an agent.
AGENT_PROSE_RE = re.compile(r"`([a-z0-9-]+)` (?:sub)?agents?\b")
SPAWN_RE = re.compile(
    r"\b[Ss]pawns?\s+`([a-z0-9-]+)`(?:\s+and\s+`([a-z0-9-]+)`)?", re.S
)
SUBAGENT_TYPE_RE = re.compile(r"subagent_type:?\s*[`\"']?([a-z0-9:-]+)")


def _names_in(text: str) -> list[tuple[str, str]]:
    """(kind, name) for every skill, agent or command the text names."""
    names: list[tuple[str, str]] = []
    for plugin, skill in QUALIFIED_RE.findall(text):
        names.append(("qualified", f"{plugin}:{skill}"))
    names += [("skill", n) for n in SKILL_PROSE_RE.findall(text)]
    names += [("command", n) for n in SHORT_COMMAND_RE.findall(text)]
    names += [("agent", n) for n in AGENT_PROSE_RE.findall(text)]
    for first, second in SPAWN_RE.findall(text):
        names += [("agent", n) for n in (first, second) if n]
    names += [("agent", n.split(":")[-1]) for n in SUBAGENT_TYPE_RE.findall(text)]
    return names


def _unresolved(text: str) -> list[str]:
    skills_by_plugin = _skills_by_plugin()
    agents_by_plugin = _agents_by_plugin()
    skills, agents = _all_skills(), _all_agents()
    bad = []
    for kind, name in _names_in(text):
        if kind == "qualified":
            plugin, item = name.split(":")
            if plugin not in skills_by_plugin and plugin not in agents_by_plugin:
                continue  # `origin/main:docs/...`, `/repo:path`: not a command
            known = skills_by_plugin.get(plugin, set()) | agents_by_plugin.get(
                plugin, set()
            )
            ok = item in known
        elif kind == "skill":
            ok = name in skills or name in EXTERNAL_SKILLS
        elif kind == "command":
            ok = name in skills or name in BUILTIN_COMMANDS
        else:
            ok = name in agents
        if not ok:
            bad.append(f"{kind} `{name}`")
    return sorted(set(bad))


@pytest.mark.parametrize("path", _prose_files(), ids=_rel)
def test_every_skill_agent_and_command_named_exists(path: Path):
    unresolved = _unresolved(path.read_text())
    assert not unresolved, (
        f"{_rel(path)} names what no plugin defines: {unresolved}. Rename the "
        "reference, or if it is not this repo's to define, list it in "
        "EXTERNAL_SKILLS or BUILTIN_COMMANDS with the reason."
    )


def test_a_renamed_skill_is_caught_in_every_form():
    """The done-when of issue #41: renaming a skill without updating what
    names it fails. Each form the files use is checked against a name that
    does not exist."""
    for text in (
        "run the `planner` skill",
        "then `/agentic-workflow:planner 3`",
        "`/planner`",
        "Spawn `quality-checker` and `security-reviewer`",
        "the `ghost` subagent",
        "subagent_type: agentic-workflow:ghost",
    ):
        assert _unresolved(text), text
    for text in (
        "run the `plan` skill",
        "`/agentic-workflow:plan <feature> <chunk>`",
        "`git show origin/main:docs/features/x.md`",
        "Spawn `quality-reviewer` and `security-reviewer`",
        "the project's `verify` skill",
    ):
        assert not _unresolved(text), text


# --- 4. relative links ---------------------------------------------------------

LINK_RE = re.compile(r"(?<!!)\[[^\]\n]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
FENCE_RE = re.compile(r"^(```|~~~).*?^\1", re.M | re.S)


def _relative_links(text: str) -> list[str]:
    """Every link that is not a URL, as written: a path, a path with an
    anchor, or an anchor alone (``#x``, into the same file)."""
    text = FENCE_RE.sub("", text)
    links = []
    for target in LINK_RE.findall(text):
        if re.match(r"^[a-z][a-z0-9+.-]*:", target):
            continue  # a URL or mailto:
        if "<" in target or "{" in target:
            continue  # a placeholder in a template
        links.append(target)
    return links


HEADING_RE = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$", re.M)


def _anchors(text: str) -> set[str]:
    """The anchors GitHub gives a Markdown file's headings: lowercased,
    punctuation other than hyphens and underscores dropped, each space a
    hyphen, and a repeat suffixed `-1`, `-2`."""
    seen: dict[str, int] = {}
    anchors = set()
    for heading in HEADING_RE.findall(FENCE_RE.sub("", text)):
        heading = re.sub(r"`([^`]*)`", r"\1", heading)
        heading = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading)
        slug = re.sub(r"[^\w\- ]", "", heading.lower()).replace(" ", "-")
        n = seen.get(slug, 0)
        seen[slug] = n + 1
        anchors.add(slug if n == 0 else f"{slug}-{n}")
    return anchors


def _broken_links(path: Path) -> list[str]:
    broken = []
    for target in _relative_links(path.read_text()):
        file_part, _, anchor = target.partition("#")
        dest = (path.parent / file_part) if file_part else path
        if not dest.exists():
            broken.append(target)
        elif (
            anchor and dest.suffix == ".md" and anchor not in _anchors(dest.read_text())
        ):
            broken.append(f"{target} (no such heading)")
    return broken


@pytest.mark.parametrize("path", _tracked("*.md"), ids=_rel)
def test_relative_links_resolve(path: Path):
    """The file, and for a link into Markdown, the heading its anchor names:
    a renamed section breaks the link as surely as a moved file."""
    broken = _broken_links(path)
    assert not broken, f"{_rel(path)} has links that do not resolve: {broken}"


def test_the_link_scan_skips_urls_and_code():
    text = (
        "[a](https://x.y) [b](#here) [c](docs/c.md) [d](../d.md#sec)\n"
        "```\n[e](in/code.md)\n```\n[f](<slug>/x.md)\n"
    )
    assert _relative_links(text) == ["#here", "docs/c.md", "../d.md#sec"]


def test_anchors_follow_githubs_rules():
    text = (
        "# Cloud sessions (claude.ai/code, the mobile app, Claude Desktop)\n"
        "## There is no commit pin, and why that is acceptable\n"
        "## The `plan` lives in [GitHub](https://github.com) issues\n"
        "## Notes\n## Notes\n"
        "```\n# not a heading\n```\n"
    )
    assert _anchors(text) == {
        "cloud-sessions-claudeaicode-the-mobile-app-claude-desktop",
        "there-is-no-commit-pin-and-why-that-is-acceptable",
        "the-plan-lives-in-github-issues",
        "notes",
        "notes-1",
    }


# --- 5. the report headers -----------------------------------------------------

AW = PLUGINS / "agentic-workflow"
QUALITY_AGENT = AW / "agents" / "quality-reviewer.md"
SECURITY_AGENT = AW / "agents" / "security-reviewer.md"
PR_REVIEW = AW / "skills" / "pr-review" / "SKILL.md"
FIX_REVIEW = AW / "skills" / "fix-review" / "SKILL.md"
RETRO = AW / "skills" / "retro" / "SKILL.md"
COVERAGE = AW / "templates" / "check_review_coverage.sh"

# The machine contract between the reviewers and what reads their reports
# (pr-review/SKILL.md, "Post the reports"): each line, who writes it, and who
# reads it. Changing a header in one place fails here, naming the others.
REPORT_CONTRACT: list[tuple[str, list[Path], list[Path]]] = [
    (
        "# Code quality review",
        [QUALITY_AGENT],
        [PR_REVIEW, FIX_REVIEW, RETRO, COVERAGE],
    ),
    (
        "# Security review verdict",
        [SECURITY_AGENT],
        [PR_REVIEW, FIX_REVIEW, RETRO, COVERAGE],
    ),
    ("Reviewed head:", [PR_REVIEW], [FIX_REVIEW, RETRO, COVERAGE]),
    ("Verdict: PASS or FAIL", [SECURITY_AGENT], []),
    ("## Blocking issues", [QUALITY_AGENT, SECURITY_AGENT], []),
    (
        "## Needs broader manual review",
        [SECURITY_AGENT],
        [FIX_REVIEW, RETRO, PR_REVIEW],
    ),
]


@pytest.mark.parametrize(
    ("line", "writers", "readers"), REPORT_CONTRACT, ids=[c[0] for c in REPORT_CONTRACT]
)
def test_the_report_headers_agree(line: str, writers: list[Path], readers: list[Path]):
    """Writers carry the line as a line of their output template (pr-review
    inserts `Reviewed head:` under each reviewer's H1); readers name it in
    their text. `fix-review`, `retro` and the coverage job match on
    these exact strings, so a reworded header strands every reader."""
    for writer in writers:
        assert any(
            row.strip().startswith(line) for row in writer.read_text().splitlines()
        ), f"{_rel(writer)} no longer writes `{line}` as a line of its report"
    # Prose wraps, so a reader may break the line across two; the header
    # itself is compared exactly.
    missing = [_rel(r) for r in readers if line not in " ".join(r.read_text().split())]
    assert not missing, f"`{line}` is read by {missing}, which no longer name it"


def test_the_coverage_job_matches_the_headers_as_prefixes():
    """check_review_coverage.sh matches `startswith`, so the header must be the
    first line of the comment the pr-review skill posts, not merely in it."""
    script = COVERAGE.read_text()
    for header in ("# Code quality review", "# Security review verdict"):
        assert f'startswith("{header}")' in script
    assert 'marker="Reviewed head: ${head_sha}"' in script
