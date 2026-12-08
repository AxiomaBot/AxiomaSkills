@AGENTS.md

# CLAUDE.md — demo-shop (fixture)

A toy project that exists only so a change to an `agentic-workflow` skill can
be exercised end to end without risking a real repository. Nothing here is a
real product.

The commands are in `AGENTS.md` → Commands, the file every harness reads, and
the import above loads it. There is no `## Models` section anywhere in this
project, so the plugin's shipped `reference/models.md` is the table in effect,
which is the case a project with no setup of its own is in.

## Layout

`roadmap.md` holds the direction, and the work items are GitHub issues (for
this fixture, the snapshot in `issues.json`). A feature's goal, decisions, chunks and
checkpoint live in `docs/features/<slug>/feature.md`. The workflow itself is
described by the `agentic-workflow` plugin's README, not here.
