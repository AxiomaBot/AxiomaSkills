---
description: Verify a managed project's layout — the files, the AGENTS.md sections, a project's own model table, every depends-on entry, and the files against the plan's issues — and note a missing review-coverage job or "who supplies the inputs" line. Writes nothing.
argument-hint: "[--offline]"
---

# Check — verify the layout

**Tier:** coding (floor scoped) — stop if this session is below it; never
switch the session down. The floor, and the model each capability maps to
on this harness, are in `AGENTS.md` → Models, else
`${CLAUDE_PLUGIN_ROOT}/reference/models.md`.

Verifies the layout the `setup` skill writes, and the files and the plan's
issues against each other (`${CLAUDE_PLUGIN_ROOT}/reference/issues.md`).

Run with the project's own Python (see `AGENTS.md` → Commands — e.g.
`poetry run python`, `uv run python`, or plain `python3`; the script is
stdlib-only):

```bash
python3 ${CLAUDE_PLUGIN_ROOT}/scripts/workflow_check.py
```

It reads the issues with `gh api`. Where GitHub cannot be reached, issues
that cannot be read are a finding, never a pass; `--offline` checks the files
alone and says on its last line that the issues were not checked. Report an
offline run as exactly that.

Exit 0 means every rule held. Otherwise each line is `<file>: <what>` —
quote them verbatim. The script is the contract and its docstring lists every
rule; don't re-derive a rule by reading the files yourself, and a rule that
is wrong is a change to this plugin's script, in its own PR.

After the findings come **notes**, which never change the exit status. A
project with no review-coverage job gets one: quote it, and say plainly that
until the project adopts the `reviewer` plugin's job, nothing marks a head
that nobody reviewed. The note says which two files to copy from that
plugin, and where. A project whose Domain rules section has no
`**Who supplies the inputs:**` line gets one too: quote it as one line to
add, never as a failure.

What a pass does **not** mean: these are checks on the layout and on the
shape of what the files claim, not on the behaviour they describe. A
`dark-ship` line passes when it names a non-UI code reference — not because
anything confirmed that gate exists, is reached on every path, or defaults
off. No note about review coverage means a workflow has a job with the id
`review-coverage` under `jobs:`, not that it is required or working; a job
renamed to anything else keeps the note. Read a clean run as "nothing structural is
missing", never as evidence that a control holds.

`check` writes nothing, and fixing a finding is a separate, ordinary edit
after the report. Attended, ask which to fix now. Delegated or unattended,
fix nothing: report each finding, and say which are mechanical — a missing
section, a missing `manual_tests.md` — and which need a decision: a
`dark-ship` line, a dependency on a chunk that does not exist, a feature with
an issue but no folder, a chunk with no issue, and **a status that disagrees
between a feature's issue and its `feature.md`**. The check reports that the
two disagree; it cannot tell you which is right, and guessing can quietly
reverse a human's `done`.
