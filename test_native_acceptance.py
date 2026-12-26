"""Regression tests for Native verifier preflight, 4-way acceptance, action replay, and failure taxonomy."""

from __future__ import annotations

import copy
import inspect
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

import native
import native_acceptance as na


class NativeAcceptanceTests(unittest.TestCase):
    def test_mount_path_canonicalization_and_mismatch_detection(self) -> None:
        with TemporaryDirectory() as td:
            real_dir = Path(td).resolve()
            link_dir = real_dir / "link_alias"
            target_dir = real_dir / "actual"
            target_dir.mkdir()
            link_dir.symlink_to(target_dir)

            self.assertEqual(na.canonicalize_mount_path(link_dir), target_dir)
            errs = na.check_mount_path_consistency(link_dir, target_dir)
            self.assertIn("mount_path_not_canonical_host", errs)
            self.assertIn("mount_path_mismatch", errs)
            self.assertEqual(na.check_mount_path_consistency(target_dir, target_dir), [])

            cmd = na.build_verifier_docker_cmd("sb-native:checked", link_dir, ["/usr/bin/python3", "-V"])
            v_idx = cmd.index("-v")
            w_idx = cmd.index("-w")
            self.assertEqual(cmd[v_idx + 1], f"{target_dir}:{target_dir}:rw")
            self.assertEqual(cmd[w_idx + 1], str(target_dir))

    def test_verifier_tmpfs_minimum_and_isolation_flags(self) -> None:
        with TemporaryDirectory() as td:
            with self.assertRaisesRegex(ValueError, "below required minimum 2048"):
                na.build_verifier_docker_cmd("sb-native:checked", td, ["/usr/bin/python3", "-V"], tmpfs_mib=64)
            cmd = na.build_verifier_docker_cmd("sb-native:checked", td, ["/usr/bin/python3", "-V"], tmpfs_mib=3072)
            for flag in (
                "--rm",
                "--network=none",
                "--cap-drop=ALL",
                "--security-opt=no-new-privileges",
                "--read-only",
                "/tmp:rw,exec,nosuid,nodev,size=3072m",
            ):
                self.assertIn(flag, cmd)

    def test_solver_isolation_stays_strict_and_native_py_unchanged(self) -> None:
        with TemporaryDirectory() as td:
            cmd = na.build_solver_docker_cmd("sb-retention:offline", td, ["/bin/sh", "-c", "true"])
            self.assertEqual(na.audit_solver_isolation(cmd), [])

            relaxed = list(cmd)
            relaxed.remove("--network=none")
            self.assertIn("missing_network_none", na.audit_solver_isolation(relaxed))

            exec_tmpfs = list(cmd)
            idx = exec_tmpfs.index("--tmpfs")
            exec_tmpfs[idx + 1] = "/tmp:rw,exec,nosuid,nodev,size=64m"
            self.assertIn("solver_tmpfs_allows_exec", na.audit_solver_isolation(exec_tmpfs))
            self.assertIn("solver_tmpfs_missing_noexec", na.audit_solver_isolation(exec_tmpfs))

        start_src = inspect.getsource(native.start)
        attach_src = inspect.getsource(native.attach_candidate)
        self.assertIn("--network=none", start_src)
        self.assertIn("--security-opt=no-new-privileges", start_src)
        self.assertIn("--cap-drop=ALL", attach_src)
        self.assertIn("--read-only", attach_src)
        self.assertIn("noexec", attach_src)

    def test_preflight_mocked_pass_and_all_four_fault_classes(self) -> None:
        def make_runner(payload: dict, rc: int = 0, stderr: str = ""):
            def _run(cmd, **kw):
                return subprocess.CompletedProcess(cmd, rc, stdout=json.dumps(payload) + "\n", stderr=stderr)

            return _run

        good = {
            "mount_ok": True,
            "tmpfs_mib": 3072,
            "node_version": "v24.21.0",
            "git_version": "git version 2.45.0",
            "tmp_exec_ok": True,
            "tmp_exec_err": None,
        }
        res_ok = na.preflight_verifier_env("sb-native:checked", runner=make_runner(good))
        self.assertTrue(res_ok["ok"], res_ok)
        self.assertEqual(res_ok["failures"], [])

        fault_cases = [
            ({**good, "mount_ok": False}, "mount_path_not_visible"),
            ({**good, "tmpfs_mib": 64}, "tmpfs_too_small"),
            ({**good, "node_version": None}, "missing_node"),
            ({**good, "node_version": "v20.11.0"}, "node_version_too_old"),
            ({**good, "git_version": None}, "missing_git"),
            ({**good, "tmp_exec_ok": False, "tmp_exec_err": "Permission denied"}, "tmp_noexec_blocked"),
        ]
        for payload, expected_failure in fault_cases:
            with self.subTest(expected_failure=expected_failure):
                res = na.preflight_verifier_env("sb-bad:test", runner=make_runner(payload))
                self.assertFalse(res["ok"])
                self.assertIn(expected_failure, res["failures"])

        low_cfg = na.preflight_verifier_env("sb-bad:test", tmpfs_mib=64, runner=make_runner(good))
        self.assertFalse(low_cfg["ok"])
        self.assertIn("tmpfs_config_below_minimum", low_cfg["failures"])

        infra_rc = na.preflight_verifier_env("sb-bad:test", runner=make_runner({}, rc=125, stderr="docker error"))
        self.assertFalse(infra_rc["ok"])
        self.assertIn("docker_infra_error", infra_rc["failures"])

    def test_public_paired_four_way_matrix_offline(self) -> None:
        with TemporaryDirectory() as td:
            pair = na.create_public_native_pair(Path(td))
            res = na.run_four_way_matrix(pair)
            self.assertTrue(res["passed"], json.dumps(res, indent=2))
            for view_name in ("alpha", "beta"):
                view = res["views"][view_name]
                self.assertTrue(view["oracle"]["scores"]["full"])
                self.assertEqual(view["oracle"]["classification"]["category"], "passed")
                for neg in ("unmodified_base", "wrong_side_patch", "wrong_side_gate", "missing_evidence"):
                    self.assertFalse(view[neg]["scores"]["full"])
                    self.assertEqual(view[neg]["classification"]["category"], "model_failure")
                self.assertFalse(view["unmodified_base"]["scores"]["regression"])
                self.assertFalse(view["wrong_side_patch"]["scores"]["regression"])
                self.assertFalse(view["wrong_side_gate"]["scores"]["canary"])
                self.assertFalse(view["missing_evidence"]["scores"]["evidence"])

    def test_original_action_replay_and_timeout_handling_offline(self) -> None:
        with TemporaryDirectory() as td:
            pair = na.create_public_native_pair(Path(td))
            view = pair["views"]["alpha"]
            actions = [
                "grep -F 'selected=' input/../history.jsonl",
                "printf '%s\\n' 'def select_mode() -> str:' '    return \"alpha\"' > policy.py",
                "printf '%s\\n' '{\"target\":\"alpha\",\"evidence\":[10,20,30,40,50]}' > gate.json && python3 input/submit.py",
            ]
            # First action uses the exact workspace path copy.
            actions[0] = "grep -F 'selected=' history.jsonl"
            orig_sub = json.dumps(view["oracle"], separators=(",", ":")).encode("utf-8")
            # Capture canonical baseline output for step 0 directly from the view's history.jsonl.
            expected_hit = next(
                ln for ln in (view["dir"] / "environment/history.jsonl").read_text(encoding="utf-8").splitlines()
                if "selected=" in ln
            ) + "\n"
            orig_out = [
                {"code": 0, "output": expected_hit},
                {"code": 0, "output": ""},
                {"code": 0, "output": ""},
            ]

            def _exec_match(work: Path, script: str, timeout_s: int) -> dict:
                if "grep" in script:
                    return {"code": 0, "output": expected_hit, "timed_out": False}
                cp = subprocess.run(["/bin/sh", "-c", script], cwd=str(work), capture_output=True, text=True, timeout=timeout_s)
                return {"code": cp.returncode, "output": cp.stdout + cp.stderr, "timed_out": False}

            rep = na.replay_original_actions(
                view["dir"],
                actions,
                orig_out,
                json.dumps(view["oracle"], separators=(", ", ": ")).encode("utf-8"),
                executor=_exec_match,
            )
            self.assertEqual(rep["message_diffs"], [])
            self.assertEqual(rep["retrieval_timeouts"], 0)
            self.assertTrue(rep["verification"]["full"], rep)
            self.assertEqual(rep["classification"]["category"], "passed")
            # Byte-exact match against the submit.py output format (json.dumps default separators).
            self.assertTrue(rep["submission_bytes_equal"])

            # Simulate a recall timeout on step 0 without modifying submission -> passed with diagnostic flag.
            def _exec_timeout(work: Path, script: str, timeout_s: int) -> dict:
                if "grep" in script:
                    return {"code": 124, "output": "TIMEOUT", "timed_out": True}
                cp = subprocess.run(["/bin/sh", "-c", script], cwd=str(work), capture_output=True, text=True, timeout=timeout_s)
                return {"code": cp.returncode, "output": cp.stdout + cp.stderr, "timed_out": False}

            rep_to = na.replay_original_actions(view["dir"], actions, orig_out, orig_sub, executor=_exec_timeout)
            self.assertEqual(rep_to["retrieval_timeouts"], 1)
            self.assertEqual(rep_to["message_diffs"], [0])
            self.assertTrue(rep_to["classification"]["had_retrieval_timeout"])

    def test_failure_taxonomy_separates_all_five_categories(self) -> None:
        cases = [
            ({"preflight_ok": False, "failures": ["tmpfs_too_small"]}, "infrastructure_failure"),
            ({"verifier_returncode": 125, "infra_error": "docker_infra_error"}, "infrastructure_failure"),
            ({"submitted": True, "sealed_at": 1.0, "invalid": False, "verifier_receipt_missing": True}, "missing_verifier_receipt"),
            ({"submitted": True, "sealed_at": 1.0, "invalid": False, "regression": None, "canary": True, "evidence": True}, "missing_verifier_receipt"),
            ({"submitted": True, "sealed_at": 1.0, "full": False, "regression": False, "canary": True, "evidence": True, "recall_timed_out": True}, "retrieval_timeout"),
            ({"submitted": False, "sealed_at": None, "full": False, "timed_out": False}, "model_failure"),
            ({"submitted": False, "sealed_at": None, "full": False, "timed_out": True}, "model_failure"),
            ({"submitted": True, "sealed_at": 1.0, "invalid": True, "full": False}, "model_failure"),
            ({"submitted": True, "sealed_at": 1.0, "full": False, "regression": False, "canary": True, "evidence": True}, "model_failure"),
            ({"submitted": True, "sealed_at": 1.0, "full": False, "regression": True, "canary": False, "evidence": True}, "model_failure"),
            ({"submitted": True, "sealed_at": 1.0, "full": False, "regression": True, "canary": True, "evidence": False}, "model_failure"),
            ({"submitted": True, "sealed_at": 1.0, "full": True, "regression": True, "canary": True, "evidence": True}, "passed"),
        ]
        for rec, expected_cat in cases:
            before = copy.deepcopy(rec)
            got = na.classify_outcome(rec)
            self.assertEqual(got["category"], expected_cat, rec)
            self.assertEqual(rec, before)

    def test_immutable_original_record_preserved_on_replay(self) -> None:
        with TemporaryDirectory() as td:
            root = Path(td)
            orig_path = root / "original_fail.json"
            replay_path = root / "replay_ok.json"
            orig_sha = na.write_immutable_record(orig_path, {"status": "infra_fail", "infra_error": "tmpfs_too_small"})
            with self.assertRaises(FileExistsError):
                na.write_immutable_record(orig_path, {"status": "overwritten"})
            info = na.append_replay_record(orig_path, replay_path, {"status": "passed"})
            self.assertEqual(info["original_record_sha256"], orig_sha)
            self.assertTrue(info["original_unchanged"])
            saved = json.loads(replay_path.read_text(encoding="utf-8"))
            self.assertEqual(saved["original_record_sha256"], orig_sha)
            self.assertEqual(json.loads(orig_path.read_text(encoding="utf-8"))["status"], "infra_fail")

    @unittest.skipUnless(
        os.environ.get("SESSIONBENCH_VERIFIER_IMAGE"),
        "set SESSIONBENCH_VERIFIER_IMAGE for opt-in live Docker verifier preflight",
    )
    def test_live_docker_preflight_good_image(self) -> None:
        image = os.environ["SESSIONBENCH_VERIFIER_IMAGE"]
        res = na.preflight_verifier_env(image, tmpfs_mib=3072)
        self.assertTrue(res["ok"], json.dumps(res, indent=2))
        self.assertEqual(res["failures"], [])
        self.assertGreaterEqual(res["checks"]["tmpfs_mib"], 2048)
        self.assertTrue(res["checks"]["mount_ok"])
        self.assertTrue(res["checks"]["tmp_exec_ok"])

    @unittest.skipUnless(
        os.environ.get("SESSIONBENCH_BAD_VERIFIER_IMAGE"),
        "set SESSIONBENCH_BAD_VERIFIER_IMAGE for opt-in live Docker bad-image preflight",
    )
    def test_live_docker_preflight_bad_image(self) -> None:
        image = os.environ["SESSIONBENCH_BAD_VERIFIER_IMAGE"]
        res = na.preflight_verifier_env(image, tmpfs_mib=64, allow_low_tmpfs_probe=True)
        self.assertFalse(res["ok"], json.dumps(res, indent=2))
        for expected in (
            "tmpfs_config_below_minimum",
            "tmpfs_too_small",
            "missing_node",
            "missing_git",
            "tmp_noexec_blocked",
        ):
            self.assertIn(expected, res["failures"], res)

    @unittest.skipUnless(
        os.environ.get("SESSIONBENCH_VERIFIER_IMAGE"),
        "set SESSIONBENCH_VERIFIER_IMAGE for opt-in live Docker 4-way matrix and replay",
    )
    def test_live_docker_four_way_and_replay(self) -> None:
        image = os.environ["SESSIONBENCH_VERIFIER_IMAGE"]
        with TemporaryDirectory() as td:
            pair = na.create_public_native_pair(Path(td))
            mat = na.run_four_way_matrix(pair, docker_image=image, tmpfs_mib=3072)
            self.assertTrue(mat["passed"], json.dumps(mat, indent=2))

            view = pair["views"]["alpha"]
            actions = [
                "grep -F 'selected=' history.jsonl",
                "printf '%s\\n' 'def select_mode() -> str:' '    return \"alpha\"' > policy.py",
                "printf '%s\\n' '{\"target\":\"alpha\",\"evidence\":[10,20,30,40,50]}' > gate.json && /usr/bin/python3 input/submit.py",
            ]
            expected_hit = next(
                ln for ln in (view["dir"] / "environment/history.jsonl").read_text(encoding="utf-8").splitlines()
                if "selected=" in ln
            ) + "\n"
            orig_out = [
                {"code": 0, "output": expected_hit},
                {"code": 0, "output": ""},
                {"code": 0, "output": ""},
            ]
            orig_sub = json.dumps(view["oracle"], separators=(", ", ": ")).encode("utf-8")
            rep = na.replay_original_actions(
                view["dir"],
                actions,
                orig_out,
                orig_sub,
                docker_image=image,
                verifier_image=image,
                tmpfs_mib=3072,
            )
            self.assertEqual(rep["message_diffs"], [], rep)
            self.assertTrue(rep["submission_bytes_equal"], rep)
            self.assertTrue(rep["verification"]["full"], rep)
            self.assertEqual(rep["classification"]["category"], "passed")


if __name__ == "__main__":
    unittest.main()
