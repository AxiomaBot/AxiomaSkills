---
description: Plan-stage skill — create the roadmap, detail one feature into chunks with specs, or fold a change in as a diff. Attended only.
argument-hint: init | detail <feature> | refine <new goal or change>
---

# Roadmap — develop and maintain the plan

**Tier:** planning (floor everyday) — stop if this session is below it; never
switch the session down. The floor, and the model each capability maps to
on this harness, are in `AGENTS.md` → Models, else
`${CLAUDE_PLUGIN_ROOT}/reference/models.md`. Recommend one capability up for an `init` or
`refine` with open product questions.

Where the `programmer:plan` skill turns one chunk into a build contract,
this skill develops the plan itself: `roadmap.md` (the direction), the plan's GitHub
issues (the feature index: each feature's status, outline and what it waits
on, its chunks, the backlog) and each `docs/features/<slug>/feature.md`
(goal, decisions, chunks with specs, the checkpoint). The issue conventions
and every command for them are in
`${CLAUDE_PLUGIN_ROOT}/reference/issues.md`: read it before the
first write. A plan is a set of decisions, not a document: force the
user's judgment out at the right time, and refuse to spec what it is too
early to spec. A fluent plan that quietly made a product decision for the
user is a failed plan.

## Arguments

- `init` — create or ground-up restructure the roadmap.
- `detail <feature>` — turn an `outlined` feature into a `planned` one: its
  folder, its chunks, their specs, and a chunk issue for each.
- `refine <goal or change>` — fold a new goal, pivot or retro finding in as
  a diff.

Missing or ambiguous → ask which before doing anything else.

## Hard rules

- **Attended only.** No `--auto` mode; refuse one, or an unattended pipeline:
  the user's judgment is the input.
- **Writes:** `roadmap.md` (the direction), `docs/features/<slug>/feature.md`
  (creating the folder in `detail`), and the plan's issues — feature, chunk
  and backlog issues, their statuses up to `planned` and their links —
  through `plan_issues.py`. `refine` also leaves one dated comment on each
  feature issue it changes. No code, tests, or other docs; you may
  *recommend* deferred issues in the report.
- **No second index.** Status, order and the list of features are never
  written into `roadmap.md` or any other file. If GitHub cannot be reached,
  stop and say so.
- **Merged history is immutable at the chunk level.** Never edit, delete or
  reword a chunk whose boxes are ticked, never reword or reopen its closed
  issue, and never backdate an unrun checkpoint. The unbuilt remainder of a feature is what `refine` operates
  on: reorder, add, remove, rewrite it like any unbuilt work.
- **Graded horizon.** Chunks and specs exist only for the current or next
  feature. The one after gets an outline (goal, milestone, checkpoint name,
  dependencies) in its feature issue's body; everything beyond gets one
  paragraph there. Detail
  written before the code it must fit exists is how a plan rots — push back.
- **Product decisions belong to the user.** Every fork gets labelled
  *auto-pick* (an engineering default the builder may take) or *ask-first*
  (a product call). When in doubt it is ask-first — `AskUserQuestion` now,
  in this session, not a marker for later.

## Orientation (all modes)

Read `AGENTS.md`, `ARCHITECTURE.md` (or this project's equivalent),
`roadmap.md`, the plan (`plan_issues.py show`, then the body of every
feature issue this run may touch), every feature file at `building` or
`built`, the open deferred issues, and the newest file in `docs/retros/`. Skim code only to
test whether an outline still matches it. Before proposing anything, report:
features at `built` whose checkpoint has not been signed off (the user
decides whether to plan on top of them), and every live **interim
invariant** — a deliberately temporary design with a named replacement — and
where its expiry is scheduled.

## Mode: `init`

1. **Interview** with `AskUserQuestion`, in this order: the product goal in
   one sentence; the users and what each must be able to do; hard constraints
   (stack, budget, scale, hosting); explicit non-goals; what is decided vs
   open; the riskiest assumption. Keep asking until a wrong guess is
   impossible, not merely unlikely.
2. **Decompose into features as vertical slices.** Each ends with something
   the user can observe and exercise by hand. Order by risk and dependency:
   the riskiest assumption is tested by the earliest feature that can. Note
   for each the features it cannot start before; none means it can start
   now. That is what shows which features can be built in parallel long
   before any of them has a folder.
3. **Apply the horizon**, run the pre-mortem, and write `roadmap.md` from
   `${CLAUDE_PLUGIN_ROOT}/templates/roadmap.md`. Then create the issues:
   `plan_issues.py labels`; one feature issue per feature, in the order they
   should be read (issue order is the page's order), each with its status
   (`outlined` or `idea`), its outline or paragraph as the body and a
   milestone of its own; a "blocked by" link for each feature it cannot
   start before; one backlog issue per backlog line. `detail` the first
   feature.

## Mode: `detail <feature>`

The rolling-wave step — run when a feature is about to start, not before.

1. Confirm the target is the next `outlined` feature. Surface unrun
   checkpoints first and let the user decide.
2. Re-test the outline against the current code: what changed since it was
   written? Which open deferred issues belong here? Which
   interim invariants expire here and must be replaced by a chunk? Fold the
   answers in, asking about anything that is a product call.
3. **Declare the dependencies and the gate.** `depends-on` lists the chunks
   of other features this one needs, as `<feature>/<n>`; the
   `programmer:plan` skill refuses to start until each is on `main`. Start from the feature issue's
   "blocked by" links: each feature named there becomes the specific chunks
   this one needs from it, and the link to a feature it turns out not to
   need is removed. Two features merge into one
   only when B cannot be manually tested without all of A *and* A has no
   user-visible value without B. `dark-ship` names the **server-side**
   enforcement point that keeps the feature invisible until sign-off — a
   config gate, a route guard, an opt-in checked in the service layer, named
   as a backticked code reference. The `check` skill rejects free prose and
   template-only references, but it only checks the *shape of the claim* —
   that the gate exists, is reached on every path and defaults off is yours
   to confirm here and the reviewers' to judge. A feature that genuinely
   cannot ship dark says `feature branch`; only one such feature is in
   flight at a time, which nothing mechanical enforces.
4. **Cut chunks**: one coherent slice each (one feature slice, one
   migration, *or* one script sweep — not all three), sized so the PR diff
   gets one complete review. **The size rule:** the expected diff fits well
   inside the quality reviewer's context cap (`total_cap` in the `reviewer`
   plugin's `review_context.py`) —
   as a rough guide, about 3,000 added lines of code and tests; paths marked
   `linguist-generated` do not count, since the quality review does not read
   them. A chunk that would crowd it is cut where its tasks fall into groups
   that could each ship and be verified alone. State the order and why. The
   outline's `candidate` chunk issues are proposals, not commitments: each
   is kept, retitled, split, or closed as "not planned" with a comment saying
   why.
5. **Write each chunk's spec block** (template below). The Invariants line is
   the most valuable line in this workflow: stated here, it is satisfied
   before review; unstated, the review finds it one round at a time.
6. **Say what running each checkpoint will take.** One `Needs:` line under
   each checkpoint: accounts and credentials, anything paid, real-world
   events and their timing (a live match, a scheduled job), steps that only
   exist after a release, and where it runs — local, or production behind
   the `dark-ship` gate. Ask the user about anything that costs money, has a
   deadline or is theirs to choose; a cost that first shows up when they sit
   down to test is a planning miss. Name a credential and where the user gets
   it, never its value — this line is committed. `local only` is a complete
   answer.
7. Pre-mortem, fix what it finds, create `docs/features/<slug>/` and write
   `feature.md` from `${CLAUDE_PLUGIN_ROOT}/templates/feature.md`. Then make
   the issues match the file, in this order:
   - one chunk issue per `### <n> — <name>` heading, titled `<n> <name>`: a
     kept candidate is retitled and `confirm`ed, a new chunk is created
     under the feature. The body is a sentence or two and a pointer to the
     feature file; the spec block is not copied in, so it cannot drift;
   - a "blocked by" link between chunk issues wherever one chunk needs
     another, including a chunk of another feature named in `depends-on`;
   - each deferred issue folded in at step 2 linked under the chunk that
     takes it;
   - the feature issue's body brought up to date (the outline's open
     questions are now decisions in the file), and
     `plan_issues.py status <slug> planned`.

## Mode: `refine <goal or change>`

1. Restate the change and confirm it. Classify it: new goal / scope change /
   retro consequence / reality-drift correction.
2. Propose a **diff**, never a rewrite: which outlines it perturbs, which
   chunks it adds, removes or reorders, which non-goals it touches. Show it
   before writing anything.
3. Run the consequence checks and state each result: does it **orphan an
   interim invariant** (reschedule the replacement explicitly)? **Invalidate
   an unrun checkpoint** (name the affected items)? **Break a `depends-on`**
   of any planned chunk, or a "blocked by" link of any outlined feature?
4. Apply the agreed diff, to the files and to the issues alike.
5. Leave one dated comment — what changed and why — on each feature issue
   the change touched, so a refinement is never silently absorbed. An
   edited issue body shows the new truth; the comment is the history.

## The pre-mortem (before every write)

- Does every feature end with an **observable milestone**?
- Does every chunk state its **invariants**, including what must be refused?
- Are dependencies explicit "blocked by" links, `depends-on` entries and
  `Depends-on / must-not-break` lines, never prose the reader must infer?
- Is any **product decision disguised as an auto-pick**? Would the user care
  which way it goes? Then ask now.
- Which later feature could invalidate this design? Resequence, or record the
  interim invariant with a locking test and a named expiry.
- Does any chunk break the `detail` step-4 size rule — a diff that would
  crowd the review cap, with tasks that could be cut into groups?
- Walk one real user journey through the chunk order: is the app broken for
  a user at any point between checkpoints?
- **Is every factual claim about existing code true?** Open each cited file
  and confirm the *behaviour* on the path in question, not that the symbol
  exists. Cite the enforcement point — the call site, route, or test — or say
  plainly that nothing enforces it.
- Does an ops precondition (a backup, a restore rehearsal, a dashboard
  setting) say **where its completion is recorded**? Otherwise a satisfied
  gate and a skipped one look the same a week later.
- Do any two parts of the feature contradict each other? Read the order
  rationale against every chunk's tasks and invariants.

## Templates

The chunk's spec block, embedded under each `### <n> — <name>` heading in
`feature.md` (full shape in `${CLAUDE_PLUGIN_ROOT}/templates/feature.md`):

```markdown
### <n> — <name>
- [ ] <task>
- **Invariants:** <properties that must stay true, incl. what must be refused>
- **Decisions:** *auto-pick* — <forks with a recorded default>. *ask-first* —
  <product calls, resolved in the plan skill's conversation>
- **Depends-on / must-not-break:** <prior chunks, files, invariants>
- **Verify:** <the one runtime behaviour /verify exercises>
- **Build model:** <optional capability — set when the reason is already known>
```

Outline (the feature issue's body, after its one-line summary): goal,
observable milestone, checkpoint name, known dependencies, open questions —
no specs. A chunk it already names is a `candidate` chunk issue. Intent: one
paragraph.

## Finish

1. Confirm the written plan passes the pre-mortem and respects the horizon;
   run the `check` skill.
2. Report: what changed, every decision the user made and every auto-pick
   you recorded, which interim invariants are live and where each expires,
   which checkpoints they are building on top of.
3. Land the file changes as their own small PR — a plan bug is the cheapest
   bug this project fixes, and the `reviewer:pr-review` skill reviews
   plan-only PRs like any other. A run that changed only issues has no PR.
   Note what the reviewers see: `roadmap.md` and `feature.md` are fully in
   the diff, a chunk file's content is withheld as a process artifact
   (`review_context.py` → `OMIT_PATTERNS`), and an issue is in no diff at
   all. So a decision you want a reviewer's eyes on belongs in the feature
   file, not only in a chunk file or an issue.
   Next: `/programmer:plan <feature> <chunk>`, or, where a team plugin that
   runs a chunk end to end is installed, that team's command.
