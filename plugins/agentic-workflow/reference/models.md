## Models

Capabilities, weakest first: bulk < scoped < everyday < frontier. Effort, lowest
first: low < medium < high < xhigh < max. A skill, an agent and a role card
name a capability, never a provider's model; the **Providers** table below is
the one place a capability becomes a model.

Each capability is named for the work it is for, not for its rank:

- `bulk` — many very simple tasks, where volume matters more than depth.
- `scoped` — a well-defined task, done in few steps.
- `everyday` — the normal choice: most planning, coding and review runs here.
- `frontier` — the most capable model, kept for the cases that need it.

| Tier | Floor | Recommended | Effort | Go one up when |
|------|-------|-------------|--------|----------------|
| planning | everyday | everyday | high | the feature touches auth, tokens, the data model, or a migration; a roadmap `init`/`refine` with open product questions; a retro that proposes removing rules |
| coding | scoped | everyday | medium | the chunk file says so; the chunk touches shared services, a migration, or concurrency; the previous chunk in the same subsystem bounced in review |
| fix-review | scoped | everyday | medium | — |
| quality review | scoped | everyday | high | the diff changes the review contract itself, or `--model` is passed to the `pr-review` skill |
| security review | everyday | frontier | high | — |

An attended skill stops if the session model is below its tier's floor and
never switches a session down; its effort is the session's. Spawned agents
receive the tier's model and effort explicitly: the recommended capability by
default, or the override, and the tier's effort.

**Fallback.** When the model an agent should run on is not available to the
session — the spawn is refused for that model, or the session's model list
does not offer it — spawn on the next capability down, never below the floor,
and say so in the report: `<model> (fallback: <wanted> unavailable)`. A
refused model is a fallback, not a failed run; below the floor there is no
fallback, and the skill stops and reports it.

**`scoped` still builds.** The coding recommendation is `everyday`, but the
planner may set `Build model: scoped` when it can say why the chunk is
mechanical: a rename, bookkeeping, a generated file. The bookkeeping skills
(`handoff`, `progress`, `workflow check`) stay on the coding floor.

### Providers

| Capability | Claude Code | GitHub Copilot |
|------------|-------------|----------------|
| frontier | fable | — |
| everyday | opus | — |
| scoped | sonnet | — |
| bulk | haiku | — |

A capability becomes a model through the column of the harness the session
runs in, and a model maps back to its capability the same way: that is how a
skill compares the session's model with a floor. A `—` cell is not mapped
yet, so a skill on that harness cannot pick a model for it and stops rather
than guess. The agent files carry the **Claude Code** column's model and the
tier's effort as `model:` and `effort:`, written from this table at release;
a skill that spawns an agent still passes both explicitly, so a project's own
table wins.

### Where the table in effect comes from

A project that wants its own puts a `## Models` section in its `AGENTS.md`,
in the shape of this file, and every skill reads that one instead. It may
hold the **Tier** table, the **Providers** table, or both; a table it leaves
out comes from this file. A table it keeps replaces this one whole: a
Providers table without a harness's column maps nothing on that harness, so
keep every column the project runs on, and a `—` copied from here stays a
`—` when this file later fills that cell in. With no `## Models` in
`AGENTS.md`, this file is the table in effect. A project's `CLAUDE.md` is not
read for it.
