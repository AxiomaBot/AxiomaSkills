# Roadmap — AxiomaSkills

## Direction

AxiomaSkills is a personal marketplace of agent plugins: roles (programmer,
reviewer, project-manager, writer) that can be called alone, and teams that
combine them. 1.0 shipped the roles and the programming team on Claude Code.
Next: make quality measurable with eval suites that run locally (never in
CI), and make the roles provider-agnostic, so the same source files install
and run on more than one harness. GitHub Copilot in VS Code comes first,
because it is what makes the roles usable at work; Codex and Antigravity can
be tried the same way. More roles are ideas until one is picked up.

## Where the plan lives

The work items are GitHub issues: a feature is an issue labelled `feature`
with its status as a `status:` label, its chunks are its sub-issues, and
`deferred` and `backlog` label the rest. "Blocked by" links carry the order.
Status and order are read from the issues, never from this file.

Issues labelled `workflow-finding` are reports about the workflow itself.
They are triaged with `/triage` and are not part of the plan.
