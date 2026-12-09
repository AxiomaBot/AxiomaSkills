#!/usr/bin/env python3
"""Read and write a project's plan, which lives in GitHub issues.

The work items of a project are issues (the contract, with every convention,
is ``reference/issues.md`` in the plugin that ships this script):

* a **feature** carries the label ``feature`` and a title ``Feature: <slug>``
  (anything after the slug is free text). While it is open it carries one
  ``status:`` label, ``idea``, ``outlined`` or ``planned``. ``building`` and
  ``built`` are never labels: a ``planned`` feature reads ``building`` once
  one of its chunk issues is closed and ``built`` once all of them are, so
  the status moves when a pull request merges and never before. A closed
  feature is ``done``. A feature closed as "not planned" was dropped and is
  left out, and so is a chunk closed that way. The features it cannot start
  before are its "blocked by" links;
* a **chunk** carries ``chunk``, is a sub-issue of its feature, and its title
  starts with its chunk id (``1.4 Agent stylist``). ``candidate`` marks one
  the project manager's ``roadmap detail`` has not confirmed;
* a **deferred entry** carries ``deferred`` and the **backlog** ``backlog``.

Every skill reads the plan through ``show`` and writes it through the other
commands here, so the rules are in one place and no skill has to remember
that a sub-issue is linked by database id rather than by number. Everything
goes through ``gh api`` and GitHub's REST API only, which is what a cloud
session can reach; nothing here touches a GitHub Project.

``show`` prints one JSON snapshot::

    {"repo": "owner/name",
     "features": [{"number": 35, "slug": "rearrangement", "title": "...",
                   "line": "<first line of the body>", "status": "outlined",
                   "label": "outlined",
                   "shipped": null, "milestone": "M1", "url": "...",
                   "after": ["foundations", "billing/2"],
                   "chunks": [{"number": 39, "id": "1.0a", "title": "1.0a CI",
                               "state": "open", "candidate": true,
                               "after": ["1.0", "billing/2", "#53"]}]}],
     "deferred": [{"number": 49, "title": "...", "parent": 42}],
     "backlog": [{"number": 64, "title": "..."}]}

Features are in issue-number order. ``label`` is the ``status:`` label as it
stands (None on a closed feature) and ``status`` is what it reads as once the
chunk issues are counted. ``shipped`` is what a done feature's
body gives on a ``**Shipped:** <tag or date>`` line, else the date its issue
was closed. An ``after`` entry is a feature's slug,
or ``<slug>/<chunk id>`` when the link points at one chunk of it. A chunk's
own ``after`` lists what its issue is blocked by: a bare chunk id for a chunk
of the same feature, ``<slug>/<chunk id>`` or a slug for another feature's,
and ``#<n>`` for any other issue (a deferred entry it waits on). It is read
for open chunks only; a closed chunk's links are history and come back
empty.
A script that reads the plan can take the same snapshot from a file instead
of calling GitHub (the project manager's layout check and progress page do,
with ``--issues FILE``), which is how such a script is tested.

Usage::

    plan_issues.py show [--out FILE]
    plan_issues.py labels
    plan_issues.py create --kind feature|chunk|deferred|backlog --title T
        --body-file F [--parent N] [--status S] [--milestone TITLE]
        [--candidate] [--needs-human] [--blocked-by N ...]
    plan_issues.py status <feature slug> idea|outlined|planned|done
    plan_issues.py link --parent N --child M
    plan_issues.py block --issue N --by M
    plan_issues.py unblock --issue N --by M
    plan_issues.py unlink --parent N --child M
    plan_issues.py confirm N [N ...]

All commands take ``--root REPO`` (default: the current directory); ``gh``
works out the repository from that checkout's remote. Exit status is 0 on
success and 2 on a usage error or a failed GitHub call, with one line saying
which.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

STATUSES = ("idea", "outlined", "planned", "building", "built", "done")
LABEL_STATUSES = STATUSES[:3]
"""The statuses a label carries. ``building`` and ``built`` are read from the
chunk issues and ``done`` from the feature issue being closed."""
STATUS_PREFIX = "status:"
KINDS = ("feature", "chunk", "deferred", "backlog")
FEATURE_TITLE = re.compile(r"^Feature:\s*([A-Za-z0-9][\w.-]*)")
SHIPPED_LINE = re.compile(r"\*\*Shipped:\*\*\s*(.+)")
REPO_PATH = "repos/{owner}/{repo}"

LABELS = {
    "feature": ("5319e7", "A roadmap feature; ends at a manual checkpoint"),
    "chunk": ("1d76db", "One reviewable unit of a feature: one pull request"),
    "deferred": ("fbca04", "Actionable follow-up waiting for a chunk to take it"),
    "backlog": ("c5def5", "Not scheduled into a feature yet"),
    "candidate": ("e4e669", "Named in an outline, not yet confirmed by detail"),
    "needs-human": ("d93f0b", "Waits on the human: a decision or a manual step"),
    "status:idea": ("ededed", "Feature status: one paragraph"),
    "status:outlined": ("bfdadc", "Feature status: goal, milestone, checkpoint"),
    "status:planned": ("0e8a16", "Feature status: folder and chunk specs exist"),
}

Api = Callable[..., Any]


class PlanError(Exception):
    """A failed GitHub call or a bad argument; reported as one line, exit 2."""


def gh_api(root: Path) -> Api:
    """An ``api(method, path, payload=None)`` that calls ``gh api`` in ``root``."""

    def api(method: str, path: str, payload: dict | None = None) -> Any:
        cmd = ["gh", "api", "-X", method, f"{REPO_PATH}/{path}".rstrip("/")]
        if payload is not None:
            cmd += ["--input", "-"]
        try:
            done = subprocess.run(
                cmd,
                cwd=root,
                input=json.dumps(payload) if payload is not None else None,
                capture_output=True,
                text=True,
                timeout=120,
            )
        except (OSError, subprocess.TimeoutExpired) as error:
            raise PlanError(f"could not run `gh api`: {error}") from error
        if done.returncode:
            detail = (done.stderr or done.stdout).strip().splitlines()
            raise PlanError(f"{method} {path}: {detail[-1] if detail else 'failed'}")
        try:
            return json.loads(done.stdout) if done.stdout.strip() else None
        except ValueError as error:
            raise PlanError(f"{method} {path}: the answer was not JSON") from error

    return api


def _pages(api: Api, path: str) -> list[dict]:
    """Every item of a list endpoint; ``--paginate`` is not reliable everywhere."""
    items: list[dict] = []
    joiner = "&" if "?" in path else "?"
    page = 1
    while True:
        batch = api("GET", f"{path}{joiner}per_page=100&page={page}") or []
        items += batch
        if len(batch) < 100:
            return items
        page += 1


def _labels(issue: dict) -> list[str]:
    return [label["name"] for label in issue.get("labels", [])]


def _issues(api: Api, label: str, state: str) -> list[dict]:
    found = _pages(api, f"issues?labels={label}&state={state}")
    return [issue for issue in found if "pull_request" not in issue]


def _parent(issue: dict) -> int | None:
    url = issue.get("parent_issue_url") or ""
    return int(url.rsplit("/", 1)[1]) if url else None


def chunk_id(title: str) -> str:
    """A chunk's id: the first word of its issue title."""
    return title.split()[0] if title.split() else ""


def status_label(issue: dict) -> str | None:
    """An open feature's one ``status:`` label's value; None when closed.

    An open feature with no such label, or with several, has a status no
    reader can use: it is returned as ``""`` or as the values joined by
    ``+``, both of which the project manager's layout check reports as
    unknown.
    """
    if issue["state"] == "closed":
        return None
    values = [
        name[len(STATUS_PREFIX) :]
        for name in _labels(issue)
        if name.startswith(STATUS_PREFIX)
    ]
    return "+".join(values)


def derived_status(label: str, chunks: list[dict]) -> str:
    """What an open feature labelled ``label`` reads as, given its chunk issues.

    Only ``planned`` moves: to ``building`` once a chunk issue is closed and to
    ``built`` once every one is. A chunk issue closes when its pull request
    merges, so these two are facts about ``main`` and nobody writes them.
    """
    if label != "planned" or not chunks:
        return label
    closed = sum(chunk.get("state") == "closed" for chunk in chunks)
    if closed == len(chunks):
        return "built"
    return "building" if closed else "planned"


def feature_status(issue: dict, chunks: list[dict] | None = None) -> str:
    """``done`` for a closed feature, else its label read through its chunks."""
    label = status_label(issue)
    return "done" if label is None else derived_status(label, chunks or [])


def shipped(issue: dict) -> str | None:
    """What a done feature shipped as: its ``**Shipped:**`` line, else the date."""
    if issue["state"] != "closed":
        return None
    match = SHIPPED_LINE.search(issue.get("body") or "")
    return match.group(1).strip() if match else (issue.get("closed_at") or "")[:10]


def first_line(body: str | None) -> str:
    for line in (body or "").splitlines():
        if line.strip():
            return line.strip()
    return ""


def snapshot(api: Api) -> dict:
    """The plan as the JSON-ready dict this module's docstring describes.

    An answer that is not shaped like GitHub's (an error page from a proxy,
    a missing field) is a :class:`PlanError` like any failed call, so a
    reader reports one line and never a traceback or half a plan.
    """
    try:
        return _snapshot(api)
    except (KeyError, TypeError, ValueError, AttributeError, IndexError) as error:
        raise PlanError(
            f"GitHub's answer was not in the expected shape ({error!r})"
        ) from error


def _snapshot(api: Api) -> dict:
    repo = api("GET", "") or {}
    issues = [
        issue
        for issue in _issues(api, "feature", "all")
        if issue.get("state_reason") != "not_planned"
    ]
    issues.sort(key=lambda issue: issue["number"])
    features, by_number, chunk_owner = [], {}, {}
    for issue in issues:
        match = FEATURE_TITLE.match(issue["title"])
        slug = match.group(1) if match else ""
        chunks = [
            {
                "number": sub["number"],
                "id": chunk_id(sub["title"]),
                "title": sub["title"],
                "state": sub["state"],
                "candidate": "candidate" in _labels(sub),
                "after": [],
                "_blocked": sub["state"] == "open"
                and (sub.get("issue_dependencies_summary") or {}).get(
                    "total_blocked_by", 1
                ),
            }
            for sub in _pages(api, f"issues/{issue['number']}/sub_issues")
            if "chunk" in _labels(sub) and sub.get("state_reason") != "not_planned"
        ]
        for chunk in chunks:
            chunk_owner[chunk["number"]] = (slug, chunk["id"])
        by_number[issue["number"]] = slug
        features.append(
            {
                "number": issue["number"],
                "slug": slug,
                "title": issue["title"],
                "line": first_line(issue.get("body")),
                "status": feature_status(issue, chunks),
                "label": status_label(issue),
                "shipped": shipped(issue),
                "milestone": (issue.get("milestone") or {}).get("title"),
                "url": issue.get("html_url"),
                "after": [],
                "chunks": chunks,
                # `total_blocked_by` counts closed blockers too; `blocked_by`
                # only the open ones, and a link to a finished feature is
                # still a link. Without the summary, ask.
                "_blocked": (issue.get("issue_dependencies_summary") or {}).get(
                    "total_blocked_by", 1
                ),
            }
        )
    for feature in features:
        if feature.pop("_blocked"):
            path = f"issues/{feature['number']}/dependencies/blocked_by"
            for blocker in _pages(api, path):
                number = blocker["number"]
                if number in by_number:
                    entry = by_number[number]
                elif number in chunk_owner:
                    entry = "/".join(chunk_owner[number])
                else:
                    continue
                if entry and entry not in feature["after"]:
                    feature["after"].append(entry)
        for chunk in feature["chunks"]:
            if chunk.pop("_blocked"):
                path = f"issues/{chunk['number']}/dependencies/blocked_by"
                for blocker in _pages(api, path):
                    number = blocker["number"]
                    if number in by_number:
                        entry = by_number[number]
                    elif number in chunk_owner:
                        slug, theirs = chunk_owner[number]
                        own = slug == feature["slug"]
                        entry = theirs if own else f"{slug}/{theirs}"
                    else:
                        entry = f"#{number}"
                    if entry and entry not in chunk["after"]:
                        chunk["after"].append(entry)
    return {
        "repo": repo.get("full_name"),
        "features": features,
        "deferred": [
            {"number": i["number"], "title": i["title"], "parent": _parent(i)}
            for i in sorted(_issues(api, "deferred", "open"), key=lambda i: i["number"])
        ],
        "backlog": [
            {"number": i["number"], "title": i["title"]}
            for i in sorted(_issues(api, "backlog", "open"), key=lambda i: i["number"])
        ],
    }


def load(root: Path, issues_file: Path | None = None) -> dict:
    """The snapshot from ``issues_file`` when given, else from GitHub."""
    if issues_file is None:
        return snapshot(gh_api(root))
    try:
        plan = json.loads(issues_file.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise PlanError(f"{issues_file}: {error}") from error
    if not isinstance(plan, dict) or not isinstance(plan.get("features"), list):
        raise PlanError(f"{issues_file}: not a plan snapshot (no `features` list)")
    return plan


# --- writes -------------------------------------------------------------------


def ensure_labels(api: Api, names: list[str] | None = None) -> list[str]:
    """Create whichever of the plan's labels the repository lacks."""
    existing = {label["name"] for label in _pages(api, "labels")}
    created = []
    for name in names or list(LABELS):
        if name not in existing:
            color, description = LABELS[name]
            api(
                "POST",
                "labels",
                {"name": name, "color": color, "description": description},
            )
            created.append(name)
    return created


def _milestone(api: Api, title: str) -> int:
    for milestone in _pages(api, "milestones?state=all"):
        if milestone["title"] == title:
            return milestone["number"]
    return api("POST", "milestones", {"title": title})["number"]


def link(api: Api, parent: int, child: int) -> None:
    """Make ``child`` a sub-issue of ``parent`` (both issue numbers)."""
    child_id = api("GET", f"issues/{child}")["id"]
    api("POST", f"issues/{parent}/sub_issues", {"sub_issue_id": child_id})


def block(api: Api, issue: int, by: int) -> None:
    """Record that ``issue`` is blocked by ``by`` (both issue numbers)."""
    by_id = api("GET", f"issues/{by}")["id"]
    api("POST", f"issues/{issue}/dependencies/blocked_by", {"issue_id": by_id})


def unblock(api: Api, issue: int, by: int) -> None:
    """Remove the link that says ``issue`` is blocked by ``by``."""
    by_id = api("GET", f"issues/{by}")["id"]
    api("DELETE", f"issues/{issue}/dependencies/blocked_by/{by_id}")


def unlink(api: Api, parent: int, child: int) -> None:
    """Stop ``child`` being a sub-issue of ``parent`` (both issue numbers)."""
    child_id = api("GET", f"issues/{child}")["id"]
    api("DELETE", f"issues/{parent}/sub_issue", {"sub_issue_id": child_id})


def create(
    api: Api,
    kind: str,
    title: str,
    body: str,
    *,
    parent: int | None = None,
    status: str | None = None,
    milestone: str | None = None,
    candidate: bool = False,
    needs_human: bool = False,
    blocked_by: tuple[int, ...] = (),
) -> int:
    """Create one plan issue and return its number."""
    if kind not in KINDS:
        raise PlanError(f"unknown kind `{kind}`")
    labels = [kind]
    if kind == "feature":
        if not FEATURE_TITLE.match(title):
            raise PlanError("a feature's title is `Feature: <slug>`")
        status = status or "idea"
        if status not in LABEL_STATUSES:
            raise PlanError(f"a new feature cannot have status `{status}`")
        labels.append(STATUS_PREFIX + status)
    elif status:
        raise PlanError("only a feature has a status")
    if kind == "chunk":
        if parent is None:
            raise PlanError("a chunk needs --parent, its feature's issue number")
        if candidate:
            labels.append("candidate")
    elif candidate:
        raise PlanError("only a chunk can be a candidate")
    if needs_human:
        labels.append("needs-human")
    ensure_labels(api, labels)
    payload: dict[str, Any] = {"title": title, "body": body, "labels": labels}
    if milestone:
        payload["milestone"] = _milestone(api, milestone)
    elif parent is not None:
        # A child sits in its feature's milestone: its parent's, which for a
        # deferred entry under a chunk is already the feature's.
        inherited = api("GET", f"issues/{parent}").get("milestone")
        if inherited:
            payload["milestone"] = inherited["number"]
    issue = api("POST", "issues", payload)
    try:
        if parent is not None:
            api("POST", f"issues/{parent}/sub_issues", {"sub_issue_id": issue["id"]})
        for number in blocked_by:
            block(api, issue["number"], number)
    except PlanError as error:
        # The issue exists; creating it again would make a second one.
        raise PlanError(
            f"#{issue['number']} was created, but a link failed ({error}). "
            "Finish it with `link` or `block`; do not create it again"
        ) from error
    return issue["number"]


def set_status(api: Api, slug: str, status: str) -> int:
    """Move feature ``slug`` to ``status``; ``done`` closes it, else it is open.

    ``planned`` on a closed feature reopens it. ``building`` and ``built``
    are refused: they are read from the chunk issues, never set.
    """
    if status in ("building", "built"):
        raise PlanError(
            f"`{status}` is read from the chunk issues, never set: it follows "
            "from the pull requests that merged"
        )
    if status not in STATUSES:
        raise PlanError(f"unknown status `{status}`")
    matches = [
        issue
        for issue in _issues(api, "feature", "all")
        if (m := FEATURE_TITLE.match(issue["title"]))
        and m.group(1) == slug
        and issue.get("state_reason") != "not_planned"
    ]
    if len(matches) != 1:
        raise PlanError(f"{len(matches)} feature issues are titled `Feature: {slug}`")
    issue = matches[0]
    labels = [n for n in _labels(issue) if not n.startswith(STATUS_PREFIX)]
    if status == "done":
        payload = {"labels": labels, "state": "closed", "state_reason": "completed"}
    else:
        ensure_labels(api, [STATUS_PREFIX + status])
        payload = {"labels": [*labels, STATUS_PREFIX + status], "state": "open"}
    api("PATCH", f"issues/{issue['number']}", payload)
    return issue["number"]


def confirm(api: Api, numbers: list[int]) -> None:
    """Drop ``candidate`` from each chunk issue: ``detail`` has confirmed it."""
    for number in numbers:
        if "candidate" in _labels(api("GET", f"issues/{number}")):
            api("DELETE", f"issues/{number}/labels/candidate")


def main(argv: list[str] | None = None, api: Api | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path.cwd(), help="repo root")
    commands = parser.add_subparsers(dest="command", required=True)
    show = commands.add_parser("show", help="print the plan snapshot as JSON")
    show.add_argument("--out", type=Path)
    commands.add_parser("labels", help="create the labels the plan uses")
    new = commands.add_parser("create", help="create one plan issue")
    new.add_argument("--kind", required=True, choices=KINDS)
    new.add_argument("--title", required=True)
    new.add_argument("--body-file", required=True, type=Path)
    new.add_argument("--parent", type=int)
    new.add_argument("--status", choices=LABEL_STATUSES)
    new.add_argument("--milestone")
    new.add_argument("--candidate", action="store_true")
    new.add_argument("--needs-human", action="store_true")
    new.add_argument("--blocked-by", type=int, nargs="*", default=[])
    status = commands.add_parser("status", help="set a feature's status")
    status.add_argument("slug")
    status.add_argument("status", choices=(*LABEL_STATUSES, "done"))
    link_cmd = commands.add_parser("link", help="make one issue a sub-issue")
    link_cmd.add_argument("--parent", required=True, type=int)
    link_cmd.add_argument("--child", required=True, type=int)
    block_cmd = commands.add_parser("block", help="add a blocked-by link")
    block_cmd.add_argument("--issue", required=True, type=int)
    block_cmd.add_argument("--by", required=True, type=int)
    unblock_cmd = commands.add_parser("unblock", help="remove a blocked-by link")
    unblock_cmd.add_argument("--issue", required=True, type=int)
    unblock_cmd.add_argument("--by", required=True, type=int)
    unlink_cmd = commands.add_parser("unlink", help="detach a sub-issue")
    unlink_cmd.add_argument("--parent", required=True, type=int)
    unlink_cmd.add_argument("--child", required=True, type=int)
    confirm_cmd = commands.add_parser("confirm", help="drop `candidate` from chunks")
    confirm_cmd.add_argument("numbers", type=int, nargs="+")
    args = parser.parse_args(argv)
    api = api or gh_api(args.root.resolve())
    try:
        if args.command == "show":
            text = json.dumps(snapshot(api), indent=1, ensure_ascii=False) + "\n"
            if args.out:
                args.out.write_text(text, encoding="utf-8")
            else:
                sys.stdout.write(text)
        elif args.command == "labels":
            print("created: " + (", ".join(ensure_labels(api)) or "nothing"))
        elif args.command == "create":
            try:
                body = args.body_file.read_text(encoding="utf-8")
            except OSError as error:
                raise PlanError(f"{args.body_file}: {error}") from error
            number = create(
                api,
                args.kind,
                args.title,
                body,
                parent=args.parent,
                status=args.status,
                milestone=args.milestone,
                candidate=args.candidate,
                needs_human=args.needs_human,
                blocked_by=tuple(args.blocked_by),
            )
            print(f"#{number}")
        elif args.command == "status":
            print(f"#{set_status(api, args.slug, args.status)} is {args.status}")
        elif args.command == "link":
            link(api, args.parent, args.child)
        elif args.command == "block":
            block(api, args.issue, args.by)
        elif args.command == "unblock":
            unblock(api, args.issue, args.by)
        elif args.command == "unlink":
            unlink(api, args.parent, args.child)
        elif args.command == "confirm":
            confirm(api, args.numbers)
    except PlanError as error:
        print(f"plan_issues: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
