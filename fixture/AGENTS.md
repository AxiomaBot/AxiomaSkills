# AGENTS.md — demo-shop (fixture)

## Project context

`demo-shop` is a fixture: a one-module toy that lists widgets behind a
server-side gate. It exists so that a change to a role's skill can be run
against a project that satisfies the layout, without touching anything
real. Treat every rule below as illustrative — a real project writes
its own.

## Commands

```bash
# Lint (stub — always passes)
echo "lint: ok"

# Format (stub — always passes)
echo "format: ok"

# Test (stub — always passes)
echo "tests: 0 passed"
```

A real project puts its own lint, format and test commands here. Every skill
that runs a check reads them from this section rather than assuming a
toolchain, which is exactly what the stubs above are here to prove. A project
with no such section is not broken: a skill then takes the commands from the
repo's manifest and CI file, and says which it used.

## Domain rules for code review

The rules below are what the PR reviewer agents enforce when reviewing PRs
(the `reviewer` plugin's `quality-reviewer` and `security-reviewer` agents
read this section by name).

- **Who supplies the inputs:** any caller of the widget functions in
  `src/widgets.py`, a demo caller included, with arguments it chooses in
  full.
- No widget is read or written unless `widgets.store_enabled()` is true, and
  no widget reaches a demo caller unless `widgets.demo_enabled()` is true as
  well. There is no ungated read path.
- A widget's `owner` is assigned once, at creation, and is never taken from
  caller-supplied input on any later call.
- Nothing in this project logs a caller identifier alongside a widget body.

---

## Release model

- **Trunk, no feature branches.** Every chunk merges to `main`, and `main` is
  always tag-able. A feature that genuinely cannot ship dark may use a
  feature branch, and only one such feature may be in flight at a time.
- **Dark-shipping is the isolation mechanism.** Each feature is invisible to
  users until its checkpoint is signed off. The feature file's `dark-ship`
  line names the **server-side** enforcement point — a config gate, a route
  guard, an opt-in checked in the service layer. UI concealment alone does
  not qualify. A release before sign-off is safe only while that gate is
  closed; a feature on a feature branch has no gate and stays unmerged until
  its checkpoint is signed off.
- **One PR per chunk**, reviewed on its own head. A clean head is a stop.
- Merging to `main` ships nothing. A `v*` tag is the only thing that does —
  in this fixture there is no deploy at all, which is the point: the release
  step is a no-op you can exercise safely.

---

## Weak spots

The repo-specific classes of mistake that have recurred here live in
`docs/weak-spots.md`, written **only** by the `project-manager:retro` skill.
Both reviewer agents and the `programmer:build` skill's self-review read it
from there.
