"""No skill, agent or role card names a provider's model; the table does.

Tiers are named by capability (`bulk < scoped < everyday < frontier`) so that the
same text holds on every harness a role runs on. The Providers table in the
models reference is the one place a capability becomes a model, and an agent
file's `model:` line is the one place a model is written down outside it --
stamped from the table by `scripts/stamp_models.py`, never by hand.

So this file asserts three things:

* every agent file's `model:` and `effort:` are what the stamp would write;
* no shipped file, no fixture file and no repo template names a model the
  Providers table maps to, except in that table, a role's byte-for-byte copy
  of it, and on a stamped `model:` line. The names are read from the table,
  so a model added to it is enforced from then on with no edit here;
* the stamp itself resolves a declaration the way its docstring says.

Deterministic, no model: the files are read as text.
"""

import importlib.util
import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
STAMP = REPO / "scripts" / "stamp_models.py"


def _load_stamp():
    spec = importlib.util.spec_from_file_location("stamp_models", STAMP)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


sm = _load_stamp()
WC, TABLE = sm.read_table()

SCANNED = ("plugins", "fixture", "templates")
"""Everything that ships, the project that stands in for a consumer, and what
a new role card is copied from."""
TEXT_SUFFIXES = {".md", ".py", ".json", ".yml", ".yaml", ".sh", ".toml", ".txt"}


def _provider_models() -> set[str]:
    return {
        model.lower()
        for row in TABLE.providers.values()
        for model in row.values()
        if model not in WC.UNMAPPED
    }


def _providers_table_lines(text: str) -> set[int]:
    """Line numbers (0-based) of the Providers table's rows in ``text``."""
    lines = text.splitlines()
    rows: set[int] = set()
    inside = False
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped.startswith("|"):
            inside = False
            continue
        first = stripped.strip("|").split("|")[0].strip().lower()
        if first == "capability":
            inside = True
        if inside:
            rows.add(i)
    return rows


def _frontmatter_model_line(text: str) -> int | None:
    lines = text.splitlines()
    if not lines or lines[0] != "---" or "---" not in lines[1:]:
        return None
    end = lines.index("---", 1)
    for i in range(1, end):
        if lines[i].startswith("model:"):
            return i
    return None


def _scanned_files() -> list[Path]:
    return sorted(
        path
        for top in SCANNED
        for path in (REPO / top).rglob("*")
        if path.is_file()
        and path.suffix in TEXT_SUFFIXES
        and "__pycache__" not in path.parts
    )


# --- the stamp is current -------------------------------------------------------


def test_every_agent_carries_the_stamp_of_its_declared_tier():
    assert sm.agent_files(), "no agent files found"
    assert sm.run(check=True) == [], (
        "run `python scripts/stamp_models.py` and commit what it writes"
    )


# --- no provider model outside the table -----------------------------------------


def test_the_table_maps_some_models():
    """Otherwise the scan below would pass by checking for nothing."""
    assert {"everyday", "frontier"} <= set(TABLE.providers)
    assert len(_provider_models()) >= len(WC.CAPABILITIES)


def test_no_file_names_a_provider_model_outside_the_table():
    pattern = re.compile(
        r"\b(" + "|".join(map(re.escape, sorted(_provider_models()))) + r")\b",
        re.IGNORECASE,
    )
    # The table's source, and a role's own copy of it, which
    # tests/test_bundled_copies.py holds byte for byte equal to the source.
    source = sm.MODELS.read_bytes()
    strays = []
    for path in _scanned_files():
        text = path.read_text(encoding="utf-8")
        is_table = path.read_bytes() == source
        allowed = _providers_table_lines(text) if is_table else set()
        if path.parent.name == "agents":
            model_line = _frontmatter_model_line(text)
            if model_line is not None:
                allowed.add(model_line)
        for i, line in enumerate(text.splitlines()):
            if i not in allowed and pattern.search(line):
                strays.append(f"{path.relative_to(REPO)}:{i + 1}: {line.strip()}")
    assert not strays, (
        "a provider's model is named outside the Providers table; name the "
        "capability (" + ", ".join(WC.CAPABILITIES) + ") instead:\n" + "\n".join(strays)
    )


def test_the_scan_covers_the_files_that_matter():
    """A scan that silently skipped skills or agents would prove nothing."""
    scanned = {str(p.relative_to(REPO)) for p in _scanned_files()}
    assert "plugins/reviewer/skills/pr-review/SKILL.md" in scanned
    assert "plugins/reviewer/agents/security-reviewer.md" in scanned
    assert "plugins/writer/agents/writer.md" in scanned
    assert "templates/role-card.md" in scanned
    assert "fixture/AGENTS.md" in scanned


# --- how the stamp resolves a declaration ----------------------------------------


@pytest.mark.parametrize(
    ("declaration", "capability", "effort"),
    [
        ("security review", "frontier", "high"),
        ("Quality Review", "everyday", "high"),
        ("everyday", "everyday", None),
        ("bulk, low effort", "bulk", "low"),
    ],
)
def test_a_declaration_resolves_to_its_capability_and_effort(
    declaration: str, capability: str, effort: str | None
):
    stamp = sm.resolve(declaration, WC, TABLE)
    assert stamp.model == TABLE.providers[capability][sm.PROVIDER]
    assert stamp.effort == effort


@pytest.mark.parametrize(
    "declaration", ["opus", "strongest", "everyday, huge effort", "planning tier"]
)
def test_a_declaration_that_is_neither_form_is_refused(declaration: str):
    with pytest.raises(sm.StampError):
        sm.resolve(declaration, WC, TABLE)


def test_an_unmapped_capability_is_refused(monkeypatch: pytest.MonkeyPatch):
    """A `—` cell is "not mapped yet": stamping a guess would hide that."""
    providers = {c: dict(row) for c, row in TABLE.providers.items()}
    providers["frontier"][sm.PROVIDER] = "—"
    table = WC.Models(TABLE.tiers, providers, [])
    with pytest.raises(sm.StampError, match="has no `Claude Code` model"):
        sm.resolve("security review", WC, table)


def test_stamping_replaces_old_lines_and_keeps_the_rest():
    text = "---\nname: a\nmodel: x\ntools: Read\neffort: low\n---\n\nbody\n"
    out = sm.stamped(text, sm.Stamp("m", "high"))
    assert out == "---\nname: a\ntools: Read\nmodel: m\neffort: high\n---\n\nbody\n"


def test_stamping_without_an_effort_drops_an_old_one():
    text = "---\nname: a\neffort: low\n---\nbody\n"
    out = sm.stamped(text, sm.Stamp("m", None))
    assert out == "---\nname: a\nmodel: m\n---\nbody\n"


def test_an_agent_without_one_declaration_is_reported(tmp_path: Path):
    agents = tmp_path / "plugins" / "p" / "agents"
    agents.mkdir(parents=True)
    (agents / "none.md").write_text("---\nname: none\n---\nbody\n", encoding="utf-8")
    (agents / "two.md").write_text(
        "---\nname: two\n---\n<!-- tier: everyday -->\n<!-- tier: bulk -->\n",
        encoding="utf-8",
    )
    lines = sm.run(check=True, repo=tmp_path)
    assert lines == [
        "plugins/p/agents/none.md: needs exactly one `<!-- tier: ... -->` line, has 0",
        "plugins/p/agents/two.md: needs exactly one `<!-- tier: ... -->` line, has 2",
    ]


def test_check_mode_writes_nothing(tmp_path: Path):
    agents = tmp_path / "plugins" / "p" / "agents"
    agents.mkdir(parents=True)
    path = agents / "a.md"
    original = "---\nname: a\nmodel: wrong\n---\n\n<!-- tier: everyday -->\n"
    path.write_text(original, encoding="utf-8")
    assert sm.run(check=True, repo=tmp_path) == [
        "plugins/p/agents/a.md: `model:`/`effort:` disagree with the table"
    ]
    assert path.read_text(encoding="utf-8") == original
    assert sm.run(check=False, repo=tmp_path) == ["plugins/p/agents/a.md: stamped"]
    assert sm.run(check=True, repo=tmp_path) == []
