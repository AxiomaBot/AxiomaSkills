#!/usr/bin/env python3
"""Build the compact PR-review context that both reviewer subagents read.

The `pr-review` skill (`skills/pr-review/SKILL.md`, in the `agentic-workflow`
plugin) runs this instead of assembling the diffs by prompt: the allocation
below is the part that has to be exact.

For each variant it writes two files into ``<out-dir>/<variant>/``:

``changed-files.txt``
    ``git diff --name-status`` over the PR range -- every changed file, never
    abridged, so a reviewer is never misled about the PR's real scope.
``pr.diff``
    one entry per changed file in alphabetical order, each file's share of the
    variant's total cap decided by max-min fair allocation -- except that, in
    the security variant, paths declared generated come after all the rest
    (see below).

Four properties, all held by :func:`allocate`:

* the allocated total never exceeds the cap (the written total matches it
  except for the markers noted on :func:`fit` and ``UNAVAILABLE_MARKER``);
* no file is truncated while budget goes unspent;
* no file is ever dropped -- every file gets at least ``cap / file count``;
* it is order-independent, so alphabetical order is layout, not priority.

Process artifacts (:data:`OMIT_PATTERNS`) are listed but never expanded in
either variant: ``pr.diff`` carries a one-line marker instead.

Paths the project declares generated with the ``linguist-generated``
attribute (:func:`read_generated`) are handled per variant, by
:attr:`Variant.withholds_generated`:

* **quality** withholds them behind a one-line marker, as for process
  artifacts: reading generated output adds nothing to a code-quality review.
* **security** never withholds a file because of a declaration -- marking a
  lockfile, a vendored directory or a migration generated is a common GitHub
  convention, and a dependency change is security-relevant. It diffs them
  *last* instead (:func:`allocate_in_order`): every other file is allocated
  first, exactly as if the generated paths were absent, and the generated
  paths share whatever budget that leaves, under the same max-min rule. So
  the four properties hold within each tier, and across tiers the floor
  becomes: an ordinary file gets at least ``cap / ordinary file count``; a
  generated file gets only leftover budget, and when that is too small it is
  cut with the ordinary truncation marker -- still named, still counted as
  truncation, so `/pr-review` step 5 applies to it as to any other.

Usage::

    python scripts/review_context.py --out-dir <dir outside the worktree>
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
    when false they are diffed last, from leftover budget. False is the
    default because it is the one that can never hide a change.
    """

    name: str
    code_unified: int
    total_cap: int
    withholds_generated: bool = False


VARIANTS = (
    Variant("quality", code_unified=80, total_cap=300_000, withholds_generated=True),
    Variant("security", code_unified=120, total_cap=400_000),
)

EXCLUDES = (
    ":(exclude)*.ipynb",
    ":(exclude)dist/**",
    ":(exclude)build/**",
    ":(exclude)coverage/**",
)
"""Only genuine build/output artifacts.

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
skill writes to either path and ``workflow init`` scaffolds neither, so a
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
does not see and which the security reviewer reads last, so it is the one
file that must always reach both in full, at any depth.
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
"""The two markers deliberately share no token, so a scan for truncation can
never match an omission."""
GENERATED_MARKER = (
    "[GENERATED — {path} not shown: the project declares it "
    "linguist-generated in .gitattributes]\n"
)
"""Quality variant only. Names the reason, so a reviewer neither reports the
file as unreviewed nor mistakes it for truncation; it shares no token with the
other markers. "in .gitattributes" is true because nothing else is honoured:
the clone's ``info/attributes`` makes the attribute unread instead."""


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


def changed_paths(name_status_z_out: bytes) -> list[str]:
    """Every changed path in the range, sorted; renames report their new path.

    Reads NUL-delimited fields: a status, then one path, except an R/C status
    which is followed by the old path and then the new one. The new path is the
    one to diff by; ``changed-files.txt`` keeps the full R row, so a rename's
    old path is never lost to the reviewer.
    """
    fields = name_status_z_out.split(b"\0")
    paths = set()
    i = 0
    while i < len(fields):
        status = fields[i]
        if not status:
            i += 1
            continue
        wanted = i + 2 if status[:1] in (b"R", b"C") else i + 1
        if wanted >= len(fields):
            break
        paths.add(fields[wanted].decode(errors="replace"))
        i = wanted + 1
    return sorted(paths)


def file_diff(repo: Path, base: str, path: str, unified: int) -> bytes:
    """The full diff for one path at ``unified`` lines of context."""
    return _run(
        [
            "git",
            "diff",
            f"--unified={unified}",
            "--no-ext-diff",
            f"{base}...HEAD",
            "--",
            # :(top) because a pathspec is cwd-relative but --name-status
            # paths are repo-root-relative; :(literal) so a filename
            # containing glob characters is a filename.
            f":(top,literal){path}",
        ],
        repo,
    )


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
    sent = [path.encode() for path in paths]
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
    clone and writable by the author's own session, so a declaration there
    would decide what a reviewer sees with no committed trace. If it mentions
    the attribute at all, the attribute counts as unread. Resolved with
    ``--git-path`` so a linked worktree finds the common directory's file.
    A macro defined in ``.gitattributes`` and applied from ``info/attributes``
    would slip past this text check; that takes a deliberate two-file setup.
    """
    location = _run(["git", "rev-parse", "--git-path", "info/attributes"], repo)
    path = repo / location.decode().strip()
    try:
        text = path.read_bytes()
    except FileNotFoundError:
        return None
    if GENERATED_ATTRIBUTE.encode() in text:
        return f"{path} mentions {GENERATED_ATTRIBUTE}, which no commit records"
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
    errors = (RuntimeError, OSError, subprocess.TimeoutExpired)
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


def allocate_in_order(tiers: list[dict[str, int]], cap: int) -> dict[str, int]:
    """:func:`allocate` over each tier in turn, each from what the last left.

    The first tier is allocated exactly as if the later ones did not exist, so
    a later tier can never take budget from an earlier one; it can only spend
    what an earlier tier did not need. Within a tier the four properties hold
    unchanged. A later tier that finds nothing left gets shares of zero, which
    :func:`fit` turns into a truncation marker: named, never silently dropped.
    """
    shares: dict[str, int] = {}
    budget = cap
    for sizes in tiers:
        tier = allocate(sizes, budget)
        shares |= tier
        budget -= sum(tier.values())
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
    """Declared generated: withheld, or diffed last, per the variant."""
    generated_unread: str | None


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
    omitted = [path for path in paths if is_process_artifact(path)]
    omitted_set = set(omitted)
    # A process artifact keeps its own, stricter marker ("never open it").
    declared = [
        path
        for path in paths
        if path in generated.paths
        and path not in omitted_set
        and not is_attributes_file(path)
    ]
    declared_set = set(declared)
    withheld = declared_set if variant.withholds_generated else set()

    def render(path: str) -> bytes:
        if path in omitted_set:
            return OMISSION_MARKER.format(path=path).encode()
        if path in withheld:
            return GENERATED_MARKER.format(path=path).encode()
        return file_diff(repo, base, path, unified_for(path, variant))

    rendered = {path: render(path) for path in paths}
    sizes = {p: len(c) for p, c in rendered.items()}
    # An omitted or withheld file's marker counts toward its share like any
    # other content: it is trivially small, so it never meaningfully taxes the
    # pool. A generated file that is diffed is allocated after everything
    # else, and written after it too, so pr.diff's order matches its priority.
    last = declared_set - withheld
    first = [p for p in paths if p not in last]
    later = [p for p in paths if p in last]
    shares = allocate_in_order(
        [{p: sizes[p] for p in first}, {p: sizes[p] for p in later}],
        variant.total_cap,
    )

    chunks: list[bytes] = []
    truncated: list[str] = []
    for path in first + later:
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
    (directory / "changed-files.txt").write_bytes(status)
    (directory / "pr.diff").write_bytes(blob)

    return VariantResult(
        variant=variant,
        directory=directory,
        total=len(blob),
        file_count=len(paths),
        truncated=truncated,
        omitted=omitted,
        generated=declared,
        generated_unread=generated.unread,
    )


def report(results: list[VariantResult]) -> str:
    """The summary `/pr-review` reads: paths, budgets, and truncation state.

    Generated paths and an unread attribute appear only when they occur, so a
    project that declares nothing gets the summary it always did.
    """
    lines = []
    for res in results:
        how = "withheld" if res.variant.withholds_generated else "diffed last"
        counts = f"{len(res.truncated)} truncated, {len(res.omitted)} omitted"
        if res.generated:
            counts += f", {len(res.generated)} generated {how}"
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
        for path in res.generated:
            lines.append(f"  generated, {how}: {path}")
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
        if not paths:
            print(f"No changed files against {base}.", file=sys.stderr)
            return 1

        generated = read_generated(repo, paths)
        results = [
            build_variant(
                repo, base, variant, args.out_dir, status, paths_status, generated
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
