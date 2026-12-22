"""Hold the programming team in place.

What a team is, is checked for every team in `tests/test_roles.py`, and that
its skill, its `dependencies` and the models table agree in
`tests/test_structure.py`, section 6. This file pins what is this team's
alone:

* its definition: one skill, `run`, and exactly the two roles it declares.
  The project manager is not one of them on purpose: only a chunk needs it,
  and the skill stops before building one where it is missing;
* that nothing in it depends on a subagent starting subagents: it never
  spawns the `reviewer` agent, and it runs the project manager's `handoff`
  in its own session;
* the rules whose loss would let a run merge what it must not: the merge
  flag is never read from stored or foreign text; the task's class and the
  list of findings recorded and not fixed come from the state file; a
  finding the PR description already holds still goes on that list; and the
  fixer gets the reports this run holds, never a pointer to PR comments;
* that a merge is pinned to the head that was reviewed, and that a head
  which moved is an escalation, never "clean and ready"; and that a stop
  while CI runs is not read later as a finished PR;
* that non-blocking findings cause one fix round at most, and that the
  final message lists the ones no fixer fixed;
* the two classes of finding that are recorded, never left in a thread
  only: security-relevant, and a result its tests cannot show; and that a
  security fix's regression test is seen to fail without the fix;
* the reachability bar its builder and fixer work to: no guard or test for
  an input the system cannot receive, a refusal the entry point makes is
  not repeated behind it, a doubt is settled by reading first, and the
  fixer holds a non-blocking finding to the same bar without touching what
  is recorded;
* that every commit of a run is staged by name. The run's clean-tree check
  ignores untracked files, so this is all that keeps one out of a commit;
* the feature status its final message reports, which it derives itself
  because a skill cannot run another plugin's script. The prose is pinned to
  `plan_issues.derived_status`, so the two cannot drift apart unseen.

Deterministic, no model: the files are read as text. Whether the skill does
what it says is a smoke run's question, and the evals'.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
TEAM = REPO / "plugins" / "programming-team"
RUN = TEAM / "skills" / "run" / "SKILL.md"
MANIFEST = TEAM / ".claude-plugin" / "plugin.json"
BUILD = REPO / "plugins" / "programmer" / "skills" / "build" / "SKILL.md"
FIX = REPO / "plugins" / "programmer" / "skills" / "fix" / "SKILL.md"
PLAN = REPO / "plugins" / "programmer" / "skills" / "plan" / "SKILL.md"
PR_BY_BRANCH = REPO / "plugins" / "reviewer" / "skills" / "pr-review" / "SKILL.md"
PLAN_ISSUES = REPO / "plugins" / "project-manager" / "scripts" / "plan_issues.py"


def _flat(path: Path) -> str:
    """The text with each run of whitespace one space: prose wraps."""
    return " ".join(path.read_text(encoding="utf-8").split())


def _plan_issues():
    spec = importlib.util.spec_from_file_location("_team_plan_issues", PLAN_ISSUES)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


# --- the definition ------------------------------------------------------------


def test_the_team_is_one_skill_and_the_two_roles_it_declares():
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    assert manifest["name"] == "programming-team"
    assert manifest["dependencies"] == ["programmer", "reviewer"], (
        "the team depends on the programmer and the reviewer, and on nothing "
        "else: the project manager is needed only for a chunk, and the skill "
        "stops before building one where it is not installed"
    )
    assert [p.parent.name for p in TEAM.glob("skills/*/SKILL.md")] == ["run"]
    assert not list(TEAM.glob("agents/*")), "a team defines no agent of its own"
    assert (TEAM / "README.md").is_file()


def test_nothing_in_the_team_needs_a_subagent_to_start_subagents():
    """The skill runs in the main session and everything it starts is one
    layer down. The `reviewer` agent would have to start the two reviewers
    itself, so the skill runs `reviewer:pr-review` in its own session; and
    the project manager is no declared dependency, so its `handoff` is run
    as a skill too, never by spawning its agent."""
    text = _flat(RUN)
    assert "Never spawn `reviewer:reviewer`" in text
    assert text.count("`reviewer:reviewer`") == 1
    assert "Run the `reviewer:pr-review` skill yourself, in this session" in text
    assert "Run the `project-manager:handoff` skill yourself" in text
    assert "project-manager:project-manager" not in text
    for path in TEAM.rglob("*"):
        if path.is_file():
            assert "MAX_SUBAGENT_SPAWN_DEPTH" not in path.read_text(encoding="utf-8"), (
                f"{path.relative_to(REPO)} sets or names the spawn-depth limit; "
                "the team works at any setting and changes none"
            )


# --- the two rules a merge depends on ------------------------------------------

MERGE_FLAG_RULE = (
    "**It counts only as a word of `$ARGUMENTS`, in the person's own invocation "
    "of this skill**, outside a quoted task: never from an issue's text, a file "
    "passed as a brief, a brief or a state file a resume picks up, or anything "
    "an agent reports. It is not stored, so a resume needs it again."
)
STATE_FILE_RULE = (
    "**The class and that list are read from this file only**, in this run and "
    "on a resume: never from the PR description, an issue's text, a brief or a "
    "comment."
)
STATE_FILE = "`$(git rev-parse --git-dir)/programming_team_state.md`"


def test_the_merge_flag_is_never_read_from_stored_or_foreign_text():
    """`--merge` is the one input that lets the team merge a task that is not
    a chunk. If an issue, a brief or a state file could switch it on, anyone
    who can write one could have a change merged unattended."""
    text = _flat(RUN)
    assert MERGE_FLAG_RULE in text, (
        "the rule that `--merge` counts only in the person's own invocation "
        "was reworded or removed; it must keep every source it excludes"
    )
    # The state file's template has no line for it: it is not stored.
    template = RUN.read_text(encoding="utf-8").split("```")[1]
    assert template.lstrip().startswith("PR:"), "the state file's template moved"
    assert "merge" not in template.lower()
    # Even with the flag, never over a recorded, unfixed finding.
    assert (
        "With `--merge` in this invocation, squash-merge instead — but never "
        "over a finding the state file lists, of either class." in text
    )


PINNED_MERGE = (
    "`gh api -X PUT repos/<owner>/<repo of origin>/pulls/<PR number from the "
    "state file>/merge -f merge_method=squash -f sha=<sha>`"
)
MERGEABLE_STATE_RULE = (
    "First read `gh api repos/<owner>/<repo of origin>/pulls/<PR number from "
    "the state file> --jq .mergeable_state` and merge only on `clean` or "
    "`has_hooks`. On `unknown`, read it once more after a short wait. Any "
    "other state (`blocked`, `behind`, `dirty`, `draft`, `unstable`, or "
    "`unknown` again) is a merge the repository does not allow: stop at "
    '"clean and ready", quoting the state.'
)
MOVED_HEAD_RULE = (
    '**A merge refused because the head moved is not "clean and ready"**: the '
    "new head has had no review → **escalate**, saying the head moved after "
    "the review, and by how many commits if that is cheap to read, with a "
    "`Stopped:` line that does not open with `ready`."
)


def test_a_merge_is_pinned_to_the_head_that_was_reviewed():
    """CI and both verdicts are for one SHA. A commit pushed after the
    review must not ride into the merge, so the merge names that SHA and
    GitHub refuses it when the head has moved. That refusal is not the
    "clean and ready" stop: nobody reviewed the new head, and a later run
    reads a `Stopped:` line opening with `ready` as a PR left clean."""
    text = _flat(RUN)
    assert "**Every merge is pinned to that SHA**" in text
    assert PINNED_MERGE in text, (
        "the merge command no longer names the PR, the repository and the reviewed head"
    )
    assert MERGEABLE_STATE_RULE in text, (
        "the read of `mergeable_state` before the merge was reworded or "
        "removed; GitHub refuses the merge call on a blocked PR only for a "
        "token that cannot bypass protection, so an admin's could pass a "
        "required review"
    )
    assert text.index(MERGEABLE_STATE_RULE) < text.index(PINNED_MERGE)
    assert MOVED_HEAD_RULE in text, (
        "the rule that a head which moved after the review escalates was "
        "reworded or removed"
    )
    assert (
        "**A merge the repository refuses for any other reason** (branch "
        'protection, a required human review) → stop at "clean and ready"' in text
    )


AWAITING_CI_RULE = (
    "clean and awaiting CI and stop, with `Stopped: merge — awaiting CI`, "
    "never a value opening with `ready`, which a later run's step 0 reads as "
    "a finished PR"
)


def test_a_stop_while_ci_runs_is_not_read_as_ready():
    """Step 0 reads a `Stopped:` line opening with `ready` as a PR left
    clean, which a different task may then leave behind. A head whose CI
    has not finished is not that."""
    assert AWAITING_CI_RULE in _flat(RUN)


def test_the_merge_call_is_named_only_after_the_class_checks():
    """Read top to bottom, the skill must not reach the merge before the
    chunk's checks or the stop for any other task."""
    text = _flat(RUN)
    step6 = text[text.index("6. **Ready, or merge.**") : text.index("7. **Finish.**")]
    assert step6.index("check the class first") < step6.index(PINNED_MERGE)
    assert step6.count("/merge ") == 1


RECORD_ONLY_RULE = (
    "From round 2 on, add: *record only: record each security-relevant or "
    "result-unverified non-blocking finding not yet drained, and fix no "
    "non-blocking finding unless fixing it is part of fixing a blocking issue.*"
)
COMMITTED_NOTHING_RULE = (
    "If it committed nothing, because everything was already drained or "
    "because it only recorded, this head is clean → step 6"
)


def test_non_blocking_findings_cause_one_fix_round_at_most():
    """A fresh security reviewer finds a next layer of hardening every
    round, so a loop that fixes each new non-blocking finding ends at the
    round guard, not at a clean head. From the second round they are
    recorded, and the fixer is told so; `fix` honours it."""
    text = _flat(RUN)
    assert "*this is review round `<r>`* (the state file's `Round:`)" in text
    assert RECORD_ONLY_RULE in text
    assert COMMITTED_NOTHING_RULE in text, (
        "a record-only round that committed nothing must be classified clean "
        "and go to step 6, not escalate"
    )
    assert (
        "**Told to record only** (a later review round of a run): fix none of "
        "them unless fixing it is part of fixing a blocking issue, and record "
        "each one of the two classes below." in _flat(FIX)
    )


SECURITY_TEST_RULE = (
    "required for a security fix, and seen to fail against the code as it was "
    "before the fix: write it first and run it, or set the fix aside as a "
    "patch outside the worktree (`git diff -- <the fix's files> > <file>`, "
    "`git apply -R <file>`, run the test, `git apply <file>`), never with "
    "`git stash` or "
    "`git checkout -- <file>`. A test that passes either way protects nothing "
    "and does not meet the rule."
)
RESULT_UNVERIFIED_CLASS = (
    "and anything saying the change's own result may be wrong in a way its "
    "tests cannot show (**result unverified**: tests that repeat the formula "
    "the code was written from, a fake standing in for the very thing the "
    "task delivers with nothing run against the real one, a result never "
    "compared with an independent source; about what the task set out to "
    "deliver, not a missing edge-input test, a mock of a dependency in a unit "
    "test or a style point)."
)
RESULT_UNVERIFIED_FIXED = (
    "A result-unverified one you fix counts as fixed only once it is checked "
    "against something independent of the code's own formula; one that "
    "cannot be is recorded, not counted as fixed."
)
RESULT_UNVERIFIED_ROUTE = (
    "**Blocker, or a recorded class not yet drained** — a blocking issue, a "
    "security FAIL, a `## Needs broader manual review` item, a "
    "security-relevant non-blocking finding"
)


def test_a_security_fix_test_is_seen_to_fail_without_the_fix():
    """A regression test that passes with and without the fix met "add the
    test that would have caught it" and merged protecting nothing (#70). The
    fixer shows it fail on the old code, for a blocking security fix and a
    security-relevant non-blocking one alike, and says how in its report."""
    text = _flat(FIX)
    assert SECURITY_TEST_RULE in text
    assert (
        "A security-relevant one you fix gets step 3's test, seen to fail the same way."
        in text
    )
    assert "how it was seen to fail without the fix" in text


def test_a_result_its_tests_cannot_show_is_recorded_like_a_security_finding():
    """A gap in a chunk's main result that no test could show was raised in
    two rounds and merged with no record (#71). It is a second recorded
    class: the fixer records it, the run sends a round to the fixer for it,
    and its line in the PR description drains it under its own opening."""
    fix = _flat(FIX)
    assert RESULT_UNVERIFIED_CLASS in fix
    assert (
        "`Review finding, security-relevant:` or `Review finding, result "
        "unverified:`, the openings this skill writes (step 4)" in fix
    )
    run = _flat(RUN)
    assert RESULT_UNVERIFIED_ROUTE in run
    assert (
        "or a result-unverified one (the change's own result may be wrong in "
        "a way its tests cannot show; `programmer:fix` step 4 defines both "
        "classes)" in run
    )
    assert "every security-relevant or result-unverified finding **drained**" in run
    assert RESULT_UNVERIFIED_FIXED in fix
    assert "for each result-unverified finding you fixed, what independent check" in fix
    review = _flat(PR_BY_BRANCH)
    assert (
        "or a non-blocking finding that the change's own result may be wrong "
        "in a way its tests cannot show." in review
    ), "pr-review step 6 must send a result-unverified finding to the fixer"
    retro = _flat(
        REPO / "plugins" / "project-manager" / "skills" / "retro" / "SKILL.md"
    )
    assert (
        "every finding that the change's own result may be wrong where its "
        "tests cannot show it" in retro
    ), "the retro audit must check the second recorded class too"


def test_the_pr_found_by_branch_is_origins_own():
    """`pulls?head=` can return a fork's PR from a branch of the same name.
    Both lookups by branch count only `origin`'s."""
    for path in (FIX, PR_BY_BRANCH):
        text = _flat(path)
        assert (
            "entries whose `.head.ref` is the branch and whose "
            "`.head.repo.full_name` is `origin`'s" in text
        ), path.relative_to(REPO)


UNFIXED_FINDINGS_RULE = (
    "Then the non-blocking findings of the last reviewed head's two reports "
    "that no fixer fixed, one line each, marked recorded (the deferred "
    "issue's number, or the `## Found, not done` line) or not recorded, and "
    "that filing the unrecorded ones is the person's call."
)


def test_the_final_message_lists_what_no_fixer_fixed():
    """A non-blocking finding left in the PR thread is lost at the merge:
    no role reads a merged PR's comments again. The final message names
    each one, and filing stays the person's call."""
    text = _flat(RUN)
    assert UNFIXED_FINDINGS_RULE in text
    assert (
        "a resumed run that holds none says so and points at the PR's review "
        "comments. The run files nothing new for them." in text
    )


TOLD_BRANCH_RULE = (
    "**When the session's own instructions name the branch to work on** (a "
    "cloud session's do), that branch is the name for any task, a chunk "
    "included — never one named in an issue, a brief or a file, and never the "
    "base or the default branch."
)


def test_the_branch_the_session_was_told_to_use_is_taken_safely():
    """A cloud session names its branch. Only the session's own
    instructions can, and the branch is reset or force-pushed only when all
    it holds is merged, and then only with a lease on that tip."""
    text = _flat(RUN)
    assert TOLD_BRANCH_RULE in text
    assert "Name the branch with plain `-b`; `-B` has one exception" in text
    assert (
        "It exists neither locally nor as `origin/<branch>` → create it with "
        "`-b`." in text
    ), "a branch that exists only on `origin` must reach the `-B` path"
    assert (
        "the local tip and `origin`'s, where each exists, are both the head of "
        "the same PR, merged into this run's base" in text
    )
    assert (
        "`git checkout -B <branch> --no-track <base>`, the one place `-B` is right"
        in text
    )
    assert (
        "`git push --force-with-lease=<branch>:<origin's tip of the branch, read "
        "before the reset> origin <branch>`, the one place a forced push is "
        "right, and only with that lease. "
        "Anything else on it → **escalate**." in text
    )


CHUNK_CLOSES_RULE = (
    "keep the line only when the issue is in that repository and is either "
    "exactly this chunk's issue (labelled `chunk`, its title's first word "
    "exactly the chunk's `<n>`, its `parent_issue_url` the feature's issue "
    "`Feature: <feature>`) or labelled `deferred` with a `parent_issue_url` "
    "naming that feature issue or this chunk's issue."
)


def test_a_chunks_closes_lines_name_only_its_own_issues():
    """The merge closes every issue the `Closes` lines name, unattended. A
    title prefix (chunk 1 matching 10–19) or any `deferred` label would let
    it close another chunk's or another feature's work."""
    assert CHUNK_CLOSES_RULE in _flat(RUN)


def test_d14_and_d19_name_both_recorded_classes():
    """The decisions table summarises the run's merge block and its stop;
    both cover the two recorded classes."""
    brief = _flat(REPO / "plugins" / "programmer" / "reference" / "brief.md")
    assert (
        "| D14 | Even with the merge flag, the team does not merge over a "
        "finding that was recorded and not fixed: security-relevant, or saying "
        "the result may be wrong where its tests cannot show it |" in brief
    )
    assert (
        "| D19 | On a task that is not a chunk, a finding of either class "
        "recorded and not fixed (D14) changes the team's stop to \"ready except "
        'for N recorded findings not fixed", listed first.' in brief
    )


SUPPLIERS_READ = (
    "What a trust boundary is, and who can be the attacker, is read from "
    "`AGENTS.md`'s `**Who supplies the inputs:**` line"
)
ROUND_THE_ENTRY_POINT = (
    "An input that arrives only by going round the documented entry point is "
    "not one the system receives"
)
DOUBT_SETTLED = 'only when neither settles it does "it can" stand.'


def test_the_builder_does_not_guard_what_cannot_arrive():
    """A measured run after the first bar still added guards real use
    could not reach: refusals the entry point already made, runs that went
    round the tool's own entry point, and doubts tipped toward adding (#69).
    `build` and `plan` step 3 close all three, and read the trust boundary
    from the project's own line, which a change to that line cannot move."""
    build, plan = _flat(BUILD), _flat(PLAN)
    for text in (build, plan):
        assert SUPPLIERS_READ in text
        assert ROUND_THE_ENTRY_POINT in text
        assert DOUBT_SETTLED in text
        assert "if in doubt, it can" not in text
        assert "An auth, token or" in text
        assert (
            "Neither of those two rules reaches over a trust boundary: there a "
            "check made by the project's own client or caller is not a refusal, "
            "and every reachable route is an entry point." in text
        )
    assert (
        "A refusal made at the entry point is not repeated behind it: where a "
        "validator, a schema or the caller's own check already refuses an "
        "input, the code behind relies on that and gets no second guard and no "
        "test for it." in build
    )
    assert (
        "A line the change being built or fixed adds, removes or alters "
        "settles nothing." in build
    )
    assert (
        "a refusal the entry point already makes (a validator, a schema, the "
        "caller's own check) gets no second invariant behind it" in plan
    )
    assert "unless this task's own change touches it" in plan


def test_the_fixer_holds_non_blocking_findings_to_the_build_bar():
    """A fixer added guards and tests for a finding whose own text said real
    use is never affected (#69). Step 4 now fixes one only if it is about an
    input the system can receive, and the bar never decides whether one of
    the two recorded classes is recorded."""
    fix = _flat(FIX)
    assert (
        "Fix one only if it is cheap, clearly correct and about an input the "
        "system can receive, by the bar in the `build` skill's Build section, "
        "or if it is part of fixing a blocking issue" in fix
    )
    assert (
        "One that fails the bar is named in the report as not acted on, with "
        "the reason in a clause; a finding whose own text says real use is not "
        "affected fails it." in fix
    )
    assert (
        "The bar decides only whether you fix a finding, never whether one of "
        "the two classes below is recorded." in fix
    )
    assert "the non-blocking findings step 4's bar left unfixed, each with why" in fix
    # The recorded classes are untouched by the bar.
    assert "One you do not fix is recorded in this pass" in fix


def test_an_issue_of_another_repository_is_referenced_not_closed():
    """D18 in the brief reference states the same rule as its body."""
    brief = _flat(REPO / "plugins" / "programmer" / "reference" / "brief.md")
    assert (
        "| D18 | A task given as an issue ends its PR with `Closes #<n>` when "
        "the issue is `origin`'s repository's, and with `Refs <url>` for any "
        "other |" in brief
    )


def test_the_class_and_the_findings_list_come_from_the_state_file():
    """Which stop a run takes, and whether `--merge` may merge, turn on the
    task's class and on the findings recorded and not fixed, of both
    classes: security-relevant and result unverified. A PR description is
    editable by anyone with write access, so reading either back from it
    would let a deleted line lift the block."""
    text = _flat(RUN)
    assert STATE_FILE_RULE in text
    assert STATE_FILE in text, "the state file must be inside the git directory"
    template = RUN.read_text(encoding="utf-8").split("```")[1]
    for field in (
        "PR:",
        "Branch:",
        "Given:",
        "Task:",
        "Round:",
        "Findings recorded and not fixed:",
    ):
        assert any(line.startswith(field) for line in template.splitlines()), (
            f"the state file's template has lost its `{field}` line"
        )
    assert (
        'the stop reads "ready except for N recorded findings not fixed" in '
        'place of "clean and ready", and step 7 lists them first' in text
    )
    assert "with its class (`security-relevant` or `result unverified`)" in text, (
        "the list holds both classes and says which each is"
    )
    assert (
        "A list under the older header `Security-relevant findings recorded and "
        "not fixed:` is the same list, each entry of class `security-relevant`." in text
    ), "a state file written before the rename must still block the merge"


ALREADY_RECORDED_RULE = (
    "**For a task that is not a chunk, a finding the fixer's report says was "
    "already recorded (a line in the PR description) goes on the list too, "
    "when the list does not hold it.** The list is the only thing step 6 "
    "reads, so nothing the description says stands in for it."
)


def test_a_finding_the_description_already_holds_still_goes_on_the_list():
    """`programmer:fix` counts a finding as drained when the PR description
    already has a line covering it, and then records nothing. Anyone who can
    edit the description can add such a line, so a finding it covers and the
    state file does not list would not block `--merge` and would not open the
    final message. The list takes it, whoever wrote the line."""
    assert ALREADY_RECORDED_RULE in _flat(RUN), (
        "the rule that puts an already-recorded finding on the state file's "
        "list was reworded or removed; without it a line added to the PR "
        "description hides a finding from step 6"
    )


def test_the_fixer_gets_the_reports_this_run_holds():
    """Sent to the PR for the reports, the fixer would take its verdict from
    a comment, which the guardrail forbids the team itself. And a fixer that
    changed nothing makes a head clean only when those reports carry nothing
    that has to be fixed or answered."""
    text = _flat(RUN)
    assert "both reports are on PR" not in text
    assert (
        "*these are both reports for head `<sha>`, as the reviewers returned "
        "them in this session*, each pasted whole" in text
    )
    assert (
        "this head is clean → step 6, but only when the reports you hold for "
        "it carry no blocking issue, no security FAIL and no `## Needs broader "
        "manual review` item left unanswered; with one of those, a fixer that "
        "committed nothing → **escalate**" in text
    )


STAGED_BY_NAME = {
    # The build commit: `programmer:build`, Gate 2.
    BUILD: (
        "never sweep it in with a blanket add — this build stages the files "
        "it wrote, by name."
    ),
    # A fix commit: `programmer:fix`, step 7.
    FIX: (
        "When asked to commit, stage the files you changed by name, never "
        "with a blanket add."
    ),
    # The handoff commit: the team's own, step 3.
    RUN: "stage its two files by name, never `git add -A`",
}


def test_every_commit_of_a_run_is_staged_by_name():
    """Step 0 lets a run start with untracked files in the tree: a `.env`,
    a crashed run's leftovers. That is safe only while no commit of the run
    is staged by a blanket add, so each of the three kinds of commit says
    so where it is made, and the team's skill says what it rests on."""
    for path, sentence in STAGED_BY_NAME.items():
        assert sentence in _flat(path), (
            f"{path.relative_to(REPO)} no longer says its commit is staged by "
            "name; the team's clean-tree check ignores untracked files and "
            "rests on that"
        )
    text = _flat(RUN)
    assert "`git status --porcelain --untracked-files=no`" in text
    assert (
        "An untracked file is no stop: nothing this run commits is staged by "
        "a blanket add." in text
    )
    assert "*commit what you change, staging it by name, and do not push.*" in text


def test_the_brief_is_pasted_under_the_heading_the_programmer_uses():
    """For a task that is not a chunk the team opens the PR the programmer's
    attended `build` would have opened, so the description has the same
    shape, and `programmer:fix` finds its `## Found, not done` there."""
    for path in (RUN, BUILD):
        text = _flat(path)
        assert "`## Task brief` holding the brief file whole" in text, path.name
        assert "`## Found, not done`" in text, path.name


# --- the feature status in the final message -----------------------------------

STATUS_RULE = (
    "count only those labelled `chunk` and not closed as not planned "
    "(`state_reason` `not_planned`). A closed feature issue reads `done`. An "
    "open one reads its `status:` label, and only `planned` moves, and only "
    "with at least one chunk issue counted: `building` once one is closed, "
    "`built` once every one is."
)


def test_the_feature_status_rule_is_the_one_plan_issues_computes():
    """The sentence in the skill and `derived_status` are two statements of
    one rule. A change to either fails here, naming the other."""
    text = _flat(RUN)
    assert STATUS_RULE in text, (
        "the team's feature-status rule was reworded; check the new wording "
        "against plan_issues.derived_status and feature_status, then update "
        "STATUS_RULE"
    )
    # The sub-issues are paged by hand, as the script does it.
    assert "sub_issues?per_page=100&page=<k>" in text
    assert "--paginate" not in text
    source = PLAN_ISSUES.read_text(encoding="utf-8")
    assert "per_page=100&page={page}" in source
    assert (
        'if "chunk" in _labels(sub) and sub.get("state_reason") != "not_planned"'
        in source
    ), "plan_issues no longer counts chunks the way the team's skill says"

    pi = _plan_issues()
    done, todo = {"state": "closed"}, {"state": "open"}
    message = "plan_issues changed what a feature reads as; update the team's skill"
    # Only `planned` moves, and only with at least one chunk issue.
    assert pi.derived_status("planned", []) == "planned", message
    assert pi.derived_status("planned", [todo, todo]) == "planned", message
    assert pi.derived_status("planned", [done, todo]) == "building", message
    assert pi.derived_status("planned", [done, done]) == "built", message
    for label in ("idea", "outlined", ""):
        assert pi.derived_status(label, [done, done]) == label, message
    # A closed feature issue reads `done`, whatever its chunks say.
    closed = {"state": "closed", "labels": [{"name": "status:planned"}]}
    assert pi.feature_status(closed, [todo]) == "done", message
    opened = {"state": "open", "labels": [{"name": "status:planned"}]}
    assert pi.feature_status(opened, [done, todo]) == "building", message
