# AxiomaSkills

A personal marketplace of Claude Code plugins. One plugin per directory under
`plugins/`, served from this repo by relative path.

The repo is a set of **roles** that can be called alone or combined into
**teams** ([what those are](#roles-and-teams)). They replace the single
`agentic-workflow` plugin they were split out of; a project that used it
follows [Upgrading from `agentic-workflow`](#upgrading-from-agentic-workflow).

| Plugin | What it is |
|--------|-----------|
| [`programmer`](plugins/programmer/) | A role that plans, builds and fixes one code change: a chunk of a managed project, or any task in any repo, given in words, as an issue or as a brief. Three skills, `/programmer:plan`, `/programmer:build` and `/programmer:fix`, and one agent that preloads them for when the role is delegated to; a delegated build ends at a tested commit and a report. Never reviews its own work. Reads a project's `AGENTS.md`, architecture doc and `docs/weak-spots.md` when present. [Details](plugins/programmer/README.md) |
| [`programming-team`](plugins/programming-team/) | A team that takes one task from a request to a reviewed change, unattended: the programmer plans, builds and fixes, the reviewer's two fresh reviewers judge each head, and the loop runs until both are clean. A chunk of a managed project gets its bookkeeping and a squash-merge; any other task, in any repo, stops at "clean and ready" unless you pass `--merge`. One skill, `/programming-team:run`, and no agent of its own. [Details](plugins/programming-team/README.md) |
| [`project-manager`](plugins/project-manager/) | A role that keeps a managed project's structure: you supply product judgment and manual testing, the roles do the planning, coding, reviewing and bookkeeping. Six skills: `/project-manager:setup` and `/project-manager:check` for the layout, `roadmap` for the plan in GitHub issues, `handoff` for a chunk's bookkeeping, `progress` for a page of where the project stands, `retro` at a feature's close. One agent runs `progress`, `check` and `handoff` when the role is delegated to. [Operator's manual](plugins/project-manager/README.md) |
| [`reviewer`](plugins/reviewer/) | A role that reviews a change for code quality and security with two fresh subagents that see only the diff — on any PR, posting both reports, or on a branch with no PR, returning them in the conversation. Either reviewer can run alone. One skill, `/reviewer:pr-review`, the two reviewer agents, and one agent that runs the skill when the role is delegated to. Reads a project's `AGENTS.md` review rules and `docs/weak-spots.md` when present. [Details](plugins/reviewer/README.md) |
| [`writer`](plugins/writer/) | A role that writes, rewrites or summarises prose in a plain, peer-to-peer voice — evidence records, analysis notes, CV and cover-letter paragraphs, orientation summaries, correspondence. One skill, `/writer:write`, and one agent that preloads it. Reads a project's `writing-style.md` as an override. [Details](plugins/writer/README.md) |

Each plugin is versioned and installed **independently**. Adding one never
forces a version bump on the others.

## Install

```shell
claude plugin marketplace add AxiomaBot/AxiomaSkills
claude plugin install programming-team@axioma-skills
```

Adding a marketplace enables nothing on its own — the install is always a
separate step. Installing a team installs the roles it declares as
`dependencies`: here, `programmer` and `reviewer`. A managed project installs
`project-manager` as well. Add `--scope user` to make a plugin available in
every repo on the machine; the default records it against the current project
instead.

This repo works as a private marketplace as long as the machine's git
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
    "programmer@axioma-skills": true,
    "programming-team@axioma-skills": true,
    "project-manager@axioma-skills": true,
    "reviewer@axioma-skills": true,
    "writer@axioma-skills": true
  }
}
```

The marketplace key must be `axioma-skills`, the `name` in this repo's
`marketplace.json`, because that is what the `@axioma-skills` suffix resolves
against. List only the plugins the project uses, and with a team the roles it
depends on. Neither key is a permission grant, so the project manager's
committed-grant guard lets the file through.

The same file also makes a local session in that repo offer the marketplace
and plugins on first open, so it replaces the per-machine install rather than
adding to it.

### There is no commit pin, and why that is acceptable

A consuming project cannot pin a plugin of this marketplace to a **commit
SHA**, so that a skill edit never changes a build mid-feature. The reason is
structural rather than an oversight:

- A plugin entry's `source` accepts `npm`, `github`, `url` or a local path.
  `github` takes `repo`, `ref` and `sha` — and **no** subdirectory field, so it
  can only ever address a repo *root*. After a fetch, Claude Code looks for
  `.claude-plugin/plugin.json` at the root of what it cloned.
- Every plugin here lives in `plugins/<name>/`, so no plugin entry can name
  one. Pinning the *marketplace* instead does not help: a marketplace source's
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
3. **So the rule that matters is a habit:** do not edit a skill while a task is
   in flight. Land the plugin change, then start the next task.

What you give up by having no pin is **reproducibility, not safety**: you can no
longer say for certain which version of the method produced a given PR. A retro
reading rounds across a feature is the one thing that depends on it, so if a
feature spanned a plugin change, say so in the retro rather than trusting the
count.

> **Two traps.** Neither reports an error. The first was found by pinning
> a plugin for real; both were later confirmed against the CLI itself, which
> is the only way to be sure of either.
>
> 1. **`sha` on a marketplace's own source is accepted and then ignored.**
>    The schema takes the field, so nothing complains. The marketplace fetch
>    passes only `ref` to the clone and drops `sha` on the floor, so
>    `claude plugin marketplace update` prints "Successfully updated" and
>    checks out the branch tip regardless. A project that puts a `sha` there
>    believes it is pinned and is not. Only a *plugin entry's* source honours
>    `sha` — and that route cannot address a plugin in a subdirectory, which
>    together is why no plugin here has a pin at all.
> 2. **The plugin cache is keyed by `version`, not by commit.** Change the
>    content without touching `version` and every machine keeps serving the
>    old copy, while `claude plugin update` answers "already at the latest
>    version (x.y.z)" and does nothing. **So every release bumps `version` in
>    that plugin's own `.claude-plugin/plugin.json`** — the file inside
>    `plugins/<name>/`, which is per plugin, so a change to one never forces a
>    version on the others. Without a pin this is the *only* thing telling a
>    consumer's machine that anything changed, so skipping it is not a
>    cosmetic slip: it is a release that silently does not ship.

## Upgrading from `agentic-workflow`

Release 1.0 split the `agentic-workflow` plugin into the roles and the team
above, and `main` no longer serves it. Upgrade a project between chunks, never
with one in flight: finish or park its open PRs first.

1. In the project's `.claude/settings.json`, replace
   `agentic-workflow@axioma-skills` under `enabledPlugins` with the plugins it
   uses, as in [Cloud sessions](#cloud-sessions-claudeaicode-the-mobile-app-claude-desktop).
   On a machine that installed from the CLI, run
   `claude plugin marketplace update axioma-skills`, install the new plugins
   and uninstall the old one.
2. Use the new command names, and replace the old ones wherever the project's
   `AGENTS.md`, `CLAUDE.md` or docs name them:

   | Was `/agentic-workflow:` | Is now |
   |---|---|
   | `plan`, `build` | `/programmer:plan`, `/programmer:build` |
   | `fix-review` | `/programmer:fix` |
   | `pr-review` | `/reviewer:pr-review` |
   | `roadmap`, `handoff`, `retro`, `progress` | `/project-manager:` and the same name |
   | `workflow init`, `workflow check` | `/project-manager:setup`, `/project-manager:check` |
   | `auto-chunk <feature> <chunk>` | `/programming-team:run <feature> <chunk>` |

3. Run `/project-manager:check` and fix what it lists. What changed in the
   layout, the CI guard and the models table, version by version, is in the
   project manager's
   [Coming from `agentic-workflow`](plugins/project-manager/README.md#coming-from-agentic-workflow).

A project that is not upgraded yet keeps the old plugin by pointing its
marketplace at the `pre-1.0` branch, which is `main` as it was before the
release: add `"ref": "pre-1.0"` to the marketplace's `source` in
`.claude/settings.json`, or on a machine
`claude plugin marketplace add AxiomaBot/AxiomaSkills@pre-1.0`. Checked
against the CLI: that installs `agentic-workflow` 0.9.0.

## Developing a plugin

```bash
claude --plugin-dir plugins/project-manager                       # one
claude --plugin-dir plugins/project-manager --plugin-dir plugins/other    # two
```

`--plugin-dir` names a directory holding `.claude-plugin/plugin.json`. It is
**repeatable**, one flag per plugin; it does not scan a folder for them. The
plugin loads for that session only, and `/reload-plugins` picks up edits
without a restart.

Run the checks from **this** directory, never from inside a plugin:

```bash
pip install -r requirements-ci.txt
pytest -q
ruff check . && ruff format --check .
git ls-files -z '*.py' | xargs -0 -n1 mypy
```

CI also runs shellcheck and actionlint over the shell script and workflows the
plugins ship, `claude plugin validate --strict` over each plugin and the
marketplace, gitleaks over each PR's commits, and the version-bump check
below. No CI job calls a model or needs a login.

`tests/test_structure.py` reads the skill and agent files as text. It fails a
skill, agent or command that is named but does not exist, a
`${CLAUDE_PLUGIN_ROOT}/` path that does not resolve, a relative link or anchor
that is broken, bad frontmatter, and a reworded review-report header. It
finds names only in the phrasings listed in its section 3, such as a
plugin-qualified slash command or a backticked name followed by "skill"; a
name written any other way is not seen. A name that is not this repo's to
define goes in its `EXTERNAL_INVOCABLE` or `EXTERNAL_AGENTS`, with the reason.
A command that is this repo's to define and is not built yet goes in its
`PLANNED`, for the one file that names it, and the entry fails as stale once
the command's plugin exists. A `brief.md` in any plugin fails if it has an
open-points section or points into one, or cites an issue by number outside
a code span or a link's anchor.
Its section 6 holds each team's skill, `dependencies` and tiers together,
reading tiers only in the phrasings listed there.

## Roles and teams

Three layers, each built from the one before:

| Layer | What it is |
|-------|-----------|
| Skills and scripts | One procedure each. |
| Roles | A plugin that uses skills to do one job: `programmer`, `reviewer`, `project-manager`, `writer`. |
| Teams | A plugin that routes work to roles: `programming-team`. |

One plugin per role and one per team. A marketplace entry says which it is
with `"category": "role"` or `"category": "team"`, and `tests/test_roles.py`
holds the plugin to the rules for that kind.

**A role** is a plugin that holds three things:

- **Its skills.** These are what the main session runs when a person drives
  the role. A subagent cannot ask the person a question, so anything attended
  has to run this way.
- **One agent definition, `agents/<role>.md`,** used when the role is
  delegated to. Its `skills:` frontmatter preloads every skill of the plugin,
  so the delegated role works from the same text as the attended one.
- **A role card, `ROLE.md`.** One short file with seven fixed headings:
  Purpose, Input, Returns, Skills, Tier, Never does, Evals. It is what a
  person, a team or another role reads to decide whether to call the role and
  what to hand it. The template is
  [`templates/role-card.md`](templates/role-card.md).

**A team** is a plugin with one orchestrating skill and no agent of its own.
The skill runs in the main session and spawns roles as subagents. The roles it
needs are declared as `dependencies` in its `plugin.json`, so installing the
team installs them. Claude Code lets subagents nest three layers below the
main conversation by default, which is enough for a team that is itself called
by another team. A role whose agent starts subagents of its own is the
exception: the `reviewer` agent starts two reviewers, so it works only where
nesting is on. A team that must not depend on that runs the role's skill
(`reviewer:pr-review`) in its own session instead, which starts the reviewers
one layer down at any setting.

**Nothing is shared between plugins at run time.** A skill can read files only
from its own plugin (`${CLAUDE_PLUGIN_ROOT}`), and there is no `core` plugin.
So every file has one plugin that owns it. When a second plugin needs the same
file, it ships its own copy, and a row in the parametrised test at the top of
`tests/test_bundled_copies.py` holds the copies byte for byte equal.

## Models

A skill, an agent and a role card name a **capability** — `bulk`,
`scoped`, `everyday`, `frontier` — and a reasoning effort, never a provider's
model, so the same text runs on Claude Code and on GitHub Copilot. The one
table that maps a capability to a model, with a column per provider, is
[`plugins/project-manager/reference/models.md`](plugins/project-manager/reference/models.md),
the project manager's, since its `setup` and `check` own a project's
`AGENTS.md` → Models; every other plugin whose skills read it ships a copy
that `tests/test_bundled_copies.py` holds byte for byte equal to it.
It also holds the task tiers (planning, coding, fix-review, quality review,
security review) with their floors, recommendations and efforts. It ships as
the default; a project that wants its own puts a `## Models` section in its
`AGENTS.md`, the file other harnesses read, and every skill reads that one
instead.

Some harnesses honour only a model written in the agent file, so every agent
carries `model:` and `effort:` in its frontmatter. Neither is written by hand:
the agent declares its tier once, in a `<!-- tier: ... -->` line in its body
(a task tier such as `security review`, or a capability such as `everyday, high
effort`), and `scripts/stamp_models.py` writes the two lines from the table.
`tests/test_models.py` fails an agent whose lines disagree with the table, and
any file under `plugins/`, `fixture/` or `templates/` that names a provider's
model anywhere but in that table or on a stamped `model:` line.

## Reporting a workflow finding

A retro (the project manager's) measures one project and can only *propose*
edits; it never touches a plugin. Anything you learn about a role's skills or
agents comes back here as an issue, using the
[Workflow finding](https://github.com/AxiomaBot/AxiomaSkills/issues/new?template=workflow-finding.yml)
form: one finding per issue, labelled `workflow-finding`. The form asks for
the same evidence a retro does — project, plugin version, PR and round,
verbatim wording, the stage that should have caught it, the skill text that
let it through, and optionally a proposed edit that names what it replaces.

Filing is cheap; changing a skill is not. Triage uses the retro's own bar:

- **Fix it** when the class recurred — across two projects, or two features
  of one — and link the issues; when it cost multiple rounds; or when it is a
  `security` class.
- **Otherwise label it `one-off` and leave it open.** It is variance until it
  repeats, and an open one-off is what a later finding links to. Close it as
  *not planned* after 90 days with no linked repeat; reopen it if one turns up.
- **Decline it** — close as *not planned* with a one-line reason — when it
  works as intended, it is out of scope, the claim does not hold against the
  skill text, or the cheapest fix costs more text than the problem does.

A finding that matches an earlier one, open or closed, from another project or
another feature is a recurrence, not a duplicate: link the two and fix. The
same incident filed twice is a duplicate. Filers need do nothing more;
maintainers triage with `/triage <issue>` in a clone of this repo, a skill that
proposes and leaves the decision to them.

The fix is a normal skill change, tested as [Developing a plugin](#developing-a-plugin)
says, whose PR closes every finding it addresses.

## Layout

```
.claude-plugin/marketplace.json   the index — lists every ./plugins/<name>,
                                  and whether it is a role or a team
plugins/<name>/                   one plugin; everything here ships to consumers
  .claude-plugin/plugin.json      its own name, version and description
  ROLE.md                         a role's card
  skills/<skill>/SKILL.md         a role's skills, or a team's one
  agents/<name>.md                a role's agent
templates/role-card.md            what a new role card is copied from
tests/                            covers the bundled scripts, this layout, and the
                                  skill and agent files (test_structure.py)
fixture/                          a toy project for smoke-testing a skill change
scripts/                          this repo's own CI guards, dogfooded, and
                                  the release step that stamps agent models
```

The split is the rule worth keeping: **a plugin directory holds only what gets
installed.** Anything that exists to develop or test a plugin stays at the repo
root, because everything inside `plugins/<name>/` is copied to every consumer.

## Adding a plugin

Every new plugin is a role or a team. Both start the same way:

1. Create `plugins/<name>/.claude-plugin/plugin.json` with `name`, `version`
   and `description`. The `name` must equal the directory name.
2. Add an entry to `.claude-plugin/marketplace.json` with
   `"source": "./plugins/<name>"`, the same `description`, and a `category`
   of `role` or `team`.
3. `pytest -q`. `tests/test_marketplace.py` checks all of the above, so a
   half-finished addition fails by name rather than shipping broken.

### Adding a role

1. Write its skills under `skills/<skill>/SKILL.md`.
2. Write `agents/<name>.md`, named after the role, with every one of those
   skills on its `skills:` line (`skills: [plan, build]`; frontmatter here is
   one `key: value` per line), and a `<!-- tier: ... -->` line in its body.
   Run `python scripts/stamp_models.py` to write its `model:` and `effort:`.
3. Copy `templates/role-card.md` to `ROLE.md` and fill in every section. List
   each skill under `## Skills` by its backticked name.
4. `pytest -q`. `tests/test_roles.py` fails a role with no skills, no agent
   named after it, a skill the agent does not preload or the card does not
   list, a card that lacks a heading, adds one, or leaves one empty, and a
   `## Tier` that names no capability.

### Adding a team

1. Write its one skill, the orchestrator, under `skills/<skill>/SKILL.md`. It
   names the role agents it spawns as `<role>:<role>`, a role whose skill it
   runs in its own session as the `<role>:<skill>` skill, and a team it calls
   by its skill, as the `<team>:<skill>` skill or `/<team>:<skill>`.
2. List those roles and teams under `dependencies` in `plugin.json`, by
   plugin name. A role the team uses only when it is installed, as
   `programming-team` uses the project manager for a chunk, is not listed,
   and the skill must say what it does without it.
3. `pytest -q`. `tests/test_roles.py` fails a team with more or fewer than one
   skill, an agent of its own, no dependencies, or a dependency that is not a
   role or a team in this marketplace. `tests/test_structure.py` fails a team
   whose skill spawns a role that has no agent file or is not in
   `dependencies`, declares a role it never spawns or a team it never names,
   or names a tier that is not in the models table.

A plugin can bundle more than skills and agents — hooks, MCP servers, LSP
servers and output styles all load by directory convention, and `plugin.json`
can override any path.

## Releasing

If the models table or an agent's tier declaration changed, run
`python scripts/stamp_models.py` and commit what it writes; `pytest -q` fails
until you do.

Bump `version` in the changed plugin's own `.claude-plugin/plugin.json`. The
plugin cache is keyed by version, not by commit, so without a bump every
machine keeps serving the old content and `claude plugin update` reports there
is nothing to do. With no pin, that version is the only signal a consumer's
machine gets that anything changed, so a release without a bump silently does
not ship. A PR into `main` that changes a file under `plugins/<name>/` without
changing that plugin's `version` fails CI (`scripts/check_version_bump.py`).
