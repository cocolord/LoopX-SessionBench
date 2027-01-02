import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import audit_roster
import autonomous
import build_retriever as build
import paired


class Roster(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.paths = {}
        self.roster = {}
        with patch.object(build, "cases", return_value=[]):
            autonomous.prepare(
                self.root / "seed", self.root / "brief", 60, fixed_window=True
            )
        self.add("left", 1)
        self.add("right", 2)

    def add(self, label, repeat, seconds=60, **options):
        run = shutil.copytree(self.root / "seed", self.root / label)
        work = shutil.copytree(self.root / "brief", self.root / (label + "-work"))
        study = self.root / (label + "-study")
        study.mkdir()
        self.paths[label] = dict(run=run.name, study=study.name)
        settings = dict(
            arm="turn",
            entry="loopx-planned",
            model="local",
            effort="high",
            workload="fixture",
            revision="test",
            fixed_window=True,
            assignment_sha256=autonomous.assignment_digest(label),
        )
        settings.update(options)
        self.roster[label] = dict(
            arm=settings["arm"], entry=settings["entry"], repeat=repeat, seconds=seconds
        )
        with patch.object(
            autonomous, "time", SimpleNamespace(monotonic=lambda: 1, time=lambda: 1)
        ):
            trial = autonomous.Trial(run, work, seconds, settings)
            shutil.copyfile(work / "retriever.mjs", work / "candidate.mjs")
            final = trial.collect(lambda: False)
        with patch.object(build, "evaluate", return_value=({}, [])):
            build.submit(run, "final", final, autonomous=True)
        with (
            patch("acceptance.panel", return_value=[("a", "v", "view")]),
            patch("paired.fixture", return_value="fixture"),
            patch("native.freeze_image", return_value="sha256:" + "a" * 64),
        ):
            plan = paired.freeze(
                self.root,
                run,
                {"a": "one"},
                2,
                "solver",
                "high",
                [2, 1, 4],
                {},
                two_layer=True,
                expect_assignment=label,
            )
        (study / "study.json").write_text(json.dumps(plan))

    def audit(self):
        roster = self.root / "roster.json"
        paths = self.root / "paths.json"
        roster.write_text(json.dumps(self.roster))
        paths.write_text(json.dumps(self.paths))
        return audit_roster.audit(roster, paths)

    def test_independent_repeats_can_deliver_the_same_file(self):
        self.add("plain", 1, arm="plain", entry="seeded-todo")
        self.paths = dict(reversed(self.paths.items()))
        self.assertEqual(self.audit(), dict(assignments=3, distinct_modules=1))
        for field in ("run", "study"):
            with (
                self.subTest(field=field),
                patch.dict(self.paths["right"], {field: self.paths["left"][field]}),
            ):
                with self.assertRaisesRegex(ValueError, "assignment|assigned build"):
                    self.audit()
        del self.paths["right"]
        with self.assertRaisesRegex(ValueError, "each assignment"):
            self.audit()

    def test_duplicate_label_cannot_silently_replace_an_attempt(self):
        self.audit()
        roster = self.root / "roster.json"
        roster.write_text('{"left":{},' + roster.read_text()[1:])
        with self.assertRaisesRegex(ValueError, "duplicate JSON"):
            audit_roster.audit(roster, self.root / "paths.json")

    def test_roster_slots_and_builder_settings(self):
        for edit in [
            dict(repeat=1),
            dict(repeat=True),
            dict(entry="seeded-todo"),
            dict(seconds=61),
        ]:
            with self.subTest(edit=edit), patch.dict(self.roster["right"], edit):
                with self.assertRaises(ValueError):
                    self.audit()
        self.add("third", 3, delivery="changed")
        with self.assertRaisesRegex(ValueError, "settings across repeats"):
            self.audit()

    def test_separately_valid_builds_with_different_windows(self):
        self.add("short", 3, seconds=59)
        with self.assertRaisesRegex(ValueError, "different build inputs"):
            self.audit()

    def test_single_study_drift(self):
        filename = self.root / "right-study/study.json"
        base = json.loads(filename.read_bytes())
        edits = [
            dict(repeats=3),
            dict(effort="low"),
            dict(model="different"),
            dict(two_layer=False),
            dict(lineages={"a": "two"}),
            dict(images={"a/v": "sha256:" + "b" * 64}),
            dict(rates=[2, 1, 5]),
            dict(views={}),
            dict(runtime="changed"),
            dict(providers=dict(base["providers"], sess="other")),
            dict(providers=dict(candidate="a" * 64)),
            dict(
                id=json.loads((self.root / "left-study/study.json").read_bytes())["id"]
            ),
        ]
        for edit in edits:
            filename.write_text(json.dumps(dict(base, **edit)))
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                self.audit()
