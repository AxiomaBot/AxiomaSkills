# CLAUDE.md — demo-shop (fixture)

A toy project that exists only so a change to an `agentic-workflow` skill can
be exercised end to end without risking a real repository. Nothing here is a
real product; the commands below are stubs that always succeed.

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
toolchain, which is exactly what the stubs above are here to prove.

## Models

Order, weakest first: haiku < sonnet < opus < fable (the current Claude
model families; extend the line when a new one ships). Effort, lowest first:
low < medium < high < xhigh < max.

| Tier | Floor | Recommended | Effort | Go one up when |
|------|-------|-------------|--------|----------------|
| planning | opus | opus | high | the feature touches auth, tokens, the data model, or a migration; a roadmap `init`/`refine` with open product questions; a retro that proposes removing rules |
| coding | sonnet | opus | medium | the chunk file says so; the chunk touches shared services, a migration, or concurrency; the previous chunk in the same subsystem bounced in review |
| fix-review | sonnet | opus | medium | — |
| quality review | sonnet | opus | high | the diff changes the review contract itself, or `--model` is passed to the `pr-review` skill |
| security review | opus | fable | high | — |

An attended skill stops if the session model is below its tier's floor and
never switches a session down; its effort is the session's. Spawned agents
receive the tier's model and effort explicitly: the recommended model by
default, or the override, and the tier's effort.

**Fallback.** When the model an agent should run on is not available to the
session — the spawn is refused for that model, or the session's model list
does not offer it — spawn on the next one down, never below the floor, and
say so in the report: `<model> (fallback: <wanted> unavailable)`. A refused
model is a fallback, not a failed run; below the floor there is no fallback,
and the skill stops and reports it.

**Sonnet still builds.** The coding recommendation is opus, but the planner
may set `Build model: sonnet` when it can say why the chunk is mechanical: a
rename, bookkeeping, a generated file. The bookkeeping skills (`handoff`,
`progress`, `workflow check`) stay on the coding floor.

## Layout

`roadmap.md` holds the direction, and the work items are GitHub issues (for
this fixture, the snapshot in `issues.json`). A feature's goal, decisions, chunks and
checkpoint live in `docs/features/<slug>/feature.md`. The workflow itself is
described by the `agentic-workflow` plugin's README, not here.
