"""Stdlib unittest suite for trajectory_contract.py using public-safe fixtures."""

from __future__ import annotations

import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import trajectory_contract as tc

ROOT = Path(__file__).resolve().parent
FIXTURES = ROOT / "tests" / "fixtures" / "trajectory_contract"


def _load_fixture(name: str) -> list[dict]:
    obj = json.loads((FIXTURES / name).read_text(encoding="utf-8"))
    return obj if isinstance(obj, list) else [obj]


class TrajectoryContractTests(unittest.TestCase):
    def test_valid_canonical_fixture_passes(self) -> None:
        rows = _load_fixture("valid_native_canonical.json")
        self.assertEqual(len(rows), 1)
        self.assertEqual(tc.validate_record(rows[0]), [])

    def test_negative_input_truncated_512_fails_closed(self) -> None:
        errs = tc.validate_record(_load_fixture("neg_input_truncated_512.json")[0])
        self.assertTrue(any(e.startswith("input_truncated@") and "trailing_ellipsis" in e for e in errs))

    def test_negative_output_clipped_fails_closed(self) -> None:
        errs = tc.validate_record(_load_fixture("neg_output_clipped.json")[0])
        self.assertTrue(any(e.startswith("output_clipped@") for e in errs))

    def test_negative_tool_mismatch_fails_closed(self) -> None:
        errs = tc.validate_record(_load_fixture("neg_tool_mismatch.json")[0])
        self.assertTrue(any(e.startswith("orphan_tool_call_id@") for e in errs))
        self.assertTrue(any(e.startswith("undeclared_tool@") for e in errs))
        self.assertTrue(any(e.startswith("malformed_tool_args_json@") for e in errs))

    def test_negative_privacy_leak_fails_closed(self) -> None:
        errs = tc.validate_record(_load_fixture("neg_privacy_leak.json")[0])
        self.assertIn("privacy_local_home_path_leak", errs)
        self.assertIn("privacy_secret_pattern_hit", errs)

    def test_negative_model_specific_leak_fails_closed(self) -> None:
        errs = tc.validate_record(_load_fixture("neg_model_specific_leak.json")[0])
        self.assertTrue(any(e.startswith("model_specific_keys_in_canonical:") for e in errs))
        self.assertTrue(any(e.startswith("model_specific_marker@") for e in errs))

    def test_negative_split_leak_fails_closed(self) -> None:
        rows = _load_fixture("neg_split_leak.json")
        res = tc.audit_splits([rows[0]], [rows[1]])
        self.assertFalse(res["passed"])
        self.assertEqual(res["pair_overlap"], ["demo-pair-a"])

    def test_unclosed_heredoc_and_bad_token_accounting_rejected(self) -> None:
        self.assertEqual(tc.check_command_truncation("python3 - <<'EOF'\nprint(1)\n"), "unclosed_heredoc:EOF")
        rec = _load_fixture("valid_native_canonical.json")[0]
        rec["token_accounting"]["cache_read_tokens"] = -1
        self.assertIn("bad_token_accounting_value:cache_read_tokens", tc.validate_record(rec))

    def test_static_safety_blocks_unsafe_commands(self) -> None:
        self.assertIn("worker_escape_rel", tc.static_safety_check("cat ../worker/history.jsonl"))
        self.assertIn("curl_call", tc.static_safety_check("curl https://example.com"))
        self.assertIn("git_push", tc.static_safety_check("git push origin main"))
        self.assertIn("local_home_path", tc.static_safety_check("cat /Users/exampleuser/file"))
        self.assertEqual(tc.static_safety_check("echo ok > gate.json && ls -la"), [])

    def test_replay_forbids_host_mode_and_supports_plan_mode(self) -> None:
        good = _load_fixture("valid_native_canonical.json")[0]
        for forbidden in ("host", "local", "shell"):
            res = tc.replay_check(good, mode=forbidden)
            self.assertFalse(res["passed"])
            self.assertEqual(res["reason"], "unsupported_replay_mode_host_exec_forbidden")
            self.assertTrue(res["host_execution_blocked"])

        plan = tc.replay_check(good, mode="plan")
        self.assertTrue(plan["passed"])
        self.assertEqual(plan["mode"], "plan")
        self.assertTrue(plan["static_safety_passed"])
        self.assertTrue(plan["host_execution_blocked"])
        self.assertEqual(plan["step_count"], 2)

        unsafe = {
            "messages": [
                {"role": "assistant", "content": None, "tool_calls": [
                    {"id": "call_1", "type": "function", "function": {"name": "shell", "arguments": json.dumps({"script": "cat ../worker/history.jsonl"})}}
                ]}
            ]
        }
        blocked = tc.replay_check(unsafe, mode="plan")
        self.assertFalse(blocked["passed"])
        self.assertEqual(blocked["reason"], "static_safety_blocked")

    def test_docker_replay_command_hardening_flags(self) -> None:
        cmd = tc.build_docker_replay_cmd("alpine:3.20", Path("."), "echo ok")
        for flag in (
            "--rm",
            "--network=none",
            "--cap-drop=ALL",
            "--security-opt=no-new-privileges",
            "--read-only",
            "--pids-limit=64",
            "--memory=256m",
            "65534:65534",
        ):
            self.assertIn(flag, cmd)

    def test_export_cli_is_deterministic(self) -> None:
        good = _load_fixture("valid_native_canonical.json")[0]
        bad = _load_fixture("neg_input_truncated_512.json")[0]
        with TemporaryDirectory() as td:
            root = Path(td)
            inp = root / "raw.jsonl"
            inp.write_text(json.dumps(good) + "\n" + json.dumps(bad) + "\n", encoding="utf-8")
            out1, out2 = root / "c1.jsonl", root / "c2.jsonl"
            m1, m2 = root / "m1.json", root / "m2.json"
            self.assertEqual(tc.main(["export", "--input", str(inp), "--output", str(out1), "--manifest", str(m1)]), 0)
            self.assertEqual(tc.main(["export", "--input", str(inp), "--output", str(out2), "--manifest", str(m2)]), 0)
            d1, d2 = json.loads(m1.read_text()), json.loads(m2.read_text())
            self.assertEqual(d1["accepted"], 1)
            self.assertEqual(d1["rejected"], 1)
            self.assertEqual(d1["output_sha256"], d2["output_sha256"])

    def test_cli_validate_rejects_bad_fixture(self) -> None:
        self.assertEqual(tc.main(["validate", str(FIXTURES / "valid_native_canonical.json")]), 0)
        self.assertEqual(tc.main(["validate", str(FIXTURES / "neg_input_truncated_512.json")]), 1)

    @unittest.skipUnless(
        os.environ.get("SESSIONBENCH_TRAJECTORY_DOCKER_IMAGE"),
        "set SESSIONBENCH_TRAJECTORY_DOCKER_IMAGE for opt-in isolated Docker replay",
    )
    def test_live_docker_isolated_replay(self) -> None:
        image = os.environ["SESSIONBENCH_TRAJECTORY_DOCKER_IMAGE"]
        rec = {
            "messages": [
                {"role": "assistant", "content": None, "tool_calls": [
                    {"id": "call_1", "type": "function", "function": {"name": "shell", "arguments": json.dumps({"script": "echo '{\"target\":\"a\",\"evidence\":[1]}' > gate.json && test -f gate.json && sh submit.sh"})}}
                ]}
            ]
        }
        with TemporaryDirectory() as td:
            wd = Path(td)
            (wd / "submit.sh").write_text("#!/bin/sh\necho submitted\n", encoding="utf-8")
            res = tc.replay_check(rec, wd, mode="docker", docker_image=image, timeout_s=30)
            self.assertTrue(res["passed"], res)
            self.assertEqual(res["clipped_calls"], 0)
            # Caller workdir must remain unmutated (replay runs on a fresh temp copy).
            self.assertFalse((wd / "gate.json").exists())


if __name__ == "__main__":
    unittest.main()
