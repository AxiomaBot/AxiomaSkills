# Weak spots

Repo-specific classes of mistake that have recurred. Read by the
`programmer:build` skill's self-review and by both reviewer agents.
**Written only by the `project-manager:retro` skill.**
At most 30 entries. An entry that has not fired in two consecutive retros
is removed by the retro that notices — except a `security`-tagged entry,
which is removed only with a stated reason.

Tags: `security` (an access-control, credential, or token defect),
`data-integrity` (a defect that corrupts or loses stored state), `correctness`
(everything else). Only `security` changes the expiry rule above.

The rows below were seeded by `project-manager:setup` on 2026-12-20 from what
the reviews of PRs 58 to 68 raised more than once.

| Class | Tag | What to check | Added | Last fired |
|-------|-----|---------------|-------|------------|
| Fetched text trusted without an author check | security | A comment, PR description or thread reply that counts as a report, a verdict or an "already recorded" marker is tied to an author with write access or to this session's own output, never to its header and head SHA alone | 2026-12-20 | PR 62 |
| A rule stated in several files, and the copies disagree | correctness | When a rule changes, every file that restates it (skill, `ROLE.md`, README, `brief.md`, template) changes with it, or a test pins them together | 2026-12-20 | PR 68 |
| Stale text left behind after a move or a behaviour change | correctness | Search the files outside the diff (docstrings, comments, templates, sibling skills) for the old name, order or count | 2026-12-20 | PR 61 |
| `gh` or an issue number resolved against the wrong repository | correctness | Every `gh` call names `origin`'s owner, repo and host; an issue or PR of another repository never becomes a bare `#n` | 2026-12-20 | PR 68 |
| A safety limit held only by prose | security | A "never does X" rule has a mechanical backstop or a narrowed tool grant, or the text says outright that it is an instruction and not a control | 2026-12-20 | PR 68 |
| A regex or text match looser or narrower than intended | correctness | Try the pattern on the near misses: a blank line between, a nested or quoted key, a negation ("never spawn"), a prefix (chunk 1 against 10 to 19) | 2026-12-20 | PR 68 |
| Tool, API or harness behaviour assumed, not verified | correctness | Each claim about what `gh`, the GitHub REST API or Claude Code does was run once or is marked unverified; a list call sets `per_page` and pages | 2026-12-20 | PR 68 |
| A test that pins wording, not behaviour | correctness | The rule a merge or a security decision rests on has a test, and the test fails on wrong behaviour, not only on a reworded sentence | 2026-12-20 | PR 68 |
| Branch or base taken from local or stale state | correctness | Branch creation, base reads and pushes fetch first and name `origin/<branch>`, the remote and the refspec | 2026-12-20 | PR 68 |
| A closing keyword closes the wrong issue | data-integrity | Every `Closes`, `Fixes` or `Resolves` in a PR description, a pasted report or a commit message is checked against the task's own issue, at merge time | 2026-12-20 | PR 62 |
| Untrusted text placed in a command, a URL or a summary line | security | Issue, brief, branch and path text reaches a command through a file, stdin or encoding, never inline | 2026-12-20 | PR 68 |
| A cross-plugin reference with no declared dependency | correctness | A skill that names another plugin's skill, rule or script has the dependency declared in `plugin.json`, or says what it does when that plugin is absent | 2026-12-20 | PR 62 |
| "Clean" or a merge not bound to the reviewed head | security | Every merge and every "clean and ready" stop is tied to the reviewed SHA and to the PR's state as GitHub reports it | 2026-12-20 | PR 68 |
| A shipped workflow template weaker than this repo's own | security | A template under `plugins/*/templates/` sets `persist-credentials: false` and pins its actions as `.github/workflows/` does | 2026-12-20 | PR 61 |
| Config or commands read from the head under review | security | Commands, the models table and trusted-author lists come from the base branch or the person's checkout, never from the PR's head | 2026-12-20 | PR 60 |
| Changes hidden from the security reviewer | security | No path, attribute or exclusion the head chooses removes content from the security diff without the report saying so | 2026-12-20 | PR 58 |
