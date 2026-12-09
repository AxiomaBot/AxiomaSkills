# `fixture/` — a toy project for smoke-testing a skill change

`demo-shop` is not a real project. It is the smallest repository that still
satisfies every rule the `project-manager:check` skill enforces: two
features (`demo-foundation`, closed; `demo-widget`, mid-flight), one chunk
with a build contract, one dependency edge between features, one real
dark-ship gate, and lint/format/test commands that are stubs which always
exit 0. Nothing here needs a language toolchain — the point is to exercise
the roles' skills, not a build.

## Smoke-test a skill change

**1. The layout check, from the plugin repo root:**

```bash
python plugins/project-manager/scripts/workflow_check.py \
  --root fixture --issues fixture/issues.json
```

A real project's plan is in GitHub issues. The fixture has no repository
behind it, so `issues.json` is the snapshot `plan_issues.py show` would
print for it (four features, one chunk, one deferred entry, two backlog
items), and `--issues` makes the check and `progress.py` read that instead of
calling GitHub. A skill smoke-tested here that tries to write an issue has
nowhere to write it: that step is tested against a real repository.

Exit 0 and `layout check: OK, 1 note(s)` is the expected result on a clean
checkout. The note is the missing review-coverage job: the fixture has no
`.github/workflows/`, so it shows the case a project in that state is in.
The script is standard library only, so any Python 3.10+ will run it; a
consuming project prefixes it with whatever its own `AGENTS.md` → Commands
uses to run Python (`poetry run`, `uv run`, or nothing).

**2. The skill you actually changed.** Open a Claude Code session with its
working directory set to `fixture/` and the plugins loaded — during
development that is
`claude --plugin-dir /path/to/AxiomaSkills/plugins/project-manager --plugin-dir /path/to/AxiomaSkills/plugins/programmer`
— then invoke the skill by its namespaced name and watch what it writes:

```shell
/project-manager:check
/programmer:plan demo-widget 1
/programmer:build demo-widget 1
/project-manager:handoff demo-widget 1
```

`demo-widget`'s chunk 1 is deliberately planned but **not built**:
`src/widgets.py` carries the store and its gate, and ends with a comment
marking where `demo_enabled`, `set_demo` and `demo_list` go. That is the hole
a `plan`/`build` smoke test fills.

**3. The whole loop.** `/programming-team:run demo-widget 1` takes that chunk
from plan to a merged PR, which needs what the fixture does not have: a
GitHub repository with the plan's issues, a PR to open and a `main` to merge
into. Copy `fixture/` into a repository of its own, create the issues
`issues.json` describes, and run it there with all four plugins loaded
(`programming-team`, `programmer`, `reviewer`, `project-manager`). It is not
run from inside this checkout, whose `origin` is the marketplace itself.

## Putting it back

The fixture is meant to be dirtied. After a run, throw the changes away:

```bash
git checkout -- fixture && git clean -fd fixture
```

If a skill change means the fixture *should* now look different — a new
required section, a new file the layout expects — that edit belongs in the
same PR as the skill change, and the check above has to go back to exit 0
before it merges.
