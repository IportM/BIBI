#!/usr/bin/env python3
"""Audit generated preview events for all task acquisitions.

The BIDS dataset is not modified. This script checks that each preview
events.tsv/json file is linked to the expected BIDS bold file and TDAT source,
and that the events are suitable as GLM regressors at the basic BIDS level.
"""

from __future__ import annotations

import csv
import gzip
import json
import re
import struct
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BIDS_ROOT = ROOT / "Data" / "BIDS_FINAL_UPGRADE_3SESSIONS"
PREVIEW_ROOT = ROOT / "scripts" / "events_preview"
OUT_REPORT = PREVIEW_ROOT / "all_tasks_events_audit_report.csv"
OUT_SUMMARY = PREVIEW_ROOT / "all_tasks_events_audit_summary.csv"

TASKS = {
    "production2": {
        "report": PREVIEW_ROOT / "production2_generation_report.csv",
        "events_dir": PREVIEW_ROOT / "production2_events",
        "title_re": re.compile(r"^Production2$", re.I),
    },
    "MVT2": {
        "report": PREVIEW_ROOT / "mvt2_generation_report.csv",
        "events_dir": PREVIEW_ROOT / "mvt2_events",
        "title_re": re.compile(r"^MVT2$", re.I),
    },
    "rimesem2": {
        "report": PREVIEW_ROOT / "rimesem2_generation_report.csv",
        "events_dir": PREVIEW_ROOT / "rimesem2_events",
        "title_re": re.compile(r"^Rimesem2$", re.I),
    },
    "comprehension2": {
        "report": PREVIEW_ROOT / "comprehension2_generation_report.csv",
        "events_dir": PREVIEW_ROOT / "comprehension2_events",
        "title_re": re.compile(r"^Compr.*2$", re.I),
    },
    "lecture2": {
        "report": PREVIEW_ROOT / "lecture2_generation_report.csv",
        "events_dir": PREVIEW_ROOT / "lecture2_events",
        "title_re": re.compile(r"^Lecture2$", re.I),
    },
    "ebissecL3": {
        "report": PREVIEW_ROOT / "ebissecL3_generation_report.csv",
        "events_dir": PREVIEW_ROOT / "ebissecL3_events",
        "title_re": re.compile(r"^ebisecL3$", re.I),
    },
    "romain": {
        "report": PREVIEW_ROOT / "romain_generation_report.csv",
        "events_dir": PREVIEW_ROOT / "romain_events",
        "title_re": re.compile(r"^RoMain$", re.I),
    },
    "compcal5": {
        "report": PREVIEW_ROOT / "compcal5_generation_report.csv",
        "events_dir": PREVIEW_ROOT / "compcal5_events",
        "title_re": re.compile(r"^CompCal5$", re.I),
    },
}

MANDATORY_COLUMNS = {"onset", "duration", "trial_type"}
TRIAL_TYPE_RE = re.compile(r"^[A-Za-z0-9_]+$")


def norm_code(value: str | None) -> str:
    value = str(value or "")
    if value.startswith("sub-"):
        value = value[4:]
    if value.startswith("t"):
        return value
    if value.isdigit():
        return "t" + value.zfill(4)
    return value


def nifti_nvol(path: Path) -> int:
    with gzip.open(path, "rb") as f:
        hdr = f.read(56)
    if struct.unpack("<i", hdr[:4])[0] == 348:
        endian = "<"
    elif struct.unpack(">i", hdr[:4])[0] == 348:
        endian = ">"
    else:
        raise RuntimeError(f"Invalid NIfTI header: {path}")
    return int(struct.unpack(endian + "8h", hdr[40:56])[4])


def read_tdat_header(path: Path) -> dict[str, str]:
    header: dict[str, str] = {}
    with path.open(encoding="ISO-8859-1", errors="replace") as f:
        for raw in f:
            parts = raw.rstrip("\r\n").split("\t")
            if len(parts) >= 4 and parts[1] == "Header":
                header[parts[2]] = parts[3]
            elif len(parts) >= 2 and parts[1] == "Scan":
                break
    return header


def read_events(path: Path) -> tuple[list[dict[str, str]], list[str]]:
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f, delimiter="\t")
        return list(reader), list(reader.fieldnames or [])


def expected_event_paths(task: str, events_dir: Path, bids_json: Path, subject: str) -> tuple[Path, Path]:
    base = bids_json.name.replace("_bold.json", "_events")
    return events_dir / subject / base.replace("_events", "_events.tsv"), events_dir / subject / base.replace("_events", "_events.json")


def closest_event_paths(events_dir: Path, subject: str, task: str) -> tuple[Path | None, Path | None]:
    subdir = events_dir / subject
    tsvs = sorted(subdir.glob(f"*_task-{task}*_events.tsv"))
    jsons = sorted(subdir.glob(f"*_task-{task}*_events.json"))
    return (tsvs[0] if len(tsvs) == 1 else None, jsons[0] if len(jsons) == 1 else None)


def audit_row(task: str, cfg: dict[str, object], row: dict[str, str]) -> dict[str, str]:
    subject = row["subject"]
    bids_fun = row["bids_imagecomments"]
    excel_fun = row["excel_fun_id"]
    issues: list[str] = []
    blockers: list[str] = []

    bids_json = Path(row["bids_json"])
    if not bids_json.exists():
        blockers.append("bids_json_missing_or_stale")
        # If the report became stale after a task rename, try to discover the new BIDS file.
        candidates = sorted((BIDS_ROOT / subject).glob(f"ses-*/func/{subject}_*_task-{task}*_bold.json"))
        if len(candidates) == 1:
            bids_json = candidates[0]
            issues.append("bids_json_path_updated_by_audit")
        else:
            candidates = []

    bids_task = ""
    imagecomments = ""
    tr = None
    scan_duration = None
    nii_path = Path("")
    if bids_json.exists():
        bids_data = json.loads(bids_json.read_text(errors="replace"))
        bids_task = str(bids_data.get("TaskName") or "")
        imagecomments = str(bids_data.get("ImageComments") or "")
        tr = float(bids_data.get("RepetitionTime") or 0)
        nii_path = bids_json.with_name(bids_json.name.replace("_bold.json", "_bold.nii.gz"))
        if not nii_path.exists():
            blockers.append("bold_nifti_missing")
        else:
            scan_duration = nifti_nvol(nii_path) * tr
        if bids_task != task:
            blockers.append("bids_taskname_mismatch")
        if imagecomments != bids_fun:
            blockers.append("bids_imagecomments_mismatch_report")
        if excel_fun and excel_fun != bids_fun:
            blockers.append("excel_fun_mismatch")

    tdat_path = Path(row["tdat_path"]) if row.get("tdat_path") else None
    tdat_title = ""
    tdat_pid = ""
    tdat_pname = ""
    tdat_discarded = ""
    if row["status"] == "fail" or row.get("errors"):
        issues.extend([x for x in row.get("errors", "").split(";") if x])
    if tdat_path:
        if not tdat_path.exists():
            blockers.append("tdat_path_missing")
        else:
            header = read_tdat_header(tdat_path)
            tdat_title = header.get("Title", "")
            tdat_pid = header.get("PatientID", "")
            tdat_pname = header.get("PatientName", "")
            tdat_discarded = header.get("NrOfDiscardedVolumes", "")
            if not cfg["title_re"].match(tdat_title):
                blockers.append("tdat_title_mismatch")
            if tdat_discarded != "6":
                blockers.append("tdat_discarded_volumes_not_6")
            subject_code = subject.replace("sub-", "")
            if norm_code(tdat_pid) != subject_code and subject_code not in str(tdat_path):
                blockers.append("tdat_subject_identity_mismatch")
            if tdat_pname not in {bids_fun, subject_code, ""}:
                issues.append("tdat_patientname_unusual")
    else:
        blockers.append("no_verified_tdat")

    expected_tsv = expected_json = None
    events: list[dict[str, str]] = []
    event_columns: list[str] = []
    event_types = Counter()
    max_offset = None
    min_onset = None
    event_count = 0
    exact_duplicate_events = 0
    json_levels_missing: list[str] = []

    if bids_json.exists():
        expected_tsv, expected_json = expected_event_paths(task, cfg["events_dir"], bids_json, subject)
        if not expected_tsv.exists() or not expected_json.exists():
            fallback_tsv, fallback_json = closest_event_paths(cfg["events_dir"], subject, task)
            if fallback_tsv and fallback_json:
                expected_tsv, expected_json = fallback_tsv, fallback_json
                issues.append("events_filename_stale_or_nonstandard")

        if not expected_tsv.exists():
            blockers.append("events_tsv_missing")
        if not expected_json.exists():
            blockers.append("events_json_missing")

        if expected_tsv.exists():
            events, event_columns = read_events(expected_tsv)
            event_count = len(events)
            if not MANDATORY_COLUMNS.issubset(event_columns):
                blockers.append("events_missing_mandatory_columns")
            seen = Counter()
            offsets: list[float] = []
            onsets: list[float] = []
            for idx, event in enumerate(events, start=2):
                try:
                    onset = float(event["onset"])
                    duration = float(event["duration"])
                except Exception:
                    blockers.append(f"non_numeric_onset_duration_line_{idx}")
                    continue
                trial_type = event.get("trial_type", "")
                event_types[trial_type] += 1
                if onset < -0.000001:
                    blockers.append(f"negative_onset_line_{idx}")
                if duration < -0.000001:
                    blockers.append(f"negative_duration_line_{idx}")
                if scan_duration is not None and onset + duration > scan_duration + 0.05:
                    blockers.append(f"event_after_scan_line_{idx}")
                if not trial_type:
                    blockers.append(f"missing_trial_type_line_{idx}")
                elif not TRIAL_TYPE_RE.match(trial_type):
                    blockers.append(f"trial_type_not_regressor_friendly_line_{idx}")
                onsets.append(onset)
                offsets.append(onset + duration)
                seen[tuple(event.get(col, "") for col in event_columns)] += 1
            exact_duplicate_events = sum(count - 1 for count in seen.values() if count > 1)
            if exact_duplicate_events:
                issues.append("exact_duplicate_event_rows")
            if onsets:
                min_onset = min(onsets)
                max_offset = max(offsets)
            if event_count == 0 and "no_verified_tdat" not in blockers:
                blockers.append("events_empty")

        if expected_json.exists() and expected_tsv.exists():
            try:
                meta = json.loads(expected_json.read_text(encoding="utf-8"))
                levels = set(meta.get("trial_type", {}).get("Levels", {}).keys())
                json_levels_missing = sorted(set(event_types) - levels)
                if json_levels_missing:
                    blockers.append("events_json_missing_trial_type_levels")
                for col in MANDATORY_COLUMNS:
                    if col not in meta:
                        issues.append(f"events_json_missing_{col}_description")
            except Exception:
                blockers.append("events_json_invalid")

    blockers = sorted(set(blockers))
    issues = sorted(set(issues))
    audit_status = "fail" if blockers else ("warning" if issues or row["status"] == "warning" else "ok")
    usable_for_regressors = "yes" if not blockers and event_count > 0 else "no"

    return {
        "task": task,
        "subject": subject,
        "session": row["session"],
        "bids_fun": bids_fun,
        "excel_fun": excel_fun,
        "audit_status": audit_status,
        "usable_for_regressors": usable_for_regressors,
        "blockers": ";".join(blockers),
        "issues": ";".join(issues),
        "generation_status": row["status"],
        "generation_errors": row.get("errors", ""),
        "generation_warnings": row.get("warnings", ""),
        "generation_correction": row.get("correction", ""),
        "event_count": str(event_count),
        "event_types": ";".join(f"{key}:{event_types[key]}" for key in sorted(event_types)),
        "min_onset": "" if min_onset is None else f"{min_onset:.3f}",
        "max_offset": "" if max_offset is None else f"{max_offset:.3f}",
        "scan_duration": "" if scan_duration is None else f"{scan_duration:.3f}",
        "exact_duplicate_events": str(exact_duplicate_events),
        "json_levels_missing": ";".join(json_levels_missing),
        "bids_json": str(bids_json),
        "events_tsv": "" if expected_tsv is None else str(expected_tsv),
        "events_json": "" if expected_json is None else str(expected_json),
        "tdat_path": "" if tdat_path is None else str(tdat_path),
        "tdat_title": tdat_title,
        "tdat_patientid": tdat_pid,
        "tdat_patientname": tdat_pname,
        "tdat_discarded_volumes": tdat_discarded,
    }


def main() -> None:
    audit_rows: list[dict[str, str]] = []
    for task, cfg in TASKS.items():
        with cfg["report"].open(newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                audit_rows.append(audit_row(task, cfg, row))

    with OUT_REPORT.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(audit_rows[0]))
        writer.writeheader()
        writer.writerows(audit_rows)

    summary_rows: list[dict[str, str]] = []
    by_task: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in audit_rows:
        by_task[row["task"]].append(row)

    for task, rows in sorted(by_task.items()):
        statuses = Counter(row["audit_status"] for row in rows)
        usable = sum(row["usable_for_regressors"] == "yes" for row in rows)
        blockers = Counter()
        issues = Counter()
        for row in rows:
            blockers.update([x for x in row["blockers"].split(";") if x])
            issues.update([x for x in row["issues"].split(";") if x])
        summary_rows.append(
            {
                "task": task,
                "acquisitions": str(len(rows)),
                "usable_for_regressors": str(usable),
                "ok": str(statuses["ok"]),
                "warning": str(statuses["warning"]),
                "fail": str(statuses["fail"]),
                "top_blockers": ";".join(f"{k}:{v}" for k, v in blockers.most_common(8)),
                "top_issues": ";".join(f"{k}:{v}" for k, v in issues.most_common(8)),
            }
        )

    with OUT_SUMMARY.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(summary_rows[0]))
        writer.writeheader()
        writer.writerows(summary_rows)

    print(f"Wrote {OUT_REPORT}")
    print(f"Wrote {OUT_SUMMARY}")
    total = Counter(row["audit_status"] for row in audit_rows)
    print("Overall:", dict(total))
    for row in summary_rows:
        print(
            row["task"],
            "n=" + row["acquisitions"],
            "usable=" + row["usable_for_regressors"],
            "ok=" + row["ok"],
            "warning=" + row["warning"],
            "fail=" + row["fail"],
            "blockers=" + row["top_blockers"],
        )


if __name__ == "__main__":
    main()
