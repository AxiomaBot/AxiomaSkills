#!/usr/bin/env python3
"""Fail a change to a plugin that does not bump that plugin's version.

The plugin cache is keyed by `version`, not by commit. A change under
`plugins/<name>/` that leaves `plugins/<name>/.claude-plugin/plugin.json`'s
`version` as it was reaches no consumer: every machine keeps serving the old
content and `claude plugin update` reports nothing to do. The README calls that
a release that "silently does not ship"; this is the check that makes it loud.

It compares HEAD with the merge base of HEAD and BASE, so commits that landed on
the base branch after the PR branched off are not counted against the PR.

  * A plugin that does not exist at the merge base is new: its first version is
    whatever it says, and passes.
  * A plugin removed by the change has nothing left to bump, and passes.
  * Otherwise the version must differ from the merge base's, and when both read
    as MAJOR.MINOR.PATCH, it must be higher.

IT FAILS CLOSED. A `plugin.json` it cannot read or that has no `version` is an
error, never a pass.

Usage: check_version_bump.py BASE_REF
"""

from __future__ import annotations

import json
import re
import subprocess
import sys

PLUGIN_PATH = re.compile(r"^plugins/([^/]+)/")
SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], check=True, capture_output=True, text=True
    ).stdout


def manifest_path(name: str) -> str:
    return f"plugins/{name}/.claude-plugin/plugin.json"


def version_at(rev: str, name: str) -> str | None:
    """The plugin's version at `rev`, or None if the plugin is absent there."""
    path = manifest_path(name)
    listed = git("ls-tree", "--name-only", rev, "--", path).strip()
    if not listed:
        return None
    try:
        data = json.loads(git("show", f"{rev}:{path}"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"error: {path} at {rev} is not valid JSON: {exc}") from exc
    version = data.get("version") if isinstance(data, dict) else None
    if not isinstance(version, str) or not version:
        raise SystemExit(f"error: {path} at {rev} has no string `version`")
    return version


def changed_plugins(base: str) -> list[str]:
    names = git("diff", "--name-only", "-z", f"{base}...HEAD").split("\0")
    return sorted({m.group(1) for n in names if (m := PLUGIN_PATH.match(n))})


def check(base: str) -> list[str]:
    merge_base = git("merge-base", base, "HEAD").strip()
    failures = []
    for name in changed_plugins(base):
        head = version_at("HEAD", name)
        if head is None:
            continue  # removed, or never a plugin (no manifest at HEAD)
        old = version_at(merge_base, name)
        if old is None:
            continue  # new plugin
        if head == old:
            failures.append(
                f"{manifest_path(name)}: `{name}` changed but its version is "
                f"still {old}; bump it or the change does not ship"
            )
            continue
        new_parts, old_parts = SEMVER.match(head), SEMVER.match(old)
        if new_parts and old_parts:
            new_v = tuple(map(int, new_parts.groups()))
            old_v = tuple(map(int, old_parts.groups()))
            if new_v < old_v:
                failures.append(
                    f"{manifest_path(name)}: `{name}` version went down, "
                    f"{old} -> {head}"
                )
    return failures


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__.strip().splitlines()[-1], file=sys.stderr)
        return 2
    try:
        failures = check(argv[1])
    except subprocess.CalledProcessError as exc:
        print(f"error: git {' '.join(exc.cmd[1:])} failed:", file=sys.stderr)
        print(exc.stderr, file=sys.stderr)
        return 2
    for failure in failures:
        print(f"::error::{failure}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
