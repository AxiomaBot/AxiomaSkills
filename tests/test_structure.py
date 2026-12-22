"""Structure checks on what the plugins ship: the skill and agent files.

The skills and agents are the product, and they name each other in prose: "run
the `plan` skill", `/reviewer:pr-review`, "Spawn `quality-reviewer`",
`${CLAUDE_PLUGIN_ROOT}/reference/models.md`. A broken name is silent at
runtime: the model looks for the skill, finds none, and improvises. So every
such name is checked here, and a rename that misses one of them fails by name.

Deterministic, no model: these read the files as text. Whether a skill
triggers on the right prompt is behaviour, and belongs to the local evals.

Seven checks:

* every SKILL.md and agent file has frontmatter in the one-line `key: value`
  form, with its required fields, a name that matches its directory or file,
  and a description within the length limit;
* every file a skill or agent names under the plugin root exists;
* every skill, agent or slash command named in another file's text exists,
  in the phrasings listed at section 3 (a name in some other phrasing is not
  seen). A file that specifies work not done yet may name what that work
  will create, through `PLANNED`, until it exists. A contract a plugin
  ships may not cite an issue by number, nor reopen a point its owner
  settled;
* every relative Markdown link, and the heading its anchor names, resolves;
* the report headers that the programmer's `fix`, `retro` and the
  review-coverage job read are pinned in one place, with the reviewers'
  read of a project's "who supplies the inputs" line, which a diff that
  touches the line cannot move;
* a team's skill, its `dependencies` and the models table agree: every role
  it spawns has an agent file and is declared, every declared role is
  spawned, and every tier it names is in the table, in the phrasings listed
  at section 6;
* no tracked file under `plugins/`, and not the root README, names `gh pr`,
  `gh issue`, `gh repo` or `gh api graphql`, as a command line or as a
  subprocess argument list (`"gh", "pr"`, `"gh", "api", "graphql"`): each
  goes through GitHub's GraphQL API, which a Claude Code cloud session
  refuses, and `gh api` REST works wherever `gh` does.
"""

from __future__ import annotations

import functools
import importlib.util
import json
import re
import subprocess
import sys
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

import pytest

# The one import of one test module from another: what a team is, and how its
# `dependencies` read, are defined once, in test_roles.py. It resolves because
# pytest's default `prepend` import mode, and mypy run on one file, put tests/
# on the path; `--import-mode=importlib` would break it.
from test_roles import _categories, _dependencies, _plugins_of

REPO = Path(__file__).resolve().parents[1]
PLUGINS = REPO / "plugins"

# Claude Code's limits for a skill or agent: a name of lowercase letters,
# digits and hyphens, and a description it truncates past this length.
NAME_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
NAME_MAX = 64
DESCRIPTION_MAX = 1024


# Patterns are git pathspecs, where `*` also matches `/`: `fixture/*.md` is
# every Markdown file in the fixture, at any depth. (`fixture/**/*.md` would
# miss `fixture/README.md`.)
@functools.cache
def _tracked(*patterns: str) -> list[Path]:
    """Tracked files that exist: an untracked scratch file is nobody's
    contract, and a file moved but not yet staged is no longer there."""
    try:
        out = subprocess.run(
            ["git", "ls-files", "-z", "--", *patterns],
            cwd=REPO,
            check=True,
            capture_output=True,
            text=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError) as exc:
        raise RuntimeError(
            "tests/test_structure.py lists the files to check with "
            f"`git ls-files`, so it needs git and a checkout: {exc}"
        ) from exc
    paths = (REPO / p for p in out.split("\0") if p)
    return sorted(p for p in paths if p.is_file())


def _rel(path: Path) -> str:
    return path.relative_to(REPO).as_posix()


def _parts(path: Path) -> tuple[str, ...]:
    return path.relative_to(REPO).parts


# --- the inventory -------------------------------------------------------------


@functools.cache
def _plugin_names() -> frozenset[str]:
    return frozenset(
        p.parent.parent.name for p in _tracked("plugins/*/.claude-plugin/plugin.json")
    )


def _skill_files() -> list[Path]:
    """Every plugin's skills, and this repo's own (`.claude/skills/`)."""
    return [
        p
        for p in _tracked("plugins/*/skills/*/SKILL.md", ".claude/skills/*/SKILL.md")
        if len(_parts(p)) == 4 or (len(_parts(p)) == 5 and _parts(p)[0] == "plugins")
    ]


def _agent_files() -> list[Path]:
    # A git pathspec `*` also matches `/`, so keep only plugins/<p>/agents/<a>.md.
    return [p for p in _tracked("plugins/*/agents/*.md") if len(_parts(p)) == 4]


def _command_files() -> list[Path]:
    return [p for p in _tracked("plugins/*/commands/*.md") if len(_parts(p)) == 4]


@functools.cache
def _invocable_by_plugin() -> dict[str, frozenset[str]]:
    """What `/<plugin>:<name>` can call: a plugin's skills and commands.
    This repo's own skills (`.claude/skills/`) are listed under ``""``."""
    found: dict[str, set[str]] = {}
    for path in _skill_files():
        plugin = _parts(path)[1] if _parts(path)[0] == "plugins" else ""
        found.setdefault(plugin, set()).add(path.parent.name)
    for path in _command_files():
        found.setdefault(_parts(path)[1], set()).add(path.stem)
    return {k: frozenset(v) for k, v in found.items()}


@functools.cache
def _agents_by_plugin() -> dict[str, frozenset[str]]:
    found: dict[str, set[str]] = {}
    for path in _agent_files():
        found.setdefault(_parts(path)[1], set()).add(path.stem)
    return {k: frozenset(v) for k, v in found.items()}


def _all_invocable() -> frozenset[str]:
    return frozenset().union(*_invocable_by_plugin().values())


def _all_agents() -> frozenset[str]:
    return frozenset().union(*_agents_by_plugin().values())


def _prose_files() -> list[Path]:
    """Where skills, agents and commands are named: everything that ships,
    this repo's own skills, the root README, and the fixture project, whose
    instructions tell a person which skills to run against it."""
    return [
        *_tracked("plugins/*.md", ".claude/*.md", "fixture/*.md"),
        REPO / "README.md",
    ]


def test_the_inventory_is_not_empty():
    """Guards every other test here against passing on nothing."""
    prose = {_rel(p) for p in _prose_files()}
    assert {"fixture/README.md", "plugins/writer/README.md", "README.md"} <= prose
    assert _skill_files()
    assert _agent_files()
    assert "programming-team" in _plugin_names()
    assert _invocable_by_plugin().get("programming-team") == {"run"}


# --- 1. frontmatter ------------------------------------------------------------


@dataclass
class Frontmatter:
    fields: dict[str, str]
    errors: list[str]


FIELD_RE = re.compile(r"^([A-Za-z][A-Za-z0-9_-]*):(?:\s+(.*))?$")


def _parse_frontmatter(text: str) -> Frontmatter:
    """The YAML subset these files use: one ``key: value`` per line.

    Stdlib only, so no YAML parser. Anything outside that subset is reported
    rather than guessed at: a block scalar, a list, a nested map, a duplicate
    key, an unbalanced quote, or an unquoted value holding `: ` (which YAML
    rejects) or ` #` (which YAML cuts off as a comment).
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
        if key in fields:
            errors.append(f"line {n}: `{key}` is given twice")
        if value in {"|", ">", "|-", ">-", "|+", ">+"}:
            errors.append(f"line {n}: `{key}` is a block scalar; keep it on one line")
            continue
        if value[:1] in {'"', "'"}:
            if len(value) < 2 or value[-1] != value[0]:
                errors.append(f"line {n}: `{key}` opens a quote it does not close")
                continue
            value = value[1:-1]
        elif ": " in value or " #" in value:
            errors.append(
                f"line {n}: `{key}` holds an unquoted `: ` or ` #`, which YAML "
                "rejects or cuts off; quote the value"
            )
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


@pytest.mark.parametrize(
    "text",
    [
        "no frontmatter",
        "---\nname: x\n",
        "---\ndescription: >\n  folded\n---\n",
        "---\nname: a\nname: b\n---\n",
        "---\ndescription: a: b\n---\n",
        "---\ndescription: a #b\n---\n",
        '---\ndescription: "abc\n---\n',
    ],
)
def test_the_frontmatter_parser_rejects_what_it_cannot_read(text: str):
    assert _parse_frontmatter(text).errors


def test_the_frontmatter_parser_reads_what_the_files_use():
    ok = _parse_frontmatter(
        '---\nname: a\ndescription: "b: c"\nargument-hint: <x> [y]\n---\nbody\n'
    )
    assert ok.errors == []
    assert ok.fields == {"name": "a", "description": "b: c", "argument-hint": "<x> [y]"}


# --- 2. files named under the plugin root --------------------------------------

PLUGIN_ROOT_RE = re.compile(r"\$\{CLAUDE_PLUGIN_ROOT\}/([A-Za-z0-9_./-]*)")

# A backticked path inside a plugin's own files that starts with one of the
# plugin's own top-level directories. `scripts/...` is not among them: in
# these files it nearly always means the consuming project's scripts/.
PLUGIN_RELATIVE_RE = re.compile(
    r"`((?:skills|templates|reference|agents|commands)/[A-Za-z0-9_./-]+)`"
)


def _plugin_paths_named(path: Path) -> list[str]:
    text = path.read_text()
    found = PLUGIN_ROOT_RE.findall(text) + PLUGIN_RELATIVE_RE.findall(text)
    return sorted({p.rstrip(".") for p in found if p})


@pytest.mark.parametrize("path", _tracked("plugins/*.md"), ids=_rel)
def test_every_file_named_under_the_plugin_root_exists(path: Path):
    """`${CLAUDE_PLUGIN_ROOT}/x` and a backticked `templates/x` in a plugin's
    files are paths in that plugin; a skill that runs one that moved fails at
    the step that needs it, in someone else's project."""
    plugin = PLUGINS / _parts(path)[1]
    missing = [p for p in _plugin_paths_named(path) if not (plugin / p).exists()]
    assert not missing, f"{_rel(path)} names files {plugin.name} lacks: {missing}"


def test_the_plugin_path_scan_finds_the_paths_it_should():
    """The scan has to see the forms the files actually use, or the test
    above passes on nothing."""
    pr_review = PLUGINS / "reviewer" / "skills" / "pr-review" / "SKILL.md"
    assert "skills/pr-review/scripts/review_context.py" in _plugin_paths_named(
        pr_review
    )


# --- 3. skills, agents and commands named in text ------------------------------

# Names that are not this repo's to define, with the reason. Each applies to
# every phrasing: "the `verify` skill" and "`/verify`" alike. Anything else a
# file names as a skill, agent or command must exist.
EXTERNAL_INVOCABLE = {
    "verify": "the consuming project's own skill, if it has one",
    "code-review": "a harness skill Claude Code provides; this repo does not ship it",
    "reload-plugins": "a Claude Code built-in command",
}
EXTERNAL_AGENTS = {
    "general-purpose": "a Claude Code built-in agent",
}

# Commands that are this repo's to define and do not exist yet, each allowed
# in one file and only as `/<plugin>:<name>`: a contract one plugin ships may
# specify what a later plugin will take over, and so name the command it
# will create. No other file may run ahead of a plugin, and no other phrasing
# may. `test_a_planned_name_is_still_only_planned` fails an entry once its
# plugin exists, under whatever skill names it shipped, so this empties
# itself as the plugins land. From then on the command resolves like any
# other, or fails as a name that was never built. It is empty now: the
# task-brief contract named the team's command before the team existed.
PLANNED: dict[str, dict[str, frozenset[str]]] = {}

# The phrasings recognised. A backticked name, or a list of them ("the
# `roadmap`, `plan` and `handoff` skills"), before "skill(s)" or
# "(sub)agent(s)", across a line break as prose wraps. A name may carry its
# plugin, `writer:writer`, as a team names the role agents it spawns; it must
# then be in that plugin.
_REF = r"[a-z0-9-]+(?::[a-z0-9-]+)?"
_NAME = rf"`{_REF}`"
_NAME_LIST = rf"{_NAME}(?:\s*,\s*{_NAME})*(?:,?\s+(?:and|or)\s+{_NAME})?"
SKILL_PROSE_RE = re.compile(rf"({_NAME_LIST})\s+skills?\b")
AGENT_PROSE_RE = re.compile(rf"({_NAME_LIST})\s+(?:sub)?agents?\b")
# "Spawn `quality-reviewer` and `security-reviewer`".
SPAWN_RE = re.compile(rf"\b[Ss]pawns?\s+({_NAME_LIST})")
# "Never spawn `x`", "it never spawns `x`": the word directly before the
# verb, which makes it the opposite of a spawn.
_NEVER_BEFORE_RE = re.compile(r"\bnever\s+$", re.I)
# `subagent_type: writer`, `subagent_type="plugin:writer"`.
SUBAGENT_TYPE_RE = re.compile(
    r"subagent_type\s*[:=]\s*[`\"']?([a-z0-9-]+(?::[a-z0-9-]+)?)"
)
# `/programmer:plan`. Outside backticks and code blocks a `/x:y` may be a
# path (`/repo:docs`), so there an unknown x is let pass; inside, it is a
# command, and an unknown plugin fails.
QUALIFIED_RE = re.compile(r"(?<![\w/.-])/([a-z0-9-]+):([a-z0-9-]+)\b")
# "`/plan`": the short form of a skill's slash command.
SHORT_COMMAND_RE = re.compile(r"`/([a-z0-9-]+)(?:\s[^`]*)?`")
CODE_RE = re.compile(r"^(```|~~~).*?^\1|`[^`\n]+`", re.M | re.S)


def _names(group: str) -> list[str]:
    return re.findall(rf"`({_REF})`", group)


def _spawned(text: str) -> list[str]:
    """The name lists after "Spawn", leaving out a spawn the text forbids:
    one whose verb has "never" directly before it. A "never" anywhere else
    in the sentence says nothing about the spawn."""
    return [
        match.group(1)
        for match in SPAWN_RE.finditer(text)
        if not _NEVER_BEFORE_RE.search(text[: match.start()])
    ]


def _agents_named(text: str) -> list[str]:
    """Every agent the text names as one it uses, in the three agent
    phrasings above: the `x` (sub)agent, Spawn `x`, and subagent_type `x`.
    Each as written, bare or `plugin:agent`, in the order found."""
    groups = AGENT_PROSE_RE.findall(text) + _spawned(text)
    return [n for g in groups for n in _names(g)] + SUBAGENT_TYPE_RE.findall(text)


def _known(
    ref: str, by_plugin: Mapping[str, frozenset[str]], bare: Collection[str]
) -> bool:
    """A `plugin:name` must be in that plugin; a bare name in ``bare``."""
    plugin, _, name = ref.rpartition(":")
    return name in by_plugin.get(plugin, frozenset()) if plugin else name in bare


def _unresolved(
    text: str, planned: Mapping[str, frozenset[str]] | None = None
) -> list[str]:
    """What ``text`` names that nothing defines. ``planned`` is the entry
    ``PLANNED`` holds for the file the text came from, if it has one."""
    planned = planned or {}
    invocable_by_plugin = _invocable_by_plugin()
    agents_by_plugin = _agents_by_plugin()
    plugins = _plugin_names()
    invocable = _all_invocable() | set(EXTERNAL_INVOCABLE)
    agents = _all_agents() | set(EXTERNAL_AGENTS)
    bad: list[str] = []

    code = " ".join(m.group(0) for m in CODE_RE.finditer(text))
    for source, strict in ((text, False), (code, True)):
        for plugin, name in QUALIFIED_RE.findall(source):
            if name in planned.get(plugin, frozenset()):
                continue
            if plugin not in plugins:
                if strict:
                    bad.append(f"command `/{plugin}:{name}` (no plugin `{plugin}`)")
                continue
            if name not in invocable_by_plugin.get(plugin, frozenset()):
                bad.append(f"command `/{plugin}:{name}`")
    for name in SHORT_COMMAND_RE.findall(text):
        if name not in invocable:
            bad.append(f"command `/{name}`")
    for group in SKILL_PROSE_RE.findall(text):
        # "a `programmer` skill" names the plugin, not a skill.
        bad += [
            f"skill `{n}`"
            for n in _names(group)
            if not _known(n, invocable_by_plugin, invocable | plugins)
        ]
    for group in AGENT_PROSE_RE.findall(text) + SPAWN_RE.findall(text):
        bad += [
            f"agent `{n}`"
            for n in _names(group)
            if not _known(n, agents_by_plugin, agents | plugins)
        ]
    for ref in SUBAGENT_TYPE_RE.findall(text):
        if not _known(ref, agents_by_plugin, agents):
            bad.append(f"agent `{ref}`")
    return sorted(set(bad))


@pytest.mark.parametrize("path", _prose_files(), ids=_rel)
def test_every_skill_agent_and_command_named_exists(path: Path):
    unresolved = _unresolved(path.read_text(), PLANNED.get(_rel(path)))
    assert not unresolved, (
        f"{_rel(path)} names what no plugin defines: {unresolved}. Rename the "
        "reference, or if it is not this repo's to define, list it in "
        "EXTERNAL_INVOCABLE or EXTERNAL_AGENTS with the reason. A command "
        "that is this repo's to define and is not built yet is allowed only "
        "through PLANNED, which is keyed by the path of the one file that "
        "names it: a file that moved needs its entry re-keyed."
    )


def test_a_planned_name_passes_only_as_planned():
    """The allowance is one command of one plugin, in the qualified form.
    It lets through no other command of that plugin and no other phrasing,
    and a file with no entry in `PLANNED` is checked as before. The names
    are invented, so that nothing here changes when a planned plugin lands:
    the staleness test below is the one that fires then."""
    planned = {"ghost": frozenset({"haunt"})}
    assert _unresolved("`/ghost:haunt`")
    assert not _unresolved("`/ghost:haunt`", planned)
    assert _unresolved("`/ghost:vanish`", planned)
    assert _unresolved("`/spectre:haunt`", planned)
    assert _unresolved("the `haunt` skill", planned)
    assert _unresolved("the `ghost` agent", planned)


def _stale_planned(
    by_plugin: Mapping[str, frozenset[str]], text: str, plugins: Collection[str]
) -> list[str]:
    """Why one file's entry in ``PLANNED`` should go, given the file's text
    and the plugins that exist; empty while the entry still holds."""
    named = set(QUALIFIED_RE.findall(text))
    stale = []
    for plugin, names in by_plugin.items():
        if plugin in plugins:
            stale.append(f"the plugin `{plugin}` exists now")
            continue
        stale += [
            f"`/{plugin}:{name}` is not named there"
            for name in sorted(names)
            if (plugin, name) not in named
        ]
    return stale


def test_a_planned_name_is_still_only_planned():
    """An allowance with nothing to remove it outlives its reason. An entry
    is stale when its file is no longer one the scan reads, when the file no
    longer names the command, or when the plugin exists at all: its commands
    then resolve without help, and one it did not ship is a real finding."""
    prose = {_rel(p) for p in _prose_files()}
    stale = []
    for rel, by_plugin in PLANNED.items():
        if rel not in prose:
            stale.append(f"{rel} is not a file the scan reads")
            continue
        text = (REPO / rel).read_text()
        stale += [
            f"{rel}: {why}" for why in _stale_planned(by_plugin, text, _plugin_names())
        ]
    assert not stale, (
        f"these entries in PLANNED no longer hold: {stale}. Delete each one, "
        "or, where the file moved and still names a command whose plugin "
        "does not exist, re-key that part of the entry to the file's new path."
    )


def test_a_planned_entry_goes_stale():
    planned = {"ghost": frozenset({"haunt"})}
    assert not _stale_planned(planned, "then `/ghost:haunt`", set())
    # The plugin shipping ends the allowance, whatever it named its skills.
    assert _stale_planned(planned, "then `/ghost:haunt`", {"ghost"})
    # A longer command that starts the same way is not the one planned.
    assert _stale_planned(planned, "then `/ghost:haunted`", set())
    assert _stale_planned(planned, "nothing of the kind", set())


# The contract in `PLANNED` sits in a plugin, so it ships, and three things
# in it belong to a draft. An open-points section, or a pointer into one: the
# owner settled those points, and each is now a row of the contract's
# decisions table. And an issue cited by number: a released file cannot rely
# on a reader looking an issue up. `#<n>`, the placeholder the contract's own
# rules use, is not a citation, and neither is the anchor of a link,
# same-file (`[x](#3-foo)`) or not, nor a number in a code span: that is input
# written the way a person types it (`#30` as a task), which the contract
# quotes as an example. A role card is not scanned: it points to the
# contract rather than copying it, and may name the issue that adds its
# evals, as the writer's does.
OPEN_POINTS_HEADING_RE = re.compile(r"^#+ .*\bopen points for the owner\b", re.I | re.M)
OPEN_POINT_RE = re.compile(r"\bopen point \d+", re.I)
ISSUE_NUMBER_RE = re.compile(r"(?<!\w)(?<!\]\()#\d+\b")


def _draft_marks(text: str) -> list[str]:
    """What in ``text`` belongs to a draft of a contract; empty when it reads
    as a file a plugin ships."""
    marks = []
    if OPEN_POINTS_HEADING_RE.search(text):
        marks.append("the section 'Open points for the owner'")
    pointed = sorted({m.lower() for m in OPEN_POINT_RE.findall(text)})
    if pointed:
        marks.append(f"a pointer into that section: {', '.join(pointed)}")
    prose = CODE_RE.sub("", text)
    cited = sorted(set(ISSUE_NUMBER_RE.findall(prose)), key=lambda c: int(c[1:]))
    if cited:
        marks.append(f"an issue cited by number: {', '.join(cited)}")
    return marks


def test_a_shipped_contract_is_no_draft():
    """Every `brief.md` a plugin ships, wherever the file was moved to, has
    no open-points section, no pointer into one, and no issue cited by number
    in its prose. A number in backticks passes on purpose: the contract quotes
    `#30` as input a person might type, and a code span is where such an
    example goes. That is also the one way a citation could slip through, so
    write a real citation in prose, never in a code span."""
    contracts = _tracked("plugins/*/brief.md")
    assert contracts, "no plugin ships a brief.md: this test would pass on nothing"
    drafts = {
        _rel(path): marks
        for path in contracts
        if (marks := _draft_marks(path.read_text()))
    }
    assert not drafts, (
        f"a task-brief contract reads as a draft: {drafts}. Its open points "
        "were settled, and each is a row of its decisions table: a new "
        "decision is stated there, never in an open-points section. Reword "
        "an issue number as what that issue built (a released file cannot "
        "rely on a reader looking an issue up)."
    )


def test_the_marks_of_a_draft_are_found():
    assert _draft_marks("## 9. Open points for the owner\n\n| 1 |")
    assert _draft_marks("the PR opens as a draft (open point 3)")
    assert _draft_marks("the move (#987) rewords it")
    assert _draft_marks("issues #987–#989 follow this file")
    # The placeholders the rules themselves use, a link's anchor, an example
    # in code, and prose that only uses the words.
    assert not _draft_marks("ends with `Closes #<n>`, or `Refs #<m>`")
    assert not _draft_marks("from free text, issue #n, or a file")
    assert not _draft_marks("see [the rules](rules.md#3-what-holds)")
    assert not _draft_marks("see [section 3](#3-the-kind-of-repo)")
    assert not _draft_marks("An issue written `#30` is one word")
    assert not _draft_marks("```\nCloses #12\n```")
    assert not _draft_marks("no open points remain, the owner agreed")
    # Neither exemption hides a citation beside it.
    assert _draft_marks("see [x](#3-foo), done in #987")
    assert _draft_marks("`#30` was built in #987")


@pytest.mark.parametrize(
    "text",
    [
        "run the `planner` skill",
        "the `planner`\n   skill's own check",
        "the `roadmap`, `planner` and `handoff` skills",
        "then `/programmer:planner 3`",
        "then `/programer:plan`",
        "```\n/programer:plan\n```",
        "`/planner`",
        "Spawn `quality-checker` and `security-reviewer`",
        "the `ghost` subagent",
        "subagent_type: reviewer:ghost",
        "subagent_type: writer:quality-reviewer",
        "`/reviewer:quality-reviewer`",
        "Spawn `writer:ghost`",
        "Spawn `programming-team:writer`",
        "the `writer:quality-reviewer` agent",
        "run the `programmer:planner` skill",
        "then `/programming-team:plan demo-widget 1`",
    ],
)
def test_a_missing_name_is_caught(text: str):
    """The done-when of issue #41: renaming a skill without updating what
    names it fails. Each phrasing is checked against a name that does not
    exist, or one in the wrong place."""
    assert _unresolved(text), text


@pytest.mark.parametrize(
    "text",
    [
        "run the `plan` skill",
        "the `roadmap`, `plan` and `handoff` skills",
        "`/programmer:plan <feature> <chunk>`",
        "`git show origin/main:docs/features/x.md`",
        "see /repo:path in prose",
        "Spawn `quality-reviewer` and `security-reviewer`",
        "the project's `verify` skill, or `/verify`",
        "a `programmer` skill",
        "`/programming-team:run demo-widget 1`",
        "pass a subagent_type of writer",
        "subagent_type: reviewer:quality-reviewer",
        "Spawn `writer:writer` and `reviewer:security-reviewer`",
        "the `programmer:plan` skill",
    ],
)
def test_an_existing_name_passes(text: str):
    assert not _unresolved(text), text


# --- 4. relative links ---------------------------------------------------------

LINK_RE = re.compile(r"(?<!!)\[[^\]\n]*\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
FENCE_RE = re.compile(r"^(```|~~~).*?^\1", re.M | re.S)
HEADING_RE = re.compile(r"^#{1,6}\s+(.+?)\s*#*\s*$", re.M)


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


def _linked_files() -> list[Path]:
    """Every tracked Markdown file but the templates a plugin copies into a
    consuming project: their relative links resolve there, not here."""
    return [
        p
        for p in _tracked("*.md")
        if not (_parts(p)[0] == "plugins" and _parts(p)[2:3] == ("templates",))
    ]


@pytest.mark.parametrize("path", _linked_files(), ids=_rel)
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

PM = PLUGINS / "project-manager"
REVIEWER = PLUGINS / "reviewer"
QUALITY_AGENT = REVIEWER / "agents" / "quality-reviewer.md"
SECURITY_AGENT = REVIEWER / "agents" / "security-reviewer.md"
PR_REVIEW = REVIEWER / "skills" / "pr-review" / "SKILL.md"
FIX = PLUGINS / "programmer" / "skills" / "fix" / "SKILL.md"
RETRO = PM / "skills" / "retro" / "SKILL.md"
RUN = PLUGINS / "programming-team" / "skills" / "run" / "SKILL.md"
COVERAGE = REVIEWER / "templates" / "check_review_coverage.sh"

# The machine contract between the reviewers and what reads their reports
# (pr-review/SKILL.md, "Post the reports"): each line, who writes it, and who
# reads it. Changing a header in one place fails here, naming the others.
REPORT_CONTRACT: list[tuple[str, list[Path], list[Path]]] = [
    (
        "# Code quality review",
        [QUALITY_AGENT],
        [PR_REVIEW, FIX, RETRO, COVERAGE],
    ),
    (
        "# Security review verdict",
        [SECURITY_AGENT],
        [PR_REVIEW, FIX, RETRO, COVERAGE],
    ),
    ("Reviewed head:", [PR_REVIEW], [FIX, RETRO, COVERAGE]),
    ("Verdict: PASS or FAIL", [SECURITY_AGENT], []),
    ("## Blocking issues", [QUALITY_AGENT, SECURITY_AGENT], []),
    (
        "## Needs broader manual review",
        [SECURITY_AGENT],
        [PR_REVIEW, FIX, RETRO, RUN],
    ),
]


def _flat(path: Path) -> str:
    """The text with each run of whitespace one space: prose wraps, and a
    reader may break a header across two lines."""
    return " ".join(path.read_text().split())


@pytest.mark.parametrize(
    ("line", "writers", "readers"), REPORT_CONTRACT, ids=[c[0] for c in REPORT_CONTRACT]
)
def test_the_report_headers_agree(line: str, writers: list[Path], readers: list[Path]):
    """Writers carry the line as a line of their output template (pr-review
    inserts `Reviewed head:` under each reviewer's H1); readers name it in
    their text. `fix`, `retro` and the coverage job match on these
    exact strings, so a reworded header strands every reader."""
    for writer in writers:
        assert any(
            row.strip().startswith(line) for row in writer.read_text().splitlines()
        ), f"{_rel(writer)} no longer writes `{line}` as a line of its report"
    missing = [_rel(r) for r in readers if line not in _flat(r)]
    assert not missing, f"`{line}` is read by {missing}, which no longer name it"


def test_each_report_opens_with_its_header_and_is_posted_verbatim():
    """check_review_coverage.sh matches the header with `startswith`, so it
    has to be the comment's first line. That holds only while each reviewer
    is told to start its report with the H1, and pr-review posts it verbatim
    with its own line inserted under the H1, not above it."""
    for agent in (QUALITY_AGENT, SECURITY_AGENT):
        assert "starting with the H1 line" in _flat(agent), _rel(agent)
    assert "verbatim, with one line inserted directly under the H1" in _flat(PR_REVIEW)
    script = COVERAGE.read_text()
    for header in ("# Code quality review", "# Security review verdict"):
        assert f'startswith("{header}")' in script
    assert 'marker="Reviewed head: ${head_sha}"' in script


def test_reviewers_hold_the_build_bar_and_a_changed_suppliers_line_settles_nothing():
    """Both reviewers read the trust boundary from the project's
    `**Who supplies the inputs:**` line, raise no finding that needs a
    supplier it rules out, name what it kept out in the Summary, and keep
    their fail-safe default when the line is absent or does not settle it.
    The quality reviewer holds the builder's bar: no second guard behind a
    refusal the entry point makes, no input that only goes round it.
    The line is read where the head can change it, so two layers keep a head
    from narrowing its own review: pr-review compares the bullet with the
    base's and says so in the spawn prompt, and a reviewer reviews a bullet
    the diff touches, or one the prompt flags, as if there were none. The
    security reviewer never lets the line excuse what is not an input."""
    line = "`**Who supplies the inputs:**`"
    quality, security = _flat(QUALITY_AGENT), _flat(SECURITY_AGENT)
    for text in (quality, security):
        assert line in text
        assert "needs a supplier" in text and "is not raised" in text
        assert "one Summary line names any it kept out." in text
        assert (
            "With no such line, or when the line does not settle it, when you "
            "cannot tell whether an input can arrive, assume it can." in text
        )
        assert (
            f"A diff that adds, removes or changes the {line} bullet, "
            "continuation lines included, or one your spawn prompt says differs "
            "from the base, is reviewed as if the project had no such line, and "
            "you say so" in text
        )
    assert "and you say so in one line of the Summary." in quality
    assert "and you say so under `## Needs broader manual review`." in security
    assert (
        "Short of a trust boundary, an input that arrives only round the "
        "documented entry point is not one the system receives, and a refusal "
        "the entry point makes (a validator, a schema, the caller's own check) "
        "needs no second guard or test behind it: its absence is no finding, "
        "its presence overbuilding." in quality
    )
    assert (
        "The line narrows inputs only: it never excuses a committed secret, a "
        "credential in a log, a workflow permission, a dependency, a committed "
        "permission grant, or what a `docs/weak-spots.md` row or an `AGENTS.md` "
        "domain rule requires." in security
    )
    assert (
        f"and, only when `AGENTS.md`'s {line} bullet, continuation lines "
        "included, differs in any way between `git show <base>:AGENTS.md` and "
        "the head's, the line \"the who-supplies-the-inputs line differs from "
        'the base". **Nothing else**' in _flat(PR_REVIEW)
    )


def test_the_coverage_workflow_runs_the_script_the_reviewer_ships():
    """A project adopts the two templates as a pair: the workflow lands in
    .github/workflows/ and runs the script from scripts/, under the name the
    reviewer ships it as. A renamed script strands the workflow."""
    workflow = (REVIEWER / "templates" / "review-coverage.yml").read_text()
    landed = f"scripts/{COVERAGE.name}"
    assert COVERAGE.is_file()
    assert f"[ ! -f {landed} ]" in workflow
    assert f'bash {landed} "$HEAD_SHA"' in workflow


def test_the_coverage_workflow_checks_the_branches_it_triggers_on():
    """`pull_request` filters by `branches`, but `issue_comment` fires for a
    comment on every PR, so the Resolve step's `case` repeats the list. A
    branch added to one and not the other is checked on push and not on
    comment, or the other way round."""
    workflow = (REVIEWER / "templates" / "review-coverage.yml").read_text()
    trigger = re.search(r"pull_request:\n\s+branches: \[([^\]]*)\]", workflow)
    assert trigger, "pull_request.branches is no longer a one-line list"
    branches = {b.strip().strip("'\"") for b in trigger.group(1).split(",")}
    case = re.search(r"case [^\n]*\.base\.ref[^\n]* in\n(.*?)\n\s*esac", workflow, re.S)
    assert case, "the Resolve step no longer has its .base.ref case"
    arms = re.findall(r"^\s*([^\s)][^)]*)\)\s*check=true", case.group(1), re.M)
    assert len(arms) == 1, "expected one `<branches>) check=true ;;` arm"
    assert {a.strip().strip("'\"") for a in arms[0].split("|")} == branches


@pytest.mark.skipif(
    subprocess.run(["which", "jq"], capture_output=True).returncode != 0,
    reason="jq is not installed",
)
def test_a_not_reviewed_line_keeps_a_report_counting_for_coverage(tmp_path: Path):
    """pr-review inserts `Not reviewed: <paths>` under `Reviewed by:` when a
    path was withheld. The coverage check must still find both reports."""
    head = "a" * 40
    lines = f"Reviewed head: {head}\nReviewed by: x\nNot reviewed: dist/a.js, logo.png"
    comments = [
        {"body": f"# Code quality review\n{lines}\n\n## Blocking issues\nNone."},
        {"body": f"# Security review verdict\n{lines}\n\nVerdict: PASS"},
    ]
    assert "Not reviewed: <paths>" in PR_REVIEW.read_text()
    file = tmp_path / "comments.json"
    file.write_text(json.dumps(comments))
    run = subprocess.run(
        ["bash", str(COVERAGE), head, str(file)], capture_output=True, text=True
    )
    assert run.returncode == 0, run.stderr
    file.write_text(json.dumps(comments[:1]))
    run = subprocess.run(
        ["bash", str(COVERAGE), head, str(file)], capture_output=True, text=True
    )
    assert run.returncode == 1, "one half alone must still fail"


# --- 6. a team's roles, dependencies and tiers agree ---------------------------

# A team routes work to roles by name (README, "Roles and teams"): its one
# skill spawns each role's agent, or runs one of the role's skills by name in
# its own session where the agent would need to nest (the reviewer's starts
# subagents of its own), its plugin.json declares the roles as
# `dependencies` so that installing the team installs them, and it names the
# tier each spawn runs at. Three names for the same plan, and nothing at run
# time checks that they agree: a role spawned but not declared is missing
# from a fresh install, one declared but never spawned is dead weight, and a
# tier that is not in the table leaves the model to guess. So they are held
# together here.
#
# The roles a team spawns are read with section 3's agent phrasings (the
# `x` (sub)agent, Spawn `x`, subagent_type `x`). `role:agent` is the agent
# `agent` of the role `role`, which a team writes as `<role>:<role>`; a bare
# `x` is taken as `x:x`, since a role's agent is named after it. Agents in
# EXTERNAL_AGENTS are built in, not roles, and are left out.
#
# A team may also depend on another team (test_roles.py allows it), which has
# no agent to spawn: its skill is run instead. So a dependency whose category
# is `team` is held to being named with its plugin, in section 3's skill or
# command phrasings: the `crew:run` skill, or `/crew:run`. That the skill
# exists is section 3's check. A dependency that is neither a role nor a team
# is test_roles.py's to fail, and is left alone here.
#
# The tiers a team names are read in these phrasings, the ones the shipped
# orchestrators use (the programming team's `run` and the reviewer's
# `pr-review`), in any case and across a line break as prose wraps:
#
#   **Tier:** coding (floor scoped)       the skill's own tier, and its floor
#   (floor scoped, recommended everyday   a floor and a recommendation
#   the quality-review tier's             the <tier> tier
#   the planning recommendation           the <tier> recommendation
#   on the fix-review model               on the <tier> model
#   the frontier capability               the <capability> capability
#
# A tier is one word, hyphenated or not, or "<word> review", as the table's
# rows are; a hyphen and a space are the same (`quality-review` is the
# `quality review` row). A name must be a row of the Tier table or of the
# Providers table in the shipped models reference. A tier written any other
# way is not seen.

# Words that fill a tier phrasing's slot without naming a tier, with the
# reason. Anything else in a slot must be in the models table.
NOT_TIERS = {
    "next": "the next capability down, which the Fallback rule spawns on",
    "recommended": "a tier's recommended capability, whichever that is",
    "same": "the same tier as one just named",
    "build": "a chunk file's `Build model:`, which the planner picks per chunk",
}

_TIER_WORD = r"[a-z]+(?:-[a-z]+)*"
_TIER = rf"{_TIER_WORD}(?:\s+review)?"
TIER_PHRASES = (
    re.compile(r"\*\*Tier:\*\*\s+`?([a-z][a-z -]*?)`?\s*(?=[(,.;:—]|$)", re.M | re.I),
    re.compile(rf"\(floor\s+`?({_TIER_WORD})`?", re.I),
    re.compile(
        rf"\(floor\s+`?{_TIER_WORD}`?,\s+recommended\s+`?({_TIER_WORD})`?", re.I
    ),
    re.compile(rf"\bthe\s+({_TIER})\s+tier\b", re.I),
    re.compile(rf"\bthe\s+({_TIER})\s+recommendation\b", re.I),
    re.compile(rf"\bon\s+the\s+({_TIER})\s+model\b", re.I),
    re.compile(rf"\bthe\s+({_TIER_WORD})\s+capability\b", re.I),
)

STAMP = REPO / "scripts" / "stamp_models.py"


def _tier_key(name: str) -> str:
    """How a tier name is compared: lowercase, a hyphen read as a space."""
    return " ".join(name.lower().replace("-", " ").split())


@functools.cache
def _table_names() -> tuple[str, ...]:
    """The tiers and capabilities of the shipped models table, read by the
    release step's own reader, which refuses a table that breaks its rules."""
    spec = importlib.util.spec_from_file_location("_structure_stamp_models", STAMP)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    _, table = module.read_table()
    return tuple(_tier_key(n) for n in (*table.tiers, *table.providers))


def _tiers_named(text: str) -> list[str]:
    """Every tier the text names in the phrasings above, as written but on
    one line and lowercase, each once, in the order of the phrasings."""
    found: dict[str, None] = {}
    for phrase in TIER_PHRASES:
        for name in phrase.findall(text):
            name = " ".join(name.lower().split())
            if _tier_key(name) not in NOT_TIERS:
                found[name] = None
    return list(found)


def _plugins_run(text: str) -> set[str]:
    """The plugins whose skills the text names with their plugin, in section
    3's phrasings: the `p:s` skill, or `/p:s`."""
    named = {
        n.partition(":")[0]
        for group in SKILL_PROSE_RE.findall(text)
        for n in _names(group)
        if ":" in n
    }
    return named | {plugin for plugin, _ in QUALIFIED_RE.findall(text)}


def team_routing_problems(
    skills: Sequence[Path],
    manifest: dict,
    agents_by_plugin: Mapping[str, frozenset[str]],
    categories: Mapping[str, str | None],
    table: Collection[str],
) -> list[str]:
    """Where a team's skill files, its parsed plugin.json and the models
    table disagree; empty when they agree. ``categories`` is each plugin's
    marketplace `category`; ``table`` holds the tier and capability names as
    `_tier_key` writes them."""
    text = "\n".join(p.read_text(encoding="utf-8") for p in skills)
    problems: list[str] = []

    spawned: set[str] = set()
    found: dict[str, str] = {}  # each role whose agent exists: the first ref
    for ref in dict.fromkeys(_agents_named(text)):
        if ref in EXTERNAL_AGENTS:
            continue
        role, _, agent = ref.rpartition(":")
        bare = not role
        role = role or agent
        spawned.add(role)
        if agent in agents_by_plugin.get(role, frozenset()):
            found.setdefault(role, ref)
            continue
        read_as = f", read as `{role}:{agent}`" if bare else ""
        problem = (
            f"spawns `{ref}`{read_as}, but there is no plugins/{role}/agents/{agent}.md"
        )
        # A bare name that is another plugin's agent: say whose, since the
        # `x:x` reading above is not what the author meant.
        owners = sorted(p for p, a in agents_by_plugin.items() if agent in a)
        if bare and owners:
            problem += f"; `{agent}` is an agent of " + ", ".join(
                f"`{owner}`" for owner in owners
            )
        problems.append(problem)

    declared = dict.fromkeys(name for name, _ in _dependencies(manifest))
    problems += [
        f"spawns `{ref}`, but `dependencies` in plugin.json does not declare `{role}`"
        for role, ref in found.items()
        if role not in declared
    ]
    run = _plugins_run(text)
    problems += [
        f"declares the role `{dep}` in `dependencies`, but its skill never spawns "
        f"it or runs one of its skills by name"
        for dep in declared
        if categories.get(dep) == "role" and dep not in spawned | run
    ]
    problems += [
        f"declares the team `{dep}` in `dependencies`, but its skill never runs "
        f"one of its skills by name (the `{dep}:<skill>` skill, or `/{dep}:<skill>`)"
        for dep in declared
        if categories.get(dep) == "team" and dep not in run
    ]

    problems += [
        f"names the tier `{name}`, which is not in the models table "
        f"({', '.join(table)})"
        for name in _tiers_named(text)
        if _tier_key(name) not in table
    ]
    return problems


def test_there_is_a_team_to_check():
    """With no team listed, the test below would run on nothing and pytest
    would report it as skipped, which reads as a pass."""
    assert "programming-team" in _plugins_of("team")


@pytest.mark.parametrize("name", _plugins_of("team"))
def test_every_team_spawns_what_it_declares_at_tiers_the_table_has(name: str):
    skills = [p for p in _skill_files() if _parts(p)[:2] == ("plugins", name)]
    manifest = json.loads(
        (PLUGINS / name / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
    )
    problems = team_routing_problems(
        skills, manifest, _agents_by_plugin(), _categories(), _table_names()
    )
    assert not problems, f"plugins/{name}: " + "; ".join(problems)


def test_the_models_table_is_read():
    """Otherwise every tier would be unknown, or, read wrong, none would."""
    names = set(_table_names())
    assert {"planning", "quality review", "fix review", "frontier", "bulk"} <= names


@pytest.mark.parametrize(
    ("path", "tiers"),
    [
        (RUN, {"coding", "scoped", "planning", "fix-review"}),
        (PR_REVIEW, {"coding", "scoped", "quality-review", "security-review"}),
    ],
    ids=["run", "pr-review"],
)
def test_the_tier_scan_reads_the_shipped_orchestrators(path: Path, tiers: set[str]):
    """The first team's skill and the skill it runs in its own session: the
    scan has to see the tiers they name, and see nothing there that is not a
    tier."""
    named = _tiers_named(path.read_text())
    assert set(named) == tiers
    assert all(_tier_key(n) in _table_names() for n in named)


@pytest.mark.parametrize(
    ("text", "name"),
    [
        ("**Tier:** reviewing (floor scoped) — stop if", "reviewing"),
        ("**Tier:** the best one available", "the best one available"),
        ("**Tier:** coding (floor strong). You", "strong"),
        ("(floor scoped, recommended best — when", "best"),
        ("spawn it on the\n  quality-check tier's capability", "quality-check"),
        ("on the code review tier", "code review"),
        ("on the senior recommendation and effort", "senior"),
        ("Spawn a subagent on the big model", "big"),
        ("spawn it on the strongest capability", "strongest"),
    ],
)
def test_an_unknown_tier_is_caught(text: str, name: str):
    unknown = [n for n in _tiers_named(text) if _tier_key(n) not in _table_names()]
    assert unknown == [name]


@pytest.mark.parametrize(
    ("text", "names"),
    [
        (
            "**Tier:** fix-review (floor scoped, recommended everyday — disagreeing",
            ["fix-review", "scoped", "everyday"],
        ),
        ("**Tier:** Frontier, high effort", ["frontier"]),
        ("the security review tier's", ["security review"]),
        ("The Security-Review tier", ["security-review"]),
        ("on the Planning model", ["planning"]),
        ("(Floor Everyday)", ["everyday"]),
    ],
)
def test_a_known_tier_is_found_and_passes(text: str, names: list[str]):
    """The scan must find the tier, in any case, so that a pass means a
    name was checked against the table rather than that none was seen."""
    assert _tiers_named(text) == names
    assert all(_tier_key(n) in _table_names() for n in names)


@pytest.mark.parametrize(
    "text",
    [
        "spawn on the next capability down",
        "the recommended capability",
        "The Same tier as the planner",
        "`build` on the build model",
    ],
)
def test_a_word_that_is_not_a_tier_is_not_read_as_one(text: str):
    assert _tiers_named(text) == []


# The sample team below routes to two roles, `coder` and `checker`, in the
# phrasings a team will use. Each test breaks one thing and expects exactly
# the problem that names it.
SAMPLE_SKILL = """\
---
name: run
description: Route one change through the crew.
---

# Run

**Tier:** coding (floor scoped) — stop if this session is below it.

1. Spawn `coder:coder` on the coding recommendation and effort.
2. Spawn `checker:checker` on the quality-review tier's recommended
   capability; it sees only the diff.
3. A model the session cannot spawn falls back to the next capability down.
"""


def _write_sample(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def _sample_team(
    root: Path,
    dependencies: list,
    skill: str = SAMPLE_SKILL,
    roles: tuple[str, ...] = ("coder", "checker"),
) -> Path:
    """A team `crew` and its roles under ``root``, which stands for plugins/.
    Each role gets only what this check reads: its agent file."""
    for role in roles:
        _write_sample(
            root / role / "agents" / f"{role}.md", f"---\nname: {role}\n---\n"
        )
    team = root / "crew"
    _write_sample(
        team / ".claude-plugin" / "plugin.json",
        json.dumps({"name": "crew", "dependencies": dependencies}),
    )
    _write_sample(team / "skills" / "run" / "SKILL.md", skill)
    return team


def _sample_problems(team: Path, teams: tuple[str, ...] = ()) -> list[str]:
    """The check on the sample, with every plugin under ``root`` that has an
    agent taken as a role and each of ``teams`` as a team. ``tmp_path`` is
    not a git checkout, so here the files are found with glob."""
    agents: dict[str, set[str]] = {}
    for path in team.parent.glob("*/agents/*.md"):
        agents.setdefault(path.parent.parent.name, set()).add(path.stem)
    categories: dict[str, str | None] = dict.fromkeys(agents, "role")
    categories |= dict.fromkeys(teams, "team")
    return team_routing_problems(
        sorted(team.glob("skills/*/SKILL.md")),
        json.loads((team / ".claude-plugin" / "plugin.json").read_text()),
        {k: frozenset(v) for k, v in agents.items()},
        categories,
        _table_names(),
    )


def test_a_team_whose_skill_dependencies_and_tiers_agree_passes(tmp_path: Path):
    team = _sample_team(tmp_path, ["coder", "checker@axioma-skills"])
    assert _sample_problems(team) == []


@pytest.mark.parametrize(
    "spawn",
    [
        "Spawn `checker:checker`",
        "Spawn `checker`",
        "Hand the diff to the `checker:checker` subagent",
        "Use subagent_type: checker:checker",
    ],
)
def test_each_spawn_phrasing_counts(tmp_path: Path, spawn: str):
    skill = SAMPLE_SKILL.replace("Spawn `checker:checker`", spawn)
    team = _sample_team(tmp_path, ["coder", {"name": "checker"}], skill)
    assert _sample_problems(team) == []


def test_a_spawned_role_with_no_agent_file_fails(tmp_path: Path):
    skill = SAMPLE_SKILL.replace("`checker:checker`", "`checker:reviewer`")
    team = _sample_team(tmp_path, ["coder", "checker"], skill)
    assert _sample_problems(team) == [
        "spawns `checker:reviewer`, but there is no plugins/checker/agents/reviewer.md"
    ]


def test_a_bare_name_that_is_another_plugins_agent_says_whose(tmp_path: Path):
    """A bare `quality-reviewer` is read as a role of that name; the problem
    says so, and names the plugin the agent belongs to."""
    _write_sample(tmp_path / "workflow" / "agents" / "quality-reviewer.md", "x")
    skill = SAMPLE_SKILL.replace("`checker:checker`", "`quality-reviewer`")
    team = _sample_team(tmp_path, ["coder", "checker"], skill)
    assert _sample_problems(team) == [
        "spawns `quality-reviewer`, read as `quality-reviewer:quality-reviewer`, "
        "but there is no plugins/quality-reviewer/agents/quality-reviewer.md; "
        "`quality-reviewer` is an agent of `workflow`",
        "declares the role `checker` in `dependencies`, but its skill never spawns "
        "it or runs one of its skills by name",
    ]


def test_a_spawned_role_the_team_does_not_declare_fails(tmp_path: Path):
    team = _sample_team(tmp_path, ["coder"])
    assert _sample_problems(team) == [
        "spawns `checker:checker`, but `dependencies` in plugin.json does not "
        "declare `checker`"
    ]


def test_a_declared_role_the_team_never_spawns_fails(tmp_path: Path):
    team = _sample_team(
        tmp_path, ["coder", "checker", "scribe"], roles=("coder", "checker", "scribe")
    )
    assert _sample_problems(team) == [
        "declares the role `scribe` in `dependencies`, but its skill never spawns "
        "it or runs one of its skills by name"
    ]


def test_a_team_that_runs_a_roles_skill_in_its_own_session_passes(tmp_path: Path):
    """A role whose agent starts subagents of its own (the reviewer's) needs
    nesting; a team that must not depend on it runs the role's skill in its
    own session instead, which routes the work to that role just the same."""
    team = _sample_team(
        tmp_path,
        ["coder", "checker", "scribe"],
        SAMPLE_SKILL + "4. Run the `scribe:note` skill in this session.\n",
        roles=("coder", "checker", "scribe"),
    )
    assert _sample_problems(team) == []


@pytest.mark.parametrize(
    "line",
    [
        "4. Hand the merged change to the `shipping:ship` skill.\n",
        "4. Then run `/shipping:ship` on the merged change.\n",
    ],
)
def test_a_team_that_runs_a_team_it_declares_passes(tmp_path: Path, line: str):
    """A team has no agent to spawn, so a team dependency is held to having
    one of its skills named with its plugin instead."""
    team = _sample_team(tmp_path, ["coder", "checker", "shipping"], SAMPLE_SKILL + line)
    assert _sample_problems(team, teams=("shipping",)) == []


def test_a_declared_team_the_skill_never_runs_fails(tmp_path: Path):
    team = _sample_team(tmp_path, ["coder", "checker", "shipping"])
    assert _sample_problems(team, teams=("shipping",)) == [
        "declares the team `shipping` in `dependencies`, but its skill never runs "
        "one of its skills by name (the `shipping:<skill>` skill, or "
        "`/shipping:<skill>`)"
    ]


def test_a_tier_the_table_does_not_have_fails(tmp_path: Path):
    skill = SAMPLE_SKILL.replace(
        "the coding recommendation", "the senior recommendation"
    )
    team = _sample_team(tmp_path, ["coder", "checker"], skill)
    assert _sample_problems(team) == [
        "names the tier `senior`, which is not in the models table "
        f"({', '.join(_table_names())})"
    ]


@pytest.mark.parametrize(
    "line",
    [
        "4. Never spawn `scribe:scribe`: it starts agents of its own.\n",
        "4. This team never spawns `scribe:scribe`, which starts its own.\n",
    ],
)
def test_a_spawn_the_skill_forbids_is_not_a_spawn(tmp_path: Path, line: str):
    """A team may name a role's agent only to say it is never spawned. That
    is no use of the role: an undeclared one needs no declaring, and a
    declared one is still dead weight."""
    roles = ("coder", "checker", "scribe")
    team = _sample_team(tmp_path, ["coder", "checker"], SAMPLE_SKILL + line, roles)
    assert _sample_problems(team) == []
    team = _sample_team(
        tmp_path, ["coder", "checker", "scribe"], SAMPLE_SKILL + line, roles
    )
    assert _sample_problems(team) == [
        "declares the role `scribe` in `dependencies`, but its skill never spawns "
        "it or runs one of its skills by name"
    ]


@pytest.mark.parametrize(
    "line",
    [
        "4. Never push twice. Spawn `scribe:scribe` to note it.\n",
        "4. Never push twice, then spawn `scribe:scribe` to note it.\n",
        "4. If CI never starts, spawn `scribe:scribe` to note it.\n",
    ],
)
def test_a_never_that_is_not_about_the_spawn_does_not_hide_it(
    tmp_path: Path, line: str
):
    """Only "never" directly before the verb forbids the spawn."""
    team = _sample_team(
        tmp_path,
        ["coder", "checker"],
        SAMPLE_SKILL + line,
        ("coder", "checker", "scribe"),
    )
    assert _sample_problems(team) == [
        "spawns `scribe:scribe`, but `dependencies` in plugin.json does not "
        "declare `scribe`"
    ]


def test_a_built_in_agent_is_not_a_role(tmp_path: Path):
    """`general-purpose` is Claude Code's, so there is nothing to declare."""
    skill = SAMPLE_SKILL + "4. Spawn `general-purpose` to tidy up.\n"
    team = _sample_team(tmp_path, ["coder", "checker"], skill)
    assert _sample_problems(team) == []


# --- 7. GitHub calls go through REST -------------------------------------------

# `gh pr …`, `gh issue …`, `gh repo …` and `gh api graphql` go through GraphQL,
# which a Claude Code cloud session refuses. Caught as a command line (`gh pr`)
# or as the argument list a script passes to subprocess (`"gh", "pr"`,
# `"gh", "api", "graphql"`), with any whitespace between the words.
GRAPHQL_GH_RE = re.compile(
    r"""\bgh\s+(?:pr|issue|repo|api\s+graphql)\b"""
    r"""|["']gh["'],\s*(?:["'](?:pr|issue|repo)["']|["']api["'],\s*["']graphql["'])"""
)


def _shipped_text_files() -> list[Path]:
    return [*_tracked("plugins/*"), REPO / "README.md"]


@pytest.mark.parametrize("path", _shipped_text_files(), ids=_rel)
def test_no_shipped_file_names_a_graphql_gh_command(path: Path):
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return
    found = sorted({m.group(0) for m in GRAPHQL_GH_RE.finditer(text)})
    assert not found, (
        f"{_rel(path)} names {found}: spell the call as `gh api` REST "
        "(`gh api repos/<owner>/<repo>/pulls…`), which a cloud session allows"
    )


@pytest.mark.parametrize(
    "text",
    [
        "`gh pr create --body-file x`",
        "(`gh issue view 3`)",
        'gh repo view "$(git remote get-url origin)"',
        'cmd = ["gh", "pr", "view"]',
        "gh api graphql -f query=x",
        'cmd = ["gh", "api", "graphql"]',
    ],
)
def test_the_graphql_gh_scan_finds_the_commands(text: str):
    assert GRAPHQL_GH_RE.search(text)


@pytest.mark.parametrize(
    "text",
    [
        "`gh api repos/o/r/pulls -F body=@f`",
        'cmd = ["gh", "api", "-X", "GET"]',
        "gh api repos/o/r/graphs",
        "the gh program, a PR",
    ],
)
def test_the_graphql_gh_scan_passes_rest_calls(text: str):
    assert not GRAPHQL_GH_RE.search(text)
