# The plan lives in GitHub issues

The work items of a project are GitHub issues: features, their chunks,
deferred entries and the backlog. Status, order and what waits on what are
read from the issues, never from a file. The repository keeps what a builder
or a reviewer reads from a checkout: `roadmap.md` (the direction),
`docs/features/<slug>/feature.md` (a feature's decisions and chunk specs),
the chunk files, `manual_tests.md`, the retros and `docs/weak-spots.md`.

Every skill reads this file rather than restating it.

## The four kinds

| Kind | Label | Title | Where it sits |
|------|-------|-------|---------------|
| Feature | `feature` | `Feature: <slug>`, free text after the slug | Its own milestone. Body: one line saying what it is, then its outline (goal, observable milestone, checkpoint, known dependencies, open questions), or one paragraph while it is an `idea` |
| Chunk | `chunk` | `<n> <name>`, starting with the chunk id | A sub-issue of its feature. Body: a sentence or two and what it owns; the spec block is in `feature.md` |
| Deferred entry | `deferred` | What is wrong, in a few words | A sub-issue of the chunk or feature expected to take it, when one is known |
| Backlog item | `backlog` | The idea, in a few words | Nowhere; it is not scheduled |

Two more labels cut across them. `candidate` marks a chunk named in an
outline that the `roadmap` skill's `detail` mode has not confirmed.
`needs-human` marks anything that waits on the human: a decision, a
measurement, a manual test.

## Status and order

- **A feature's status** is one `status:<value>` label while it is open:
  `idea`, `outlined`, `planned`, `building`, `built`. A closed feature is
  `done`. Closing it is the human's, at sign-off. A feature dropped from the
  plan is closed as "not planned" and every reader skips it.
- **The status is also in `feature.md`'s frontmatter** once the feature has a
  folder. The two must agree, and `workflow check` reports it when they do
  not. It cannot say which is right, and neither can you: ask.
- **A chunk is open until its pull request merges.** The pull request body
  says `Closes #<chunk issue>`, so the merge closes it. Nobody closes a chunk
  issue by hand.
- **Order is "blocked by" links.** Between features, a link says one cannot
  start before the other; a link to one chunk issue of another feature says
  it needs only that chunk. `depends-on` in `feature.md` stays the gate the
  `plan` skill enforces, because it is checked against `main`, where a merge
  is a fact and an issue's state is only a claim.
- **A feature's milestone** holds the feature, its chunks and the deferred
  entries it takes. A new sub-issue inherits its parent's.

## Deferred entries

Actionable only: something a later chunk can pick up and finish. A decision
record is not one; it belongs in the feature file or the project's decision
log. The body is three lines:

```markdown
- **Found:** <feature>/<chunk>, or the pull request it came out of
- **What:** <one or two sentences>
- **Why not now:** <what put it out of the chunk's scope>
```

The pull request that lands an entry closes it with `Closes #<n>`. One that
turns out to need nothing is closed by hand with a comment saying why.
Before filing one, search the open and closed `deferred` issues for the same
gap, by substance: filing it twice is how a tracker stops being read.

## Rules for anything written to an issue

- **An issue is held to the same rules as a committed file.** No secret, no
  credential value, and nothing the project's `AGENTS.md` keeps out of
  tracked files (an address, a customer's data). An issue keeps its edit
  history and cannot be scrubbed the way a file's history can.
- **One paragraph per line.** GitHub renders a line break inside a paragraph
  of an issue body as a line break, so hard-wrapped text reads as a ragged
  column. Write the body to a file with unwrapped paragraphs and pass the
  file.
- **A change to the plan is recorded where it happened:** one dated comment
  on each feature issue a `roadmap refine` touches, saying what changed and
  why. Edit the body to the new truth; the comment is the history.
- **Never reword or reopen a closed chunk issue.** It is merged history.
- **Nothing here touches a GitHub Project.** A board is fed by the Project's
  own "auto-add from repository" and "item closed" workflows, which the
  human switches on once. A session's token usually cannot reach a Project,
  and no skill depends on one.

## Commands

All through `gh api` and GitHub's REST API, which is what a cloud session can
reach. Run them from the project's root with the project's own Python
(`CLAUDE.md` → Commands); the script is standard library only. `gh` fills in
`{owner}` and `{repo}` itself, so type those braces literally.

```bash
P=${CLAUDE_PLUGIN_ROOT}/skills/workflow/scripts/plan_issues.py

python3 $P show                        # the whole plan as JSON: read this first
python3 $P labels                      # create the labels the plan uses
python3 $P create --kind feature --title 'Feature: <slug>' --body-file <file> \
    --status outlined --milestone '<milestone title>' [--blocked-by <n> ...]
python3 $P create --kind chunk --title '<n> <name>' --body-file <file> \
    --parent <feature issue> [--candidate] [--blocked-by <n> ...]
python3 $P create --kind deferred --title '<title>' --body-file <file> \
    [--parent <chunk or feature issue>] [--needs-human]
python3 $P create --kind backlog --title '<title>' --body-file <file>
python3 $P status <slug> <status>      # swaps the label; done closes, any other reopens
python3 $P confirm <n> [<n> ...]       # drop `candidate` from chunk issues
python3 $P link --parent <n> --child <m>
python3 $P block --issue <n> --by <m>
```

`show` gives every feature with its status, its first body line, its
`after` list (the slugs, or `<slug>/<chunk id>`, it is blocked by) and its
chunk issues, plus the open deferred entries (with the issue each sits
under) and the backlog. It does not carry bodies. For those, and for the
few writes the script leaves out:

```bash
gh api "repos/{owner}/{repo}/issues/<n>"                                  # one issue, body included
gh api "repos/{owner}/{repo}/issues?labels=deferred&state=all&per_page=100"   # every deferred entry
gh api -X PATCH "repos/{owner}/{repo}/issues/<n>" -F body=@<file>         # replace a body
gh api -X PATCH "repos/{owner}/{repo}/issues/<n>" -f title='<title>'
gh api -X POST "repos/{owner}/{repo}/issues/<n>/comments" -F body=@<file>
gh api -X PATCH "repos/{owner}/{repo}/issues/<n>" -f state=closed -f state_reason=not_planned
```

Removing a "blocked by" link or a sub-issue link takes the other issue's
database `id` (the `id` field of the issue, not its number):

```bash
gh api -X DELETE "repos/{owner}/{repo}/issues/<n>/dependencies/blocked_by/<id of the blocker>"
gh api -X DELETE "repos/{owner}/{repo}/issues/<parent>/sub_issue" -F sub_issue_id=<id of the child>
```

If a call fails because GitHub cannot be reached or refuses the token, stop
and say so. Never fall back to writing the plan into a file: a second index
is the thing this layout removes.

## Who writes what

| Skill | Writes |
|-------|--------|
| `workflow init` | The labels; on a migration, every issue the old plan becomes |
| `roadmap` | Feature, chunk and backlog issues: bodies, statuses up to `planned`, links, the refinement comment |
| `plan` | Nothing. It reads the chunk's issue and the deferred entries under it |
| `build` | A deferred issue for what it finds out of scope; `Closes #<n>` lines in the pull request body |
| `handoff` | The feature's status: `building`, `built`, or back from `done` |
| `fix-review` | A deferred issue for a security-relevant finding it does not fix |
| `retro`, `progress`, `pr-review`, the reviewer agents | Nothing |
| The human | Closing a feature at sign-off, and anything on the board |
