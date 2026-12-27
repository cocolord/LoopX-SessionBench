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
