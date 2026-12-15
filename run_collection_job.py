"""Collect snapshots and evaluate their local dates without retraining."""

import argparse
from datetime import datetime
import fcntl
import json
from pathlib import Path
import subprocess
import sys
import time
from zoneinfo import ZoneInfo


PROJECT = Path(__file__).resolve().parent
LOCAL_TIME = ZoneInfo("America/New_York")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--count", type=int, default=31)
    parser.add_argument("--interval", type=int, default=60)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if args.count < 1:
        parser.error("--count must be at least 1")
    if args.interval < 60:
        parser.error("--interval must be at least 60 seconds")

    if args.dry_run:
        print(f"Project: {PROJECT}")
        print(f"Python: {sys.executable}")
        print(f"Planned attempts: {args.count}")
        print(f"Wait between attempts: {args.interval} seconds")
        print("Then evaluate dates with successfully saved snapshots.")
        print("Dry run: no requests, files, training, or evaluation.")
        return 0

    log_folder = PROJECT / "data/processed/collection_jobs"
    log_folder.mkdir(parents=True, exist_ok=True)

    # macOS releases this lock automatically when the process exits.
    # It prevents two copies of this job from collecting simultaneously.
    with (log_folder / "job.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("Another collection job is already running.")
            return 1

        started = datetime.now(LOCAL_TIME)
        job_id = started.strftime("%Y%m%dT%H%M%S_%f")
        log_path = log_folder / f"{job_id}.log"
        summary_path = log_folder / f"{job_id}.json"

        summary = {
            "started_at": started.isoformat(),
            "requested_attempts": args.count,
            "successful": 0,
            "failed": 0,
            "interrupted": False,
            "evaluation_return_codes": {},
        }
        dates = set()
        raw_folder = PROJECT / "data/raw"

        print(f"Job log: {log_path}", flush=True)

        with log_path.open("w", encoding="utf-8") as log:
            try:
                for attempt in range(1, args.count + 1):
                    before = set(raw_folder.glob("trainview_*.json"))
                    log.write(f"\nAttempt {attempt}/{args.count}\n")
                    log.flush()

                    try:
                        result = subprocess.run(
                            [sys.executable, str(PROJECT / "collect_snapshot.py")],
                            cwd=PROJECT,
                            stdout=log,
                            stderr=subprocess.STDOUT,
                            timeout=45,
                            check=False,
                        )
                        success = result.returncode == 0
                    except subprocess.TimeoutExpired:
                        log.write("Collector timed out.\n")
                        success = False

                    after = set(raw_folder.glob("trainview_*.json"))
                    new_files = after - before

                    if success and new_files:
                        summary["successful"] += 1
                        for path in new_files:
                            snapshot = json.loads(
                                path.read_text(encoding="utf-8")
                            )
                            timestamp = datetime.fromisoformat(
                                snapshot["collected_at"]
                            )
                            if timestamp.tzinfo is None:
                                raise ValueError("Collection timestamp lacks timezone.")
                            dates.add(timestamp.astimezone(LOCAL_TIME).date())
                    else:
                        summary["failed"] += 1

                    print(
                        f"Attempt {attempt}/{args.count}: "
                        f"{'saved' if success and new_files else 'failed'}",
                        flush=True,
                    )

                    if attempt < args.count:
                        time.sleep(args.interval)

            except KeyboardInterrupt:
                summary["interrupted"] = True
                print("\nStopped. Saved snapshots are preserved.")

            finally:
                summary["collection_finished_at"] = (
                    datetime.now(LOCAL_TIME).isoformat()
                )
                summary_path.write_text(
                    json.dumps(summary, indent=2) + "\n",
                    encoding="utf-8",
                )

            if not summary["interrupted"]:
                for day in sorted(dates):
                    log.write(f"\nEvaluating collection date {day}\n")
                    log.flush()
                    try:
                        result = subprocess.run(
                            [
                                sys.executable,
                                str(PROJECT / "evaluate_live_session.py"),
                                "--date",
                                str(day),
                            ],
                            cwd=PROJECT,
                            stdout=log,
                            stderr=subprocess.STDOUT,
                            timeout=300,
                            check=False,
                        )
                        code = result.returncode
                    except subprocess.TimeoutExpired:
                        code = 124
                        log.write("Evaluation timed out.\n")

                    summary["evaluation_return_codes"][str(day)] = code

        summary["finished_at"] = datetime.now(LOCAL_TIME).isoformat()
        summary_path.write_text(
            json.dumps(summary, indent=2) + "\n",
            encoding="utf-8",
        )

        print(json.dumps(summary, indent=2))
        print(f"Saved job summary: {summary_path}")

        return int(
            summary["interrupted"]
            or summary["failed"] > 0
            or summary["successful"] == 0
            or any(summary["evaluation_return_codes"].values())
        )


if __name__ == "__main__":
    raise SystemExit(main())