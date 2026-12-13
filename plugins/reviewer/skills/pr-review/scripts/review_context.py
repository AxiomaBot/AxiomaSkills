#!/usr/bin/env python3
"""Build the compact PR-review context that both reviewer subagents read.

The `pr-review` skill (`skills/pr-review/SKILL.md`, in the `reviewer`
plugin) runs this instead of assembling the diffs by prompt: the allocation
below is the part that has to be exact.

For each variant it writes two files into ``<out-dir>/<variant>/``:

``changed-files.txt``
    ``git diff --name-status`` over the PR range for every path that is
    diffed, then one ``[EXCLUDED — ...]`` line per changed path
    :data:`EXCLUDES` keeps out of the diff -- every changed file is named, so
    a reviewer is never misled about the PR's real scope.
``pr.diff``
    one entry per diffed file in alphabetical order, each file's share of the
    variant's total cap decided by max-min fair allocation.

Four properties, all held by :func:`allocate`:

* the allocated total never exceeds the cap (the written total matches it
  except for the markers noted on :func:`fit` and ``UNAVAILABLE_MARKER``);
* no file is truncated while budget goes unspent;
* no file is ever dropped -- every file gets at least ``cap / file count``;
* it is order-independent, so alphabetical order is layout, not priority.

Process artifacts (:data:`OMIT_PATTERNS`) are listed but never expanded in
either variant: ``pr.diff`` carries a one-line marker instead.

The quality variant also withholds, behind a one-line marker, paths the
project declares generated with the ``linguist-generated`` attribute
(:func:`read_generated`): reading generated output adds nothing to a
code-quality review. The security variant ignores the declaration entirely --
marking lockfiles, vendored code or migrations generated is a common GitHub
convention, and a dependency change is security-relevant -- so its ``pr.diff``
is byte-for-byte what it would be with no declaration at all.

A file git renders only as ``Binary files ... differ`` gets a one-line
``[BINARY — ...]`` marker after the notice and is listed in the summary as not
shown. That notice is what a ``-diff`` or ``binary`` attribute produces too, and
the head under review ships its own ``.gitattributes``, so the security variant
re-diffs with ``--text`` any such file whose blobs hold no NUL byte and are not
over :data:`TEXT_RECHECK_LIMIT` (:func:`blobs_are_text`): a head cannot switch
a text file's diff off, and real binary content never spends the budget. The
quality variant honours the attribute, as it honours ``linguist-generated``.
Every diff runs with ``--no-textconv``: the head picks a ``diff=`` driver by
attribute, and must not get to run a converter the machine has configured.

Usage::

    python3 review_context.py --repo <checkout to review> \\
        --base-ref <base, e.g. origin/main> --out-dir <dir outside the checkout>

``--repo`` defaults to the current directory and ``--base-ref`` to
``origin/main``. The skill always passes both, and runs this with plain
``python3`` from outside the checkout under review.
"""

from __future__ import annotations

import argparse
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

PROSE_SUFFIX = ".md"
PROSE_UNIFIED = 3
"""Context lines for prose.

Wide context earns its budget on code -- a reviewer judging a changed function
needs the surrounding guards and call sites. On markdown it buys almost
nothing, and at ``--unified=80`` a one-line edit drags in 160 lines of
neighbouring paragraphs.
"""


@dataclass(frozen=True)
class Variant:
    """One reviewer's context budget.

    ``withholds_generated`` replaces declared-generated paths with a marker;
    when false the declaration is ignored. ``honours_binary_attribute`` leaves
    a file git shows only as binary that way even when its content is text;
    when false such a file is re-diffed as text. False is the default for both
    because it is the one that can never hide a change.
    """

    name: str
    code_unified: int
    total_cap: int
    withholds_generated: bool = False
    honours_binary_attribute: bool = False


VARIANTS = (
    Variant(
        "quality",
        code_unified=80,
        total_cap=300_000,
        withholds_generated=True,
        honours_binary_attribute=True,
    ),
    Variant("security", code_unified=120, total_cap=400_000),
)

EXCLUDES = (
    ":(exclude)*.ipynb",
    ":(exclude)dist/**",
    ":(exclude)build/**",
    ":(exclude)coverage/**",
)
"""Only genuine build/output artifacts.

Kept out of ``pr.diff``, never out of sight: each changed path they match is
named in ``changed-files.txt`` behind :data:`EXCLUDED_MARKER` and in the
summary, so the caller can report it as not reviewed.

Two inclusions are deliberate, not oversights. **Lockfiles** stay in, because
a dependency change is security-relevant and allocation bounds any one of them
without starving the rest. **The archive files** under ``docs/archive/`` stay
in too: excluding them was tried and reverted, because a ``/handoff`` reopen
legitimately deletes a section from an archive and that is exactly the edit
worth a reviewer's eyes. This plugin's own repo pins both in CI.
"""

OMIT_PATTERNS = (
    # The only path this plugin's own layout ever produces.
    "docs/features/*/chunks/*.md",
    # Legacy, from the project this plugin was extracted from -- see below.
    "docs/audits/**/*.md",
    "docs/plan.md",
)
"""Process artifacts: listed in ``changed-files.txt``, never expanded.

A chunk file is the build's own *input specification* -- its goal, assumptions
and rationale are exactly what spawning fresh reviewers withholds, so shipping
it inside ``pr.diff`` would hand back what the prompt is written to keep out.
Scoped to markdown deliberately: a script or config that ever lands under one
of these paths stays fully in the diff like any other changed file.

**The last two patterns are legacy and match nothing this plugin creates.** No
skill writes to either path and the project manager's ``setup`` scaffolds neither, so a
project set up from this plugin will never hit them. They are the pre-extraction
layout of the project this workflow came out of: ``docs/plan.md`` was the single
chunk file before per-feature folders, and ``docs/audits/`` held auditors' prose
about the workflow rather than about the change under review.

They stay because the cost is asymmetric. A pattern that matches nothing costs a
consuming project nothing, while dropping one that still matches somewhere would
quietly start feeding a reviewer the author's own rationale -- the exact
property this module exists to hold. Drop them once no repository using this
plugin has a file at either path; note that a migration moves both under
``docs/archive/`` with ``git mv``, and that directory is deliberately *not*
omitted (see :data:`EXCLUDES`).
"""

GENERATED_ATTRIBUTE = "linguist-generated"
"""The attribute a project sets on its committed generated output.

It is GitHub's own convention -- the PR view already collapses these files --
so a project declares its generated paths once, in ``.gitattributes``, and
both GitHub and the review context honour it. Regenerated JSON, reports and
plots are checked by a deterministic step or the manual checkpoint, not by a
code reviewer, and in ``pr.diff`` they only spend the budget real code needs.
Only committed declarations count: see :func:`info_attributes_declaration`.
"""

ATTRIBUTES_FILE = ".gitattributes"
"""Never treated as generated, whatever it declares about itself.

A ``.gitattributes`` change is what decides which files the quality reviewer
does not see, so at any depth it is diffed like ordinary code.
"""

OUTPUT_FILES = {"changed-files.txt", "pr.diff"}
"""The only files this script writes into a variant directory."""

TRUNCATION_MARKER = (
    "[DIFF TRUNCATED for {path} at {boundary} boundary: review may be incomplete]\n"
)
UNAVAILABLE_MARKER = (
    "[DIFF TRUNCATED for {path}: git produced no diff for this changed path, "
    "so none of it was reviewed]\n"
)
"""Emitted when a changed path yields an empty diff.

`git diff` never returns nothing for a path in the range, so an empty result
means the path we reconstructed is not the path git changed -- a filename
whose bytes do not survive decoding is the realistic cause now that the paths
come from ``-z`` output. Writing zero bytes would break "no file is ever
dropped" silently, so it counts as truncation and shows up in the summary
`/pr-review` reads. It bypasses the file's share: naming a path beats silence,
and one marker cannot meaningfully tax the pool.
"""
OMISSION_MARKER = (
    "[PROCESS ARTIFACT — {path} deliberately not shown; "
    "see review_context.py → OMIT_PATTERNS]\n"
)
GENERATED_MARKER = (
    "[GENERATED — {path} not shown: the project declares it "
    "linguist-generated in .gitattributes]\n"
)
"""Quality variant only. Names the reason, so a reviewer neither reports the
file as unreviewed nor mistakes it for truncation. "in .gitattributes" is true
because nothing else is honoured: rules in the clone's ``info/attributes``
make the attribute unread instead.

No two markers in this module share a token -- ``DIFF TRUNCATED``,
``PROCESS ARTIFACT``, ``GENERATED``, ``EXCLUDED``, ``BINARY`` -- so a scan for
one kind can never match another."""
EXCLUDED_MARKER = (
    "[EXCLUDED — {status}\t{path}: build output or a notebook, listed but never "
    "diffed (see review_context.py → EXCLUDES), so no reviewer saw its content]\n"
)
"""One line per excluded changed path, appended to ``changed-files.txt``."""
BINARY_MARKER = (
    "[BINARY — {path}: git shows no content for this file (binary data, or a "
    "-diff or binary attribute in .gitattributes), so none of it was reviewed]\n"
)
"""Appended after git's ``Binary files ... differ`` notice in ``pr.diff``."""

TEXT_RECHECK_LIMIT = 4_000_000
"""Largest blob, in bytes, the security variant reads to decide it is text.

Bigger than any source file worth a review; small enough that reading one to
look for a NUL byte costs nothing a review would notice. A bigger blob behind a
binary notice stays listed as not shown."""


GIT_TIMEOUT_S = 120


def _run(
    args: list[str],
    repo: Path,
    stdin: bytes | None = None,
    env: dict[str, str] | None = None,
) -> bytes:
    """Run a git command in ``repo`` and return its raw stdout."""
    result = subprocess.run(
        args,
        cwd=repo,
        input=stdin,
        env=env,
        capture_output=True,
        timeout=GIT_TIMEOUT_S,
    )
    if result.returncode != 0:
        detail = result.stderr.decode(errors="replace").strip()
        raise RuntimeError(f"{' '.join(args)} failed ({result.returncode}): {detail}")
    return result.stdout


def _glob_to_regex(pattern: str) -> re.Pattern[str]:
    """Compile a path glob where ``*`` stops at ``/`` and ``**/`` spans dirs."""
    out = ["(?s:"]
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            out.append("(?:[^/]+/)*")
            i += 3
        elif pattern.startswith("**", i):
            out.append(".*")
            i += 2
        elif pattern[i] == "*":
            out.append("[^/]*")
            i += 1
        elif pattern[i] == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(pattern[i]))
            i += 1
    out.append(")\\Z")
    return re.compile("".join(out))


_OMIT_REGEXES = tuple(_glob_to_regex(p) for p in OMIT_PATTERNS)


def is_process_artifact(path: str) -> bool:
    """True if ``path`` is listed but never expanded (see OMIT_PATTERNS)."""
    return any(rx.match(path) for rx in _OMIT_REGEXES)


def unified_for(path: str, variant: Variant) -> int:
    """Context lines for ``path``: the prose value for markdown, else code."""
    return PROSE_UNIFIED if path.endswith(PROSE_SUFFIX) else variant.code_unified


def worktree_root(path: Path) -> Path:
    """The repository root for ``path``.

    Everything downstream is repo-root-relative: ``--name-status`` paths are,
    and a pathspec is cwd-relative unless it carries ``:(top)``. Resolving the
    root once means a run from a subdirectory behaves identically instead of
    pairing root-relative paths with subdirectory-relative excludes.
    """
    return Path(_run(["git", "rev-parse", "--show-toplevel"], path).decode().strip())


def merge_base(repo: Path, base_ref: str = "origin/main") -> str:
    """The merge base of ``base_ref`` and HEAD -- the PR range's start."""
    return _run(["git", "merge-base", base_ref, "HEAD"], repo).decode().strip()


def name_status(repo: Path, base: str) -> bytes:
    """Raw ``--name-status`` output for the PR range (the changed-files file)."""
    return _run(
        [
            "git",
            "-c",
            "core.quotepath=false",
            "diff",
            "--name-status",
            f"{base}...HEAD",
            "--",
            *EXCLUDES,
        ],
        repo,
    )


def name_status_z(repo: Path, base: str) -> bytes:
    """``--name-status -z`` for the same range.

    ``-z`` is what makes the paths parseable: in normal output git c-quotes any
    path containing a tab, newline or quote, and a reconstructed quoted path
    matches nothing when handed back as a pathspec. The text form above stays
    the one written to ``changed-files.txt``, so a reviewer reads git's own
    rendering.
    """
    return _run(
        [
            "git",
            "diff",
            "--name-status",
            "-z",
            f"{base}...HEAD",
            "--",
            *EXCLUDES,
        ],
        repo,
    )


def name_status_all_z(repo: Path, base: str) -> bytes:
    """``--name-status -z`` with no excludes: what :func:`excluded` diffs against."""
    return _run(
        ["git", "diff", "--name-status", "-z", f"{base}...HEAD"],
        repo,
    )


def excluded(paths_status: bytes, all_status: bytes) -> list[tuple[str, str]]:
    """``(status, path)`` for each changed path :data:`EXCLUDES` kept out, sorted.

    The difference between the two ``-z`` listings, so it is exactly what the
    pathspecs removed and nothing is decided twice.
    """
    kept = set(changed_paths(paths_status))
    left_out = {
        path: status.decode(errors="replace")
        for status, path in _entries(all_status)
        if path not in kept
    }
    return [(left_out[path], path) for path in sorted(left_out)]


def _entries(name_status_z_out: bytes) -> list[tuple[bytes, str]]:
    """``(status, path)`` per changed file; renames report their new path.

    Reads NUL-delimited fields: a status, then one path, except an R/C status
    which is followed by the old path and then the new one. The new path is the
    one to diff by; ``changed-files.txt`` keeps the full R row, so a rename's
    old path is never lost to the reviewer.
    """
    fields = name_status_z_out.split(b"\0")
    entries = []
    i = 0
    while i < len(fields):
        status = fields[i]
        if not status:
            i += 1
            continue
        wanted = i + 2 if status[:1] in (b"R", b"C") else i + 1
        if wanted >= len(fields):
            break
        entries.append((status, fields[wanted].decode(errors="replace")))
        i = wanted + 1
    return entries


def changed_paths(name_status_z_out: bytes) -> list[str]:
    """Every changed path in the range, sorted; renames report their new path."""
    return sorted({path for _, path in _entries(name_status_z_out)})


def arrived_paths(name_status_z_out: bytes) -> set[str]:
    """New paths of renames and copies: content that came from elsewhere."""
    return {
        path
        for status, path in _entries(name_status_z_out)
        if status[:1] in (b"R", b"C")
    }


def _pathspec(path: str) -> str:
    # :(top) because a pathspec is cwd-relative but --name-status paths are
    # repo-root-relative; :(literal) so a filename containing glob characters
    # is a filename.
    return f":(top,literal){path}"


def file_diff(
    repo: Path, base: str, path: str, unified: int, as_text: bool = False
) -> bytes:
    """The full diff for one path at ``unified`` lines of context.

    ``--no-ext-diff`` and ``--no-textconv`` because the head chooses a
    ``diff=`` driver by attribute and the machine's config supplies its
    command: neither may run over the change under review. ``as_text`` adds
    ``--text``, overriding a ``-diff`` or ``binary`` attribute.
    """
    text = ["--text"] if as_text else []
    return _run(
        [
            "git",
            "diff",
            f"--unified={unified}",
            "--no-ext-diff",
            "--no-textconv",
            *text,
            f"{base}...HEAD",
            "--",
            _pathspec(path),
        ],
        repo,
    )


def is_binary_notice(diff: bytes) -> bool:
    """True when git rendered no hunk for a file, only a binary notice."""
    return b"\n@@" not in diff and (
        b"\nBinary files " in diff or b"\nGIT binary patch" in diff
    )


def blobs_are_text(repo: Path, base: str, path: str) -> bool:
    """True when both sides of ``path`` are blobs git would diff as text.

    git's own test is a NUL byte, so a blob with none behind a binary notice
    was blanked by an attribute. Anything unreadable, over
    :data:`TEXT_RECHECK_LIMIT`, or not a blob (a submodule) counts as binary:
    the file then stays listed as not shown, which is visible.
    """
    try:
        raw = _run(
            [
                "git",
                "diff",
                "--raw",
                "-z",
                "--no-abbrev",
                f"{base}...HEAD",
                "--",
                _pathspec(path),
            ],
            repo,
        )
        header = raw.split(b"\0", 1)[0].decode()
        fields = header.lstrip(":").split()
        modes, shas = fields[0:2], fields[2:4]
        if len(shas) != 2 or any(m.startswith("160") for m in modes):
            return False
        for sha in shas:
            if set(sha) == {"0"}:
                continue
            size = int(_run(["git", "cat-file", "-s", sha], repo))
            if size > TEXT_RECHECK_LIMIT:
                return False
            if b"\0" in _run(["git", "cat-file", "blob", sha], repo):
                return False
    except (RuntimeError, ValueError, IndexError, subprocess.TimeoutExpired):
        return False
    return True


@dataclass(frozen=True)
class GeneratedPaths:
    """The changed paths the project declares generated at the PR head.

    ``unread`` is why the attribute could not be read, or ``None`` when it
    was. Unread means nothing is treated as generated: a review that diffs
    too much is truncated visibly, one that withholds code it should not have
    is wrong silently.
    """

    paths: frozenset[str]
    unread: str | None = None


def _declares_generated(value: bytes) -> bool:
    """Read a ``check-attr`` value the way GitHub's Linguist does.

    Set (``linguist-generated``) or any value but ``false`` marks a path
    generated; unset (``-linguist-generated``), ``=false`` and unspecified do
    not -- so a nested ``.gitattributes`` can carve an exception out of a
    broader pattern, and a project sees the same files collapsed on GitHub as
    withheld here.
    """
    return value not in (b"unspecified", b"unset", b"false")


def check_attr_generated(repo: Path, paths: list[str], source: str) -> frozenset[str]:
    """The ``paths`` git reports as generated, reading attributes per ``source``.

    ``source`` is a ``check-attr`` option: ``--source=<tree-ish>`` or
    ``--cached``. git itself resolves nested files, negation and precedence;
    nothing here parses ``.gitattributes``. The global and system attribute
    files are switched off because they belong to the machine, not the
    project -- the context should be a function of the commit. The clone's
    ``info/attributes`` cannot be switched off; :func:`read_generated` checks
    it first.
    """
    if not paths:
        return frozenset()
    sent = [os.fsencode(path) for path in paths]
    out = _run(
        [
            "git",
            "-c",
            f"core.attributesFile={os.devnull}",
            "check-attr",
            "-z",
            "--stdin",
            source,
            GENERATED_ATTRIBUTE,
        ],
        repo,
        stdin=b"".join(p + b"\0" for p in sent),
        env={**os.environ, "GIT_ATTR_NOSYSTEM": "1"},
    )
    fields = out.split(b"\0")[:-1]
    records = [fields[i : i + 3] for i in range(0, len(fields), 3)]
    # One record per path, in order. Anything else is output this parser does
    # not understand, and guessing would decide what a reviewer never sees.
    if len(records) != len(sent) or any(
        len(rec) != 3 or rec[0] != path for rec, path in zip(records, sent, strict=True)
    ):
        raise RuntimeError("git check-attr returned output this script cannot read")
    return frozenset(
        path
        for path, rec in zip(paths, records, strict=True)
        if _declares_generated(rec[2])
    )


def info_attributes_declaration(repo: Path) -> str | None:
    """Why the clone's own ``info/attributes`` rules the attribute out, or None.

    git reads that file on top of the commit's ``.gitattributes`` and offers
    no switch to stop it. It is unversioned, shared by every worktree of the
    clone and writable by the author's own session, so a rule there could
    decide what a reviewer sees with no committed trace -- directly, or
    through a macro the commit defines. Any line that is not blank or a
    comment therefore makes the attribute unread. Resolved with
    ``--git-path`` so a linked worktree finds the common directory's file.
    """
    location = _run(["git", "rev-parse", "--git-path", "info/attributes"], repo)
    path = repo / os.fsdecode(location.strip())
    try:
        text = path.read_bytes()
    except FileNotFoundError:
        return None
    for line in text.splitlines():
        stripped = line.strip()
        if stripped and not stripped.startswith(b"#"):
            return f"{path} holds attribute rules, which no commit records"
    return None


_NO_SOURCE_OPTION = re.compile(r"unknown option [`'\"]?source")
"""How git before 2.40 rejects ``check-attr --source``."""


def read_generated(repo: Path, paths: list[str], head: str = "HEAD") -> GeneratedPaths:
    """Which of ``paths`` are ``linguist-generated`` as of ``head``.

    Read from the PR head's tree (``--source``), not the checkout: the diff
    being reviewed is ``base...HEAD``, so an uncommitted ``.gitattributes``
    edit must not change what the reviewers see, and a PR that declares new
    output generated is read with the declaration it ships. ``--source``
    needs git 2.40; when git rejects the option as unknown, the index is read
    instead, but only once it is shown to hold the head's ``.gitattributes``
    files, so either path reads the same declarations. Any other failure is
    not an old git and is reported as it is.

    Never raises: a review must not fail because attributes could not be
    read, but the reason is returned so the summary says so rather than
    silently diffing everything.
    """
    # ValueError covers a path that will not encode or decode: never raise.
    errors = (RuntimeError, OSError, subprocess.TimeoutExpired, ValueError)
    try:
        local = info_attributes_declaration(repo)
    except errors as exc:
        return GeneratedPaths(frozenset(), unread=f"info/attributes unreadable: {exc}")
    if local:
        return GeneratedPaths(frozenset(), unread=local)
    try:
        return GeneratedPaths(check_attr_generated(repo, paths, f"--source={head}"))
    except errors as exc:
        if not _NO_SOURCE_OPTION.search(str(exc)):
            return GeneratedPaths(frozenset(), unread=str(exc))
    try:
        staged = _run(
            [
                "git",
                "diff",
                "--cached",
                "--name-only",
                head,
                "--",
                f":(top,glob)**/{ATTRIBUTES_FILE}",
            ],
            repo,
        )
        if staged.strip():
            raise RuntimeError(
                f"git has no check-attr --source, and the index's "
                f"{ATTRIBUTES_FILE} files differ from {head}'s"
            )
        return GeneratedPaths(check_attr_generated(repo, paths, "--cached"))
    except errors as exc:
        return GeneratedPaths(frozenset(), unread=str(exc))


def is_attributes_file(path: str) -> bool:
    """True for a ``.gitattributes`` file at any depth (see ATTRIBUTES_FILE)."""
    return PurePosixPath(path).name == ATTRIBUTES_FILE


def allocate(sizes: dict[str, int], cap: int) -> dict[str, int]:
    """Max-min fair allocation of ``cap`` bytes over ``sizes``.

    Every file that fits the current equal share is written in full; the budget
    it leaves unspent raises the share for the rest. When nothing fits, the
    remaining files split what is left equally.
    """
    pool = dict(sizes)
    shares: dict[str, int] = {}
    budget = cap
    while pool:
        share = budget // len(pool)
        fits = {path: size for path, size in pool.items() if size <= share}
        if not fits:
            return shares | dict.fromkeys(pool, share)
        for path, size in fits.items():
            shares[path] = size
            budget -= size
            del pool[path]
    return shares


def _utf8_safe_end(content: bytes, end: int) -> int:
    """The largest cut at or below ``end`` that does not split a character.

    A cut inside a multi-byte character leaves ``pr.diff`` undecodable from
    that point, which costs the reviewer the rest of the file rather than the
    few bytes saved. Anything that is not UTF-8-shaped is left alone.
    """
    if end >= len(content) or end <= 0:
        return end
    start = end
    while start > 0 and 0x80 <= content[start - 1] < 0xC0:
        start -= 1
    if start == 0 or content[start - 1] < 0x80:
        return end
    lead = content[start - 1]
    width = 2 if lead < 0xE0 else 3 if lead < 0xF0 else 4
    char_end = start - 1 + width
    return char_end if char_end <= end else start - 1


def _retains_hunk_body(prefix: bytes) -> bool:
    """True if ``prefix`` keeps at least one line of an actual hunk.

    A git diff opens with ``diff --git``, mode and ``---``/``+++`` lines, so a
    line-boundary cut can always find a boundary and still retain nothing but
    that preamble. This is what distinguishes "truncated with content" from
    "truncated to a header".
    """
    after_hunk_header = prefix.split(b"\n@@", 1)
    if len(after_hunk_header) < 2:
        return False
    body = after_hunk_header[1].split(b"\n", 1)
    return len(body) > 1 and bool(body[1].strip())


def fit(content: bytes, share: int, path: str) -> tuple[bytes, str | None]:
    """Cut ``content`` to ``share`` bytes, marker included.

    Returns the bytes to write and the boundary used, or ``None`` when the
    content fit in full. Cuts at a line boundary; falls back to a byte boundary
    when not even one whole line fits, so an oversized single diff line (a
    minified asset, the committed Tailwind build) can never leave a changed
    file at zero bytes, and never at a header with none of the change. The
    marker counts inside the share, so the written file stays within it --
    except when the share is smaller than the marker itself, where naming the
    file beats silence.
    """
    if len(content) <= share:
        return content, None

    def marker_for(boundary: str) -> bytes:
        return TRUNCATION_MARKER.format(path=path, boundary=boundary).encode()

    line_marker = marker_for("line")
    if share - len(line_marker) <= 0:
        # Share too small for content and marker both: the marker alone wins,
        # so the reviewer still learns the file exists and was not reviewed.
        # This is the one case where a file exceeds its share.
        return marker_for("byte"), "byte"
    cut = content.rfind(b"\n", 0, share - len(line_marker))
    if cut >= 0 and _retains_hunk_body(content[: cut + 1]):
        return content[: cut + 1] + line_marker, "line"
    # Either no whole line fits, or the only whole lines that do are the diff
    # header -- which tells a reviewer nothing changed-files.txt hasn't already
    # said. Cut mid-line instead so some of the change itself is reviewable,
    # sized against the byte marker, the one actually written.
    byte_marker = marker_for("byte")
    end = _utf8_safe_end(content, max(0, share - len(byte_marker)))
    return content[:end] + byte_marker, "byte"


@dataclass
class VariantResult:
    """What one variant's context came out as."""

    variant: Variant
    directory: Path
    total: int
    file_count: int
    truncated: list[str]
    omitted: list[str]
    generated: list[str]
    """Withheld from this variant as declared generated."""
    renamed_in: list[str]
    """Declared generated, but arrived by rename or copy, so diffed anyway."""
    generated_unread: str | None
    excluded: list[str]
    """Changed, but kept out of the diff by :data:`EXCLUDES`."""
    not_shown: list[str]
    """Rendered only as git's binary notice: none of the content reached it."""
    diffed_as_text: list[str]
    """Behind a binary notice, but text, so re-diffed with ``--text``."""


def clear_variant_dir(directory: Path) -> None:
    """Remove a variant directory, but only if this script wrote it.

    A stale ``pr.diff`` is a context anchored to a different head, so it must
    never survive into a run -- but a mistyped ``--out-dir`` must not delete
    someone's unrelated ``quality/`` either, so only a directory holding
    nothing outside :data:`OUTPUT_FILES` is removed.
    """
    if not directory.exists():
        return
    extra = {p.name for p in directory.iterdir()} - OUTPUT_FILES
    if extra:
        raise RuntimeError(
            f"{directory} holds files this script did not write "
            f"({', '.join(sorted(extra))}); point --out-dir at a directory "
            "dedicated to review contexts"
        )
    shutil.rmtree(directory)


def build_variant(
    repo: Path,
    base: str,
    variant: Variant,
    out_dir: Path,
    status: bytes,
    paths_status: bytes,
    generated: GeneratedPaths | None = None,
    left_out: list[tuple[str, str]] | None = None,
) -> VariantResult:
    """Write one variant's ``changed-files.txt`` and ``pr.diff``.

    ``status`` is the text ``--name-status`` output written verbatim to
    ``changed-files.txt``; ``paths_status`` is the ``-z`` form the paths are
    parsed from. Both are required deliberately: passing the text form as
    ``paths_status`` parses to no paths at all, which would write an empty
    ``pr.diff`` and silently defeat "no file is ever dropped".

    ``generated`` is read here when not given; :func:`main` reads it once and
    passes it to both variants so they cannot disagree on what is generated.
    The variant decides what that means (:attr:`Variant.withholds_generated`).
    ``left_out`` -- the :func:`excluded` paths -- likewise.
    """
    directory = out_dir / variant.name
    # Rebuilt from scratch: a surviving pr.diff from an earlier run would be a
    # context anchored to a different head. chmod explicitly, since mkdir's
    # mode applies to neither an existing directory nor the parents.
    clear_variant_dir(directory)
    directory.mkdir(parents=True, exist_ok=True)
    directory.chmod(0o700)

    paths = changed_paths(paths_status)
    if generated is None:
        generated = read_generated(repo, paths)
    if left_out is None:
        left_out = excluded(paths_status, name_status_all_z(repo, base))
    omitted = [path for path in paths if is_process_artifact(path)]
    omitted_set = set(omitted)
    # A process artifact keeps its own, stricter marker ("never open it").
    # A path that arrived by rename or copy is diffed anyway: moving code into
    # a declared directory must not be how its edits leave the review.
    arrived = arrived_paths(paths_status)
    declared = [
        path
        for path in paths
        if variant.withholds_generated
        and path in generated.paths
        and path not in omitted_set
        and not is_attributes_file(path)
    ]
    withheld = [path for path in declared if path not in arrived]
    withheld_set = set(withheld)
    not_shown: list[str] = []
    diffed_as_text: list[str] = []

    def render(path: str) -> bytes:
        if path in omitted_set:
            return OMISSION_MARKER.format(path=path).encode()
        if path in withheld_set:
            return GENERATED_MARKER.format(path=path).encode()
        unified = unified_for(path, variant)
        diff = file_diff(repo, base, path, unified)
        if not is_binary_notice(diff):
            return diff
        if not variant.honours_binary_attribute and blobs_are_text(repo, base, path):
            diffed_as_text.append(path)
            return file_diff(repo, base, path, unified, as_text=True)
        not_shown.append(path)
        return diff + BINARY_MARKER.format(path=path).encode()

    rendered = {path: render(path) for path in paths}
    # An omitted or withheld file's marker counts toward its share like any
    # other content: it is trivially small, so it never meaningfully taxes the
    # pool.
    shares = allocate({p: len(c) for p, c in rendered.items()}, variant.total_cap)

    chunks: list[bytes] = []
    truncated: list[str] = []
    for path in paths:
        if not rendered[path]:
            chunks.append(UNAVAILABLE_MARKER.format(path=path).encode())
            truncated.append(path)
            continue
        body, boundary = fit(rendered[path], shares[path], path)
        if boundary is not None:
            truncated.append(path)
        chunks.append(body)
    blob = b"".join(chunks)
    # Both files land only once every diff is assembled, so a git failure
    # part-way leaves no half-written context for a reviewer to be handed.
    listing = status + b"".join(
        EXCLUDED_MARKER.format(status=code, path=_one_line(path)).encode()
        for code, path in left_out
    )
    (directory / "changed-files.txt").write_bytes(listing)
    (directory / "pr.diff").write_bytes(blob)

    return VariantResult(
        variant=variant,
        directory=directory,
        total=len(blob),
        file_count=len(paths),
        truncated=truncated,
        omitted=omitted,
        generated=withheld,
        renamed_in=[path for path in declared if path in arrived],
        generated_unread=generated.unread,
        excluded=[path for _, path in left_out],
        not_shown=not_shown,
        diffed_as_text=diffed_as_text,
    )


def _one_line(path: str) -> str:
    """``path`` as one line: control characters escaped the way git quotes them.

    The excluded paths come from ``-z`` output, and a newline in one must not
    split its marker into a line a reviewer would read as another path.
    """
    if not any(ord(ch) < 0x20 or ch in '"\\' for ch in path):
        return path
    escaped = path.encode("unicode_escape").decode("ascii").replace('"', '\\"')
    return f'"{escaped}"'


def report(results: list[VariantResult]) -> str:
    """The summary `/pr-review` reads: paths, budgets, and truncation state.

    Generated, excluded, binary and re-diffed paths and an unread attribute
    appear only when they occur, so a change with none of them gets the
    summary it always did. ``omitted:``, ``excluded:`` and ``not shown`` lines
    are the paths that variant's reviewer saw none of.
    """
    lines = []
    for res in results:
        counts = f"{len(res.truncated)} truncated, {len(res.omitted)} omitted"
        if res.generated:
            counts += f", {len(res.generated)} generated withheld"
        if res.excluded:
            counts += f", {len(res.excluded)} excluded"
        if res.not_shown:
            counts += f", {len(res.not_shown)} not shown"
        lines.append(
            f"{res.variant.name}: {res.file_count} files, "
            f"{res.total}/{res.variant.total_cap} B, {counts}"
        )
        lines.append(f"  changed-files: {res.directory / 'changed-files.txt'}")
        lines.append(f"  diff:          {res.directory / 'pr.diff'}")
        for path in res.truncated:
            lines.append(f"  TRUNCATED: {path}")
        for path in res.omitted:
            lines.append(f"  omitted:   {path}")
        for path in res.excluded:
            lines.append(f"  excluded:  {_one_line(path)}")
        for path in res.not_shown:
            lines.append(f"  not shown (binary or -diff): {path}")
        for path in res.diffed_as_text:
            lines.append(f"  diffed as text over a -diff attribute: {path}")
        for path in res.generated:
            lines.append(f"  generated, withheld: {path}")
        for path in res.renamed_in:
            lines.append(f"  generated, renamed in — diffed: {path}")
    unread = sorted({res.generated_unread for res in results if res.generated_unread})
    for reason in unread:
        lines.append(
            f"GENERATED: {GENERATED_ATTRIBUTE} not read, so every changed path "
            f"was treated as ordinary ({reason})"
        )
    any_truncated = any(res.truncated for res in results)
    lines.append(f"TRUNCATION: {'yes' if any_truncated else 'none'}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--out-dir",
        required=True,
        type=Path,
        help="directory to write the variants into (keep it outside the worktree)",
    )
    parser.add_argument(
        "--repo",
        type=Path,
        default=Path.cwd(),
        help="the worktree to diff (default: the current directory)",
    )
    parser.add_argument(
        "--base-ref",
        default="origin/main",
        help="branch the PR targets (default: origin/main)",
    )
    parser.add_argument(
        "--merge-base",
        help="use this SHA as the range start instead of computing the merge base",
    )
    args = parser.parse_args(argv)

    try:
        repo = worktree_root(args.repo.resolve())
    except (RuntimeError, OSError) as exc:
        print(f"Could not resolve the worktree root: {exc}", file=sys.stderr)
        return 1
    if repo == args.out_dir.resolve() or repo in args.out_dir.resolve().parents:
        parser.error(
            f"--out-dir {args.out_dir} is inside the worktree {repo}; "
            "write the context outside it so it never lands in a diff"
        )
    try:
        # Cleared before anything can fail, so no exit path leaves a previous
        # head's context on disk for a reviewer to be handed.
        for variant in VARIANTS:
            clear_variant_dir(args.out_dir / variant.name)
        base = args.merge_base or merge_base(repo, args.base_ref)
        status = name_status(repo, base)
        paths_status = name_status_z(repo, base)
        paths = changed_paths(paths_status)
        left_out = excluded(paths_status, name_status_all_z(repo, base))
        if not paths:
            print(f"No changed files to review against {base}.", file=sys.stderr)
            for code, path in left_out:
                print(f"  excluded:  {code} {_one_line(path)}", file=sys.stderr)
            return 1

        generated = read_generated(repo, paths)
        results = [
            build_variant(
                repo,
                base,
                variant,
                args.out_dir,
                status,
                paths_status,
                generated,
                left_out,
            )
            for variant in VARIANTS
        ]
    except (RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
        print(f"Could not build the review context: {exc}", file=sys.stderr)
        return 1

    print(f"merge base: {base}")
    print(report(results))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
