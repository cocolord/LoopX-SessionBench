import json
import os
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import unittest

from workshop import ROOT, measure


class Workshop(unittest.TestCase):
    def test_complete_and_partial(self):
        history = [{"text": "green"}, {"text": "blue"}]
        gold = {"seq": 1, "span": "green", "links": [{"seq": 2, "span": "blue"}]}
        result = dict(hits=[{"turn_id": "e1"}], pool=["e1", "e2"], searches=1)
        self.assertEqual(
            measure(history, gold, result),
            dict(complete=False, links=1, required=2, available=2, calls=1),
        )
        result["hits"].append({"turn_id": "e2"})
        self.assertTrue(measure(history, gold, result)["complete"])
        for delta in (
            dict(searches=5),
            dict(searches=True),
            dict(pool=["e1", "e2", "e3"]),
            dict(pool=["e1", "e2", "e1"]),
            dict(pool=["e1", "e2", "e01"]),
            dict(pool=["e1"]),
            dict(hits=result["hits"] * 2),
        ):
            with self.assertRaises(ValueError):
                measure(history, gold, result | delta)

    @unittest.skipUnless(shutil.which("node"), "requires Node")
    def test_runner(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copy(ROOT / "diverse.mjs", root / "policy.mjs")
            shutil.copy(ROOT / "run.mjs", root)
            stub = root / "sess"
            stub.write_text('#!/bin/sh\nprintf "%s" "$REPLY"\n')
            stub.chmod(0o755)
            hits = [dict(turn_id=f"e{i}") for i in range(1, 7)]
            hits[1]["snippet"] = None
            hits[2]["snippet"] = ""
            hits[3]["snippet"] = "timeline"

            def run(*args, **updates):
                receipt = (
                    dict(
                        operation="search",
                        ok=True,
                        status="completed",
                        reason_code="target_unreadable",
                        coverage_state="partial",
                        result_count=6,
                    )
                    | updates
                )
                reply = json.dumps(dict(receipt=receipt, context=dict(hits=hits)))
                return subprocess.run(
                    ["node", "run.mjs", "--all", *args],
                    cwd=root,
                    capture_output=True,
                    check=True,
                    env=dict(
                        os.environ,
                        PATH=tmp + os.pathsep + os.environ["PATH"],
                        REPLY=reply,
                    ),
                ).stdout

            selected = json.loads(run())
            self.assertEqual(selected["receipts"][0]["coverage_state"], "partial")
            self.assertEqual(len(selected["hits"]), 5)
            self.assertEqual(selected["hits"][:2], hits[:2])
            all_hits = json.loads(run("--all"))["hits"]
            self.assertEqual(all_hits[:5], selected["hits"])
            self.assertCountEqual(all_hits, hits)
            for delta in (
                dict(result_count=0),
                dict(status="provider_unavailable", ok=False),
                dict(
                    status="degraded",
                    ok=False,
                    reason_code="budget_truncated",
                    truncated=True,
                ),
            ):
                with self.assertRaises(subprocess.CalledProcessError):
                    run(**delta)

            hits.extend(dict(turn_id=f"e{i}") for i in range(7, 11))
            capped = dict(
                status="degraded",
                ok=False,
                reason_code="budget_truncated",
                result_count=10,
            )
            self.assertEqual(len(json.loads(run(**capped, truncated=True))["pool"]), 10)
            with self.assertRaises(subprocess.CalledProcessError):
                run(**capped, truncated="false")
            del hits[6:]

            # A policy may recover locally, but an interrupted provider
            # comparison cannot be reported as an ordinary one-query miss.
            (root / "policy.mjs").write_text(
                """export function retrieve(query, search) {
  const hits = search(query);
  try { search('retry'); } catch {}
  return hits.slice(0, 5);
}
"""
            )
            stub.write_text("""#!/bin/sh
case "$1" in
  *retry*) exit 1 ;;
  *) printf "%s" "$REPLY" ;;
esac
""")
            with self.assertRaises(subprocess.CalledProcessError) as err:
                run()
            self.assertIn(b"incomplete search", err.exception.stderr)


class Batch(unittest.TestCase):
    def compare(self, *slugs, revisions=None):
        from contextlib import redirect_stdout
        from io import StringIO
        from unittest.mock import patch
        import workshop

        output = StringIO()
        with (
            redirect_stdout(output),
            patch(
                "workshop.subprocess.check_output",
                return_value="abc",
                side_effect=revisions,
            ),
        ):
            code = workshop.main(["--loopx", ".", "--policy", "example.mjs", *slugs])
        return code, [json.loads(line) for line in output.getvalue().splitlines()]

    def test_bad_import_then_working_pair(self):
        from unittest.mock import patch

        response = json.dumps(
            dict(
                pool=[], searches=1, hits=[], receipts=[dict(coverage_state="partial")]
            )
        ).encode()
        with (
            patch(
                "native.install",
                side_effect=[RuntimeError("private diagnostic"), None, None],
            ),
            patch("workshop.install_policy", return_value="digest"),
            patch("native.docker", return_value=response) as docker,
        ):
            status, rows = self.compare("caption-cache", "hidden-tab-poll")
        self.assertEqual(status, 1)
        self.assertEqual([r["arm"] for r in rows], ["starter", "candidate"] * 2)
        self.assertEqual([r["status"] for r in rows], ["error", "not_run", "ok", "ok"])
        self.assertEqual(rows[0]["stage"], "provider")
        self.assertNotIn("private diagnostic", str(rows))
        for r in rows[:2]:
            self.assertNotIn("complete", r)
            self.assertFalse(r["pair_valid"])
        for r in rows[2:]:
            self.assertTrue(r["pair_valid"])
            self.assertFalse(r["complete"])
            self.assertEqual(r["receipts"][0]["coverage_state"], "partial")
        self.assertEqual(sum(c.args[0] == "rm" for c in docker.call_args_list), 3)

    def test_incomplete_output_preserves_starter(self):
        from unittest.mock import patch

        good = dict(
            pool=[], searches=1, hits=[], receipts=[dict(coverage_state="partial")]
        )
        for bad in (
            None,
            {"hits": []},
            good | dict(receipts=[]),
            good | dict(hits=[None]),
        ):
            with (
                self.subTest(bad=bad),
                patch("native.install"),
                patch("workshop.install_policy", return_value="digest"),
                patch(
                    "native.docker",
                    side_effect=[
                        b"id",
                        json.dumps(good),
                        b"",
                        b"id",
                        json.dumps(bad),
                        b"",
                    ],
                ),
            ):
                status, rows = self.compare("gallery-walk")
                self.assertEqual(status, 1)
                self.assertEqual(rows[0]["links"], 0)
                self.assertNotIn("links", rows[1])
                self.assertEqual(rows[1]["stage"], "response")
                self.assertFalse(any(r["pair_valid"] for r in rows))

    def test_pin_and_clean_exit(self):
        from unittest.mock import patch

        with patch("workshop.trial", return_value=dict(status="ok")):
            self.assertEqual(self.compare("gallery-walk")[0], 0)
            with self.assertRaisesRegex(ValueError, "checkout changed"):
                self.compare("gallery-walk", revisions=["abc", "def"])
