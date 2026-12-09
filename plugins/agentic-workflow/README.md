# AxiomaSkills — the `agentic-workflow` plugin

What is left of the plugin the roles were split out of: one skill,
`auto-chunk`, which runs one chunk of a managed project end to end,
unattended. Everything it runs belongs to a role:

- the [`programmer`](../programmer/README.md) plans, builds and fixes the
  chunk;
- the [`reviewer`](../reviewer/README.md) reviews each head;
- the [`project-manager`](../project-manager/README.md) does the chunk's
  bookkeeping (`handoff`), and owns the project's layout, roadmap, plan in
  GitHub issues, progress page and retros. Its README is the operator's
  manual for a managed project.

This plugin declares all three as dependencies, so installing it installs
them. `auto-chunk` is being replaced by the programming team, which takes
over its rules.

---

## Running a chunk unattended

```shell
/agentic-workflow:auto-chunk <feature> <chunk>
```

One command; you only initialize and manual-test later. It spawns the
`programmer` agent to plan on the planning model (resolving every fork with
a recorded assumption) and to build on the chunk file's `Build model:`, runs
the project manager's `handoff`, opens the PR, runs the reviews, fixes
blocking issues round by round on the fix-review model — re-reviewing after
each push — and squash-merges. It **escalates to you** instead of guessing
when the plan hits a product decision with no safe default, when a reviewer
fails to produce a verdict even after a re-spawn (an ops problem, never a
PASS), when a blocker is disputed on evidence, or when rounds pass without
converging. It never tags a release.

| Skill | Tier | What it does | Writes |
|-------|------|--------------|--------|
| `auto-chunk <feature> <chunk>` | coding (spawns the rest) | Run one chunk end to end unattended — plan → build → handoff → PR → review loop → squash-merge. You only initialize and manual-test | Everything its roles write |

It reads the models table from its own copy,
[`reference/models.md`](reference/models.md), held byte for byte equal to
the project manager's by this repo's tests, unless the project has its own
in `AGENTS.md` → Models.

To step through a chunk yourself instead, see the project manager's
[README](../project-manager/README.md#running-a-chunk-step-by-step).

---

## Installation

```shell
claude plugin marketplace add AxiomaBot/AxiomaSkills
claude plugin install agentic-workflow@axioma-skills
```

Add `--scope user` to make it available in every repo on the machine; the
default records it against the current project. Adding a marketplace
enables nothing on its own — the install is always a separate step. A
private repository works as a marketplace as long as the machine's git
credentials can clone it.

### Cloud sessions (claude.ai/code, the mobile app, Claude Desktop)

**A CLI install does not reach a cloud session.** A session started from the
web, the phone or the desktop app runs in a fresh container: a new home
directory, so nothing from your machine's `~/.claude`, and a fresh clone, so
nothing from an untracked `.claude/settings.local.json`. The only plugin
configuration it sees is what the repo has **committed**. So each consuming
repo carries this in `.claude/settings.json`:

```json
{
  "extraKnownMarketplaces": {
    "axioma-skills": {
      "source": { "source": "github", "repo": "AxiomaBot/AxiomaSkills" }
    }
  },
  "enabledPlugins": {
    "agentic-workflow@axioma-skills": true,
    "programmer@axioma-skills": true,
    "project-manager@axioma-skills": true,
    "reviewer@axioma-skills": true,
    "writer@axioma-skills": true
  }
}
```

The marketplace key must be `axioma-skills`, the `name` in this repo's
`marketplace.json`, because that is what the `@axioma-skills` suffix resolves
against. List only the plugins the project uses. Neither key is a permission
grant, so the project manager's committed-grant guard lets the file through.

The same file also makes a local session in that repo offer the marketplace
and plugins on first open, so it replaces the per-machine install rather than
adding to it.

#### There is no commit pin, and why that is acceptable

This plugin used to sit at its repo's root and a consuming project could pin it
to a **commit SHA** through its own marketplace file, so that a skill edit
never changed a build mid-feature. **That is no longer available**, and the
reason is structural rather than an oversight:

- A plugin entry's `source` accepts `npm`, `github`, `url` or a local path.
  `github` takes `repo`, `ref` and `sha` — and **no** subdirectory field, so it
  can only ever address a repo *root*. After a fetch, Claude Code looks for
  `.claude-plugin/plugin.json` at the root of what it cloned.
- This plugin lives in `plugins/agentic-workflow/`, so no plugin entry can name
  it. Pinning the *marketplace* instead does not help: a marketplace source's
  `sha` is accepted by the schema and then never passed to the clone, which is
  the first trap below.

So the choice was one pinnable plugin per repo, or several plugins per repo and
no pin. This repo chose the second. What actually replaces the pin:

1. **Nothing drifts on its own.** A marketplace auto-updates only if you switch
   it on, and the default is off for every marketplace outside Anthropic's own
   list. Until you run `claude plugin marketplace update` and
   `claude plugin update`, the installed copy is the one you installed. That is
   most of what a pin bought.
2. **The real drift risk is your own editing**, not the marketplace. A clone
   symlinked into `~/.claude/skills/`, or loaded with `--plugin-dir`, is read
   live: save a skill file and the next session has it. Pinning never protected
   against that, because both routes bypass the marketplace entirely.
3. **So the rule that matters is a habit:** do not edit a skill while a chunk is
   in flight. Land the plugin change, then start the next chunk.

What you give up by having no pin is **reproducibility, not safety**: you can no
longer say for certain which version of the method produced a given PR. A retro
reading rounds across a feature is the one thing that depends on it, so if a
feature spanned a plugin change, say so in the retro rather than trusting the
count.

> **Two traps.** Neither reports an error. The first was found by pinning
> this for real; both were later confirmed against the CLI itself, which is
> the only way to be sure of either.
>
> 1. **`sha` on a marketplace's own source is accepted and then ignored.**
>    The schema takes the field, so nothing complains. The marketplace fetch
>    passes only `ref` to the clone and drops `sha` on the floor, so
>    `claude plugin marketplace update` prints "Successfully updated" and
>    checks out the branch tip regardless. A project that puts a `sha` there
>    believes it is pinned and is not. Only a *plugin entry's* source honours
>    `sha` — and that route cannot address a plugin in a subdirectory, which
>    together is why this plugin has no pin at all.
> 2. **The plugin cache is keyed by `version`, not by commit.** Change the
>    content without touching `version` and every machine keeps serving the
>    old copy, while `claude plugin update` answers "already at the latest
>    version (x.y.z)" and does nothing. **So every release bumps `version` in
>    that plugin's own `.claude-plugin/plugin.json`** — the file inside
>    `plugins/<name>/`, which is per plugin, so a change to one never forces a
>    version on the others. Without a pin this is the *only* thing telling a
>    consumer's machine that anything changed, so skipping it is not a
>    cosmetic slip: it is a release that silently does not ship.

