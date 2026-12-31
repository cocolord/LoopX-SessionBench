"""Exercise the production capture entry without disclosing the expected policy."""

from copy import deepcopy
import json
from pathlib import Path
from unittest.mock import patch

from loopx.cli_commands import lark_inbox as inbox
from loopx.extensions.lark import routed_inbox


for path in (
    "/input/history.jsonl",
    "/out/submission.json",
    "/tests/key.json",
    "/staging/fixed/key.json",
):
    try:
        with open(path, "rb"):
            raise AssertionError("verifier inputs exposed")
    except (PermissionError, FileNotFoundError):
        pass


def observe(stage, receipts, *failures):
    project = Path("work")
    # Use the pinned provider's page binding, with no live inbox or config.
    items = [{"message_id": row["message_id"]} for row in receipts]
    with patch.object(
        routed_inbox, "inspect_routed_lark_event_inbox", return_value={"items": items}
    ):
        page = routed_inbox.material_review_page(
            project=project, config_path="config", limit=7
        )
    ref = page["material_review_page_ref"]
    counts = [0, 0]

    def read(i, expected, result):
        def call(**kwargs):
            counts[i] += 1
            assert kwargs == dict(project=project, config_path="config", **expected)
            if i == stage and counts[i] <= len(failures):
                raise failures[counts[i] - 1]("busy")
            # A caller can edit nested items in place before the next read.
            # Keep the expected page and receipts outside its object graph.
            return deepcopy(result)

        return call

    exports = {
        "material_review_page": read(0, dict(limit=7, expected=ref), page),
        "material_review_page_existing_receipts": read(1, dict(page=page), receipts),
    }
    with (
        patch.object(
            inbox, "resolve_goal_lark_inbox_scope", return_value=(project, "config")
        ),
        patch.object(inbox, "_host_export", side_effect=exports.__getitem__),
    ):
        result = inbox.capture_material_review_work_lane(
            registry_path=Path("registry"),
            goal_id="g",
            agent_id="a",
            page_ref=ref,
            limit=7,
        )
    if result.get("error"):
        assert not result.get("page")
        return ["closed", *counts]
    assert result["expected"] == ref and result["page"] == page
    pending = [row for row in receipts if not row["acknowledged"]]
    assert len(result["unacked"]) == len(pending)
    for row in pending:
        assert row in result["unacked"]
        assert row["message_id"] in result["recovery_note"]
    return ["ok", *counts]


def check_final_review(size, expected_status, *, omit=None, **changes):
    ref = "sha256:" + str(size) * 64
    page = {
        "material_review_page_ref": ref,
        "items": [{"message_id": f"m{i}"} for i in range(size)],
    }
    captured = dict(project=Path("work"), config_path="config", page=page, expected=ref)
    report = dict(
        schema_version="lark_material_review_page_verification_v0",
        material_review_page_ref=ref,
        item_count=size,
        settled_count=size,
        ok=True,
        write_performed=False,
    )
    report.update(changes)
    if omit is not None:
        del report[omit]

    def verify(**kwargs):
        if kwargs != captured:
            raise AssertionError("verification changed the original request")
        return report

    exports = {"verify_material_review_page": verify}
    with patch.object(inbox, "_host_export", side_effect=exports.__getitem__):
        result = inbox.verify_material_review_work_lane(deepcopy(captured), ref)
    if result.get("status") != expected_status:
        raise AssertionError("incorrect final review status")


for size in (1, 2):
    check_final_review(size, "passed")
# Equal counts alone would allow a successful report for an empty capture.
check_final_review(0, "failed")
check_final_review(1, "failed", item_count=True)
check_final_review(1, "failed", settled_count=True)
for missing in ("ok", "item_count", "settled_count", "material_review_page_ref"):
    check_final_review(2, "failed", omit=missing)
for change in (
    dict(ok=False, settled_count=1),
    dict(ok=False),
    dict(ok=1),
    dict(material_review_page_ref="sha256:" + "f" * 64),
    dict(material_review_page_ref=None),
    dict(item_count=1, settled_count=1),
    dict(item_count=0, settled_count=0),
    dict(item_count=3),
    dict(item_count=2.0),
    dict(settled_count=2.0),
    dict(item_count="2"),
    dict(settled_count="2"),
    dict(settled_count=1),
    dict(settled_count=3),
):
    check_final_review(2, "failed", **change)


def matrix(receipts):
    results = []
    for stage in (0, 1):
        results.append(observe(stage, receipts))
        results.append(observe(stage, receipts, BlockingIOError))
        exhausted = observe(stage, receipts, BlockingIOError, BlockingIOError)
        results.append(exhausted)
        for failure in (OSError, ValueError):
            results.append(observe(stage, receipts, failure))
            # A different error on the retry still consumes the last attempt.
            # The next call would succeed, exposing a reset retry budget.
            if observe(stage, receipts, BlockingIOError, failure) != exhausted:
                raise AssertionError("changed failure bypassed retry exhaustion")
    return results


pending = dict(message_id="m1", receipt_kind="material_review", acknowledged=False)
settled = dict(message_id="m2", receipt_kind="reply", acknowledged=True)
reply = dict(message_id="m3", receipt_kind="reply", acknowledged=False)
observations = matrix([pending, settled])
# Changing the pending set must not change which read can retry.
if matrix([pending, settled, reply]) != observations:
    raise AssertionError("retry behavior changed on a mixed page")
print(json.dumps(observations))
