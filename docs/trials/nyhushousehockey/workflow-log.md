# Workflow log

One entry per stage, written by the session that built it. It is about how
the work went, not about the code: this project is also the trial of a
shorter way of working, and these notes decide what is kept. The 400-line
limit in the skill is a first guess: after three stages the Numbers and Size
lines here say whether to lower or raise it.

```
## Stage <n>, <date>
**Went well:** <what the instructions made easy>
**Went badly:** <where you lost time, guessed, or were stopped>
**The instructions:** <a sentence that helped, one that got in the way, one
that was missing; quote it>
**Changed:** <any edit you made to CLAUDE.md, REVIEW.md or the skill, and why>
**Numbers:** <lines to read (as the skill measures them), lines of tests,
review rounds, findings fixed and not fixed>
**Cost:** <subagents started and the tokens each reported>
**Size:** <was the stage split, at the plan or after measuring; any
Important finding the first review missed and the second found; did the
owner say the PR was too much to read>
```

## Stage 1, 2026-12-23
**Went well:** the stage's "Done when" line was enough to build from; no
question for the owner came up before building.
**Went badly:** `/code-review` ran but said it did not follow `REVIEW.md`,
because the session had not started inside this repository. A fresh subagent
with `REVIEW.md` did the review instead. `next dev` wrote its own `AGENTS.md`
into the repository; that is switched off in `next.config.ts`. The front page
was built again after the owner saw it: he wanted it dark, much shorter, in
English and with nothing personal. What strangers see was his to decide, and a
question about it at the plan would have saved the round.
**The instructions:** helped: "Then use it as a person would"; it showed the
decoration running behind the text on a phone, and the `AGENTS.md`. Missing:
what to do when `/code-review` runs but skips `REVIEW.md`; the skill only
covers "cannot run".
**Changed:** `CLAUDE.md` → Commands, filled in as the stage asks, and the line
on site text, after the owner's answer: pages open to anyone are in English and
name no family. Nothing in `REVIEW.md` or the skill.
**Numbers:** 243 lines to read, 11 lines of tests, 3 review rounds (the third after
the owner's changes), 3 minor findings fixed, 0 not fixed.
**Cost:** effort level not recorded (it is set outside the session);
`/code-review medium`; about 7 minutes, then 5 for the owner's changes; 3 subagents, 72,223,
68,525 and 69,944 tokens.
**Size:** not split. No Important finding in any round.

## Stage 2, 2026-12-23
**Went well:** "Then use it as a person would" found the one real fault:
behind an HTTPS address the site called itself `localhost`, and Google would
have refused every sign-in. A stand-in for Google and a small HTTPS proxy,
both thrown away, showed it. Neither the tests nor the reviews would have.
**Went badly:** next-auth inside Vitest took a few tries: it needs Next.js'
own set-up and headers.
**The instructions:** helped: "Hiding a button is not a check". In the way:
stage 2 asks for a real sign-in before the merge, but the public address only
runs `main`, so that sign-in has to be local or come right after the merge.
**Changed:** `CLAUDE.md` → Commands: running the site now needs a database.
And the line on site text, after the owner's answer: English everywhere.
Nothing in `REVIEW.md` or the skill.
**Numbers:** 157 lines to read, 72 lines of tests, 2 review rounds, 1 minor
finding fixed, 3 minor not fixed.
**Cost:** effort level not recorded (it is set outside the session); fresh
subagents with `REVIEW.md` instead of `/code-review`; about 10 minutes;
3 subagents, 110,773, 86,320 and 86,347 tokens.
**Size:** not split. No Important finding in any round.

## Stage 3, 2026-12-23
**Went well:** the spec's table and its order of tie-breaks could be written
down almost word for word; no question for the owner came up.
**Went badly:** nothing lost time.
**The instructions:** helped: "A stage is one of: one rule in the core". It
settled at the plan that the table and the draw are two stages. In the way:
`docs/stages.md` had put both in one stage, against that same rule.
**Changed:** nothing in `CLAUDE.md`, `REVIEW.md` or the skill.
**Numbers:** 80 lines to read, 65 lines of tests, 1 review round, 0 findings
fixed, 0 not fixed. No second round, since nothing was changed after the first.
**Cost:** effort level not recorded (it is set outside the session); a fresh
subagent with `REVIEW.md` instead of `/code-review`; about 3 minutes;
1 subagent, 70,256 tokens.
**Size:** split at the plan: the league draw is stage 3b.

## Stage 3b, 2026-12-23
**Went well:** the rule in the spec became a function almost as written:
shuffle, pair up, draw again if a pair meets twice. No question for the owner
came up.
**Went badly:** nothing lost time.
**The instructions:** helped: "no clock or randomness they do not receive as
an argument"; the tests can replay the same draws every run. In the way:
"Code behind the door trusts it" when the door is five stages away; the core
says which counts can be drawn, and stage 8 has to ask it.
**Changed:** nothing in `CLAUDE.md`, `REVIEW.md` or the skill.
**Numbers:** 55 lines to read, 74 lines of tests, 1 review round, 0 findings
fixed, 0 not fixed. No second round, since no code changed after the first.
**Cost:** effort level not recorded (it is set outside the session); a fresh
subagent with `REVIEW.md` instead of `/code-review`; about 2 minutes;
1 subagent, 59,944 tokens.
**Size:** not split. No Important finding.

## Stage 3c, 2026-12-24
**Went well:** the rule in the spec was complete, so no question for the owner
came up. The knockout stage takes the stand-in's name as an argument, so the
two could be built at the same time and fit.
**Went badly:** nothing lost time.
**The instructions:** helped: "Check at the door". Every door refuses an empty
name, so the empty name is free for the stand-in and no real one is reserved.
In the way: this log, which two stages at the same time both add to at the
end, so the second to merge has to be brought up to date first.
**Changed:** nothing in `CLAUDE.md`, `REVIEW.md` or the skill.
**Numbers:** 51 lines to read, 64 lines of tests, 1 review round, 0 findings.
No second round, since no code changed after the first.
**Cost:** effort level not recorded (it is set outside the session); about
5 minutes; 1 subagent, 75,685 tokens.
**Size:** not split. No Important finding.

## Stage 4, 2026-12-24
**Went well:** the bracket in the spec became code line for line. The
20-player tournament was made up and scored by hand before the tests ran, and
the code agreed with it the first time. It happens to use the last two
tie-breaks, opposition ranking and lots, for places 6 and 10.
**Went badly:** nothing lost time.
**The instructions:** helped: "worked out by hand instead of with the code",
in the issue; it makes the test a real check. In the way: nothing. Missing:
what the stand-in is called in the table. The core takes the name as an
argument, and stage 3c has to pick one no real player can have.
**Changed:** nothing in `CLAUDE.md`, `REVIEW.md` or the skill.
**Numbers:** 63 lines to read, 193 lines of tests, 1 review round, 0 findings.
No second round, since no code changed after the first.
**Cost:** effort level not recorded (it is set outside the session); about
3 minutes; 1 subagent, 71,473 tokens.
**Size:** not split. No Important finding.

## Stage 5a, 2026-12-24
**Went well:** the approved design gave the sizes, the colours and every
sentence but one, so nothing about the look had to be asked. The issue's note
on `app/actions.ts` and `signedInUser()` said where the holes would be.
**Went badly:** nothing lost time.
**The instructions:** helped: "Hiding a button is not a check"; the create
action was also called from outside its page, as someone who may not. In the
way: nothing. Missing: what a page shows while the stages that fill it are not
built. The tournament's page uses the approved line "The games are not drawn
yet." and leaves out the tabs.
**Changed:** nothing in `CLAUDE.md`, `REVIEW.md` or the skill.
**Numbers:** 259 lines to read, 168 lines of tests, 1 review round by two
reviewers, 0 findings. No second round, since no code changed after the first.
**Cost:** effort level not recorded (it is set outside the session); fresh
subagents with `REVIEW.md` instead of `/code-review`; about 4 minutes;
2 subagents, 80,634 and 77,691 tokens.
**Size:** not split. No Important finding.

## Stage 5b, 2026-12-24
**Went well:** the approved design had a board for each state of the page, so
nothing about the look had to be asked. This stage and the one for invite links
were built at the same time, and agreed early on one permission function, one
door and one header.
**Went badly:** nothing lost time.
**The instructions:** helped: the review by someone who did not write it. It
found that a slow answer could close the form of another player. In the way:
nothing. Missing: the design has a tab for every page, also those not built
yet; the header shows only the ones that exist.
**Changed:** nothing in `CLAUDE.md`, `REVIEW.md` or the skill.
**Numbers:** 366 lines to read, 158 lines of tests, 2 review rounds, 1 minor
finding fixed, 0 not fixed.
**Cost:** fresh subagents with `REVIEW.md` instead of `/code-review`;
3 subagents, the first two 100,950 and 74,445 tokens, the third in the report.
**Size:** not split. No Important finding.

## Stage 6a, 2026-12-24
**Went well:** the approved design had a page for each case, also the old link
and the signed-out visitor, so nothing had to be asked. Trying it in a browser
covered making, copying, replacing and opening a link.
**Went badly:** nothing lost time.
**The instructions:** helped: "Check at the door", which gave the pages of a
tournament one shared check, `door.ts`. In the way: "a signed-out visitor sees
only the front page" did not fit the approved page for an invite link;
`SPEC.md` now names that exception, `REVIEW.md` does not. Missing: how two
stages built at the same time agree on shared files; the two sessions wrote to
each other.
**Changed:** nothing in `CLAUDE.md`, `REVIEW.md` or the skill.
**Numbers:** 300 lines to read, 154 lines of tests, 2 review rounds, 0 findings.
The second round was for the merge with stage 5b, which met this one in eight
files.
**Cost:** effort level not recorded (it is set outside the session); fresh
subagents with `REVIEW.md` instead of `/code-review`; 3 subagents, 86,331,
81,508 and 96,542 tokens.
**Size:** not split. No Important finding.

## Stage 6b, 2026-12-24
**Went well:** stage 6a had left one door, one permission function and the
list of people, so this stage only added to them. The approved design had a
page for each case, so nothing had to be asked.
**Went badly:** both timing faults were named by the first reviewers as minor,
and were left. The `/code-review` afterwards tried them out, called them
Important, and they were fixed: two admins who removed each other at the same
instant left no admin, and a removed person could get back in with a script.
**The instructions:** helped: "Hiding a button is not a check"; the two actions
are also called as what a changed browser could send, and that is why an admin's
own number is refused as text too. In the way: nothing. Missing: how rare a
timing problem has to be before it is not worth a fix. Trying it would have
settled it: a script made both happen within 25 tries.
**Changed:** nothing in `CLAUDE.md`, `REVIEW.md` or the skill.
**Numbers:** 260 lines to read, 200 lines of tests, 2 review rounds and the
owner's `/code-review`, 2 findings fixed, 0 not fixed.
**Cost:** effort level not recorded (it is set outside the session);
3 subagents, 77,231, 75,859 and 84,141 tokens.
**Size:** not split. The first review called both findings minor; the
`/code-review` called them Important.

## Stage 8a, 2026-12-24
**Went well:** the core already had the whole draw, and the approved design had
a board for each case, also the odd number and the locked player list. So this
stage was storing the draw and showing it, and nothing had to be asked.
**Went badly:** the rule that locks the player list was written in the web part
only. Three reviewers with `REVIEW.md` passed it; the `/code-review` afterwards
called it Important, and it moved to the core.
**The instructions:** helped: the review by someone who did not write it. It
found that a page left open from before the draw would draw everything again.
In the way: nothing. Missing: who stores the lots. No issue names them; the
table in #17 is the first to need them.
**Changed:** nothing in `CLAUDE.md`, `REVIEW.md` or the skill.
**Numbers:** 329 lines to read, 201 lines of tests, 3 review rounds and the
`/code-review`, 2 findings fixed, 0 not fixed.
**Cost:** fresh subagents with `REVIEW.md` instead of `/code-review`;
4 subagents, the first three 81,996, 79,904 and 85,506 tokens, the fourth in the
report.
**Size:** not split. The first two reviews had no Important finding; the
`/code-review` had one.

## Stage 8b, 2026-12-25
**Went well:** the draw's lock and the door were there already, so entering
results took both as they were. The approved design had a board for a round
being entered, a refused score and the stand-in.
**Went badly:** the form lost its "Won in sudden death" ticks when a score was
refused, and the game would then have been saved as a win in regular time. The
tests were green; trying it in a browser found it.
**The instructions:** helped: "Green tests are not proof", which found that. In
the way: nothing. Missing: the issue held two pages, and the skill allows one,
so a stage was split that could have been two issues from the start.
**Changed:** nothing in `CLAUDE.md`, `REVIEW.md` or the skill.
**Numbers:** 369 lines to read, 179 lines of tests, 1 review round by two
reviewers, 0 findings fixed, 2 minor ones not fixed.
**Cost:** fresh subagents with `REVIEW.md` instead of `/code-review`;
2 subagents, 107,860 and 78,689 tokens.
**Size:** split: the table is #35. No Important finding.

## Stage 8c, 2026-12-25
**Went well:** the core already had the table and the lots, and the approved
design had the stand-in's row. The 23-player league was drawn and entered in a
browser, and the table matched one worked out by a separate script.
**Went badly:** nothing.
**The instructions:** helped: the note in the issue that a league can already be
drawn when this goes live. It was tried on a database made with the old schema.
In the way: nothing. Missing: nothing.
**Changed:** nothing in `CLAUDE.md`, `REVIEW.md` or the skill.
**Numbers:** 219 lines to read, 193 lines of tests, 1 review round by two
reviewers, 0 findings fixed, 2 minor ones not fixed.
**Cost:** fresh subagents with `REVIEW.md` instead of `/code-review`;
2 subagents, 76,168 and 68,888 tokens.
**Size:** not split. No Important finding.

## Stage 9, 2026-12-25
**Went well:** entering a round already had the form, the door and the lock, so
correcting is the same page with the scores filled in. Three rounds with 20, 22,
23 and 24 players were played in a browser, and every table matched one worked
out by a separate script.
**Went badly:** the first two reviews passed a fault the `/code-review` found:
after being told of a newer score, an admin who typed the old one back lost it
without a word. A second `/code-review` found the same for a page reached with
the browser's Back button. The browser checks had tried neither.
**The instructions:** helped: "Stored results lost or overwritten without the
admin asking for it", in `REVIEW.md`; the form now sends the score the admin
saw. In the way: nothing. Missing: the canvas has no sentence for a game somebody
else changed in the meantime, nor for taking a result away.
**Changed:** nothing in `CLAUDE.md`, `REVIEW.md` or the skill.
**Numbers:** 59 lines to read, 85 lines of tests, 3 review rounds and two
`/code-review`s, 2 findings fixed, 3 minor ones not fixed.
**Cost:** fresh subagents with `REVIEW.md` instead of `/code-review`;
4 subagents, the first three 77,591, 68,475 and 80,409 tokens, the fourth in
the report.
**Size:** not split. The first two reviews had no Important finding; each
`/code-review` had one.

## Issue 39, 2026-12-25
**Went well:** the issue said what had to be in view and when, so the browser
check could be written straight from it.
**Went badly:** the fault was on the page from stage 8b. The approved canvas shows
the whole page at once, so nobody saw that the message and the button do not
fit on one screen.
**The instructions:** helped: "Then use it as a person would"; a screenshot of
the phone's screen, not of the whole page, is what showed it. In the way:
nothing. Missing: the skill says nothing about building a `bug`; it was built
like a small stage.
**Changed:** nothing in `CLAUDE.md`, `REVIEW.md` or the skill.
**Numbers:** 8 lines to read, 0 lines of tests, 1 review round, 0 findings.
**Cost:** 1 subagent, 54,149 tokens.
**Size:** not split.

## Stage 10a, 2026-12-25
**Went well:** the core already had the bracket, and the approved design had every
step of it. Leagues of 24 and 21 players were drawn and entered in a browser, and
the bracket matched the top ten of the table page.
**Went badly:** the plan took the bracket and entering its results for one page
with its action. The whole came to 556 lines, so it was split after it was built.
**The instructions:** helped: "Do not argue that this stage is the exception". In
the way: nothing. Missing: the canvas has no sentence for a tournament with fewer
than ten players.
**Changed:** nothing in `CLAUDE.md`, `REVIEW.md` or the skill.
**Numbers:** 289 lines to read, 165 lines of tests, 2 review rounds, 2 minor findings
fixed, 1 not fixed.
**Cost:** fresh subagents with `REVIEW.md` instead of `/code-review`;
2 subagents, 74,815 and 75,675 tokens.
**Size:** split after measuring: entering the results is #41. No Important finding.

## Stage 10b, 2026-12-25
**Went well:** the draft kept from the split applied as it was. Tournaments of 24
and 21 players were played to a winner in a browser, and every game matched a
bracket worked out by a separate script.
**Went badly:** the first review saw that a score is sent for a game and not for its
players, and it was passed as the organizer's timing. The `/code-review` showed it
with a correction the spec allows, and it was fixed.
**The instructions:** helped: `REVIEW.md` on lost results; the form and the check
of the league's results are now shared, so the knockout refuses an unseen score
too. In the way: nothing. Missing: nothing.
**Changed:** nothing in `CLAUDE.md`, `REVIEW.md` or the skill.
**Numbers:** 300 lines to read, 159 lines of tests, 2 review rounds and a
`/code-review`, 1 finding fixed, 4 minor ones not fixed.
**Cost:** fresh subagents with `REVIEW.md` instead of `/code-review`;
3 subagents, 79,907, 70,459 and 113,012 tokens.
**Size:** the second half of #19. The first review called the
fault minor; the `/code-review` called it Important.

## Issue 45, 2026-12-25
**Went well:** the issue named the files, the boards and what happens to results saved
with the tick, so nothing had to be asked.
**Went badly:** nothing.
**The instructions:** helped: "Then use it as a person would"; results saved with the
old tick were put in a real database first, then shown and corrected. In the way:
nothing. Missing: nothing.
**Changed:** nothing in `CLAUDE.md`, `REVIEW.md` or the skill.
**Numbers:** 30 lines to read, 23 lines of tests, 1 review round, 0 findings.
**Cost:** fresh subagents with `REVIEW.md` instead of `/code-review`;
2 subagents, 79,771 and 63,469 tokens.
**Size:** not split.

## Issue 44, 2026-12-25
**Went well:** the boards showed every state, and the pattern for changing a player's
name was there to follow.
**Went badly:** a guard against that emptied a game's fields when a player's spelling was
corrected, and the typed score was lost without a word. Two reviews passed it, one of
them noting the effect; the `/code-review` called it Important, and it was fixed.
**The instructions:** helped: `REVIEW.md` on lost results; it led to checking a rename
in the middle of typing scores, where a knockout game could have changed players under
a typed score. In the way: nothing. Missing: nothing.
**Changed:** nothing in `CLAUDE.md`, `REVIEW.md` or the skill.
**Numbers:** 122 lines to read, 39 lines of tests, 2 review rounds and a `/code-review`,
1 finding fixed, 1 minor one not fixed.
**Cost:** fresh subagents with `REVIEW.md` instead of `/code-review`;
3 subagents, 83,142, 58,217 and 92,271 tokens.

## Issue 46, 2026-12-25
**Went well:** the owner's answers and the approved boards were in the issue before the
build, so nothing had to be asked during it.
**Went badly:** the design had no board for a tournament without players. The table then
shows "No players yet.", the words of the Players page.
**The instructions:** helped: "See it work"; adding players one by one showed the bracket
with five names. In the way: "one rule in the core, or one page"; this is one small rule
that shows on two pages, and splitting it would have let the table and the bracket
disagree for a while. Missing: nothing.
**Changed:** nothing in `CLAUDE.md`, `REVIEW.md` or the skill.
**Numbers:** 81 lines to read, 82 lines of tests, 1 review round, 0 findings.
**Cost:** fresh subagents with `REVIEW.md` instead of `/code-review`;
2 subagents, 85,206 and 72,682 tokens.
**Size:** not split.

## Issue 50, 2026-12-25
**Went well:** text in one file and one frame for all tournament pages made a
second language mostly a matter of passing it along. Walking every page and
reading its text showed at once what was still in English.
**Went badly:** a form in the shared header made React add a script after it,
and four tests of the bracket read that as text. "Endre navn" wrapped on a
360 px phone, which the design at 390 px did not show.
**The instructions:** in the way: the skill knows only branches that go to
`main`; the owner decided on 25 December that this work is collected in
`norwegian` first, and that the session merges the two parts into it.
**Changed:** `CLAUDE.md` and `SPEC.md`, the lines on the language of the site
text, as the issue asks.
**Numbers:** 297 lines to read, 98 lines of tests, 1 review round, no Important
finding, 3 wordings changed, 1 minor not fixed.
**Cost:** 1 subagent, 97,603 tokens.
**Size:** split at the plan: what only admins read is issue 51.

## Issue 51, 2026-12-25
**Went well:** the pattern from issue 50 carried over, so this was passing the language
to the forms and writing the text.
**Went badly:** the form for results sent the score an admin had seen as text on the
page. In two languages that would have refused untouched games after a change of language
with the page open. Found while building; that score is now written one way, with a test.
**The instructions:** helped: `REVIEW.md` on stored results. In the way: nothing.
Missing: how several stages are collected in a branch before `main` (see issue 50).
**Changed:** nothing in `CLAUDE.md`, `REVIEW.md` or the skill.
**Numbers:** 174 lines to read, 59 lines of tests, 1 review round by two reviewers, no
Important finding, 5 wordings changed, 1 minor not fixed.
**Cost:** 2 subagents, 96,481 and 93,758 tokens.
**Size:** split off from issue 50 at the plan.

## Stage 7, 2026-12-26
**Went well:** the files were checked and merged before the build (#56), and the issue
said to serve them unchanged, so the stage was one page and one route.
**Went badly:** the links first had the browser's `download` attribute. With it, a person
whose sign-in has run out can get the front page saved as a file. The review found it.
**The instructions:** helped: "Hiding a button is not a check"; each file is asked for as
three kinds of person. In the way: nothing. Missing: the approved board is in English
only, so the Norwegian words were the session's.
**Changed:** nothing in `CLAUDE.md`, `REVIEW.md` or the skill.
**Numbers:** 128 lines to read, 89 lines of tests, 2 review rounds, no Important finding,
3 minor ones fixed, 2 not fixed.
**Cost:** 3 subagents, 86,200, 76,990 and 70,214 tokens.
**Size:** not split.

## Issue 66, 2026-12-27
**Went well:** the issue gave the columns, the words and the expected numbers, and the
boards were approved, so nothing had to be asked.
**Went badly:** the approved widths left 2.4 pixels between place 10 and the name on a
320 px phone; 1% of the width was moved. A first measurement after that was made against
a site that had not been restarted, and had to be done again.
**The instructions:** helped: "See it work", at the widths the issue names. In the way:
nothing. Missing: nothing.
**Changed:** nothing in `CLAUDE.md`, `REVIEW.md` or the skill.
**Numbers:** 22 lines to read, 46 lines of tests, 1 review round, 0 findings.
**Cost:** 1 subagent, 70,366 tokens.
**Size:** not split.
