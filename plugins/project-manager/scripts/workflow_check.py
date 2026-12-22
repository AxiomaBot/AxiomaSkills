#!/usr/bin/env python3
"""Verify a project against the per-feature workflow layout.

The `check` skill (`skills/check/SKILL.md`, in the `project-manager`
plugin) runs this instead of reading the layout by prompt, and `setup` runs
it last: every rule below is a fact about files that a skill downstream
depends on, and a prompt that re-derives them drifts.

What is checked, in order:

* the layout -- ``roadmap.md``, ``AGENTS.md``, ``docs/features/``,
  ``docs/weak-spots.md``, ``docs/retros/``;
* balanced code fences in every file parsed below, since an unclosed one
  hides every heading after it;
* the sections the skills read -- ``AGENTS.md`` → Domain rules for code
  review, Release model, Weak spots. ``## Commands`` and ``## Models`` are
  optional there: without them a skill finds the commands in the repo and
  uses the plugin's shipped ``reference/models.md``. A ``CLAUDE.md`` that
  holds either section while ``AGENTS.md`` does not is a finding: it was
  never moved, and no skill reads it there;
* a project's own ``AGENTS.md`` → ``## Models``, when it has one -- a
  ``Tier`` table with one row per tier, every floor and recommendation a
  capability in ``CAPABILITIES``, no recommendation below its floor, and an
  ``Effort`` column whose every cell is a level in ``EFFORTS``; a
  ``Capability`` table with one row per capability, at least one provider
  column, and no model mapped to two capabilities. Either table may be left
  out, and the shipped one applies;
* ``roadmap.md`` -- a ``## Direction`` section, and no ``## Features``,
  ``## Done`` or ``## Backlog`` section: the work items are GitHub issues,
  and a second index in a file is one that drifts;
* the plan in GitHub issues, read through ``plan_issues.py`` beside this
  script (its docstring has the conventions). Every feature issue is titled
  ``Feature: <slug>`` and carries a valid status, no two share a slug; a
  feature at ``planned`` or later has a folder, an earlier one has none, and
  every folder has a feature issue whose status agrees with the file (a
  closed issue is ``done``). An issue reads ``building`` or ``built`` from
  its closed chunk issues, never from a label, so on a chunk's own branch
  the file is one merge ahead: it may hold the status the issue will read
  once the open chunk issues whose boxes this checkout ticks have closed.
  The "blocked by" links between features form no cycle. While a feature is
  ``planned``, ``building`` or ``built``, every
  chunk heading whose task boxes are not all ticked has a chunk issue under
  the feature, none of its chunk issues is still a ``candidate``, and every
  open one names a chunk the file has a heading for. A ``done`` feature has
  no open chunk issue;
* every ``docs/features/<slug>/feature.md`` -- frontmatter ``status`` (one a
  feature folder can hold: ``planned`` and later), ``depends-on``,
  ``dark-ship``, ``checkpoint``; a ``## Chunks`` section with
  ``### <n> — <name>`` headings; a ``## Test checkpoint`` section; a
  ``manual_tests.md`` beside it once the feature is ``building``;
* every ``depends-on`` entry names ``<feature>/<chunk>`` where both exist;
* every ``chunks/<n>-<slug>.md`` names a chunk ``feature.md`` has a heading
  for, and carries the ``Build model:`` line ``/programmer:build`` refuses to
  start without;
* every ``dark-ship`` line names a server-side enforcement point, as a
  backticked reference shaped like code (a path, a dotted or underscored
  identifier, a call) that is not a template, stylesheet or script -- free
  prose, backticked prose and UI-only references are rejected. This checks
  the shape of the claim, not that the gate it names holds;
* ``docs/weak-spots.md`` -- the five columns present, every row carrying all
  five, at most 30 rows.

Two more lines are **notes**, not findings. A project with no
``review-coverage`` job in ``.github/workflows/``: until it adopts the one
the ``reviewer`` plugin ships, nothing marks a head that nobody reviewed. The
job is another plugin's template, which a project may adopt or not, so its
absence never fails the check; the note says what to copy, and from where.
And a ``## Domain rules for code review`` section with no
``- **Who supplies the inputs:**`` bullet: the reviewers, ``plan`` and
``build`` read what a trust boundary is from it, and without it they assume
any input can arrive. A project set up before the line existed is not
broken, so this is one line to add, never a failure.

A file that cannot be *read* is itself a finding rather than a traceback.
Directory traversal is not wrapped: an unreadable ``docs/features/`` still
raises, which is a broken checkout rather than a layout problem.

Exit status is 0 when nothing fails, 1 otherwise; a note does not change
it. Each finding or note is one line, ``<file>: <what>``, so the output can be
quoted verbatim; the notes come after the findings, and the last line counts
both.

Usage::

    python scripts/workflow_check.py [--root <repo>]
        [--issues <snapshot.json> | --offline]

The issues are read from GitHub with ``gh api``. ``--issues`` reads a
snapshot written by ``plan_issues.py show --out`` instead. ``--offline``
skips every rule that needs the issues and says so on its last line; without
it, issues that cannot be read are a finding, never a silent pass.
"""

from __future__ import annotations

import argparse
import fnmatch
import importlib.util
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

STATUSES = ("idea", "outlined", "planned", "building", "built", "done")
"""Feature status values, in order (``reference/issues.md``)."""

FOLDER_STATUSES = STATUSES[2:]
"""Statuses at which ``docs/features/<slug>/`` must exist."""

CAPABILITIES = ("bulk", "scoped", "everyday", "frontier")
"""Model capabilities, weakest first (``reference/models.md``).

A floor or a recommendation names one of these, never a provider's model: the
``Capability`` table is the one place a capability becomes a model, so the
same project table holds on any harness."""

TIERS = ("planning", "coding", "fix-review", "quality review", "security review")
"""The rows the ``## Models`` table must carry, one per skill tier."""

MODEL_COLUMNS = ("Floor", "Recommended", "Effort")
"""The ``## Models`` columns the skills read, found by header name."""

EFFORTS = ("low", "medium", "high", "xhigh", "max")
"""The reasoning-effort levels a skill may pass to a spawned agent."""

WEAK_SPOT_CAP = 30
WEAK_SPOT_COLUMNS = ("Class", "Tag", "What to check", "Added", "Last fired")

REQUIRED_PATHS = (
    "roadmap.md",
    "AGENTS.md",
    "docs/features",
    "docs/weak-spots.md",
    "docs/retros",
)

AGENTS_SECTIONS = ("Domain rules for code review", "Release model", "Weak spots")
MOVED_FROM_CLAUDE = ("Commands", "Models")
"""Sections the skills once read from ``CLAUDE.md`` and now read from
``AGENTS.md``, the file other harnesses read too."""
UNMAPPED = ("", "—", "-")
"""A ``Capability`` table cell that maps the capability to no model."""
ROADMAP_SECTIONS = ("Direction",)
ROADMAP_MOVED = ("Features", "Done", "Backlog")
"""Sections that were the plan before it moved to GitHub issues."""
IN_FLIGHT = FOLDER_STATUSES[:-1]
"""Statuses at which a feature's unbuilt chunks each need a chunk issue."""
ANY_BOX = re.compile(r"^\s*- \[([ xX])\]", re.M)
FEATURE_SECTIONS = ("Chunks", "Test checkpoint")
FRONTMATTER_KEYS = ("status", "depends-on", "dark-ship", "checkpoint")

UI_ONLY_PATTERNS = ("*.html", "*templates/*", "*.jinja", "*.jinja2", "*.css", "*.js")
"""A backticked reference matching one of these is UI concealment, not a gate."""
CODE_REFERENCE = re.compile(r"^\w+([./_]\w+)+$|^\w+\(\)$")
"""What a backticked reference must look like to count as an enforcement point.

A column, path, module or function carries a separator and no whitespace:
``accounts.feature_enabled``, ``shared/services/gate.py``, ``is_feature_enabled``.
Backticks around prose do not -- ``the page is `hidden` from the menu`` would
otherwise satisfy the check on the word ``hidden`` alone, which is the UI
concealment the rule exists to reject. Alphanumerics are required on both
sides of every separator, so an abbreviation like ``e.g.`` does not qualify
either."""
FEATURE_BRANCH = "feature branch"
"""The one accepted non-gate value: the feature cannot ship dark."""

HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
CHUNK_HEADING = re.compile(r"^###\s+(\S+)\s+[—-]+\s+\S")
DEPENDS_ENTRY = re.compile(r"^([A-Za-z0-9][\w.-]*)/(\S+)")
BACKTICKED = re.compile(r"`([^`]+)`")
BUILD_MODEL = re.compile(r"^Build model:\s*\S", re.M)
"""The closing line ``/programmer:plan`` writes and ``/programmer:build``
refuses to start without."""


class MalformedFrontmatter(Exception):
    """A frontmatter block with one unparseable line.

    Distinct from "no frontmatter" so the finding names the offending line:
    reporting a one-character typo as a missing block, plus one finding per
    key it could not read, points the reader away from the actual edit.
    """

    def __init__(self, line: str) -> None:
        super().__init__(line)
        self.line = line


@dataclass
class Report:
    """Findings, one line each, in the order they were found.

    A finding is recorded once. Several checks legitimately read the same
    file -- ``AGENTS.md`` is read by the fence, section and model checks --
    so without this an unreadable one would be reported three times and the
    summary would count three findings for a single cause.
    """

    findings: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    """What the project lacks that is not a layout rule: reported, never a
    failure."""

    def fail(self, path: str, what: str) -> None:
        finding = f"{path}: {what}"
        if finding not in self.findings:
            self.findings.append(finding)

    def note(self, path: str, what: str) -> None:
        note = f"{path}: note: {what}"
        if note not in self.notes:
            self.notes.append(note)

    @property
    def ok(self) -> bool:
        return not self.findings


def read_text(path: Path, rel: str, report: Report) -> str | None:
    """Read a file, turning one that cannot be read into a finding.

    Every check parses text, so letting a decode or IO error escape would
    abort the whole run with a traceback instead of the ``<file>: <what>``
    line this script promises -- and because the live repo is a pytest
    fixture, that surfaces as an opaque test error rather than something a
    reader can act on. ``None`` means "reported, skip this file".
    """
    try:
        return path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError) as error:
        report.fail(rel, f"cannot be read ({type(error).__name__})")
        return None


def sections(text: str, level: int) -> dict[str, str]:
    """Map each heading at ``level`` (lower-cased) to the text under it."""
    found: dict[str, str] = {}
    current: str | None = None
    body: list[str] = []
    open_marker: str | None = None
    for line in text.splitlines():
        marker = _fence_marker(line)
        if marker is not None:
            if open_marker is None:
                open_marker = marker
            elif marker == open_marker:
                open_marker = None
        match = None if open_marker is not None else HEADING.match(line)
        if match and len(match.group(1)) <= level:
            if current is not None:
                found[current] = "\n".join(body)
            current = match.group(2).lower() if len(match.group(1)) == level else None
            body = []
            continue
        body.append(line)
    if current is not None:
        found[current] = "\n".join(body)
    return found


def has_section(text: str, level: int, title: str) -> bool:
    return title.lower() in sections(text, level)


def _fence_marker(line: str) -> str | None:
    """The fence character run that opens or closes a block, if this is one."""
    stripped = line.lstrip()
    for marker in ("```", "~~~"):
        if stripped.startswith(marker):
            return marker
    return None


def fences_balanced(text: str) -> bool:
    """False if a code fence is opened and never closed.

    A fence closes only on its own marker, so a ``~~~`` block quoting a
    ``` example -- which these prompt files do -- is balanced, not an
    imbalance. Counting fence lines by parity reported those as broken, and
    since the live repo is a test fixture that would have failed the suite on
    an unrelated docs edit.

    :func:`sections` treats everything after an unclosed fence as fenced, so
    every heading past it disappears and the file quietly passes checks that
    should have run. A silent pass on a malformed file is the worst thing
    this script can do, so a real imbalance is a finding.
    """
    open_marker: str | None = None
    for line in text.splitlines():
        marker = _fence_marker(line)
        if marker is None:
            continue
        if open_marker is None:
            open_marker = marker
        elif marker == open_marker:
            open_marker = None
    return open_marker is None


def frontmatter(text: str) -> dict[str, str] | None:
    """Return the top-level keys of a YAML frontmatter block, or None.

    Only the shape the skills write is parsed: ``key: value`` lines and
    ``key:`` followed by ``- item`` lines (joined with newlines), with blank
    lines and ``#`` comments ignored. A block that does not open and close
    with ``---`` is "no frontmatter", and so is one holding a line that is
    none of those.

    Two failure shapes, because they have different fixes. A line carrying a
    colon but an unusable key (``dark ship: x``) is a typo in real
    frontmatter, and raises :class:`MalformedFrontmatter` naming it. A line
    with no colon at all means the block was never frontmatter, or never
    closed and this is body prose -- that is "no frontmatter", reported as
    ``None``, and must not be described as a broken key.
    """
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        return None
    try:
        end = next(i for i, line in enumerate(lines[1:], 1) if line.strip() == "---")
    except StopIteration:
        return None
    keys: dict[str, str] = {}
    current: str | None = None
    for line in lines[1:end]:
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if line.startswith((" ", "\t")) or line.lstrip().startswith("- "):
            if current is not None:
                item = line.strip()
                item = item[2:] if item.startswith("- ") else item
                keys[current] = f"{keys[current]}\n{item}".strip()
            continue
        key, sep, value = line.partition(":")
        if not sep:
            return None
        if not key.strip() or " " in key.strip():
            raise MalformedFrontmatter(line.strip())
        current = key.strip()
        keys[current] = value.strip()
    return keys


def list_items(value: str) -> list[str]:
    """Split a frontmatter list value into its entries (``[]`` is empty)."""
    stripped = value.strip()
    if stripped in ("", "[]"):
        return []
    if stripped.startswith("[") and stripped.endswith("]"):
        return [item.strip().strip("'\"") for item in stripped[1:-1].split(",")]
    return [line.strip().strip("'\"") for line in stripped.splitlines() if line.strip()]


def chunk_numbers(feature_text: str) -> list[str]:
    """The ``<n>`` of every ``### <n> — <name>`` heading under ``## Chunks``."""
    chunks = sections(feature_text, 2).get("chunks", "")
    numbers = []
    for line in chunks.splitlines():
        match = CHUNK_HEADING.match(line)
        if match:
            numbers.append(match.group(1))
    return numbers


def dark_ship_ok(value: str) -> bool:
    """True if a dark-ship line names something enforceable outside the UI.

    The line must carry at least one backticked reference that both looks
    like code (:data:`CODE_REFERENCE`) and is not a template, stylesheet or
    script path -- a column, a function, a service module. Free prose is
    rejected outright, however server-side it sounds: "the page is not linked
    anywhere" reads like a gate and is exactly the UI concealment
    ``AGENTS.md`` -> Release model forbids, and no wording test can tell the
    two apart. Backticks alone do not make prose a reference, which is why
    the shape test is on the reference and not merely on its presence.
    ``feature branch`` is the one accepted non-gate value, for a feature that
    genuinely cannot ship dark.

    This is a shape check on the *claim*, not on the code: it cannot confirm
    the named gate exists, is reached on every path, or defaults off. A
    passing line is a reviewable claim, not a verified control.
    """
    text = value.strip().strip("'\"")
    if not text:
        return False
    if text.lower() == FEATURE_BRANCH:
        return True
    return any(
        CODE_REFERENCE.match(ref)
        and not any(fnmatch.fnmatch(ref, pattern) for pattern in UI_ONLY_PATTERNS)
        for ref in BACKTICKED.findall(text)
    )


def check_layout(root: Path, report: Report) -> None:
    for rel in REQUIRED_PATHS:
        if not (root / rel).exists():
            report.fail(rel, "missing")


def check_fences(root: Path, report: Report) -> None:
    """Every markdown file the other checks parse must close its fences."""
    paths = ["roadmap.md", "AGENTS.md", "CLAUDE.md", "docs/weak-spots.md"]
    features = root / "docs" / "features"
    if features.is_dir():
        paths += [
            f"docs/features/{folder.name}/feature.md"
            for folder in sorted(features.iterdir())
            if folder.is_dir() and (folder / "feature.md").exists()
        ]
    for rel in paths:
        path = root / rel
        if not path.exists():
            continue
        text = read_text(path, rel, report)
        if text is not None and not fences_balanced(text):
            report.fail(rel, "a code fence is opened and never closed")


SUPPLIERS_LINE = re.compile(
    r"^[ \t]*[-*][ \t]+\*\*Who supplies the inputs(?::\*\*|\*\*:)", re.I
)
"""The domain-rules bullet that says who supplies the project's inputs: a
``-`` or ``*`` bullet, indented or not, the colon inside the bold or after it."""


def has_suppliers_line(section: str) -> bool:
    """Whether ``section`` holds the bullet outside a fenced code block."""
    open_marker: str | None = None
    for line in section.splitlines():
        marker = _fence_marker(line)
        if marker is not None:
            if open_marker is None:
                open_marker = marker
            elif marker == open_marker:
                open_marker = None
        elif open_marker is None and SUPPLIERS_LINE.match(line):
            return True
    return False


SUPPLIERS_NOTE = (
    "`## Domain rules for code review` has no `- **Who supplies the inputs:**` "
    "line, so the reviewers, plan and build treat any input as able to arrive. "
    "Add one, as templates/agents-sections.md shows"
)


def check_sections(root: Path, report: Report) -> None:
    agents: str | None = None
    path = root / "AGENTS.md"
    if path.exists():
        agents = read_text(path, "AGENTS.md", report)
        if agents is not None:
            for title in AGENTS_SECTIONS:
                if not has_section(agents, 2, title):
                    report.fail("AGENTS.md", f"missing section `## {title}`")
            rules = sections(agents, 2).get(AGENTS_SECTIONS[0].lower())
            if rules is not None and not has_suppliers_line(rules):
                report.note("AGENTS.md", SUPPLIERS_NOTE)
    path = root / "CLAUDE.md"
    if path.exists():
        text = read_text(path, "CLAUDE.md", report)
        if text is not None:
            # Only a section that was never moved: once `AGENTS.md` has its
            # own, a `CLAUDE.md` heading of the same name is the project's
            # business (a list of slash commands, say), not a stale copy.
            for title in MOVED_FROM_CLAUDE:
                moved = agents is not None and has_section(agents, 2, title)
                if has_section(text, 2, title) and not moved:
                    report.fail(
                        "CLAUDE.md",
                        f"`## {title}` is read from `AGENTS.md` now; move it there",
                    )


@dataclass
class Models:
    """A ``## Models`` section as the skills read it.

    ``tiers`` maps each tier row to its (floor, recommended, effort) cells and
    ``providers`` maps each capability to ``{provider: model}``; either is
    ``None`` when the section has no such table. ``problems`` are the
    findings, worded to follow ``<file>: ``.
    """

    tiers: dict[str, tuple[str, str, str]] | None = None
    providers: dict[str, dict[str, str]] | None = None
    problems: list[str] = field(default_factory=list)


def _tables(section: str) -> list[list[list[str]]]:
    """Every pipe table outside a code fence: its rows of stripped cells,
    header first, the separator row dropped."""
    tables: list[list[list[str]]] = []
    current: list[list[str]] | None = None
    open_marker: str | None = None
    for line in section.splitlines():
        marker = _fence_marker(line)
        if marker is not None:
            if open_marker is None:
                open_marker = marker
            elif marker == open_marker:
                open_marker = None
        stripped = line.strip()
        fenced = open_marker is not None or marker is not None
        if fenced or not stripped.startswith("|"):
            current = None
            continue
        cells = [c.strip() for c in stripped.strip("|").split("|")]
        if all(set(c) <= {"-", ":", " "} for c in cells):
            continue
        if current is None:
            current = []
            tables.append(current)
        current.append(cells)
    return tables


def read_models(section: str) -> Models:
    """Read a ``## Models`` section and say what is wrong with it.

    Used here on a project's ``AGENTS.md``, and by this repo's tests and
    release step on the plugin's own ``reference/models.md``, so the shipped
    table is held to the same rules as a project's.
    """
    models = Models()
    for table in _tables(section):
        kind = table[0][0].lower()
        if kind == "tier" and models.tiers is None:
            models.tiers = _read_tiers(table, models.problems)
        elif kind == "capability" and models.providers is None:
            models.providers = _read_providers(table, models.problems)
    if models.tiers is None and models.providers is None:
        models.problems.append(
            "`## Models` has no table with a `Tier` or `Capability` header"
        )
    return models


def _read_tiers(
    table: list[list[str]], problems: list[str]
) -> dict[str, tuple[str, str, str]]:
    columns = {c.lower(): i for i, c in enumerate(table[0])}
    missing = [c for c in MODEL_COLUMNS if c.lower() not in columns]
    for column in missing:
        problems.append(f"`## Models` table has no `{column}` column")
    if missing:
        return {}
    rows: dict[str, tuple[str, str, str]] = {}
    for cells in table[1:]:
        tier = cells[0].strip("`").lower()
        if tier in TIERS:
            floor, recommended, effort = (
                cells[columns[c.lower()]].strip("`").lower()
                if columns[c.lower()] < len(cells)
                else ""
                for c in MODEL_COLUMNS
            )
            rows[tier] = (floor, recommended, effort)
    known = ", ".join(CAPABILITIES)
    for tier in TIERS:
        if tier not in rows:
            problems.append(f"`## Models` table has no `{tier}` row")
            continue
        floor, recommended, effort = rows[tier]
        for label, value in (("floor", floor), ("recommended", recommended)):
            if value not in CAPABILITIES:
                problems.append(
                    f"`{tier}` {label} `{value}` is not a capability ({known})"
                )
        if (
            floor in CAPABILITIES
            and recommended in CAPABILITIES
            and CAPABILITIES.index(recommended) < CAPABILITIES.index(floor)
        ):
            problems.append(f"`{tier}` recommends `{recommended}` below its floor")
        if effort not in EFFORTS:
            problems.append(
                f"`{tier}` effort `{effort}` is not one of {', '.join(EFFORTS)}"
            )
    return rows


def _read_providers(
    table: list[list[str]], problems: list[str]
) -> dict[str, dict[str, str]]:
    providers = table[0][1:]
    if not providers:
        problems.append("`## Models` Capability table names no provider")
    rows: dict[str, dict[str, str]] = {}
    for cells in table[1:]:
        capability = cells[0].strip("`").lower()
        if capability not in CAPABILITIES:
            problems.append(
                f"`## Models` Capability table has a `{cells[0]}` row, "
                f"which is not a capability ({', '.join(CAPABILITIES)})"
            )
            continue
        rows[capability] = {
            provider: (cells[i + 1].strip("`") if i + 1 < len(cells) else "")
            for i, provider in enumerate(providers)
        }
    for capability in CAPABILITIES:
        if capability not in rows:
            problems.append(f"`## Models` Capability table has no `{capability}` row")
    for provider in providers:
        seen: dict[str, str] = {}
        for capability in CAPABILITIES:
            model = rows.get(capability, {}).get(provider, "")
            if model in UNMAPPED:
                continue
            if model.lower() in seen:
                problems.append(
                    f"`{provider}` maps `{model}` to both `{seen[model.lower()]}` "
                    f"and `{capability}`"
                )
            else:
                seen[model.lower()] = capability
    return rows


def check_models(root: Path, report: Report) -> None:
    """A project's own ``## Models``, if it has one; the shipped table is
    held to the same rules by this repo's own tests."""
    path = root / "AGENTS.md"
    if not path.exists():
        return
    text = read_text(path, "AGENTS.md", report)
    if text is None:
        return
    section = sections(text, 2).get("models")
    if section is None:
        return
    for problem in read_models(section).problems:
        report.fail("AGENTS.md", problem)


def _load_plan_issues():
    """``plan_issues.py`` beside this script, loaded by path: the script is run
    as a file from the plugin, never installed as a package."""
    name = "_workflow_plan_issues"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).resolve().with_name("plan_issues.py")
    )
    if spec is None or spec.loader is None:
        raise ImportError(f"cannot load {name} beside {__file__}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def chunk_boxes_ticked(feature_text: str, number: str) -> bool:
    """True when chunk ``number`` has task boxes and every one is ticked."""
    body: list[str] = []
    inside = False
    for line in sections(feature_text, 2).get("chunks", "").splitlines():
        heading = CHUNK_HEADING.match(line)
        if heading:
            inside = heading.group(1) == number
            continue
        if inside:
            body.append(line)
    boxes = ANY_BOX.findall("\n".join(body))
    return bool(boxes) and all(box in "xX" for box in boxes)


def _cycle(graph: dict[str, list[str]]) -> list[str] | None:
    """One cycle in ``graph`` as ``[a, b, ..., a]``, or None."""
    state: dict[str, int] = {}
    path: list[str] = []

    def visit(node: str) -> list[str] | None:
        state[node] = 1
        path.append(node)
        for nxt in graph.get(node, []):
            if state.get(nxt) == 1:
                return [*path[path.index(nxt) :], nxt]
            if nxt not in state and (found := visit(nxt)):
                return found
        path.pop()
        state[node] = 2
        return None

    for node in graph:
        if node not in state and (found := visit(node)):
            return found
    return None


def check_roadmap(root: Path, report: Report) -> None:
    """``roadmap.md`` holds the direction, and no index of the work items."""
    path = root / "roadmap.md"
    if not path.exists():
        return
    text = read_text(path, "roadmap.md", report)
    if text is None:
        return
    for title in ROADMAP_SECTIONS:
        if not has_section(text, 2, title):
            report.fail("roadmap.md", f"missing section `## {title}`")
    for title in ROADMAP_MOVED:
        if has_section(text, 2, title):
            report.fail(
                "roadmap.md",
                f"still has a `## {title}` section; the work items are GitHub "
                "issues (`/project-manager:setup` migrates them)",
            )


def _ref(feature: dict) -> str:
    return f"issue #{feature.get('number')}"


def status_after_ticked(feature: dict, feature_text: str) -> str:
    """The status ``feature``'s issue will read once every open chunk issue
    whose boxes ``feature_text`` ticks has closed.

    A chunk's branch ticks its boxes and moves the file's status before the
    merge that closes the chunk's issue, so until then the file is ahead of
    the issue by exactly this much.
    """
    status = feature.get("status") or ""
    chunks = feature.get("chunks", [])
    landing = [
        chunk
        for chunk in chunks
        if chunk.get("state") == "open"
        and chunk_boxes_ticked(feature_text, chunk.get("id") or "")
    ]
    if status not in IN_FLIGHT or not landing:
        return status
    after = [{"state": "closed"} if chunk in landing else chunk for chunk in chunks]
    return _load_plan_issues().derived_status("planned", after)


def check_plan(root: Path, report: Report, plan: dict) -> dict[str, dict]:
    """Check the feature issues and return ``{slug: feature}`` for each."""
    statuses: dict[str, dict] = {}
    graph: dict[str, list[str]] = {}
    for feature in plan.get("features", []):
        ref, slug, status = _ref(feature), feature.get("slug"), feature.get("status")
        if not slug:
            report.fail(ref, f"title `{feature.get('title')}` is not `Feature: <slug>`")
            continue
        if slug in statuses:
            report.fail(ref, f"a second feature issue for `{slug}`")
            continue
        if status not in STATUSES:
            shown = f"unknown status `{status}`" if status else "no `status:` label"
            report.fail(ref, f"`{slug}` has {shown}")
            continue
        label = feature.get("label")
        if label in ("building", "built"):
            report.fail(
                ref,
                f"`{slug}` carries the label `status:{label}`; `{label}` is read "
                "from the chunk issues, so the label stays `status:planned`",
            )
        statuses[slug] = feature
        graph[slug] = [entry.split("/")[0] for entry in feature.get("after", [])]
        folder = root / "docs" / "features" / slug
        if status in FOLDER_STATUSES and not folder.is_dir():
            # A feature that closed before the project had folders (a migrated
            # legacy phase) is done with none, and that is its honest state.
            if status != "done":
                report.fail(ref, f"`{slug}` is `{status}` but has no folder")
        elif status not in FOLDER_STATUSES and folder.is_dir():
            report.fail(ref, f"`{slug}` is `{status}` but has a folder")
        check_chunk_issues(report, feature, folder / "feature.md")
    cycle = _cycle(graph)
    if cycle:
        loop = " → ".join(f"`{slug}`" for slug in cycle)
        report.fail("issues", f"blocked-by links between features form a cycle: {loop}")
    return statuses


def check_chunk_issues(report: Report, feature: dict, feature_md: Path) -> None:
    """A feature's chunk issues against the chunk headings of its file."""
    ref, slug, status = _ref(feature), feature["slug"], feature["status"]
    chunks = feature.get("chunks", [])
    if status == "done":
        for chunk in chunks:
            if chunk.get("state") == "open":
                report.fail(
                    ref, f"`{slug}` is done but chunk issue #{chunk['number']} is open"
                )
        return
    if status not in IN_FLIGHT or not feature_md.is_file():
        return
    try:
        text = feature_md.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return  # reported against the file itself by check_features
    numbers = chunk_numbers(text)
    by_id = {chunk.get("id"): chunk for chunk in chunks}
    for number in numbers:
        if number not in by_id and not chunk_boxes_ticked(text, number):
            report.fail(ref, f"`{slug}` chunk `{number}` has no chunk issue")
    for chunk in chunks:
        if chunk.get("candidate"):
            report.fail(
                ref,
                f"chunk issue #{chunk['number']} is still a `candidate` "
                f"while `{slug}` is `{status}`",
            )
        elif chunk.get("state") == "open" and chunk.get("id") not in numbers:
            report.fail(
                ref,
                f"chunk issue #{chunk['number']} names chunk `{chunk.get('id')}`, "
                "which feature.md has no heading for",
            )


def check_features(root: Path, report: Report, index: dict[str, dict] | None) -> None:
    """Every feature folder. ``index`` is ``{slug: feature}`` from the feature
    issues, or None when the issues were not read (``--offline``)."""
    features_dir = root / "docs" / "features"
    if not features_dir.is_dir():
        return
    folders = sorted(p for p in features_dir.iterdir() if p.is_dir())
    texts: dict[str, str] = {}
    unreadable: set[str] = set()
    for folder in folders:
        rel = f"docs/features/{folder.name}/feature.md"
        path = folder / "feature.md"
        if not path.exists():
            report.fail(rel, "missing")
            continue
        text = read_text(path, rel, report)
        if text is None:
            unreadable.add(folder.name)
        else:
            texts[folder.name] = text
    for slug, text in texts.items():
        rel = f"docs/features/{slug}/feature.md"
        # A frontmatter problem is reported once and then set aside: the body
        # and the chunk files are checked regardless. Bailing out here instead
        # would hide every other finding for this feature behind one typo, so
        # fixing the typo would surface a second wave on the next run -- the
        # silent skip this script's own docstring calls its worst failure.
        # Every key-dependent check below already degrades safely on ``{}``.
        readable = True
        try:
            meta = frontmatter(text)
        except MalformedFrontmatter as bad:
            report.fail(rel, f"frontmatter line is not `key: value`: `{bad.line}`")
            meta, readable = {}, False
        if meta is None:
            report.fail(rel, "no frontmatter block")
            meta = {}
        if readable:
            for key in FRONTMATTER_KEYS:
                if key not in meta:
                    report.fail(rel, f"frontmatter lacks `{key}`")
        status = meta.get("status", "")
        if "status" in meta and status not in FOLDER_STATUSES:
            report.fail(rel, f"status `{status}` is not one a feature folder can hold")
        if index is None:
            pass
        elif slug not in index:
            report.fail(rel, f"no feature issue is titled `Feature: {slug}`")
        elif "status" in meta and status not in (
            index[slug]["status"],
            status_after_ticked(index[slug], text),
        ):
            report.fail(
                rel,
                f"status `{status}` disagrees with its issue's "
                f"`{index[slug]['status']}`",
            )
        for title in FEATURE_SECTIONS:
            if not has_section(text, 2, title):
                report.fail(rel, f"missing section `## {title}`")
        if has_section(text, 2, "Chunks") and not chunk_numbers(text):
            report.fail(rel, "`## Chunks` has no `### <n> — <name>` heading")
        if (
            status in FOLDER_STATUSES[1:]
            and not (root / rel).with_name("manual_tests.md").exists()
        ):
            report.fail(
                f"docs/features/{slug}/manual_tests.md", f"missing while `{status}`"
            )
        if "dark-ship" in meta and not dark_ship_ok(meta["dark-ship"]):
            report.fail(rel, "`dark-ship` names no server-side enforcement point")
        check_chunks(report, text, features_dir / slug)
        for entry in list_items(meta.get("depends-on", "")):
            match = DEPENDS_ENTRY.match(entry)
            if not match:
                report.fail(rel, f"depends-on `{entry}` is not `<feature>/<chunk>`")
                continue
            dep_slug, dep_chunk = match.groups()
            if dep_slug in unreadable:
                # The folder is there; its feature.md just could not be read,
                # and that is already reported against the file itself. Saying
                # "no folder" here would send the reader to the wrong place.
                report.fail(
                    rel, f"depends-on `{entry}` names a feature that could not be read"
                )
            elif dep_slug not in texts:
                report.fail(rel, f"depends-on `{entry}` names a feature with no folder")
            elif dep_chunk not in chunk_numbers(texts[dep_slug]):
                report.fail(
                    rel, f"depends-on `{entry}` names a chunk that does not exist"
                )


def check_chunks(report: Report, feature_text: str, folder: Path) -> None:
    """Every chunk file names a real chunk and carries the line
    ``/programmer:build`` needs.

    ``/programmer:build`` stops on a chunk file with no ``Build model:`` line,
    and finds the file by the chunk number, so a mis-numbered file makes it
    plan the chunk again while a perfectly good plan sits beside it.
    """
    chunks_dir = folder / "chunks"
    if not chunks_dir.is_dir():
        return
    numbers = set(chunk_numbers(feature_text))
    for path in sorted(chunks_dir.glob("*.md")):
        rel = f"docs/features/{folder.name}/chunks/{path.name}"
        number = path.stem.split("-", 1)[0]
        if number not in numbers:
            report.fail(
                rel, f"names chunk `{number}`, which feature.md has no heading for"
            )
        chunk_text = read_text(path, rel, report)
        if chunk_text is not None and not BUILD_MODEL.search(chunk_text):
            report.fail(rel, "has no `Build model:` line")


def check_weak_spots(root: Path, report: Report) -> None:
    path = root / "docs" / "weak-spots.md"
    if not path.exists():
        return
    text = read_text(path, "docs/weak-spots.md", report)
    if text is None:
        return
    rows = []
    header_ok = False
    for line in text.splitlines():
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if tuple(cells) == WEAK_SPOT_COLUMNS:
            header_ok = True
        elif header_ok and not set(cells[0]) <= {"-", ":", " "}:
            rows.append(cells)
    if not header_ok:
        report.fail(
            "docs/weak-spots.md",
            "table columns are not " + " | ".join(WEAK_SPOT_COLUMNS),
        )
    for number, cells in enumerate(rows, start=1):
        if len(cells) != len(WEAK_SPOT_COLUMNS):
            report.fail(
                "docs/weak-spots.md",
                f"row {number} has {len(cells)} cells, "
                f"expected {len(WEAK_SPOT_COLUMNS)}",
            )
    if len(rows) > WEAK_SPOT_CAP:
        report.fail(
            "docs/weak-spots.md", f"{len(rows)} entries, cap is {WEAK_SPOT_CAP}"
        )


REVIEW_COVERAGE_JOB_ID = "review-coverage"
"""The job id of the ``reviewer`` plugin's ``review-coverage.yml`` (and of the
job an older ``pr-guards.yml`` template carried). Matched by id, so a project
that renamed the job keeps the note."""

_WORKFLOW_JOBS = re.compile(r"^jobs:[ \t]*(#.*)?$")
_JOB_ID_LINE = re.compile(r"([A-Za-z0-9_-]+):[ \t]*(#.*)?$")


def job_ids(workflow: str) -> list[str]:
    """The job ids of a workflow file, read by its layout, not a YAML parser.

    The ids are the keys directly under the column-0 ``jobs:`` line: the
    indent of the first line after it that is not blank or a comment is the
    job indent, and an id is a ``<id>:`` line at exactly that indent, up to
    the next column-0 line. A key nested deeper under a job, or a line inside
    a ``run: |`` block, is further in and never counts.
    """
    ids: list[str] = []
    lines = iter(workflow.splitlines())
    for line in lines:
        if _WORKFLOW_JOBS.match(line):
            break
    else:
        return ids
    indent: str | None = None
    for line in lines:
        stripped = line.lstrip(" \t")
        if not stripped or stripped.startswith("#"):
            continue
        lead = line[: len(line) - len(stripped)]
        if not lead:
            break
        if indent is None:
            indent = lead
        if lead == indent and (match := _JOB_ID_LINE.match(stripped)):
            ids.append(match.group(1))
    return ids


REVIEW_COVERAGE_NOTE = (
    "no workflow has a job with the id review-coverage under jobs:, so "
    "nothing marks a head that nobody reviewed. "
    "Adopt the reviewer plugin's: copy its templates/review-coverage.yml to "
    ".github/workflows/review-coverage.yml and its "
    "templates/check_review_coverage.sh to scripts/check_review_coverage.sh "
    "(executable); install that plugin first if this project does not have it"
)


def check_review_coverage(root: Path, report: Report) -> None:
    """A note, never a finding, when no workflow has a job whose id, under
    ``jobs:``, is ``review-coverage`` (see ``job_ids``).

    A file that cannot be read is skipped: this looks for a job, and the
    workflows are not this check's to validate.
    """
    workflows = root / ".github" / "workflows"
    if workflows.is_dir():
        for path in sorted(workflows.iterdir()):
            if path.suffix not in {".yml", ".yaml"} or not path.is_file():
                continue
            try:
                text = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
            if REVIEW_COVERAGE_JOB_ID in job_ids(text):
                return
    report.note(".github/workflows", REVIEW_COVERAGE_NOTE)


def run(root: Path, plan: dict | None = None, offline: bool = False) -> Report:
    """Check the project at ``root``.

    ``plan`` is a snapshot from ``plan_issues.py``; without one the issues are
    read from GitHub, unless ``offline`` skips the rules that need them.
    """
    report = Report()
    check_layout(root, report)
    check_fences(root, report)
    check_sections(root, report)
    check_models(root, report)
    check_roadmap(root, report)
    index: dict[str, dict] | None = None
    if plan is None and not offline:
        issues = _load_plan_issues()
        try:
            plan = issues.load(root)
        except issues.PlanError as error:
            report.fail("issues", f"could not be read: {error}")
    if plan is not None:
        index = check_plan(root, report, plan)
    check_features(root, report, index)
    check_weak_spots(root, report)
    check_review_coverage(root, report)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="repo root")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--issues", type=Path, help="a plan_issues.py snapshot")
    source.add_argument(
        "--offline", action="store_true", help="skip the rules that need the issues"
    )
    args = parser.parse_args(argv)
    root = args.root.resolve()
    plan = None
    if args.issues:
        issues = _load_plan_issues()
        try:
            plan = issues.load(root, args.issues)
        except issues.PlanError as error:
            print(f"issues: could not be read: {error}")
            print("layout check: 1 finding(s)")
            return 1
    report = run(root, plan, offline=args.offline)
    for line in report.findings + report.notes:
        print(line)
    verdict = "OK" if report.ok else f"{len(report.findings)} finding(s)"
    if report.notes:
        verdict += f", {len(report.notes)} note(s)"
    if args.offline:
        verdict += " (offline: the GitHub issues were not checked)"
    print(f"layout check: {verdict}")
    return 0 if report.ok else 1


if __name__ == "__main__":
    sys.exit(main())
