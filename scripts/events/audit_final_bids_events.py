#!/usr/bin/env python3
"""Audit final events installed in the BIDS tree."""

from __future__ import annotations

import csv
import json
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BIDS_ROOT = ROOT / "Data" / "BIDS_FINAL_UPGRADE_3SESSIONS"
REPORT = ROOT / "scripts" / "events_preview" / "final_bids_events_audit.csv"
SUMMARY = ROOT / "scripts" / "events_preview" / "final_bids_events_audit_summary.csv"

MODEL_LEVEL_TSV_COLUMNS = [
    "onset",
    "duration",
    "trial_type",
    "source_trial_type",
    "source_event_count",
]

DETAILED_TSV_COLUMNS_BY_TASK = {
    "production2": [
        "onset",
        "duration",
        "trial_type",
        "trial_number",
        "trial_condition",
        "event_condition",
        "response",
        "response_time",
    ],
    "lecture2": [
        "onset",
        "duration",
        "trial_type",
        "trial_number",
        "trial_condition",
        "event_condition",
        "response",
        "response_time",
    ],
    "comprehension2": [
        "onset",
        "duration",
        "trial_type",
        "trial_number",
        "trial_condition",
        "event_condition",
        "response",
        "response_time",
    ],
    "rimesem2": [
        "onset",
        "duration",
        "trial_type",
        "trial_number",
        "trial_condition",
        "event_condition",
        "response",
        "response_time",
    ],
    "MVT2": [
        "onset",
        "duration",
        "trial_type",
        "trial_number",
        "trial_condition",
        "response",
        "response_time",
    ],
    "ebissecL3": [
        "onset",
        "duration",
        "trial_type",
        "trial_number",
        "trial_condition",
        "event_condition",
        "response",
        "response_time",
    ],
    "romain": [
        "onset",
        "duration",
        "trial_type",
        "trial_number",
        "trial_condition",
        "event_condition",
        "response",
        "response_time",
    ],
    "compcal5": [
        "onset",
        "duration",
        "trial_type",
        "trial_number",
        "trial_condition",
        "event_condition",
        "response",
        "response_time",
    ],
}


def expected_column_sets(task: str) -> list[list[str]]:
    columns = [MODEL_LEVEL_TSV_COLUMNS]
    detailed = DETAILED_TSV_COLUMNS_BY_TASK.get(task)
    if detailed is not None:
        columns.append(detailed)
    return columns


def task_from_name(path: Path) -> str:
    return path.name.split("_task-", 1)[1].split("_", 1)[0]


def read_tsv(path: Path) -> tuple[list[dict[str, str]], list[str]]:
    with path.open(newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")
        rows = list(reader)
        return rows, reader.fieldnames or []


def audit_bold(bold: Path) -> dict[str, str]:
    stem = bold.name.removesuffix("_bold.nii.gz")
    tsv = bold.with_name(f"{stem}_events.tsv")
    sidecar = bold.with_name(f"{stem}_events.json")
    task = task_from_name(bold)

    row = {
        "bold": str(bold),
        "task": task,
        "events_tsv": str(tsv),
        "events_json": str(sidecar),
        "status": "ok",
        "n_events": "0",
        "trial_types": "",
        "issues": "",
    }

    issues: list[str] = []
    if task == "rest":
        row["status"] = "rest_no_events_expected"
        return row

    if not tsv.exists():
        issues.append("events_tsv_missing")
    if not sidecar.exists():
        issues.append("events_json_missing")
    if issues:
        row["status"] = "missing_events"
        row["issues"] = ";".join(issues)
        return row

    try:
        events, columns = read_tsv(tsv)
    except Exception as exc:  # pragma: no cover - diagnostic script
        row["status"] = "invalid_events"
        row["issues"] = f"events_tsv_read_error:{exc}"
        return row

    valid_column_sets = expected_column_sets(task)
    if columns not in valid_column_sets:
        issues.append("unexpected_tsv_columns")

    trial_types = Counter()
    for index, event in enumerate(events, start=2):
        trial_types[event.get("trial_type", "")] += 1
        try:
            onset = float(event["onset"])
            duration = float(event["duration"])
        except Exception:
            issues.append(f"non_numeric_onset_or_duration_line_{index}")
            continue
        if onset < 0:
            issues.append(f"negative_onset_line_{index}")
        if duration < 0:
            issues.append(f"negative_duration_line_{index}")

    try:
        data = json.load(sidecar.open())
    except Exception as exc:  # pragma: no cover - diagnostic script
        issues.append(f"events_json_read_error:{exc}")
    else:
        for key in columns:
            if key not in data:
                issues.append(f"events_json_missing_key_{key}")

    row["n_events"] = str(len(events))
    row["trial_types"] = ";".join(f"{key}:{value}" for key, value in sorted(trial_types.items()))
    row["issues"] = ";".join(dict.fromkeys(issues))
    row["status"] = "ok" if not issues else "invalid_events"
    return row


def write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = ["bold", "task", "events_tsv", "events_json", "status", "n_events", "trial_types", "issues"]
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:
    rows = [audit_bold(path) for path in sorted(BIDS_ROOT.glob("sub-*/ses-*/func/*_bold.nii.gz"))]
    write_csv(REPORT, rows)

    counts = Counter((row["task"], row["status"]) for row in rows)
    summary_rows = [
        {"task": task, "status": status, "count": str(count)}
        for (task, status), count in sorted(counts.items())
    ]
    with SUMMARY.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["task", "status", "count"])
        writer.writeheader()
        writer.writerows(summary_rows)

    print(f"BOLD files audited: {len(rows)}")
    for (task, status), count in sorted(counts.items()):
        print(f"{task}\t{status}\t{count}")
    print(f"Report: {REPORT}")
    print(f"Summary: {SUMMARY}")


if __name__ == "__main__":
    main()
