# reviewer

A role that reviews a change for code quality and security. Two fresh reviewers
read only the diff, so neither shares the author's assumptions. It works on any
PR, yours or a colleague's, on a branch before it has a PR, and in a repository
that has never seen any other plugin of this marketplace.

It has one skill, `pr-review`, and three agents. `quality-reviewer` and
`security-reviewer` write the reports. `reviewer` is the delegated entry: it
preloads the skill and runs it, and the skill spawns the two reviewers, so a
delegated review is done from the same text as an attended one. The role card
is [`ROLE.md`](ROLE.md).

## Using it

Attended, run the skill in the main session:

| Form | Command | Where the reports go |
|------|---------|----------------------|
| A PR | `/reviewer:pr-review 42` (a number or a URL) | One PR comment each |
| The current branch | `/reviewer:pr-review` | Its open PR if it has exactly one, else the reply |
| A branch with no PR | `/reviewer:pr-review --branch feature-x --base main` | The reply; nothing is posted |
| The current checkout, no posting | `/reviewer:pr-review --branch HEAD` | The reply |

Any form takes `--only quality` or `--only security` to run one reviewer
alone, and `--model <m>` to raise the reviewers above their recommendation
(a capability at or above each floor). Without `--base`, a branch is compared
with the remote's default branch, else `main`, else `master`. The local form
reviews commits only, and says so when the checkout has uncommitted edits.

Delegated, hand the job to the `reviewer` subagent with the same arguments:

```
Use the reviewer agent: --branch feature-x --base main --only security.
```

A subagent cannot ask, so where the skill would ask (several open PRs, no
base) the agent stops and says what is missing.

The delegated form needs a session that lets a subagent start subagents: the
`reviewer` agent starts the two reviewers itself. Claude Code allows that by
default, and this path rests on that documented default; it has not been
tested here. Where nesting is off or its depth limit is reached, the agent
checks before doing anything else and returns at once, saying no review ran
and that this is not a verdict; run `/reviewer:pr-review` from the main
session instead. An orchestrating skill, such as a team's, should not depend
on nesting at all: it runs the `reviewer:pr-review` skill in its own session,
which starts the two reviewers one layer down and works at any setting.

Run it after a PR opens and again after every push. A head whose report
carries a blocking issue, a security FAIL, a "needs broader manual review"
item, a security-relevant finding or one saying the change's result may be
wrong where its tests cannot show it has a next step; the report names it.
This role fixes nothing.

## What the reviewers see

The skill never reviews in its own voice. Instead it:

1. builds a compact diff context with
   `${CLAUDE_PLUGIN_ROOT}/skills/pr-review/scripts/review_context.py`
   (`changed-files.txt` + `pr.diff`, budgeted per reviewer, with process
   artifacts such as chunk files listed but withheld from the diff, and
   declared generated output handled as below);
2. spawns `quality-reviewer` and `security-reviewer` **in parallel, in one
   message**, each with only its context's paths, the checkout to read other
   files from, and the PR number or branch name — no title, no description,
   no summary of intent, no brief;
3. delivers each report verbatim, with `Reviewed head: <sha>` and
   `Reviewed by: <model>` inserted under the H1.

The head is reviewed in a detached worktree outside the repository when the
current checkout is not that head, so a colleague's PR is reviewed without
touching your working tree.

**Generated output a project commits** (regenerated data, reports, plots) is
declared once in `.gitattributes`, the way GitHub already collapses it in a
PR: `out/** linguist-generated`. The context reads it from the committed
`.gitattributes` files at the head (any rule in a clone's own
`info/attributes` switches it off). The quality reviewer gets those files
listed but not diffed, unless one arrived there by rename or copy; the
security reviewer gets them diffed like any other file. A `.gitattributes`
file is never withheld as generated. Whether that output is right is the job
of a deterministic check (rebuild and compare, a validator), not of the code
reviewers.

## What it reads from a project

Nothing is required. When present, the reviewers read `AGENTS.md` → "Domain
rules for code review" and "Release model", and `docs/weak-spots.md`; when
absent they review against the code alone and say so in one line of their
Summary. A diff that changes those files is judged by the rules as they were
before it, and the change is itself reviewed. The reviewers read what a
trust boundary is from the Domain rules' `**Who supplies the inputs:**`
line, and raise no finding that needs a supplier it rules out; a diff that
touches that line is reviewed as if there were none. The skill reads `AGENTS.md` →
Models from the base, never from the head under review, and otherwise uses
its own [`reference/models.md`](reference/models.md), a copy of the
marketplace's table kept byte for byte equal by this repo's tests.

It runs nothing from the checkout under review: no install, no build, no
test, no hook. The context script runs on plain `python3` from the plugin,
and git is the only thing that reads the head. The head's own
`.gitattributes` can still steer git, so the review worktree is checked out
with `GIT_LFS_SKIP_SMUDGE=1` (git-lfs would otherwise download objects from
wherever the head's `.lfsconfig` points), and the script diffs with no
external diff driver and no textconv. A `-diff` or `binary` attribute cannot
hide a text file from the security reviewer: the script re-diffs it as text.

Some changed paths reach no reviewer: process artifacts, build output and
notebooks (`dist/`, `build/`, `coverage/`, `*.ipynb`), and files git shows
only as binary. Each is named in `changed-files.txt`, in the skill's report,
and on a `Not reviewed: <paths>` line under `Reviewed by:` in the report it
was withheld from.

The report headers — `# Code quality review` and `# Security review verdict`,
with the `Reviewed head:` and `Reviewed by:` lines — are a machine contract.
The review-coverage template below reads them, and so do a fixing skill and a
retro where a project has them. Change a header and you sweep every reader.

A posted report is an audit trail, not an authority. On a repository where
people outside the project can comment, anyone can post a comment that looks
like one, so whatever acts on fetched reports must check who wrote them.

## Requirements

- `git`, and Python 3.10+ on `PATH` for the context script, which is
  standard library only.
- For a PR: `gh`, signed in, and a repository on GitHub, to read the PR and
  post the reports. A branch with no PR needs neither.

## Model

The quality reviewer runs on the quality-review tier and the security
reviewer on the security-review tier: each tier's recommended capability and
effort, from the project's `AGENTS.md` → Models, else this plugin's copy of
the table. When the recommended model is not available, the skill falls back
one capability, never below the floor, and names the fallback on the
`Reviewed by:` line. The `reviewer` agent itself declares the coding tier
(`<!-- tier: coding -->`): it orchestrates and does not review, the same tier
the skill's own floor check uses.

Each agent's `model:` and `effort:` lines are stamped from the table by the
repo's `scripts/stamp_models.py`, for harnesses that read only the file.
Passing the model is still the skill's job: if it cannot set it explicitly,
it spawns on the file's model only when that is the one the table asks for,
and otherwise reports that instead of spawning.

## Review coverage

Nothing on GitHub runs the reviews, so a push nobody reviewed looks like any
other. A project that wants that visible can adopt two templates:

| Template | Where it lands |
|----------|----------------|
| [`templates/review-coverage.yml`](templates/review-coverage.yml) | `.github/workflows/review-coverage.yml` |
| [`templates/check_review_coverage.sh`](templates/check_review_coverage.sh) | `scripts/check_review_coverage.sh` (executable) |

The job shows a failed "Review coverage" check on a non-draft PR into `main`
until the current head has both reports posted by an owner, member or
collaborator. To cover PRs into another branch, add it in both places the
file lists branches: `on.pull_request.branches`, and the `case` that keeps a
comment on any other PR from being checked. A head
reviewed with `--only` stays red until the other half is posted. The job
checks out the base branch and never the PR head, and the first PR that adds
it fails once, since the script is not on the base branch yet. Both files are
committed to the project and never regenerated from the plugin.

A project that already has a `review-coverage` job in its
`.github/workflows/pr-guards.yml` (that template, now the `project-manager`
plugin's, carried one until this plugin took it over) deletes that job when it
adopts this workflow; otherwise two workflows post a check named "Review coverage".
