# AxiomaSkills

A personal marketplace of Claude Code plugins. One plugin per directory under
`plugins/`, served from this repo by relative path.

The repo is becoming a set of **roles** that can be called alone or combined
into **teams** ([what those are](#roles-and-teams)). That work lands on the
`next` branch and reaches `main` in one release, so `main`, which is what an
install reads, still serves the plugins below until then.

| Plugin | What it is |
|--------|-----------|
| [`agentic-workflow`](plugins/agentic-workflow/) | What is left of the plugin the roles were split out of: one skill, `auto-chunk`, which runs one chunk of a managed project end to end, unattended, through the `programmer`, `reviewer` and `project-manager` roles. [Details](plugins/agentic-workflow/README.md) |
| [`programmer`](plugins/programmer/) | A role that plans, builds and fixes one code change: a chunk of a managed project, or any task in any repo, given in words, as an issue or as a brief. Three skills, `/programmer:plan`, `/programmer:build` and `/programmer:fix`, and one agent that preloads them for when the role is delegated to; a delegated build ends at a tested commit and a report. Never reviews its own work. Reads a project's `AGENTS.md`, architecture doc and `docs/weak-spots.md` when present. [Details](plugins/programmer/README.md) |
| [`project-manager`](plugins/project-manager/) | A role that keeps a managed project's structure: you supply product judgment and manual testing, the roles do the planning, coding, reviewing and bookkeeping. Six skills: `/project-manager:setup` and `/project-manager:check` for the layout, `roadmap` for the plan in GitHub issues, `handoff` for a chunk's bookkeeping, `progress` for a page of where the project stands, `retro` at a feature's close. One agent runs `progress`, `check` and `handoff` when the role is delegated to. [Operator's manual](plugins/project-manager/README.md) |
| [`reviewer`](plugins/reviewer/) | A role that reviews a change for code quality and security with two fresh subagents that see only the diff — on any PR, posting both reports, or on a branch with no PR, returning them in the conversation. Either reviewer can run alone. One skill, `/reviewer:pr-review`, the two reviewer agents, and one agent that runs the skill when the role is delegated to. Reads a project's `AGENTS.md` review rules and `docs/weak-spots.md` when present. [Details](plugins/reviewer/README.md) |
| [`writer`](plugins/writer/) | A role that writes, rewrites or summarises prose in a plain, peer-to-peer voice — evidence records, analysis notes, CV and cover-letter paragraphs, orientation summaries, correspondence. One skill, `/writer:write`, and one agent that preloads it. Reads a project's `writing-style.md` as an override. [Details](plugins/writer/README.md) |

Each plugin is versioned and installed **independently**. Adding one never
forces a version bump on the others.

## Install

```shell
claude plugin marketplace add AxiomaBot/AxiomaSkills
claude plugin install agentic-workflow@axioma-skills
```

Adding a marketplace enables nothing on its own — the install is always a
separate step. Add `--scope user` to make a plugin available in every repo on
the machine; the default records it against the current project instead.

**There is no commit pin.** A plugin entry's `source` can address a repo root
but not a subdirectory, so nothing can name `plugins/<name>` at a given commit;
pinning the marketplace instead does not work either, because a marketplace
source's `sha` is accepted and then never used. Serving several plugins from
one repo and pinning them are mutually exclusive, and this repo chose the
former.

In practice that costs little. A marketplace auto-updates only if you switch it
on, and that is off by default here, so an installed plugin does not change
until you update it. The drift that pinning never prevented is your own: a
clone loaded with `--plugin-dir`, or symlinked into `~/.claude/skills/`, is read
live. **So the rule is a habit, not a setting: do not edit a skill while a chunk
is in flight.** The plugin's own README has the
[longer version](plugins/agentic-workflow/README.md#there-is-no-commit-pin-and-why-that-is-acceptable).

This repo works as a private marketplace as long as the machine's git
credentials can clone it.

**Cloud sessions ignore all of the above.** A session started from
claude.ai/code, the mobile app or Claude Desktop runs in a fresh container, so
a plugin installed on your machine is not there. The consuming repo has to
commit `extraKnownMarketplaces` and `enabledPlugins` in its own
`.claude/settings.json`; the plugin README has
[the snippet](plugins/agentic-workflow/README.md#cloud-sessions-claudeaicode-the-mobile-app-claude-desktop).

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
   names the role agents it spawns as `<role>:<role>`, and a team it calls by
   its skill, as the `<team>:<skill>` skill or `/<team>:<skill>`.
2. List those roles and teams under `dependencies` in `plugin.json`, by
   plugin name.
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
A PR into `next` is not held to that: the integration branch sets its versions
once, when it is released.
