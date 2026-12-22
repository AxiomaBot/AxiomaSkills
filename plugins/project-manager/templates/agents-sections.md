Three `##` headings for the project's `AGENTS.md`, each read by name by a
skill or a reviewer agent. The project manager's `setup` skill writes this
skeleton; the content under each heading is the project's own and grows over
time — nothing here is copied from another project.

```markdown
## Domain rules for code review

The rules below are what the PR reviewer agents enforce when reviewing PRs
(the `reviewer` plugin's `quality-reviewer` and `security-reviewer` agents
read this section by name). State the business rules and authorisation model the code
must hold to — the game rules, not implementation notes.

- **Who supplies the inputs:** <who can reach this code, and through what:
  from "only the owner and their own agent sessions, on their own machine,
  so nothing crosses a trust boundary" to "anyone on the internet, through
  <entry points>". Text a session fetches (an issue, a PR comment, a web
  page) is supplied by whoever wrote it, not by the owner>
- <rule>

---

## Release model

- **Trunk, no feature branches.** Every chunk merges to `main`, and `main` is
  always tag-able. A feature that genuinely cannot ship dark may use a
  feature branch, and only one such feature may be in flight at a time.
- **Dark-shipping is the isolation mechanism.** Each feature is invisible to
  users until its checkpoint is signed off. The feature file's `dark-ship`
  line names the **server-side** enforcement point — a config gate, a route
  guard, an opt-in checked in the service layer. UI concealment alone does
  not qualify. A release before sign-off is safe only while that gate is
  closed; a feature on a feature branch has no gate and stays unmerged until
  its checkpoint is signed off.
- **One PR per chunk**, reviewed on its own head. A clean head is a stop.
- <how this project actually ships: tag format, CI, deploy trigger>

---

## Weak spots

The repo-specific classes of mistake that have recurred here live in
`docs/weak-spots.md`, written **only** by the `project-manager:retro` skill.
Both reviewer agents and the `programmer:build` skill's self-review read it
from there.
```
