#!/usr/bin/env python3
"""Fail a change to a plugin that does not bump that plugin's version.

The plugin cache is keyed by `version`, not by commit. A change under
`plugins/<name>/` that leaves `plugins/<name>/.claude-plugin/plugin.json`'s
`version` as it was reaches no consumer: every machine keeps serving the old
content and `claude plugin update` reports nothing to do. The README calls that
a release that "silently does not ship"; this is the check that makes it loud.

Which plugins changed is read from the merge base of HEAD and BASE, so commits
that landed on the base branch after the PR branched off are not counted
against the PR. Renames are listed as a deletion and an addition, so a file
moved out of a plugin counts as a change to that plugin too.

Each changed plugin's version at HEAD is then held against two versions: the
one at the merge base, and the one at the tip of BASE. The second is what
catches two PRs that both bump 0.8.1 to 0.8.2: once the first merges, the
second is still at 0.8.2, which is no longer a bump.

  * A plugin whose whole directory is gone at HEAD has nothing left to bump,
    and passes.
  * A plugin that has no `plugin.json` at either base is new: its first version
    is whatever it says, and passes.
  * Otherwise its version must differ from each base's, and when both read as
    MAJOR.MINOR.PATCH, it must be higher.

IT FAILS CLOSED. A `plugin.json` it cannot read, that has no `version`, or that
is deleted while the rest of its plugin stays, is an error, never a pass.

Usage: check_version_bump.py BASE_REF
"""

from __future__ import annotations

import json
import re
import subprocess
import sys

PLUGIN_PATH = re.compile(r"^plugins/([^/]+)/")
SEMVER = re.compile(r"^(\d+)\.(\d+)\.(\d+)$")


class ManifestError(Exception):
    """A plugin.json that exists but cannot be read as one."""


def git(*args: str) -> str:
    return subprocess.run(
        ["git", *args], check=True, capture_output=True, text=True
    ).stdout


def manifest_path(name: str) -> str:
    return f"plugins/{name}/.claude-plugin/plugin.json"


def exists_at(rev: str, path: str) -> bool:
    return bool(git("ls-tree", "--name-only", rev, "--", path).strip())


def version_at(rev: str, name: str) -> str | None:
    """The plugin's version at `rev`, or None if it has no plugin.json there."""
    path = manifest_path(name)
    if not exists_at(rev, path):
        return None
    raw = subprocess.run(
        ["git", "show", f"{rev}:{path}"], check=True, capture_output=True
    ).stdout
    try:
        data = json.loads(raw.decode("utf-8"))
    except UnicodeDecodeError as exc:
        raise ManifestError(f"{path} at {rev} is not UTF-8: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ManifestError(f"{path} at {rev} is not valid JSON: {exc}") from exc
    version = data.get("version") if isinstance(data, dict) else None
    if not isinstance(version, str) or not version:
        raise ManifestError(f"{path} at {rev} has no string `version`")
    return version


def changed_plugins(merge_base: str) -> list[str]:
    names = git("diff", "--name-only", "--no-renames", "-z", merge_base, "HEAD").split(
        "\0"
    )
    return sorted({m.group(1) for n in names if (m := PLUGIN_PATH.match(n))})


def semver(version: str) -> tuple[int, ...] | None:
    match = SEMVER.match(version)
    return tuple(map(int, match.groups())) if match else None


def check(base: str) -> list[str]:
    merge_base = git("merge-base", base, "HEAD").strip()
    tip = git("rev-parse", base).strip()
    # Label each base for the messages; one entry when the PR is up to date.
    bases = {merge_base: "where this branch left " + base}
    # What to do when the clash is with the tip: this branch is behind, either
    # because another PR took the version or because this branch was cut from
    # one that has since merged.
    hints = {merge_base: ""}
    if tip != merge_base:
        bases[tip] = "on " + base + " now"
        hints[tip] = f"; merge {base} into this branch and bump past its version"

    failures = []
    for name in changed_plugins(merge_base):
        path = manifest_path(name)
        if not exists_at("HEAD", f"plugins/{name}"):
            continue  # the whole plugin was removed
        head = version_at("HEAD", name)
        old = {rev: version_at(rev, name) for rev in bases}
        if head is None:
            if any(v is not None for v in old.values()):
                failures.append(
                    f"{path}: deleted while the rest of `{name}` stays; a plugin "
                    "without it does not load"
                )
            continue  # not a plugin at any of the three: nothing to bump
        for rev, label in bases.items():
            prior = old[rev]
            if prior is None:
                continue  # new as of this base
            if head == prior:
                failures.append(
                    f"{path}: `{name}` changed but its version is {head}, the "
                    f"same as {label}; bump it or the change does not ship" + hints[rev]
                )
            elif (h := semver(head)) and (p := semver(prior)) and h < p:
                failures.append(
                    f"{path}: `{name}` version {head} is lower than {prior}, "
                    f"the version {label}" + hints[rev]
                )
    return failures


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__.strip().splitlines()[-1], file=sys.stderr)
        return 2
    try:
        failures = check(argv[1])
    except ManifestError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    except subprocess.CalledProcessError as exc:
        print(f"error: git {' '.join(exc.cmd[1:])} failed:", file=sys.stderr)
        print(exc.stderr, file=sys.stderr)
        return 2
    for failure in failures:
        print(f"::error::{failure}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
