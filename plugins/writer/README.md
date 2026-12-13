# writer

A role that writes, rewrites or summarises prose in a plain, honest, peer-to-peer voice. Reach
for it whenever the words matter and the reader is a person: an evidence or work record, an
analysis note, a report section, a CV or cover-letter paragraph, an orientation summary, an
email that has to read as human rather than generated.

It has one skill, `write`, and one agent, `writer`. The skill holds the method. The agent is
the delegated entry: it preloads the skill, so a delegated job is done from the same text as
an attended one. The role card is [`ROLE.md`](ROLE.md).

## Why it exists

Most model-written prose fails the same way regardless of subject: it reaches for the
ready-made phrase instead of the plain word, dresses ordinary work up as something grander, and
drifts into a register the person who did the work would never speak in. `writer` is built
against that failure mode directly — it carries Orwell's six rules and the reasoning behind
them, plus a word-choice test aimed at the two ways register drifts even when every individual
word is correct English: reaching for a report-and-management word for something the author
lived through directly, and letting a metaphor take over from the plain noun it stands in for.

## Using it

Both entries take the same input:

- **job** — `write`, `rewrite`, or `summarise`.
- **source or draft** — inline text or a file path.
- **genre** — record/narrative, analysis, persuasive record, reference/orientation, or
  correspondence (it infers one if you don't say).
- **author** (optional) — whose voice this is, for the register test.
- **audience** (optional) — who reads it; a peer in the same field if you don't say.
- **length** (optional) — a word budget.
- **output** (optional) — a path to write the result to.

Attended, run the skill in the main session. It asks for whatever you left out:

```
/writer:write rewrite wiki/evidence/draft.md
```

Delegated, hand the job to the `writer` subagent. A subagent cannot ask, so it infers what is
missing:

```
Use the writer agent: job rewrite, genre record, author <name>, source
wiki/evidence/draft.md, output wiki/evidence/draft.md.
```

It reads only what it is given, plus one project style file if present — never the rest of the
repository — so a draft never picks up a phrase or a fact that does not belong to it.

## Model

The agent declares the `everyday` capability and no effort (`<!-- tier: everyday -->`), and its
`model:` line is stamped from the models table by `scripts/stamp_models.py`; it is not set by
hand. A delegated job runs on that model. The skill runs on whatever model the main session
uses.

## Specialising it for a project

Add a `writing-style.md` at the consuming project's repo root (or `.claude/writing-style.md`)
and the writer treats it as authoritative on top of its own defaults: house genre floors,
register examples calibrated to the team's own vocabulary, a technical-term allowlist, and
formatting rules all override the built-in method where they conflict. Nothing in the method
itself is specific to one project, one domain, or one house style — the override file is how a
team makes it theirs.
