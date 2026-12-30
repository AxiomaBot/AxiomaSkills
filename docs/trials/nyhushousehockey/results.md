# The house hockey trial: results

A family tournament site, built from 23 to 27 December 2026 with a short way
of working instead of this repository's roles: a spec, GitHub issues of one
pull request each, one `build-stage` skill, a `REVIEW.md`, and the owner's
`/code-review` in a session of its own. Only the owner merged. The site went
live and ran the tournament.

`workflow-log.md` beside this file is the record: one entry per stage, written
by the session that built it, copied here unchanged from the project's
repository on 2026-12-27. The project keeps its log and goes on writing to it. This file is what was read out of it. Whether any of it becomes
the method of this repository is decided after the second trial, on AxiomaBets
(a bigger existing codebase), and is tracked in this repository's issues.

## Numbers

- 24 entries in the log, about 6,000 lines of code, four days.
- Lines to read per stage: 8 to 369, typically about 165. One stage came to
  556 and was split before its pull request opened.
- The instructions (`CLAUDE.md`, `REVIEW.md`, the skill) came to about 260
  lines, and nearly every entry says "Changed: nothing".
- The 400-line limit held. It stays in the hockey project as it is; the
  AxiomaBets trial decides what the final form says.

## What worked

- **A spec with worked examples.** The four core stages (table, draw,
  stand-in, knockout) each took one review round with no finding, in 2 to 5
  minutes, because the rule could be written down almost word for word.
- **Small stages, measured, not estimated.** "Do not argue that this stage is
  the exception" is the sentence that made the 556-line stage split.
- **A short instruction set that did not grow.**
- **The owner's `/code-review` in its own session.** In five stages (6b, 8a,
  9, 10b, issue 44) the in-session reviewers passed a fault or called it
  minor, and `/code-review` called it Important. All five were lost results,
  two admins at the same moment, or a rule in the wrong layer.
- **"Then use it as a person would."** The browser found three faults that
  tests and reviews missed: sign-in behind HTTPS, ticks lost after a refused
  save, a message out of sight on a phone.
- **Design approved before the build, and questions asked all at once.** Most
  page stages report "nothing had to be asked".

## What did not work

- **In-session subagent review is weak on severity.** It mostly found
  nothing, at about 75,000 tokens a reviewer, and rated real timing faults as
  minor. It did find three real things early (stages 5b, 8a and 7).
- **`/code-review` skipped `REVIEW.md`** when the session started in the
  folder above the repository.
- **The design canvas had gaps:** whole pages and not a phone's screen, no
  empty states, no board for fewer than ten players or for two people editing
  at once, English only.
- **Sizing at the plan was often wrong.** Stages 3, 8b and 10a each held two
  things. The measurement caught them, but after the work was done.
- **Stages built at the same time collided:** stages 5b and 6a met in eight
  files, and the log itself conflicted on every merge.
- **The skill had holes:** a bug, a rule that shows on two pages, a branch
  that collects several stages before `main`.
- **The front page was built twice,** because what strangers see was not asked
  at the plan.
- **Trying it before the merge was not always possible.** A real sign-in
  could only be tried on the live site, which runs `main`.

## Taken into the second trial

Written into the AxiomaBets copy of the skill
([AxiomaBot/AxiomaBets#167](https://github.com/AxiomaBot/AxiomaBets/pull/167)):

- A timing finding is tried before it is called minor.
- Look at a phone's screen, not at the whole page.
- A bug is built like a small stage. A rule on two pages is one stage.
- Planning a feature into stages is a skill of its own.
- The workflow log is not a file: its lines are part of the stage report
  comment on the pull request, which avoids the merge conflicts.
- The review session starts inside the repository.

## Still open

- Whether 400 lines is right for an existing codebase.
- What one stage is when the code is not new. Hockey said "one rule or one
  page"; AxiomaBets says "one behaviour change, with its files named".
- A test version to try a stage on before the merge, where the live site is
  the only place a thing can be tried.
- Whether the in-session review is worth its cost, or the owner's
  `/code-review` is enough.
- Where the method fits: it relied on a spec that fits in one read, rules
  that can be checked by hand, one owner who answers fast, and a cheap fault
  in production.

## Three voices to harvest

Decided with the owner on 2026-12-29. A method is judged by three voices, and
all three land in the project's own repository, so that one script here can
collect them from every project.

| Voice | Written by | Lands as |
|---|---|---|
| The builder | The session, at the end of a stage | The workflow-log lines of the stage report |
| The owner | A session, after his yes; and what GitHub records anyway | An issue labelled `finding`; the pull request's review findings and rounds |
| The users | The site's feedback, or the owner passing it on | An issue labelled `bug` or a feature request, tied to the stage that caused it |

The owner's voice was the missing one. He does not use a keyword: a session
notes what he says about the way of working and asks once, at the end,
whether to log it. And his review is of the instructions (skills, agents,
`CLAUDE.md`, `REVIEW.md`), not of the code: `/code-review` does that.
