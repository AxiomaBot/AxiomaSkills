#!/usr/bin/env python3
"""Write each agent's model and effort from the shipped models table.

Some harnesses honour only a model written in the agent file, not one the
spawning skill passes. So every agent file carries ``model:`` and, where its
tier has one, ``effort:`` in its frontmatter -- and neither is written by
hand. An agent declares its tier once, in a comment line in its body:

    <!-- tier: security review -->       a tier row of the table
    <!-- tier: everyday, high effort -->    a capability, and optionally an effort

A tier row resolves to its Recommended capability and its Effort. The
capability becomes a model through the ``Claude Code`` column of the
Providers table in ``reference/models.md``, the plugin's shipped default and
the one place a capability is mapped to a model. Run this after an edit to
that table or to a declaration, and commit what it writes; ``--check``
changes nothing and exits 1 when a file would change, which is what
``tests/test_models.py`` runs.

Usage::

    python scripts/stamp_models.py [--check]
"""

from __future__ import annotations

import argparse
import importlib.util
import re
import sys
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
OWNER = REPO / "plugins" / "agentic-workflow"
"""The plugin that owns the models table and the script that reads it."""
MODELS = OWNER / "reference" / "models.md"
CHECKER = OWNER / "skills" / "workflow" / "scripts" / "workflow_check.py"
PROVIDER = "Claude Code"
"""The Providers column whose models the agent files carry."""

DECLARATION = re.compile(r"^<!-- tier: (.+?) -->$", re.M)
CAPABILITY_FORM = re.compile(r"^(\w+)(?:,\s*(\w+) effort)?$")


class StampError(Exception):
    """A declaration, or the table, that cannot be turned into a stamp."""


@dataclass(frozen=True)
class Stamp:
    model: str
    effort: str | None


def _load_checker():
    spec = importlib.util.spec_from_file_location("_stamp_workflow_check", CHECKER)
    if spec is None or spec.loader is None:
        raise StampError(f"cannot load {CHECKER.relative_to(REPO)}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def read_table(path: Path = MODELS):
    """The shipped table, refused if it breaks a rule a project's would."""
    wc = _load_checker()
    section = wc.sections(path.read_text(encoding="utf-8"), 2).get("models")
    if section is None:
        raise StampError(f"{path.relative_to(REPO)} has no `## Models` section")
    models = wc.read_models(section)
    if models.problems:
        raise StampError(f"{path.relative_to(REPO)}: {'; '.join(models.problems)}")
    if not models.tiers or not models.providers:
        raise StampError(f"{path.relative_to(REPO)} needs both tables")
    return wc, models


def resolve(declaration: str, wc, models) -> Stamp:
    """Turn one ``tier:`` declaration into the model and effort to write."""
    text = declaration.strip().lower()
    if text in models.tiers:
        _, capability, effort = models.tiers[text]
    else:
        match = CAPABILITY_FORM.match(text)
        if not match or match.group(1) not in wc.CAPABILITIES:
            raise StampError(
                f"`{declaration}` is neither a tier ({', '.join(wc.TIERS)}) nor "
                f"`<capability>[, <effort> effort]` ({', '.join(wc.CAPABILITIES)})"
            )
        capability, effort = match.group(1), match.group(2)
        if effort is not None and effort not in wc.EFFORTS:
            raise StampError(f"`{declaration}`: `{effort}` is not an effort")
    model = models.providers[capability].get(PROVIDER, "")
    if model in wc.UNMAPPED:
        raise StampError(f"`{capability}` has no `{PROVIDER}` model in the table")
    return Stamp(model, effort)


def stamped(text: str, stamp: Stamp) -> str:
    """``text`` with its frontmatter's ``model:`` and ``effort:`` set to
    ``stamp``: any old lines dropped, the new ones last in the block."""
    lines = text.split("\n")
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        raise StampError("has no frontmatter block")
    end = lines.index("---", 1)
    head = [line for line in lines[1:end] if not line.startswith(("model:", "effort:"))]
    head.append(f"model: {stamp.model}")
    if stamp.effort:
        head.append(f"effort: {stamp.effort}")
    return "\n".join(["---", *head, *lines[end:]])


def agent_files(repo: Path = REPO) -> list[Path]:
    return sorted(repo.glob("plugins/*/agents/*.md"))


def run(check: bool, repo: Path = REPO) -> list[str]:
    """Stamp every agent file, or with ``check`` only report. Returns one
    ``<file>: <what>`` line per file that is wrong or was rewritten."""
    wc, models = read_table()
    lines = []
    for path in agent_files(repo):
        rel = path.relative_to(repo)
        text = path.read_text(encoding="utf-8")
        declarations = DECLARATION.findall(text)
        if len(declarations) != 1:
            lines.append(
                f"{rel}: needs exactly one `<!-- tier: ... -->` line, "
                f"has {len(declarations)}"
            )
            continue
        try:
            new = stamped(text, resolve(declarations[0], wc, models))
        except StampError as error:
            lines.append(f"{rel}: {error}")
            continue
        if new == text:
            continue
        if check:
            lines.append(f"{rel}: `model:`/`effort:` disagree with the table")
        else:
            path.write_text(new, encoding="utf-8")
            lines.append(f"{rel}: stamped")
    return lines


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="report, write nothing")
    args = parser.parse_args(argv)
    try:
        lines = run(args.check)
    except StampError as error:
        print(error)
        return 1
    for line in lines:
        print(line)
    failed = [line for line in lines if not line.endswith(": stamped")]
    if args.check and lines:
        print("run `python scripts/stamp_models.py` and commit the result")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
