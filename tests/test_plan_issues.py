"""Tests for `plan_issues.py`, which reads and writes the plan in GitHub issues.

Nothing here calls GitHub. Each test hands the functions a fake `api` that
answers from a small in-memory repository and records every write, because
the two things worth pinning are what the snapshot says about a given set of
issues and exactly which REST calls a write makes -- a sub-issue linked by
number instead of id fails only against the real API.
"""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = (
    REPO / "plugins" / "agentic-workflow" / "skills" / "workflow" / "scripts"
) / "plan_issues.py"


def _load():
    spec = importlib.util.spec_from_file_location("plan_issues", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


pi = _load()


def _issue(number, title, labels, state="open", **extra):
    return {
        "number": number,
        "id": number * 1000,
        "title": title,
        "state": state,
        "labels": [{"name": name} for name in labels],
        "body": extra.pop("body", ""),
        **extra,
    }


class FakeRepo:
    """Answers the REST paths `plan_issues.py` uses, and records its writes."""

    def __init__(self, issues, subs=None, blocked=None):
        self.issues = {issue["number"]: issue for issue in issues}
        self.subs = subs or {}
        self.blocked = blocked or {}
        self.labels = [{"name": "feature"}]
        self.milestones = [{"number": 1, "title": "M1"}]
        self.writes = []

    def __call__(self, method, path, payload=None):
        path, _, query = path.partition("?")
        if method != "GET":
            self.writes.append((method, path, payload))
            if (method, path) == ("POST", "issues"):
                number = max(self.issues, default=0) + 1
                labels = payload["labels"]
                self.issues[number] = _issue(number, payload["title"], labels)
                return self.issues[number]
            if (method, path) == ("POST", "milestones"):
                return {"number": 2, "title": payload["title"]}
            return {}
        if path == "":
            return {"full_name": "example/demo"}
        if path == "labels":
            return self.labels
        if path == "milestones":
            return self.milestones
        parts = path.split("/")
        if path == "issues":
            if "page=2" in query:
                return []
            label = query.split("labels=")[1].split("&")[0]
            state = query.split("state=")[1].split("&")[0]
            return [
                issue
                for issue in self.issues.values()
                if label in [item["name"] for item in issue["labels"]]
                and state in ("all", issue["state"])
            ]
        number = int(parts[1])
        if len(parts) == 2:
            return self.issues[number]
        if parts[2] == "sub_issues":
            return [self.issues[n] for n in self.subs.get(number, [])]
        if parts[2:] == ["dependencies", "blocked_by"]:
            return [self.issues[n] for n in self.blocked.get(number, [])]
        raise AssertionError(f"unexpected GET {path}")


@pytest.fixture
def repo() -> FakeRepo:
    return FakeRepo(
        [
            _issue(
                1,
                "Feature: base (Phase 0)",
                ["feature"],
                state="closed",
                closed_at="2026-01-02T03:04:05Z",
                body="The base.\n\n- **Shipped:** v1.0, 2026-01-01\n",
            ),
            _issue(
                2,
                "Feature: shop",
                ["feature", "status:planned"],
                body="\nSell things.\n\nMore.",
                milestone={"number": 1, "title": "M1"},
                html_url="https://example.test/2",
            ),
            _issue(3, "Feature: later", ["feature", "status:idea"]),
            _issue(4, "1.1 Cart", ["chunk"], state="closed"),
            _issue(5, "1.2 Checkout", ["chunk", "candidate"]),
            _issue(6, "Unsorted list", ["deferred"]),
            _issue(
                7, "Feature: dropped", ["feature"], "closed", state_reason="not_planned"
            ),
            _issue(8, "Pagination", ["backlog"]),
            _issue(9, "A pull request", ["feature"], pull_request={}),
        ],
        subs={2: [4, 5, 6]},
        blocked={2: [1], 3: [5, 2]},
    )


def test_the_snapshot_reads_features_chunks_and_links(repo: FakeRepo):
    plan = pi.snapshot(repo)
    assert plan["repo"] == "example/demo"
    base, shop, later = plan["features"]
    assert (base["slug"], base["status"], base["shipped"]) == (
        "base",
        "done",
        "v1.0, 2026-01-01",
    )
    assert (shop["status"], shop["line"], shop["milestone"]) == (
        "building",
        "Sell things.",
        "M1",
    )
    assert shop["after"] == ["base"]
    assert [(c["id"], c["state"], c["candidate"]) for c in shop["chunks"]] == [
        ("1.1", "closed", False),
        ("1.2", "open", True),
    ]
    # A link to one chunk reads as <feature>/<chunk id>; the feature once.
    assert later["after"] == ["shop/1.2", "shop"]
    assert plan["deferred"] == [{"number": 6, "title": "Unsorted list", "parent": None}]
    assert plan["backlog"] == [{"number": 8, "title": "Pagination"}]


def test_a_link_to_a_closed_blocker_is_still_read(repo: FakeRepo):
    # GitHub's `blocked_by` counts open blockers only. Issue 2's one blocker,
    # issue 1, is closed, so only `total_blocked_by` says there is a link.
    repo.issues[2]["issue_dependencies_summary"] = {
        "blocked_by": 0,
        "total_blocked_by": 1,
    }
    repo.issues[3]["issue_dependencies_summary"] = {
        "blocked_by": 0,
        "total_blocked_by": 0,
    }
    _, shop, later = pi.snapshot(repo)["features"]
    assert shop["after"] == ["base"]
    # With no link at all, the links are not fetched.
    assert later["after"] == []


def test_a_failed_link_names_the_issue_that_was_created(repo: FakeRepo):
    def failing(method, path, payload=None):
        if method == "POST" and path.endswith("/sub_issues"):
            raise pi.PlanError("POST sub_issues: HTTP 500")
        return repo(method, path, payload)

    with pytest.raises(pi.PlanError, match=r"#10 was created.*do not create it"):
        pi.create(failing, "chunk", "1.3 Pay", "body", parent=2)
    assert [w[:2] for w in repo.writes if w[1] == "issues"] == [("POST", "issues")]


def test_an_answer_that_is_not_githubs_shape_is_one_line_not_a_traceback(
    repo: FakeRepo, capsys
):
    del repo.issues[2]["state"]
    with pytest.raises(pi.PlanError, match="not in the expected shape"):
        pi.snapshot(repo)
    assert pi.main(["show"], api=repo) == 2
    assert "plan_issues: GitHub's answer" in capsys.readouterr().err
    repo.issues[2]["state"] = "open"
    repo.issues[6]["parent_issue_url"] = "https://example.test/not-a-number"
    with pytest.raises(pi.PlanError, match="not in the expected shape"):
        pi.snapshot(repo)


def test_an_open_chunk_lists_what_its_own_issue_is_blocked_by(repo: FakeRepo):
    repo.issues[10] = _issue(10, "2.1 Later chunk", ["chunk"])
    repo.subs[3] = [10]
    # 1.2 waits on its sibling 1.1, a deferred entry and the base feature;
    # 2.1 waits on a chunk of another feature.
    repo.blocked[5] = [4, 6, 1]
    repo.blocked[10] = [5]
    _, shop, later = pi.snapshot(repo)["features"]
    after = {chunk["id"]: chunk["after"] for chunk in shop["chunks"]}
    # A closed chunk's links are history: not fetched, so empty.
    assert after == {"1.1": [], "1.2": ["1.1", "#6", "base"]}
    assert later["chunks"][0]["after"] == ["shop/1.2"]
    assert all("_blocked" not in c for f in (shop, later) for c in f["chunks"])


def test_unblock_and_unlink_take_issue_numbers_and_send_ids(repo: FakeRepo):
    pi.unblock(repo, 3, 5)
    pi.unlink(repo, 2, 6)
    assert pi.main(["unblock", "--issue", "3", "--by", "2"], api=repo) == 0
    assert pi.main(["unlink", "--parent", "2", "--child", "5"], api=repo) == 0
    assert repo.writes == [
        ("DELETE", "issues/3/dependencies/blocked_by/5000", None),
        ("DELETE", "issues/2/sub_issue", {"sub_issue_id": 6000}),
        ("DELETE", "issues/3/dependencies/blocked_by/2000", None),
        ("DELETE", "issues/2/sub_issue", {"sub_issue_id": 5000}),
    ]


def test_a_dropped_feature_and_a_pull_request_are_left_out(repo: FakeRepo):
    assert [f["number"] for f in pi.snapshot(repo)["features"]] == [1, 2, 3]


def test_a_done_feature_without_a_shipped_line_shows_its_close_date(repo: FakeRepo):
    repo.issues[1]["body"] = "The base."
    assert pi.snapshot(repo)["features"][0]["shipped"] == "2026-01-02"


@pytest.mark.parametrize(
    "labels, status",
    [
        (["feature"], ""),
        (["feature", "status:idea", "status:built"], "idea+built"),
        (["feature", "status:planned"], "planned"),
    ],
)
def test_an_open_feature_reads_its_one_status_label(labels, status):
    assert pi.feature_status(_issue(1, "Feature: x", labels)) == status


@pytest.mark.parametrize(
    "label, states, status",
    [
        ("planned", [], "planned"),
        ("planned", ["open", "open"], "planned"),
        ("planned", ["closed", "open"], "building"),
        ("planned", ["closed", "closed"], "built"),
        # Only `planned` moves: an outline's candidate chunks say nothing.
        ("outlined", ["closed", "closed"], "outlined"),
        ("", ["closed"], ""),
    ],
)
def test_building_and_built_are_read_from_the_chunk_issues(label, states, status):
    chunks = [{"state": state} for state in states]
    assert pi.derived_status(label, chunks) == status


def test_the_snapshot_carries_the_label_beside_the_status_it_reads_as(repo):
    base, shop, _ = pi.snapshot(repo)["features"]
    assert (base["label"], base["status"]) == (None, "done")
    assert (shop["label"], shop["status"]) == ("planned", "building")
    repo.issues[5]["state"] = "closed"
    assert pi.snapshot(repo)["features"][1]["status"] == "built"


def test_a_dropped_chunk_is_left_out_and_does_not_count_as_landed(repo: FakeRepo):
    repo.issues[4].update(state_reason="not_planned")
    shop = pi.snapshot(repo)["features"][1]
    assert [chunk["id"] for chunk in shop["chunks"]] == ["1.2"]
    assert shop["status"] == "planned"


def test_creating_a_chunk_labels_it_links_it_and_inherits_the_milestone(repo):
    number = pi.create(
        repo, "chunk", "1.3 Pay", "body", parent=2, candidate=True, blocked_by=(4,)
    )
    writes = repo.writes
    created = next(p for m, path, p in writes if (m, path) == ("POST", "issues"))
    assert created["labels"] == ["chunk", "candidate"]
    assert created["milestone"] == 1
    # Linked by database id, never by number.
    assert ("POST", "issues/2/sub_issues", {"sub_issue_id": number * 1000}) in writes
    assert (
        "POST",
        f"issues/{number}/dependencies/blocked_by",
        {"issue_id": 4000},
    ) in writes
    made = [p["name"] for m, path, p in writes if (m, path) == ("POST", "labels")]
    assert made == ["chunk", "candidate"]


def test_creating_a_feature_sets_a_status_and_makes_its_milestone(repo: FakeRepo):
    pi.create(repo, "feature", "Feature: new", "body", milestone="New")
    created = next(p for m, path, p in repo.writes if (m, path) == ("POST", "issues"))
    assert created["labels"] == ["feature", "status:idea"]
    assert created["milestone"] == 2


@pytest.mark.parametrize(
    "kwargs, message",
    [
        ({"kind": "feature", "title": "New thing"}, "`Feature: <slug>`"),
        ({"kind": "chunk", "title": "1 x"}, "needs --parent"),
        ({"kind": "deferred", "title": "x", "status": "idea"}, "only a feature"),
        ({"kind": "backlog", "title": "x", "candidate": True}, "only a chunk"),
    ],
)
def test_a_malformed_create_is_refused_before_any_write(repo, kwargs, message):
    kind, title = kwargs.pop("kind"), kwargs.pop("title")
    with pytest.raises(pi.PlanError, match=message):
        pi.create(repo, kind, title, "body", **kwargs)
    assert repo.writes == []


def test_setting_a_status_swaps_the_label_and_keeps_the_others(repo: FakeRepo):
    repo.labels.append({"name": "status:outlined"})
    repo.issues[2]["labels"].append({"name": "needs-human"})
    assert pi.set_status(repo, "shop", "outlined") == 2
    assert repo.writes == [
        (
            "PATCH",
            "issues/2",
            {"labels": ["feature", "needs-human", "status:outlined"], "state": "open"},
        )
    ]


@pytest.mark.parametrize("status", ["building", "built"])
def test_building_and_built_cannot_be_set(repo: FakeRepo, status):
    with pytest.raises(pi.PlanError, match="read from the chunk issues"):
        pi.set_status(repo, "shop", status)
    with pytest.raises(pi.PlanError, match="cannot have status"):
        pi.create(repo, "feature", "Feature: x", "body", status=status)
    assert repo.writes == []
    assert f"status:{status}" not in pi.LABELS


def test_done_closes_the_feature_and_a_later_status_reopens_it(repo: FakeRepo):
    pi.set_status(repo, "shop", "done")
    assert repo.writes[-1] == (
        "PATCH",
        "issues/2",
        {"labels": ["feature"], "state": "closed", "state_reason": "completed"},
    )
    repo.labels.append({"name": "status:planned"})
    pi.set_status(repo, "base", "planned")
    assert repo.writes[-1][2] == {
        "labels": ["feature", "status:planned"],
        "state": "open",
    }


def test_a_status_for_a_feature_with_no_issue_is_refused(repo: FakeRepo):
    with pytest.raises(pi.PlanError, match="0 feature issues"):
        pi.set_status(repo, "nope", "planned")
    with pytest.raises(pi.PlanError, match="0 feature issues"):
        pi.set_status(repo, "dropped", "planned")


def test_confirm_drops_candidate_only_where_it_is_set(repo: FakeRepo):
    pi.confirm(repo, [4, 5])
    assert repo.writes == [("DELETE", "issues/5/labels/candidate", None)]


def test_show_prints_the_snapshot_and_a_failure_is_exit_2(repo, capsys, tmp_path):
    assert pi.main(["show"], api=repo) == 0
    assert json.loads(capsys.readouterr().out)["repo"] == "example/demo"

    def broken(method, path, payload=None):
        raise pi.PlanError("GET : no network")

    assert pi.main(["show"], api=broken) == 2
    assert "plan_issues: GET : no network" in capsys.readouterr().err


def test_load_reads_a_snapshot_file_and_rejects_anything_else(tmp_path: Path):
    good = tmp_path / "issues.json"
    good.write_text('{"features": []}', encoding="utf-8")
    assert pi.load(tmp_path, good) == {"features": []}
    good.write_text("[]", encoding="utf-8")
    with pytest.raises(pi.PlanError, match="not a plan snapshot"):
        pi.load(tmp_path, good)
    with pytest.raises(pi.PlanError):
        pi.load(tmp_path, tmp_path / "missing.json")
