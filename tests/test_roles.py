"""Pin what a role and a team are.

The repo is a set of roles that can be called alone or combined into teams
(README, "Roles and teams"). Both are plugins, and the marketplace entry says
which with `"category": "role"` or `"category": "team"`. The rules for each
are checked here, so a later plugin is held to the definition rather than to
whichever existing plugin its author happened to copy.

A role is a plugin that holds:

* its skills, which the main session runs when a person drives the role;
* `agents/<role>.md`, the agent used when the role is delegated to, whose
  `skills:` frontmatter preloads every one of those skills;
* `ROLE.md`, the role card, with the fixed headings of
  `templates/role-card.md`, none of them empty.

A team is a plugin that holds one orchestrating skill and no agent, and
declares the roles it spawns as `dependencies` in its `plugin.json`, so that
installing the team installs them.

Deterministic, no model: the files are read as text. Whether a card is true of
the role it describes is a reviewer's question, not this file's.
"""

from __future__ import annotations

import importlib.util
import json
import re
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
MARKETPLACE = REPO / ".claude-plugin" / "marketplace.json"
PLUGINS_DIR = REPO / "plugins"
CARD_TEMPLATE = REPO / "templates" / "role-card.md"

CARD_NAME = "ROLE.md"


def _capabilities() -> tuple[str, ...]:
    """The capability names, from the script that checks a project's table:
    one list, so a renamed capability is one edit."""
    script = PLUGINS_DIR / "project-manager" / "scripts" / "workflow_check.py"
    spec = importlib.util.spec_from_file_location("_roles_workflow_check", script)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return tuple(module.CAPABILITIES)


CAPABILITIES = _capabilities()
"""What a card's `## Tier` names: a capability, never a provider's model
(`tests/test_models.py` holds the second half)."""

# The role card's `##` headings, in order. Changing one is a change to every
# role's card and to templates/role-card.md, which a test below holds to this.
CARD_HEADINGS = (
    "Purpose",
    "Input",
    "Returns",
    "Skills",
    "Tier",
    "Never does",
    "Evals",
)

# Roles that do not meet the definition yet, each with the issue that brings
# it in line. The test is expected to fail for these, strictly: once the role
# passes, the entry here has to go.
NOT_YET_A_ROLE: dict[str, str] = {}

FENCE_RE = re.compile(r"^\s*(```|~~~)")
COMMENT_RE = re.compile(r"<!--.*?-->", re.S)
PLACEHOLDER_RE = re.compile(r"<[^<>]*>", re.S)


# --- reading ---------------------------------------------------------------------


def _categories() -> dict[str, str | None]:
    """Each listed plugin's `category`; None where the entry has none."""
    marketplace = json.loads(MARKETPLACE.read_text(encoding="utf-8"))
    return {entry["name"]: entry.get("category") for entry in marketplace["plugins"]}


def _plugins_of(kind: str) -> list[str]:
    return sorted(name for name, cat in _categories().items() if cat == kind)


def _h2_sections(text: str) -> list[tuple[str, str]]:
    """(heading, body) for each `## ` heading, skipping fenced code and
    comments: a heading that is commented out is not there."""
    sections: list[tuple[str, list[str]]] = []
    in_fence = False
    for line in COMMENT_RE.sub("", text).splitlines():
        if FENCE_RE.match(line):
            in_fence = not in_fence
        if not in_fence and line.startswith("## "):
            sections.append((line[3:].strip(), []))
        elif sections:
            sections[-1][1].append(line)
    return [(heading, "\n".join(body)) for heading, body in sections]


def _is_empty(body: str) -> bool:
    """Nothing written: blank, or only comments and the template's
    angle-bracket placeholders."""
    return not PLACEHOLDER_RE.sub("", COMMENT_RE.sub("", body)).strip()


def _frontmatter_list(path: Path, key: str) -> list[str]:
    """A one-line frontmatter list: `key: a, b` or `key: [a, b]`."""
    lines = path.read_text(encoding="utf-8").split("\n")
    if not lines or lines[0].rstrip() != "---":
        return []
    for line in lines[1:]:
        if line.rstrip() == "---":
            break
        if line.startswith(f"{key}:"):
            value = line.split(":", 1)[1].strip().strip("[]")
            return [v.strip().strip("\"'") for v in value.split(",") if v.strip()]
    return []


def _dependencies(manifest: dict) -> list[tuple[str, str | None]]:
    """(name, marketplace) for each `dependencies` entry. An entry is
    `"name"`, `"name@marketplace"`, or an object with `name` and optionally
    `marketplace`; the marketplace is None where the entry names none."""
    found: list[tuple[str, str | None]] = []
    for dep in manifest.get("dependencies") or []:
        if isinstance(dep, dict):
            name, marketplace = str(dep.get("name", "")), dep.get("marketplace")
        else:
            name, marketplace = str(dep), None
        if "@" in name:
            name, marketplace = name.split("@", 1)
        found.append((name, marketplace))
    return found


# --- the rules -------------------------------------------------------------------


def card_problems(text: str) -> list[str]:
    """What is wrong with a role card; empty when nothing is."""
    sections = _h2_sections(text)
    headings = tuple(heading for heading, _ in sections)
    problems = [
        f"has no `## {wanted}` section"
        for wanted in CARD_HEADINGS
        if wanted not in headings
    ]
    problems += [
        f"has a `## {heading}` section, which is not one of the fixed headings"
        for heading in headings
        if heading not in CARD_HEADINGS
    ]
    if not problems and headings != CARD_HEADINGS:
        problems.append(
            f"has its sections in the order {list(headings)}; "
            f"the fixed order is {list(CARD_HEADINGS)}"
        )
    problems += [
        f"leaves `## {heading}` empty"
        for heading, body in sections
        if heading in CARD_HEADINGS and _is_empty(body)
    ]
    tier = dict(sections).get("Tier")
    if tier is not None and not _is_empty(tier):
        named = re.findall(r"\b(" + "|".join(CAPABILITIES) + r")\b", tier.lower())
        if not named:
            problems.append(
                f"names no capability under `## Tier` ({', '.join(CAPABILITIES)})"
            )
    return problems


def role_problems(plugin_dir: Path) -> list[str]:
    """What keeps a plugin from being a role; empty when nothing does."""
    name = plugin_dir.name
    problems = []

    skills = sorted(p.parent.name for p in plugin_dir.glob("skills/*/SKILL.md"))
    if not skills:
        problems.append(
            "has no skills; a role's skills are what the main session runs "
            "when a person drives it"
        )

    agent = plugin_dir / "agents" / f"{name}.md"
    if not agent.is_file():
        problems.append(
            f"has no agents/{name}.md, the agent used when the role is delegated to"
        )
    else:
        # A skill is named bare or as `<this plugin>:<skill>`.
        preloaded = {
            s.removeprefix(f"{name}:") for s in _frontmatter_list(agent, "skills")
        }
        problems += [
            f"agents/{name}.md does not preload the `{skill}` skill in its "
            "`skills:` frontmatter"
            for skill in skills
            if skill not in preloaded
        ]
        problems += [
            f"agents/{name}.md preloads `{skill}`, which is not a skill of this plugin"
            for skill in sorted(preloaded - set(skills))
        ]

    card = plugin_dir / CARD_NAME
    if not card.is_file():
        problems.append(f"has no {CARD_NAME} (copy templates/role-card.md)")
        return problems
    text = card.read_text(encoding="utf-8")
    problems += [f"{CARD_NAME} {problem}" for problem in card_problems(text)]
    listed = dict(_h2_sections(text)).get("Skills", "")
    problems += [
        f"{CARD_NAME} does not list the `{skill}` skill under `## Skills`"
        for skill in skills
        if f"`{skill}`" not in listed
    ]
    return problems


def team_problems(
    plugin_dir: Path,
    categories: Mapping[str, str | None],
    own_marketplace: str = "axioma-skills",
) -> list[str]:
    """What keeps a plugin from being a team; empty when nothing does."""
    problems = []

    skills = sorted(p.parent.name for p in plugin_dir.glob("skills/*/SKILL.md"))
    if len(skills) != 1:
        problems.append(
            f"has {len(skills)} skills {skills}; a team has exactly one, the "
            "orchestrating skill the main session runs"
        )

    agents = sorted(p.name for p in plugin_dir.glob("agents/*.md"))
    if agents:
        problems.append(
            f"ships agents {agents}; a team spawns its roles' agents and "
            "defines none of its own"
        )

    manifest = json.loads(
        (plugin_dir / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
    )
    dependencies = _dependencies(manifest)
    if not dependencies:
        problems.append(
            "declares no `dependencies` in plugin.json; the roles a team "
            "spawns go there, so installing the team installs them"
        )
    for dep, marketplace in dependencies:
        if marketplace not in {None, own_marketplace}:
            # Claude Code installs a dependency from another marketplace only
            # where the root marketplace allows it, so the team would install
            # without it.
            problems.append(
                f"depends on `{dep}` from the marketplace `{marketplace}`; a "
                "team's roles come from this one"
            )
        elif dep == plugin_dir.name:
            problems.append("depends on itself")
        elif categories.get(dep) not in {"role", "team"}:
            problems.append(
                f"depends on `{dep}`, which is not a role or a team in this marketplace"
            )
    return problems


# --- the plugins in this repo ----------------------------------------------------


def _role_params() -> list:
    return [
        pytest.param(
            name,
            marks=pytest.mark.xfail(reason=NOT_YET_A_ROLE[name], strict=True)
            if name in NOT_YET_A_ROLE
            else (),
        )
        for name in _plugins_of("role")
    ]


@pytest.mark.parametrize("name", _role_params())
def test_every_role_meets_the_definition(name: str):
    problems = role_problems(PLUGINS_DIR / name)
    assert not problems, f"plugins/{name}: " + "; ".join(problems)


def test_the_programming_team_is_listed_as_a_team():
    """With no team listed, the test below would run on nothing and pytest
    would report it as skipped, which reads as a pass."""
    assert _plugins_of("team") == ["programming-team"]


@pytest.mark.parametrize("name", _plugins_of("team"))
def test_every_team_meets_the_definition(name: str):
    problems = team_problems(PLUGINS_DIR / name, _categories())
    assert not problems, f"plugins/{name}: " + "; ".join(problems)


def test_the_expected_failures_name_roles_that_exist():
    """An entry left behind after its plugin is renamed excuses nothing."""
    assert set(NOT_YET_A_ROLE) <= set(_plugins_of("role"))


def test_the_template_carries_exactly_the_fixed_headings():
    """The template is what a new card is copied from, so it cannot drift from
    the headings the check demands. As shipped it is all placeholders, so the
    same check must also call every section of it empty."""
    problems = card_problems(CARD_TEMPLATE.read_text(encoding="utf-8"))
    assert problems == [f"leaves `## {heading}` empty" for heading in CARD_HEADINGS]


# --- the rules themselves, on made-up plugins ------------------------------------


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _card(**changes: str | None) -> str:
    """A filled-in card. A heading set to None is dropped; a string replaces
    its body."""
    bodies = {
        heading: f"Something about {heading.lower()}." for heading in CARD_HEADINGS
    }
    bodies["Skills"] = "- `plan`: plans.\n- `build`: builds."
    bodies["Tier"] = "everyday, medium effort."
    out = ["# coder", ""]
    for heading in CARD_HEADINGS:
        body = changes.get(heading, bodies[heading])
        if body is not None:
            out += [f"## {heading}", "", body, ""]
    return "\n".join(out)


def _make_role(root: Path, name: str = "coder") -> Path:
    plugin = root / name
    _write(
        plugin / ".claude-plugin" / "plugin.json",
        json.dumps({"name": name, "version": "0.1.0", "description": "d"}),
    )
    for skill in ("plan", "build"):
        _write(
            plugin / "skills" / skill / "SKILL.md",
            f"---\nname: {skill}\ndescription: d\n---\n",
        )
    _write(
        plugin / "agents" / f"{name}.md",
        f"---\nname: {name}\ndescription: d\nskills: plan, build\n---\n",
    )
    _write(plugin / CARD_NAME, _card())
    return plugin


def _make_team(root: Path, dependencies: list) -> Path:
    plugin = root / "crew"
    _write(
        plugin / ".claude-plugin" / "plugin.json",
        json.dumps(
            {
                "name": "crew",
                "version": "0.1.0",
                "description": "d",
                "dependencies": dependencies,
            }
        ),
    )
    _write(plugin / "skills" / "run" / "SKILL.md", "---\nname: run\n---\n")
    return plugin


def test_a_complete_role_passes(tmp_path: Path):
    assert role_problems(_make_role(tmp_path)) == []


def test_a_role_without_a_card_fails(tmp_path: Path):
    plugin = _make_role(tmp_path)
    (plugin / CARD_NAME).unlink()
    assert role_problems(plugin) == ["has no ROLE.md (copy templates/role-card.md)"]


@pytest.mark.parametrize("heading", CARD_HEADINGS)
def test_a_missing_heading_fails(heading: str):
    assert f"has no `## {heading}` section" in card_problems(_card(**{heading: None}))


@pytest.mark.parametrize(
    "body",
    [
        "",
        "   \n",
        "<!-- to do -->",
        "<What comes back,\nand in what form.>",
        "<One thing.>\n\n<Another.>",
    ],
    ids=["blank", "whitespace", "comment", "placeholder", "two placeholders"],
)
def test_an_empty_heading_fails(body: str):
    assert card_problems(_card(Returns=body)) == ["leaves `## Returns` empty"]


def test_text_that_merely_mentions_a_placeholder_is_not_empty():
    assert card_problems(_card(Input="A path, or `<slug>` to look one up.")) == []


@pytest.mark.parametrize(
    ("tier", "ok"),
    [
        ("everyday, medium effort.", True),
        ("Frontier for the security pass, scoped otherwise.", True),
        ("The best model available.", False),
        ("Whatever the session runs on.", False),
    ],
)
def test_the_tier_names_a_capability(tier: str, ok: bool):
    problems = card_problems(_card(Tier=tier))
    assert (problems == []) is ok, problems


def test_an_extra_heading_fails():
    card = _card() + "\n## Notes\n\nMore.\n"
    assert card_problems(card) == [
        "has a `## Notes` section, which is not one of the fixed headings"
    ]


def test_headings_out_of_order_fail():
    sections = dict(_h2_sections(_card()))
    order = [CARD_HEADINGS[1], CARD_HEADINGS[0], *CARD_HEADINGS[2:]]
    card = "\n".join(f"## {h}\n{sections[h]}" for h in order)
    assert len(card_problems(card)) == 1
    assert "fixed order" in card_problems(card)[0]


def test_a_heading_inside_a_code_fence_is_not_a_section():
    card = _card(Input="```markdown\n## Example\n```\nA brief.")
    assert card_problems(card) == []


def test_a_skill_the_card_does_not_list_fails(tmp_path: Path):
    plugin = _make_role(tmp_path)
    _write(plugin / CARD_NAME, _card(Skills="- `plan`: plans."))
    assert role_problems(plugin) == [
        "ROLE.md does not list the `build` skill under `## Skills`"
    ]


def test_a_skill_the_agent_does_not_preload_fails(tmp_path: Path):
    plugin = _make_role(tmp_path)
    _write(plugin / "agents" / "coder.md", "---\nname: coder\nskills: plan\n---\n")
    assert role_problems(plugin) == [
        "agents/coder.md does not preload the `build` skill in its "
        "`skills:` frontmatter"
    ]


@pytest.mark.parametrize(
    "line", ["skills: [plan, build]", "skills: coder:plan, coder:build"]
)
def test_the_preload_list_is_read_in_the_forms_it_is_written(tmp_path: Path, line: str):
    plugin = _make_role(tmp_path)
    _write(plugin / "agents" / "coder.md", f"---\nname: coder\n{line}\n---\n")
    assert role_problems(plugin) == []


def test_a_role_without_its_agent_or_skills_fails(tmp_path: Path):
    plugin = tmp_path / "coder"
    _write(plugin / CARD_NAME, _card(Skills="None."))
    problems = role_problems(plugin)
    assert len(problems) == 2
    assert problems[0].startswith("has no skills")
    assert problems[1].startswith("has no agents/coder.md")


def test_a_complete_team_passes(tmp_path: Path):
    dependencies = [
        "coder",
        "checker@axioma-skills",
        {"name": "scribe", "marketplace": "axioma-skills", "version": "~1.0.0"},
    ]
    plugin = _make_team(tmp_path, dependencies)
    categories = {"coder": "role", "checker": "role", "scribe": "team"}
    assert team_problems(plugin, categories) == []


def test_the_marketplace_a_team_is_checked_against_is_this_one():
    marketplace = json.loads(MARKETPLACE.read_text(encoding="utf-8"))
    assert marketplace["name"] == "axioma-skills"


def test_a_dependency_from_another_marketplace_or_on_itself_fails(tmp_path: Path):
    dependencies = [
        "coder@elsewhere",
        {"name": "coder", "marketplace": "elsewhere"},
        "crew",
    ]
    plugin = _make_team(tmp_path, dependencies)
    elsewhere = (
        "depends on `coder` from the marketplace `elsewhere`; a team's roles "
        "come from this one"
    )
    assert team_problems(plugin, {"coder": "role", "crew": "team"}) == [
        elsewhere,
        elsewhere,
        "depends on itself",
    ]


def test_a_commented_out_heading_is_not_a_section():
    card = _card(Evals=None) + "<!--\n## Evals\n\nLater.\n-->\n"
    assert card_problems(card) == ["has no `## Evals` section"]


def test_a_skill_preloaded_under_another_plugins_name_fails(tmp_path: Path):
    plugin = _make_role(tmp_path)
    _write(
        plugin / "agents" / "coder.md",
        "---\nname: coder\nskills: coder:plan, other:build\n---\n",
    )
    assert role_problems(plugin) == [
        "agents/coder.md does not preload the `build` skill in its "
        "`skills:` frontmatter",
        "agents/coder.md preloads `other:build`, which is not a skill of this plugin",
    ]


def test_a_team_that_declares_no_dependencies_fails(tmp_path: Path):
    problems = team_problems(_make_team(tmp_path, []), {})
    assert len(problems) == 1
    assert problems[0].startswith("declares no `dependencies`")


def test_a_team_that_depends_on_something_that_is_not_a_role_fails(tmp_path: Path):
    plugin = _make_team(tmp_path, ["coder", "old-plugin", "gone"])
    problems = team_problems(plugin, {"coder": "role", "old-plugin": None})
    assert problems == [
        "depends on `old-plugin`, which is not a role or a team in this marketplace",
        "depends on `gone`, which is not a role or a team in this marketplace",
    ]


def test_a_team_with_an_agent_or_a_second_skill_fails(tmp_path: Path):
    plugin = _make_team(tmp_path, ["coder"])
    _write(plugin / "agents" / "helper.md", "---\nname: helper\n---\n")
    _write(plugin / "skills" / "other" / "SKILL.md", "---\nname: other\n---\n")
    problems = team_problems(plugin, {"coder": "role"})
    assert len(problems) == 2
    assert problems[0].startswith("has 2 skills")
    assert problems[1].startswith("ships agents ['helper.md']")
