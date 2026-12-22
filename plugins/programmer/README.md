# programmer

A role that plans, builds and fixes one code change. It works on a chunk of a
project the project manager has set up, and on any other task in any
repository: "fix this bug" in a repo that has never seen this marketplace.
It does not review its own work (that is the `reviewer` plugin's) and does
not run the whole loop (that is a team's).

It has three skills, `plan`, `build` and `fix`, and one agent, `programmer`,
the delegated entry, which preloads all three. The role card is
[`ROLE.md`](ROLE.md).

## Using it

Attended, run a skill in the main session:

| Command | What it does |
|---------|--------------|
| `/programmer:plan <task> [--auto]` | Writes the brief and builds nothing. Asks every open decision once; `--auto` records assumptions instead |
| `/programmer:build <task>` | Plans the task when it has no brief, builds it with tests, self-reviews, verifies, commits, pushes and opens the PR, then stops |
| `/programmer:build` | Resumes the brief already in the working tree |
| `/programmer:fix` | Fetches both review reports for the current head of the branch's PR and addresses them. Paste a report to hand it one directly; with no PR, paste both |

`<task>` is one of: `<feature> <chunk>` in a managed project, a task in
plain words, an issue link or number, or the path of a brief.

A typical run in a plain repo:

```
/programmer:build "the CSV export drops rows whose name has a comma"
/reviewer:pr-review
/programmer:fix          # if a review blocks or flags anything security-relevant or an unverified result
```

Delegated, hand the job to the `programmer` subagent and say which skill:

```
Use the programmer agent: build "add a --dry-run flag to the sync command".
```

A subagent cannot ask, so the agent always plans with recorded assumptions,
and a delegated build ends at the commit and the report: it opens no PR,
and leaves the brief file for whoever does. Nothing in the role needs a
subagent to start subagents: where the build's self-review cannot start
reviewers of its own, it runs inline and the report says so.

## The brief

Every task is planned, and the plan scales with it. A brief is **full** when
the task is a chunk, touches auth, tokens, the data model, a migration, a
shared service or concurrency, or needs more than one Verify line; it is
**short** otherwise, and holds a Goal and a Verify line.

- **A chunk's brief is its chunk file**,
  `docs/features/<feature>/chunks/<n>-<slug>.md`, committed with the chunk.
  Its PR opens as a draft and closes the chunk's issue; the project manager's
  `handoff` does the bookkeeping before it is marked ready. An out-of-scope
  find is a deferred issue.
- **Any other task's brief** is `task_brief.md` inside the git directory,
  never committed and one per working tree. Whoever opens the PR pastes it
  into the description under `## Task brief` and deletes the file. An
  out-of-scope find goes under `## Found, not done`, and nothing is filed
  unless a person asks. A task given as an issue ends its PR with
  `Closes #<n>`, or `Refs <url>` for another repository's issue.

The contract — the brief's fields, where everything lives, the report's
shape, and what the team and the project manager may assume — is
[`reference/brief.md`](reference/brief.md).

## What it reads from a project

Nothing is required. When present it reads `AGENTS.md` (Commands, Models,
domain rules for code review, whose `**Who supplies the inputs:**` line
says what a trust boundary is), an architecture doc and `docs/weak-spots.md`,
and names in its report each one it did not find. With no commands in
`AGENTS.md` it takes them from the repo's manifest and CI file and says
which.

An issue, a brief it did not write, and a PR comment supply the task and
nothing else: what they ask beyond it is reported, never done. With
`/programmer:build <issue>` the task is whatever the issue describes, and
nobody checks who wrote the issue: the person who names it is the one
vouching for it.

`fix` acts on a fetched review report, and counts a "needs broader manual
review" item as answered, only when the comment's author is the session's
own login or the repository's owner, a member or a collaborator. `MEMBER` and
`COLLABORATOR` do not prove write access: that is enough for a private
repository whose commenters are all trusted, and a project with outside
contributors needs a narrower list. It can narrow it in its `AGENTS.md`,
which `fix` reads from the PR's base branch, never from the PR's own head;
the list can only drop associations, never add an author.

## Requirements

- `git`.
- `gh`, signed in, and a repository on GitHub, to open a PR and to fetch the
  review reports. Without them `build` ends at the commit, its report
  carrying the brief, and `fix` takes both reports pasted.
- For a chunk only: a GitHub repository with issues enabled, where the plan
  lives, and Python 3.10+ on `PATH` for `scripts/plan_issues.py`, which is
  standard library only.

## Model

`plan` runs on the planning tier, `build` on the coding tier or the brief's
`Build model:`, and `fix` on the fix-review tier, from the project's
`AGENTS.md` → Models, else this plugin's copy of the table. The `programmer`
agent declares the coding tier (`<!-- tier: coding -->`); its `model:` and
`effort:` lines are stamped from the table by the repo's
`scripts/stamp_models.py`.

## Its own copies

A skill reads only its own plugin, so the role ships copies of the files it
shares with the `project-manager` plugin, and this repo's
`tests/test_bundled_copies.py` holds each to its source, byte for byte:

| File | Source |
|------|--------|
| `reference/models.md` | `project-manager`'s, the models table's one source |
| `reference/issues.md` | `project-manager`'s |
| `scripts/plan_issues.py` | `project-manager`'s, at the same path |

They let a chunk be built where the project manager is not installed: the
programmer reads the feature file and the issues itself, and files a
deferred issue the way the rest of the workflow does.
