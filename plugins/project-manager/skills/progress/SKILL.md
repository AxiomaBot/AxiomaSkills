---
description: Render the roadmap as one HTML page on demand — what shipped, what can be built now and in parallel, each feature's manual-checkpoint progress, and what waits on what — then publish it or hand over the file. Read-only.
argument-hint: "[<target-feature>]"
---

# Progress — the roadmap as a page

**Tier:** coding (floor scoped) — stop if this session is below it; never
switch the session down. The floor, and the model each capability maps to
on this harness, are in `AGENTS.md` → Models, else
`${CLAUDE_PLUGIN_ROOT}/reference/models.md`.

Draw where the project stands, from the GitHub issues and the files the
other skills keep current. **This skill writes nothing**, to the project or
to an issue. It writes one HTML file outside the repository and hands it
over.

Target: `$ARGUMENTS`. If it names a feature, the page ends at that feature
and marks it as the destination (for "from here to go-live", say). If it is
empty, the page shows the whole roadmap. The user may name the end point in
words ("to go-live", "to v1"). Map that to the feature it means. If two
could fit, ask when attended; unattended, leave the target off and say so.

## What the page shows, and where each part comes from

`${CLAUDE_PLUGIN_ROOT}/scripts/progress.py` does all the
reading and drawing. Its docstring is the contract, so don't re-derive a rule
by hand.

- **Shipped**: the closed feature issues, in issue order.
- **Ahead**: the open feature issues, in **waves**. Wave 1 is everything that
  can start now, and features in the same wave can be built in parallel.
  What a feature waits on is its issue's "blocked by" links plus its
  `feature.md` `depends-on`. A line joins a feature to what waits on it in
  the next wave, solid when met and dashed while waiting; every other edge,
  including what a feature waits on from Shipped, shows as a chip only. The
  header counts the waves ahead (or to the target): the sequential steps
  left.
- **Manual checkpoint progress**: ticked out of total top-level items per
  `##` checkpoint in each feature's `manual_tests.md`, and the sign-off line.
- A **status disagreement** between a feature's issue and its `feature.md`
  shows as a chip on that feature. The page reports the disagreement but
  can't say which is right.

Features with no "blocked by" link between them all land in wave 1. If that
is not true of the project, the order has not been declared: say so, and
that the `roadmap` skill's `refine` mode is what adds a link. Don't add one
yourself: this skill writes nothing, and what waits on what is a planning
call.

The page does not show chunk-level build progress, dates or forecasts, and it
has nothing that isn't in the issues or those files.

## Steps

1. **Read, don't write.** Read `roadmap.md` and the plan
   (`python3 ${CLAUDE_PLUGIN_ROOT}/scripts/plan_issues.py show`).
   Then read `feature.md` and
   `manual_tests.md` for each feature in flight (`planned`, `building`,
   `built`) and for the most recently done one. Run `git log --oneline -15`
   to see what just landed. Nothing else is needed.

2. **Write the words.** These are the only judgment in this skill, and every
   fact in them has to come from a file you just read:
   - The headline: one sentence of current state, in plain words, around
     70 characters at most. Name the last thing that finished and the
     distance left, e.g. *"Burn-in gate cleared. Seven features to
     go-live."* Invent nothing, and don't cheerlead.
   - The summary: one to three sentences covering what just finished, what
     is next, and what that next item waits on.
   - Notes, each `<slug>=<text>`, **at most three**: facts the page can't show
     otherwise, such as a verdict, a measured number against its limit, or a
     condition attached to a sign-off. Copy each one from the file that
     records it (an ADR, a `manual_tests.md` result). A note is optional.
     Leave it out rather than pad it.

3. **Render** with the project's own Python (see `AGENTS.md` → Commands; the
   script is stdlib-only):

   ```bash
   python3 ${CLAUDE_PLUGIN_ROOT}/scripts/progress.py \
     --root . --out <path> [--target <slug>] \
     --headline-file <dir>/headline.txt --summary-file <dir>/summary.txt \
     [--note-file <dir>/note-1.txt ...]
   ```

   - **Text you wrote or copied never goes on the command line.** Write the
     headline, the summary and each note (one `<slug>=<text>` per file) to
     its own file in a temporary directory outside the repository, with your
     file-writing tool, not the shell, and pass the files. The script reads
     them as text, so nothing in them, quotes, `$(…)` or backticks, can
     reach a shell. `--headline`, `--summary` and `--note` still take the
     text directly, for a person typing it; don't use them here.
   - Put `<path>` in the session's scratchpad or temp directory, **never
     inside the repository**, unless the user names a path. A generated page
     in the tree is an untracked file for the next skill to trip over.
   - Add `--fragment` when the page will be published through a tool that
     wraps it in its own document skeleton (an HTML artifact tool does).
     Without it the file is a complete document to open in a browser.
   - Exit 2 means a bad argument, a file that could not be read, no
     `roadmap.md`, or issues that could not be read, and the message names
     it. Fix the argument; never edit the project to fit the script. If GitHub cannot be reached, say so and
     stop: there is no page without the issues.

4. **Hand it over.** If this session has a tool that publishes an HTML page
   (an Artifact tool, for example), publish the file and give the link.
   Within one conversation, republish the same path so the link stays the
   same. With no such tool, give the file's path to open in a browser.

5. **Report** in two or three lines: the link or path, and the one fact the
   page leads with. If the page shows a status-disagreement chip, name it and
   point to `/project-manager:check`. Don't fix it here: which of
   the two is right is the human's call, and this skill writes nothing.
