---
description: Scaffold or migrate a project into the per-feature workflow layout (init), or verify it (check) — the layout, the AGENTS.md sections, a project's own model table, and every depends-on entry
argument-hint: init | check
---

# Workflow — scaffold and verify the layout

**Tier:** coding (floor standard) — stop if this session is below it; never
switch the session down. The floor, and the model each capability maps to
on this harness, are in `AGENTS.md` → Models, else
`${CLAUDE_PLUGIN_ROOT}/reference/models.md`.

The plan's work items are GitHub issues, and every other skill reads the
rest of the layout by path and by heading: `roadmap.md` for the direction,
`docs/features/<slug>/feature.md` for a feature, its `chunks/` for build
contracts, `docs/weak-spots.md` for the recurring mistakes, and named
sections of `AGENTS.md`. The issue conventions are in
`${CLAUDE_PLUGIN_ROOT}/reference/issues.md`. `check` verifies the files and
the issues against each other; `init` writes the skeleton `check` expects.

## `check`

Run with the project's own Python (see `AGENTS.md` → Commands — e.g.
`poetry run python`, `uv run python`, or plain `python3`; the script is
stdlib-only):

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/skills/workflow/scripts/workflow_check.py
```

It reads the issues with `gh api`. Where GitHub cannot be reached, issues
that cannot be read are a finding, never a pass; `--offline` checks the files
alone and says on its last line that the issues were not checked. Report an
offline run as exactly that.

Exit 0 means every rule held. Otherwise each line is `<file>: <what>` —
quote them verbatim. The script is the contract and its docstring lists every
rule; don't re-derive a rule by reading the files yourself, and a rule that
is wrong is a change to this skill's script, in its own PR.

What a pass does **not** mean: these are checks on the layout and on the
shape of what the files claim, not on the behaviour they describe. A
`dark-ship` line passes when it names a non-UI code reference — not because
anything confirmed that gate exists, is reached on every path, or defaults
off. Read a clean run as "nothing structural is missing", never as evidence
that a control holds.

`check` writes nothing. Fix a finding as an ordinary edit after reporting:
attended, ask which to fix now; unattended, fix only the mechanical ones — a
missing section, a missing `manual_tests.md` — and escalate anything that
needs a decision: a `dark-ship` line, a dependency on a chunk that does not
exist, a feature with an issue but no folder, a chunk with no issue, and **a
status that disagrees between a feature's issue and its `feature.md`**. The
check reports that the two disagree; it cannot tell you which is right, and
guessing can quietly reverse a human's `done`.

## `init`

Attended only: the direction paragraph and the feature list are the user's
judgment. Stop if there is no one to ask, and stop if `gh api` cannot reach
the repository's issues: there is nowhere else to put the plan. Three
starting points, one result:

- **Fresh project** — nothing exists yet. Interview for the project name, the
  direction paragraph, and the features (one line each, with their status:
  `idea`, `outlined`, or — for the one about to start — `outlined` now and
  the `roadmap` skill's `detail` mode next; and the features each cannot
  start before, for its "blocked by" links).
- **Migration** — a plan exists in another shape (one plan file, one test
  checklist, one deferred log). Read it all first. Then: closed phases become
  one closed feature issue each, with a `**Shipped:**` line; the phase in
  flight becomes a feature folder
  (the `roadmap` skill's `detail` mode writes the file — run it, or write it
  to its template with the landed chunks ticked; either way, every stage not
  yet landed is re-cut to `detail` step 4's size rule, never inherited as
  is, because the old plan's boundaries were not sized for review); every
  superseded file moves
  into `docs/archive/` **verbatim** with `git mv`, never edited; the open
  actionable entries of the deferred log become deferred issues; the
  recurring-blocker list from any build or review prompt seeds
  `docs/weak-spots.md` one line each, anecdotes dropped.
- **Upgrade from 0.7 or earlier** — the layout is this one, except that the
  plan is in files: `roadmap.md` has `## Features`, `## Done` and
  `## Backlog`, and `docs/deferred.md` holds the entries. Move it, changing
  nothing in the plan itself:
  - every `## Features` and `## Done` row becomes a feature issue with the
    row's status, except that a `building` or `built` row is created
    `planned`: those two are read from its chunk issues (a Done row is
    created, then closed with
    `plan_issues.py status <slug> done`, its `Shipped` cell on a
    `**Shipped:**` line of the body). An outlined feature's outline, or an
    idea's paragraph, becomes the issue's body;
  - every `After` entry becomes a "blocked by" link;
  - for each feature at `planned`, `building` or `built`, every chunk heading
    becomes a chunk issue. One whose boxes are all ticked has already
    landed: close its issue as soon as it is created (the command is in
    `${CLAUDE_PLUGIN_ROOT}/reference/issues.md`), so the feature reads the
    status its file holds. A `done` feature's chunks get none: their pull
    requests are the record. A chunk an outline names becomes a `candidate`
    chunk issue;
  - every open `docs/deferred.md` entry becomes a deferred issue, under the
    chunk or feature the file says takes it. Resolved entries are dropped;
  - every `## Backlog` line becomes a backlog issue;
  - then `roadmap.md` is cut down to its direction and the template's
    "Where the plan lives" section, and `docs/deferred.md` and
    `docs/roadmap_changelog.md` are removed with `git rm` (git keeps them).
  Skip steps 1 to 3 below, which are for a project that has no layout yet,
  and go to step 4. Show the user the list of issues you are about to create
  before creating any: an issue cannot be un-notified.

Then, in order:

1. Write `roadmap.md` from `${CLAUDE_PLUGIN_ROOT}/templates/roadmap.md` and
   `docs/weak-spots.md` from `${CLAUDE_PLUGIN_ROOT}/templates/weak-spots.md`;
   create `docs/features/` and `docs/retros/`.
   Put a `.keep` in each directory you leave empty: git carries files, not
   directories, so without one the directory never reaches the next clone and
   `check` fails for whoever clones next. Then create the plan's issues, as
   the `roadmap` skill's `init` step 3 describes: the labels, a feature
   issue per feature in reading order, their "blocked by" links, the backlog.
   Tell the user the one thing no session can do for them: a board is a
   GitHub Project they create themselves, with its "auto-add from
   repository" and "item closed" workflows switched on.
2. Add the `AGENTS.md` sections from
   `${CLAUDE_PLUGIN_ROOT}/templates/agents-sections.md`, and a
   `## Commands` section there too (lint, format, test, one fenced block —
   this project's own, there is no template for it). Leave `## Models` out:
   the plugin's `${CLAUDE_PLUGIN_ROOT}/reference/models.md` applies until the
   project wants its own, and then the user copies that file in under
   `## Models` and tunes the *Recommended* and *Effort* columns and the
   *Go one up when* triggers — the floors are the method, the
   recommendations are the project's to set. Never retype the table from
   memory or from the README, which deliberately does not reproduce it.

   `AGENTS.md` is the file other harnesses read too. If the project has a
   `CLAUDE.md` with no `@AGENTS.md` line, add one at its top so a Claude
   Code session loads it; move any `## Commands` or `## Models` section it
   still holds into `AGENTS.md`, since no skill reads them in `CLAUDE.md`
   and `check` reports them there.

3. Install the whole `pr-guards.yml` from
   `${CLAUDE_PLUGIN_ROOT}/templates/pr-guards.yml` to
   `.github/workflows/pr-guards.yml`, and its two scripts from
   `${CLAUDE_PLUGIN_ROOT}/templates/check_committed_permission_grants.py` and
   `${CLAUDE_PLUGIN_ROOT}/templates/check_review_coverage.sh` to
   `scripts/check_committed_permission_grants.py` and
   `scripts/check_review_coverage.sh` (the `.sh` one executable; the guard is
   run as `python3 <path>` and is stdlib-only) — gitleaks on the PR's
   commits, the committed-permission-grant guard, and review coverage. All
   three, not only review coverage — the first two are the deterministic
   floor under everything the agents do. This workflow and these two scripts
   are committed to the project, never regenerated from the plugin at review
   time: GitHub Actions runs against the project's own checkout, not the
   plugin's.
4. Run `check`. `init` is done only when it passes.

### Templates

The feature file and chunk file templates live at
`${CLAUDE_PLUGIN_ROOT}/templates/feature.md` and
`${CLAUDE_PLUGIN_ROOT}/templates/chunk.md`; the `roadmap`, `plan` and
`handoff` skills point here rather than repeating them.

Status values, in order: `idea` → `outlined` → `planned` (folder exists) →
`building` → `built` (all chunks merged, checkpoint pending) → `done` (the
feature issue is closed). `building` and `built` are read from the feature's
closed chunk issues, never set. A feature at `planned` or later has a folder;
an earlier one does not.
