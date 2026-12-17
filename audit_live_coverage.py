"""Summarize all saved live collection dates and evaluate them separately."""

import argparse
from collections import Counter
from datetime import date, datetime
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from evaluate_live_session import evaluate, summarize
from live_snapshot_data import load_snapshots_for_date
from prediction_runtime import load_model


PROJECT = Path(__file__).resolve().parent
LOCAL_ZONE = ZoneInfo("America/New_York")
MAX_COLLECTION_GAP_SECONDS = 180


def split_windows(snapshots, max_gap_seconds=MAX_COLLECTION_GAP_SECONDS):
    windows = []
    for snapshot in snapshots:
        if (
            not windows
            or (snapshot[0] - windows[-1][-1][0]).total_seconds()
            > max_gap_seconds
        ):
            windows.append([])
        windows[-1].append(snapshot)
    return windows


def coverage_summary(snapshots):
    if not snapshots:
        raise ValueError("At least one snapshot is required")
    timestamps = [timestamp for timestamp, _ in snapshots]
    if len(timestamps) != len(set(timestamps)):
        raise ValueError("Duplicate collection timestamps need review")
    gaps = [
        (later - earlier).total_seconds()
        for earlier, later in zip(timestamps, timestamps[1:])
    ]
    reports = sum(len(trains) for _, trains in snapshots)
    numeric_reports = sum(
        type(value) is int and 0 <= value <= 997
        for _, trains in snapshots
        for value in trains.values()
    )
    windows = split_windows(snapshots)
    return {
        "snapshot_count": len(snapshots),
        "report_count": reports,
        "numeric_report_count": numeric_reports,
        "first_collection_utc": timestamps[0].isoformat(),
        "last_collection_utc": timestamps[-1].isoformat(),
        "elapsed_minutes": (timestamps[-1] - timestamps[0]).total_seconds() / 60,
        "gap_count_over_180_seconds": sum(
            gap > MAX_COLLECTION_GAP_SECONDS for gap in gaps
        ),
        "maximum_gap_seconds": max(gaps, default=0),
        "continuous_window_count": len(windows),
        "window_snapshot_counts": [len(window) for window in windows],
    }


def discover_dates(raw_folder):
    dates = set()
    for path in raw_folder.glob("trainview_*.json"):
        timestamp = datetime.fromisoformat(
            json.loads(path.read_text(encoding="utf-8"))["collected_at"]
        )
        if timestamp.tzinfo is None:
            raise ValueError(f"Missing timestamp timezone: {path.name}")
        dates.add(timestamp.astimezone(LOCAL_ZONE).date())
    return sorted(dates)


def build_report(dates, model):
    date_reports = []
    totals = Counter()
    for target_date in dates:
        snapshots = load_snapshots_for_date(target_date)
        examples, exclusions = evaluate(snapshots, model)
        coverage = coverage_summary(snapshots)
        scores = summarize(examples)
        date_reports.append({
            "collection_date": str(target_date),
            "coverage": coverage,
            "evaluation": scores,
            "exclusions": exclusions,
        })
        totals["snapshots"] += coverage["snapshot_count"]
        totals["reports"] += coverage["report_count"]
        totals["numeric_reports"] += coverage["numeric_report_count"]
        totals["eligible_examples"] += scores["examples"]
    return {
        "schema_version": 1,
        "collection_timezone": "America/New_York",
        "gap_rule_seconds": MAX_COLLECTION_GAP_SECONDS,
        "dates": date_reports,
        "totals": dict(totals),
        "limitations": [
            "Dates may contain multiple sessions and overlapping examples.",
            "Collection time is not verified source-observation time.",
            "Eligibility measures available reported outcomes, not actual arrivals.",
            "Automatic live predictions remain disabled.",
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path,
                        default=PROJECT / "data/processed/live_coverage.json")
    args = parser.parse_args()
    dates = discover_dates(PROJECT / "data/raw")
    if not dates:
        parser.error("No saved snapshots found")
    report = build_report(dates, load_model())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(f"Dates: {len(report['dates'])}")
    print(json.dumps(report["totals"], indent=2))
    print(f"Saved: {args.output}")
    print("No network requests, retraining, or historical result changes performed.")


if __name__ == "__main__":
    main()
