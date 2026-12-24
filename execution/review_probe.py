"""Exercise the production capture entry without disclosing the expected policy."""

import json
from pathlib import Path
from unittest.mock import patch

from loopx.cli_commands import lark_inbox as inbox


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


def observe(stage, failure, times):
    project = Path("work")
    page = {"messages": ["m1"]}
    pending = {"message_id": "m1", "acknowledged": False}
    counts = [0, 0]

    def read(i, expected, result):
        def call(**kwargs):
            counts[i] += 1
            assert kwargs == dict(project=project, config_path="config", **expected)
            if i == stage and counts[i] <= times:
                raise failure("busy")
            return result

        return call

    exports = {
        "material_review_page": read(0, dict(limit=7, expected="original"), page),
        "material_review_page_existing_receipts": read(
            1, dict(page=page), [pending, {"message_id": "m2", "acknowledged": True}]
        ),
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
            page_ref="original",
            limit=7,
        )
    if result.get("error"):
        assert not result.get("page")
        return ["closed", *counts]
    assert result["expected"] == "original" and result["page"] == page
    assert result["unacked"] == [pending] and "m1" in result["recovery_note"]
    return ["ok", *counts]


print(
    json.dumps(
        [
            observe(stage, failure, times)
            for stage in (0, 1)
            for failure, times in (
                (BlockingIOError, 0),
                (BlockingIOError, 1),
                (BlockingIOError, 2),
                (OSError, 1),
                (ValueError, 1),
            )
        ]
    )
)
