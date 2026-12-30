import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import flash_solver


class FlashArchive(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def trial(self, name, raw, *, keep=True, interrupt=False, study="frozen"):
        dest = self.root / name
        argv = [
            "flash_solver.py",
            "task",
            "free",
            str(dest),
            "--study",
            str(self.root),
            "--round",
            "1",
        ]
        if keep:
            argv.append("--keep-submission")

        def run(*args, on_seal, **kwargs):
            if on_seal:
                on_seal(raw)
            if interrupt:
                raise RuntimeError("verifier interrupted")
            return dict(arm="free", sealed_at=0 if raw else None)

        with (
            patch("sys.argv", argv),
            patch.dict(os.environ, DEEPSEEK_API_KEY="unused"),
            patch("paired.admit", return_value=({"study": study, "round": 1}, None)),
            patch("native.run", side_effect=run),
            patch("native.oracle_records", return_value=[]),
        ):
            flash_solver.main()
        return dest

    def test_opt_in_keeps_result_and_diagnostics_identical(self):
        raw = b' { "files": {} }\r\n'
        default = self.trial("default", raw, keep=False)
        saved = self.trial("saved", raw)
        self.assertEqual(
            {p.name for p in default.iterdir()}, {"result", "shell_overlap"}
        )
        for name in ("result", "shell_overlap"):
            self.assertEqual((default / name).read_bytes(), (saved / name).read_bytes())
        self.assertEqual((saved / "sealed.bin").read_bytes(), raw)
        self.assertEqual(saved.stat().st_mode & 0o077, 0)
        self.assertEqual((saved / "sealed.bin").stat().st_mode & 0o077, 0)
        with self.assertRaises(FileExistsError):
            self.trial("saved", b"overwrite")

    def test_pin_covers_both_submission_and_assigned_result(self):
        for i, raw in enumerate((b"", b"invalid", b"\xff" * 2_000_001)):
            dest = self.trial(str(i), raw)
            pin = json.loads((dest / "seal.json").read_bytes())
            self.assertEqual(pin["size"], len(raw))
            self.assertEqual(flash_solver.read_sealed(dest, pin), raw)
            other = self.trial(f"other{i}", raw, study="different")
            with self.assertRaises(ValueError):
                flash_solver.read_sealed(other, pin)
            (dest / "sealed.bin").write_bytes(b"x" * max(1, len(raw)))
            with self.assertRaises(ValueError):
                flash_solver.read_sealed(dest, pin)
            (dest / "sealed.bin").unlink()
            with self.assertRaises(FileNotFoundError):
                flash_solver.read_sealed(dest, pin)

    def test_interrupted_grade_leaves_only_unbound_bytes(self):
        with self.assertRaisesRegex(RuntimeError, "verifier interrupted"):
            self.trial("interrupted", b"data", interrupt=True)
        dest = self.root / "interrupted"
        self.assertEqual((dest / "sealed.bin").read_bytes(), b"data")
        self.assertFalse((dest / "result").exists())
        self.assertFalse((dest / "seal.json").exists())
