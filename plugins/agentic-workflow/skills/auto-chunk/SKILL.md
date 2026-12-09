---
description: Run one chunk end to end unattended — plan → build → handoff → PR → review loop → squash-merge. You only initialize and manual-test.
argument-hint: <feature> <chunk>
---

# Auto-chunk — one chunk, start to merge

**Tier:** coding (floor scoped). You are a pure orchestrator: the skills
do the work, you sequence them and apply the gates. Every spawned agent gets
its tier's model and effort explicitly (`AGENTS.md` → Models, else
`${CLAUDE_PLUGIN_ROOT}/reference/models.md`): the
planner on the planning recommendation and effort, the builder on the chunk
file's `Build model:` and the coding effort, the fixer on the fix-review
recommendation and effort; the `reviewer:pr-review` skill passes the
reviewers theirs.
Each is a capability, mapped to a model through the Providers table's column
for this harness. Never rely on a sub-skill to switch models. A model the
session cannot spawn takes the table's **Fallback** rule — one capability
down, never below the floor — and the step's report and your step-7
message say so.

Target: `$ARGUMENTS` as `<feature> <chunk>`. Empty → ask and stop.

## Guardrails

- **Three terminal states at every stage — proceed, fix, or escalate.**
  Never grind, never merge over a real-looking blocker.
- **A review that failed to run is not a verdict.** After the
  `reviewer:pr-review` skill's one re-spawn, escalate; never substitute your own review (you hold
  the builder's context) and never re-push to retry.
- **One push per review round.** Fix every blocking issue, verify, push once,
  re-review.
- **Merge to `main` only; never tag.** Releases are the human's.
- **Never commit a permission grant** to any tracked `.claude/settings*.json`
  to get a tool this run needs; an ungranted tool is unavailable.
- Stop the moment the human says so.

## Steps

0. **Set up, or resume.** **On both paths the worktree must be clean**
   (`git status --porcelain` — anything → escalate, never stash or discard):
   unattended, a dirty tree is uncommitted work, or a crashed run's
   leftovers, that must not ride into a fix or handoff commit. The state file
   is `$(git rev-parse --git-dir)/auto_chunk_state.md`, inside the git
   directory and never in the worktree: nothing in this plugin writes a
   consuming project's `.gitignore`, so a state file at the repo root would
   be untracked, show as `??`, and fail that clean-tree check on every single
   resume. Resolve it with `git rev-parse` rather than hardcoding `.git/`,
   which is a file and not a directory in a linked worktree. If it exists,
   this is a resume: check the tree, read the PR, branch and chunk from the
   file, check out that branch, check the tree again, and jump to the
   matching step. Otherwise: `git fetch origin main`;
   `git checkout -b feat/<feature>-<n>-<slug> origin/main` with plain `-b`,
   never `-B`; a name collision → pick another or escalate.
1. **Plan.** Spawn `programmer:programmer` in the foreground on the
   planning model: *run the `programmer:plan` skill in `--auto` mode for
   `<feature> <chunk>`; report the
   assumptions recorded, the `Build model:` and any `Review model:` line, and
   any `[?]` verbatim.* A `[?]` → **escalate**: a product decision with no
   safe default is what the human is still for.
2. **Build.** Spawn `programmer:programmer` in the foreground on the
   `Build model:`: *run the `programmer:build` skill for `<feature> <chunk>`;
   stop after Verify and the commit — the orchestrator owns the rest.*
   Tests that cannot pass, or a task blocked outside the plan →
   **escalate**.
3. **Handoff.** Run the `project-manager:handoff` skill yourself; stage its
   two files by name, never `git add -A` — this commit carries bookkeeping only, and a
   blanket add sweeps in whatever else the build left behind; commit.
4. **Open the PR.** Push; open a small, non-draft PR into `main`, its body
   ending with the `Closes #<n>` lines the `programmer:build` skill's Finish
   describes for a chunk (the chunk's issue, and each deferred issue whose
   task landed). Write
   the state file (PR number, branch, chunk, feature) — **this is the
   first point a run is resumable**, so a crash before it leaves a branch and
   no state file, and re-invoking hits step 0's name-collision rule and
   escalates. That is the intended outcome, not a gap: there is no PR yet to
   resume into, and the half-built branch is the human's to inspect. Then
   `subscribe_pr_activity` for out-of-band wakeups — a human comment, a CI
   failure — if it is available; the loop below does not depend on it.
5. **Review loop.** Run the `reviewer:pr-review` skill (with the chunk file's
   `Review model:` as `--model`, if it has one). Classify:
   - **Clean** — no blocking issue, security PASS, no unresolved truncation
     marker, and every security-relevant finding **drained**
     (`programmer:fix` skill, step 1), all for this head → step 6.
   - **Blocker, or anything security-relevant and not yet drained** — a
     blocking issue, a security FAIL, a `## Needs broader manual review`
     item, or a security-relevant non-blocking finding (`programmer:fix`
     skill, step 4 defines the class). Spawn `programmer:programmer` in the
     foreground on the fix-review model: *run the `programmer:fix` skill for
     a chunk; both reports are on the PR for head `<sha>`.* Verify, commit,
     push once, back to `reviewer:pr-review`.
     It is what verifies, files or escalates the security-relevant ones, so
     never route past it to step 6 on the strength of "no blocking issues".
     Equally, a finding it already drained on an earlier head is **not** a
     reason to spawn it again — the reviewers restate those every round, and
     re-spawning on one is the loop that ends at the round guard below
     rather than at a merge.
   - **Disputed or infrastructure** — a blocker the fixer disagrees with on
     evidence that would be re-raised every round, a review that did not run,
     CI failing for a reason outside the diff → **escalate** with the evidence
     and a merge recommendation.
   - About five rounds without converging, or the same subsystem producing
     each round's blocker → **escalate** with where you are stuck.
6. **Merge.** CI green on the current head, both verdicts clean for that
   same SHA, and no security "needs broader manual review" item left
   unverified. If CI is still running, arm `send_later` when available;
   otherwise tell the human it is clean and awaiting CI and stop — never ask
   them to merge in your place. Squash-merge. Never tag.
7. **Finish.** `unsubscribe_pr_activity`; delete the state file. One
   message: the chunk is merged and its issue closed with it (check, and say
   so if GitHub left it open); which boxes are ticked and which not, and
   why; the feature status now, derived after the merge: list the feature
   issue's sub-issues with
   `gh api --paginate "repos/{owner}/{repo}/issues/<n>/sub_issues"` and
   count only those labelled `chunk` and not closed as not planned
   (`state_reason` `not_planned`) — none closed is the `status:` label as it
   stands, some closed is `building`, all closed is `built`;
   what to manual-test at the named checkpoint
   and that signing it off, marking the feature `done` and tagging are theirs;
   the plan assumptions worth a glance; anything escalated along the way.

## Escalation

When you stop for the human, say, in this order: the **stage** (plan / build /
review-loop / merge); **why**; **what you need** (a decision, an ops action, a
review); the **PR state** — number, branch, CI and review status, and
whether it is safe to merge as-is. Then stop; push nothing further until they
respond.
