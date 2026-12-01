# Roadmap — demo-shop (fixture)

## Direction

`demo-shop` is a fixture project for the `agentic-workflow` plugin. Its only
direction is to stay the smallest repository that still satisfies every rule
the `workflow` skill's `check` mode enforces: two features (one closed, one in
flight), one chunk with a build contract, one dependency edge between
features, and one dark-ship gate that is real code rather than a UI hint.

## Where the plan lives

The work items are GitHub issues: features, their chunks, deferred entries
and the backlog. A real project reads them with `plan_issues.py show`; this
fixture has no repository behind it, so the same snapshot is committed as
[`issues.json`](issues.json) and passed with `--issues`.
