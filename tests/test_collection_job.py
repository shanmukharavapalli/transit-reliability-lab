import contextlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import run_collection_job as job


class CollectionJobTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.project = Path(temporary.name)

        project_patch = patch.object(job, "PROJECT", self.project)
        project_patch.start()
        self.addCleanup(project_patch.stop)

    def invoke(self, *arguments):
        with (
            patch.object(
                job.sys, "argv", ["run_collection_job.py", *arguments]
            ),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            return job.main()

    def summary(self):
        files = list(
            (self.project / "data/processed/collection_jobs").glob("*.json")
        )
        self.assertEqual(len(files), 1)
        return json.loads(files[0].read_text())

    def save_fake_snapshot(self):
        folder = self.project / "data/raw"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / "trainview_test.json"
        path.write_text(json.dumps({
            # UTC December 15 is still December 14 in New York.
            "collected_at": "2026-12-15T00:30:00+00:00",
            "trains": [],
        }))
        return path

    def test_dry_run_has_no_side_effects(self):
        with patch.object(job.subprocess, "run") as run:
            self.assertEqual(self.invoke("--dry-run"), 0)
        run.assert_not_called()
        self.assertEqual(list(self.project.iterdir()), [])

    def test_success_evaluates_collection_local_date(self):
        def fake_run(command, **kwargs):
            if Path(command[1]).name == "collect_snapshot.py":
                self.save_fake_snapshot()
            return subprocess.CompletedProcess(command, 0)

        with patch.object(
            job.subprocess, "run", side_effect=fake_run
        ) as run:
            result = self.invoke("--count", "1")

        self.assertEqual(result, 0)
        self.assertEqual(run.call_count, 2)
        evaluation_command = run.call_args_list[1].args[0]
        self.assertEqual(
            evaluation_command[-2:], ["--date", "2026-12-14"]
        )
        summary = self.summary()
        self.assertEqual(summary["successful"], 1)
        self.assertEqual(summary["failed"], 0)
        self.assertEqual(
            summary["evaluation_return_codes"], {"2026-12-14": 0}
        )

    def test_failed_collection_skips_evaluation(self):
        with patch.object(
            job.subprocess,
            "run",
            return_value=subprocess.CompletedProcess([], 1),
        ) as run:
            self.assertEqual(self.invoke("--count", "1"), 1)

        self.assertEqual(run.call_count, 1)
        summary = self.summary()
        self.assertEqual(summary["failed"], 1)
        self.assertEqual(summary["evaluation_return_codes"], {})

    def test_success_without_snapshot_counts_as_failure(self):
        with patch.object(
            job.subprocess,
            "run",
            return_value=subprocess.CompletedProcess([], 0),
        ) as run:
            self.assertEqual(self.invoke("--count", "1"), 1)

        self.assertEqual(run.call_count, 1)
        self.assertEqual(self.summary()["failed"], 1)

    def test_collection_timeout_is_recorded(self):
        with patch.object(
            job.subprocess,
            "run",
            side_effect=subprocess.TimeoutExpired("collector", 45),
        ):
            self.assertEqual(self.invoke("--count", "1"), 1)

        self.assertEqual(self.summary()["failed"], 1)

    def test_evaluation_timeout_preserves_snapshot(self):
        def fake_run(command, **kwargs):
            if Path(command[1]).name == "collect_snapshot.py":
                self.save_fake_snapshot()
                return subprocess.CompletedProcess(command, 0)
            raise subprocess.TimeoutExpired(command, 300)

        with patch.object(job.subprocess, "run", side_effect=fake_run):
            self.assertEqual(self.invoke("--count", "1"), 1)

        self.assertTrue(
            (self.project / "data/raw/trainview_test.json").exists()
        )
        self.assertEqual(
            self.summary()["evaluation_return_codes"],
            {"2026-12-14": 124},
        )

    def test_second_job_cannot_start_while_lock_is_held(self):
        folder = self.project / "data/processed/collection_jobs"
        folder.mkdir(parents=True)

        with (folder / "job.lock").open("a") as lock:
            job.fcntl.flock(lock, job.fcntl.LOCK_EX | job.fcntl.LOCK_NB)
            with patch.object(job.subprocess, "run") as run:
                self.assertEqual(self.invoke("--count", "1"), 1)
            run.assert_not_called()

    def test_interruption_skips_evaluation(self):
        with patch.object(
            job.subprocess, "run", side_effect=KeyboardInterrupt
        ) as run:
            self.assertEqual(self.invoke("--count", "1"), 1)

        self.assertEqual(run.call_count, 1)
        self.assertTrue(self.summary()["interrupted"])
        self.assertEqual(self.summary()["evaluation_return_codes"], {})


if __name__ == "__main__":
    unittest.main()