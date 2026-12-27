"""Exercise the operator boundary with synthetic canonical records."""

from contextlib import redirect_stdout
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import trajectory_contract as tc


class SourceSplitTests(unittest.TestCase):
    def setUp(self):
        fixture = (
            Path(__file__).parent
            / "tests/fixtures/trajectory_contract/valid_native_canonical.json"
        )
        row = json.loads(fixture.read_text())
        self.train = [dict(row, pair="one")]
        self.valid = [dict(row, pair="two")]
        self.lineage = {
            "pairs": {
                "one": {"family": "east", "sources": ["s-1", "s-2"]},
                "two": {"family": "west", "sources": ["s-3", "s-4"]},
            },
            "retired": ["s-9"],
        }

    def audit(self):
        return tc.audit_splits(self.train, self.valid, lineage=self.lineage)

    def test_legacy_result_is_explicitly_pair_only(self):
        result = tc.audit_splits(self.train, self.valid)
        self.assertTrue(result["passed"])
        self.assertEqual(result["source_check"], "unrecorded")
        self.assertNotIn("lineage_sha256", result)

    def test_run_name_is_not_source_identity(self):
        self.valid.append(dict(self.valid[0], target="mode_other"))
        result = self.audit()
        self.assertTrue(result["passed"])
        self.assertEqual(result["source_check"], "declared_disjoint")
        self.assertEqual(result["valid"]["complete_2of2_pairs"], 1)
        self.assertEqual(result["valid"]["token_accounting"]["measured_records"], 2)
        before = result["lineage_sha256"]
        self.lineage["retired"].append("s-10")
        self.assertNotEqual(before, self.audit()["lineage_sha256"])

    def test_renaming_a_run_and_pair_does_not_clear_a_shared_source(self):
        self.valid[0]["provenance"] = dict(
            self.valid[0]["provenance"], source_run="second"
        )
        self.lineage["pairs"]["two"]["sources"].append("s-2")
        result = self.audit()
        self.assertFalse(result["passed"])
        self.assertEqual(result["pair_overlap"], [])
        self.assertEqual(result["source_overlap_count"], 1)
        self.assertEqual(result["source_check"], "overlap")
        self.assertNotIn("s-2", json.dumps(result))

    def test_sibling_family_and_retired_exposure(self):
        self.lineage["pairs"]["two"]["family"] = "east"
        result = self.audit()
        self.assertFalse(result["passed"])
        self.assertEqual(result["family_overlap_count"], 1)
        self.assertNotIn("east", json.dumps(result))
        self.lineage["pairs"]["two"]["family"] = "west"
        self.lineage["retired"] = ["s-4"]
        self.assertFalse(self.audit()["passed"])
        self.lineage["retired"] = ["s-1"]
        self.assertTrue(self.audit()["passed"])

    def test_map_cannot_override_pair_collision(self):
        self.valid.append(self.train[0])
        result = self.audit()
        self.assertFalse(result["passed"])
        self.assertEqual(result["pair_overlap"], ["one"])

    def test_bad_keys_and_empty_splits_fail(self):
        for rows in (
            [],
            [None],
            [{}],
            [{"pair": 1}],
            [{"pair": " "}],
            [{"pair": " one"}],
        ):
            with self.subTest(rows=rows):
                self.assertFalse(tc.audit_splits(rows, self.valid)["passed"])
                self.assertFalse(tc.audit_splits(self.train, rows)["passed"])

    def test_invalid_ids_cannot_be_exported_or_declared_disjoint(self):
        broken = dict(self.train[0], pair=["one"])
        self.assertIn("invalid_pair_id", tc.validate_record(broken))
        accepted, rejected = tc.export_canonical([broken])
        self.assertFalse(accepted)
        self.assertIn("invalid_pair_id", rejected[0]["errors"])
        self.train.append(broken)
        self.assertEqual(self.audit()["source_check"], "invalid")

    def test_manifest_must_cover_exactly_both_splits(self):
        for sources in ([], ["s-01"], ["s-1", "s-1"], [3], "s-3"):
            self.lineage["pairs"]["two"]["sources"] = sources
            with self.assertRaises(ValueError):
                self.audit()
        self.lineage["pairs"]["two"]["sources"] = ["s-3"]
        self.lineage["pairs"]["two"]["family"] = " "
        with self.assertRaises(ValueError):
            self.audit()
        self.lineage["pairs"]["two"]["family"] = "west"
        self.lineage["pairs"]["extra"] = self.lineage["pairs"]["one"]
        with self.assertRaises(ValueError):
            self.audit()
        del self.lineage["pairs"]["extra"], self.lineage["pairs"]["one"]
        with self.assertRaises(ValueError):
            self.audit()

    def test_cli_fails_closed_without_printing_the_map(self):
        with TemporaryDirectory() as directory:
            train, valid, file = (
                Path(directory) / n
                for n in ("train.jsonl", "valid.json", "sources.json")
            )
            train.write_text(json.dumps(self.train[0]) + "\n")
            valid.write_text(json.dumps(self.valid))
            argv = [
                "audit-split",
                "--train",
                str(train),
                "--valid",
                str(valid),
                "--lineage",
                str(file),
            ]

            def invoke(code):
                stream = io.StringIO()
                with redirect_stdout(stream):
                    self.assertEqual(tc.main(argv), code)
                self.assertNotIn("s-9", stream.getvalue())
                return json.loads(stream.getvalue())

            self.assertFalse(invoke(1)["passed"])
            for invalid in (
                "null",
                "{",
                '{"retired":["s-9"],' + json.dumps(self.lineage)[1:],
            ):
                file.write_text(invalid)
                self.assertFalse(invoke(1)["passed"])
            file.write_text(json.dumps(self.lineage))
            self.assertEqual(invoke(0)["source_check"], "declared_disjoint")
            self.lineage["retired"].append("s-3")
            file.write_text(json.dumps(self.lineage))
            self.assertEqual(invoke(1)["source_check"], "overlap")
            train.write_text('{"pair":"two",' + json.dumps(self.train[0])[1:])
            self.assertFalse(invoke(1)["passed"])
