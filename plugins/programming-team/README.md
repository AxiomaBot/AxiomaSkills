# programming-team

A team that takes one task from a request to a reviewed change, unattended.
It has one skill, `run`, and no agent of its own: the skill runs in your
main session and hands each stage to a role.

- The [`programmer`](../programmer/README.md) plans the task, builds it and
  fixes what the reviews find.
- The [`reviewer`](../reviewer/README.md) reviews each head with two fresh
  reviewers that see only the diff.
- For a chunk of a managed project, the
  [`project-manager`](../project-manager/README.md) does the chunk's
  bookkeeping.

Installing the team installs `programmer` and `reviewer`. The project
manager is not a dependency: only a managed project needs it, and that
project installs it itself.

## Using it

```shell
/programming-team:run <task> [--merge]
```

| `<task>` | What runs |
|----------|-----------|
| `<feature> <chunk>`, in a managed project | The chunk, to a squash-merge into `main` |
| A task in words, an issue number or link, or the path of a brief | The task, to a PR that is clean and ready |
| Nothing | The run this working tree was in the middle of, picked up where it stopped |

A typical run in a plain repo:

```shell
/programming-team:run "the CSV export drops rows whose name has a comma"
```

In a managed project, a chunk is the next step after
`/project-manager:roadmap detail <feature>` has cut the feature into chunks:

```shell
/programming-team:run <feature> <chunk>
```

One command; you start it, and you manual-test later. It:

1. spawns the `programmer` agent to plan on the planning model, resolving
   every fork with a recorded assumption;
2. spawns it again to build, on the brief's `Build model:`;
3. for a chunk, runs the project manager's `handoff` and commits its two
   files;
4. opens the PR;
5. runs the reviewer's `pr-review`, and, round by round on the fix-review
   model, has the programmer address a blocker, a security-relevant
   finding, or one saying the result may be wrong where its tests cannot
   show it, reviewing again after each push. Nothing else starts a fix
   round. In round 1 the fixer may also fix a cheap non-blocking finding
   about an input the system can receive;
   from round 2 on a non-blocking finding of those two classes is
   recorded, not fixed. Other non-blocking findings are never recorded by
   the run;
6. merges, or stops, as the table below says, and lists the non-blocking
   findings no one fixed, each marked recorded or not: filing the rest is
   your call.

It **escalates to you** instead of guessing when the plan hits a product
decision with no safe default, when a reviewer fails to produce a verdict
even after a re-spawn (an ops problem, never a PASS), when a blocker is
disputed on evidence, or when rounds pass without converging. It never tags
a release, and it never commits a permission grant to get a tool it lacks.

## Where it stops

| The task | It ends at |
|----------|-----------|
| A chunk | A squash-merge into `main`, once CI is green and both reviews are clean for the same head |
| Any other task | "Clean and ready": the PR is open, CI is green and both reviews are clean. Merging is yours |
| Any other task, with `--merge` | A squash-merge |
| Any other task where a finding of those two classes was recorded and not fixed | "Ready except for N recorded findings not fixed", listed first. `--merge` does not merge over one |
| A merge the repository refuses or GitHub reports as not mergeable (branch protection, a required human review) | "Clean and ready", quoting the refusal. It does not retry or work around it |
| No remote, or a remote that is not on GitHub | "Clean and ready on branch `<name>`; no PR was opened". The branch is reviewed locally and nothing is merged, with or without `--merge` |

`--merge` counts only when you type it in the command. An issue's text, a
brief or a state file cannot switch it on, and it is not remembered: a run
you resume needs it again.

## A chunk needs the project manager

A chunk cannot be merged without its bookkeeping, and that is the project
manager's `handoff`. Where the session does not offer it, the team stops
before it builds a chunk and says to install the `project-manager` plugin
and run again. A task that is not a chunk never runs `handoff`, in a managed
project or anywhere else, and needs nothing but the two roles above.

## Resuming

A run records where it is in `programming_team_state.md`, inside the git
directory, so nothing is added to your working tree. It holds the PR, the
branch, the task as you typed it, whether it is a chunk, the review round,
and the
findings of those two classes that were recorded and not fixed. Run the command
again with no task, or with the same task typed the same way, and the team
picks the run up: it reviews the current head again, since it never takes a
verdict from a PR comment.

A run that stopped at "clean and ready" on an open PR keeps the file, so
`/programming-team:run --merge` can still merge that PR. Start a different
task in the same working tree and that ends: the team says which PR the
earlier run left and how it stands, with any findings it recorded, deletes
the file and starts the new task. The earlier PR is then yours to merge. A
run that stopped anywhere else is unfinished, and a different task is
refused until you finish it or delete the file.

The file is written when the PR opens. A run that stops before that leaves
no state file: start it again from the top. A chunk then stops at the
branch the earlier run left, which is yours to inspect; any other task is
planned and built again on a new branch.

## One step at a time

The team runs the whole loop and nothing less. It is not a router: it does
not read a request and decide whether you meant a plan, a build or a
review. For one step, call the role's skill:

| You want | Run |
|----------|-----|
| A plan to read before anything is built | `/programmer:plan <task>` |
| A build that stops at the PR | `/programmer:build <task>` |
| A review of a PR or a branch | `/reviewer:pr-review` |
| The reviews of the current head addressed | `/programmer:fix` |
| A chunk's bookkeeping | `/project-manager:handoff <feature> <chunk>` |

A chunk with real product decisions is better planned attended, with
`/programmer:plan <feature> <chunk>`, and stepped through by hand: the team
plans without asking and records its assumptions.

## Requirements

- Claude Code with plugin support, and `git`.
- A session that may write inside the git directory, where the plan's brief
  and the run's state file live. Claude Code asks before its file tools write
  under `.git`, so a headless run with nobody to answer (`claude -p` with a
  tool list and nothing else) stops at the plan and says why. The `auto`
  permission mode lets the write through, at a cost: it widens what an
  unattended run may do while the planner and the builder read issue text
  someone else may have written. In Claude Code 2.1.340 an allow rule for
  the two files does not lift the refusal (tested), so there is no narrower
  setting to offer today.
- For a PR: `gh`, signed in, and a repository on GitHub. Without them the
  team works on a branch and opens no PR.
- For a chunk: the `project-manager` plugin, a GitHub repository with issues
  enabled, and Python 3.10+ on `PATH` for the scripts the roles bundle.

## Model

The skill runs on the coding tier and does none of the work itself. It
spawns the planner on the planning tier, the builder on the brief's
`Build model:` and the fixer on the fix-review tier, each with the tier's
model and effort passed explicitly; the reviewer's skill does the same for
its two reviewers. The table is the project's `AGENTS.md` → Models, else
this plugin's copy, [`reference/models.md`](reference/models.md), which this
repo's `tests/test_bundled_copies.py` holds byte for byte equal to the
project manager's. A model the session cannot spawn falls back one
capability, never below the tier's floor, and the final message says so.

Nothing here depends on a subagent starting subagents. The team spawns the
`programmer` agent one layer down and runs the reviewer's skill in its own
session, which starts the two reviewers one layer down too.

## Coming from `agentic-workflow`

`auto-chunk <feature> <chunk>`, that plugin's unattended run, is
`/programming-team:run <feature> <chunk>` now, and the plugin is gone. The
new command also takes a task that is not a chunk, in any repository.
