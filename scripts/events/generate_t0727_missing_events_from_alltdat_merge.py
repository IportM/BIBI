#!/usr/bin/env python3
"""Reconstruct sub-t0727 missing MVT2 and compcal5 events from _ALLTDAT_merge.csv.

The per-run TDAT files are unavailable. Match both identifiers against the
private merged export; supply the second identifier from the local crosswalk.
"""

from __future__ import annotations

import csv
import gzip
import json
import os
import struct
from collections import Counter
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BIDS_ROOT = ROOT / "Data" / "BIDS_FINAL_UPGRADE_3SESSIONS"
ALLTDAT = Path(os.environ.get("BILGIN_ALLTDAT", ROOT / "scripts" / "_ALLTDAT_merge.csv"))
REPORT = ROOT / "scripts" / "events_preview" / "t0727_alltdat_merge_reconstruction_report.csv"

SUBJECT = "sub-t0727"
PATIENT_ID = "t0727"
PATIENT_NAME = os.environ["BILGIN_T0727_TDAT_NAME"]

MVT_MAP = {
    "RightHand": "right_hand",
    "LeftHand": "left_hand",
    "VGS1.2Hz": "vgs_1_2hz",
    "VGS1.25Hz": "vgs_1_2hz",
    "VGSref": "vgs_ref",
    "FTTref": "ftt_ref",
}

COMPCAL_MAP = {
    "CompGauche": "comparison_left",
    "CompDroite": "comparison_right",
    "Compref": "comparison_ref",
    "AddC": "addition_correct",
    "AddNC": "addition_incorrect",
    "Calref": "calculation_ref",
}


def as_float(value: str | None, default: float = 0.0) -> float:
    try:
        return float(value or "")
    except ValueError:
        return default


def as_int(value: str | None, default: int = 0) -> int:
    try:
        return int(float(value or ""))
    except ValueError:
        return default


def read_rows(run_title: str) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    with ALLTDAT.open("r", encoding="ISO-8859-1", errors="replace", newline="") as f:
        reader = csv.DictReader(f, delimiter=";")
        for row in reader:
            if (
                row.get("PatientID") == PATIENT_ID
                and row.get("PatientName") == PATIENT_NAME
                and row.get("RunTitle") == run_title
            ):
                rows.append(row)
    rows.sort(key=lambda r: (as_float(r.get("ActualBlockStartTime")), as_float(r.get("TrialStartTime")), as_int(r.get("SubTrial")), as_int(r.get("LogLevel5"))))
    return rows


def bold_info(path: Path) -> tuple[int, float]:
    with gzip.open(path, "rb") as f:
        hdr = f.read(108)
    endian = "<" if struct.unpack("<i", hdr[:4])[0] == 348 else ">"
    dims = struct.unpack(endian + "8h", hdr[40:56])
    pixdim = struct.unpack(endian + "8f", hdr[76:108])
    return int(dims[4]), float(pixdim[4])


def clip(events: list[dict[str, object]], scan_duration: float) -> tuple[list[dict[str, object]], str]:
    out: list[dict[str, object]] = []
    clipped = 0
    dropped = 0
    for event in events:
        onset = float(event["onset"])
        duration = float(event["duration"])
        if onset >= scan_duration + 0.05:
            dropped += 1
            continue
        if onset + duration > scan_duration + 0.05:
            event = dict(event)
            event["duration"] = round(max(0.0, scan_duration - onset), 3)
            clipped += 1
        out.append(event)
    notes = []
    if clipped:
        notes.append(f"clipped_events_to_scan:{clipped}")
    if dropped:
        notes.append(f"dropped_events_after_scan:{dropped}")
    return out, ";".join(notes)


def build_mvt2(rows: list[dict[str, str]], scan_duration: float) -> tuple[list[dict[str, object]], str]:
    task_rows = [r for r in rows if r.get("TrialCondition") and r.get("TrialCondition") != "Fix"]
    origin = min(as_float(r.get("TrialStartTime")) for r in task_rows)

    by_block: dict[str, list[dict[str, str]]] = {}
    for row in task_rows:
        by_block.setdefault(row.get("ActualBlockStartTime", ""), []).append(row)

    events: list[dict[str, object]] = []
    trial_number = 0

    for block_start, block_rows in sorted(by_block.items(), key=lambda item: as_float(item[0])):
        block_rows.sort(key=lambda r: (as_float(r.get("TrialStartTime")), as_int(r.get("SubTrial"))))
        block_end = as_float(block_start) + as_float(block_rows[0].get("NrOfVolumesPerBlock")) * 2000.0
        for i, row in enumerate(block_rows):
            condition = row.get("TrialCondition") or "n/a"
            trial_type = MVT_MAP.get(condition, condition.lower())
            start = as_float(row.get("TrialStartTime"))
            if i + 1 < len(block_rows):
                end = as_float(block_rows[i + 1].get("TrialStartTime"))
            else:
                end = block_end
            trial_number += 1
            events.append(
                {
                    "onset": round((start - origin) / 1000.0, 3),
                    "duration": round(max(0.0, end - start) / 1000.0, 3),
                    "trial_type": trial_type,
                    "trial_number": trial_number,
                    "trial_condition": condition,
                    "response": "n/a",
                    "response_time": "n/a",
                }
            )
            if condition in {"RightHand", "LeftHand"} and as_float(row.get("FTTSlide.RTTime")) > 0:
                events.append(
                    {
                        "onset": round((as_float(row.get("FTTSlide.RTTime")) - origin) / 1000.0, 3),
                        "duration": 0.0,
                        "trial_type": "button_press",
                        "trial_number": trial_number,
                        "trial_condition": condition,
                        "response": row.get("FTTSlide.RESP") or "n/a",
                        "response_time": round(as_float(row.get("FTTSlide.RT")) / 1000.0, 3),
                    }
                )

    events.sort(key=lambda e: (float(e["onset"]), str(e["trial_type"])))
    return clip(events, scan_duration)


def build_compcal5(rows: list[dict[str, str]], scan_duration: float) -> tuple[list[dict[str, object]], str]:
    nonfix = [r for r in rows if r.get("TrialCondition") and r.get("TrialCondition") != "Fix"]
    consigne = [r for r in nonfix if r.get("TrialCondition", "").startswith("Consigne")]
    origin = min(as_float(r.get("TrialStartTime")) for r in (consigne or nonfix))

    trial_numbers: dict[str, int] = {}
    trial_number = 0
    for row in nonfix:
        key = row.get("TrialStartTime", "")
        if key and key not in trial_numbers:
            trial_number += 1
            trial_numbers[key] = trial_number

    trial_starts = sorted({as_float(r.get("TrialStartTime")) for r in nonfix if not r.get("TrialCondition", "").startswith("Consigne")})
    events: list[dict[str, object]] = []

    event_rows = [r for r in rows if r.get("EventCondition")]
    for row in event_rows:
        condition = row.get("EventCondition") or "n/a"
        event_start = as_float(row.get("EventStartTime"))
        if event_start <= 0:
            event_start = as_float(row.get("TrialStartTime"))

        rt_time = as_float(row.get("Probe.RTTime[LogLevel5]"))
        rt = as_float(row.get("Probe.RT[LogLevel5]"))
        is_ref = condition in {"Compref", "Calref"}
        if is_ref:
            future_starts = [x for x in trial_starts if x > event_start + 1]
            end = future_starts[0] if future_starts else origin + scan_duration * 1000.0
            duration = max(0.0, end - event_start) / 1000.0
        elif rt_time > event_start:
            duration = (rt_time - event_start) / 1000.0
        else:
            duration = as_float(row.get("Probe.Duration[LogLevel5]"), 5000.0) / 1000.0

        trial_key = row.get("TrialStartTime", "")
        tnum = trial_numbers.get(trial_key, 0)
        trial_condition = row.get("TrialCondition") or "n/a"
        events.append(
            {
                "onset": round((event_start - origin) / 1000.0, 3),
                "duration": round(duration, 3),
                "trial_type": COMPCAL_MAP.get(condition, condition.lower()),
                "trial_number": tnum,
                "trial_condition": trial_condition,
                "event_condition": condition,
                "response": "n/a",
                "response_time": "n/a",
            }
        )
        if rt_time > event_start and rt > 0:
            events.append(
                {
                    "onset": round((rt_time - origin) / 1000.0, 3),
                    "duration": 0.0,
                    "trial_type": "button_press",
                    "trial_number": tnum,
                    "trial_condition": trial_condition,
                    "event_condition": condition,
                    "response": row.get("Probe.RESP[LogLevel5]") or "n/a",
                    "response_time": round(rt / 1000.0, 3),
                }
            )

    events.sort(key=lambda e: (float(e["onset"]), str(e["trial_type"])))
    return clip(events, scan_duration)


def write_tsv(path: Path, events: list[dict[str, object]], columns: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(events)


def write_json(path: Path, task: str) -> None:
    if task == "MVT2":
        meta = {
            "onset": {"Description": "Event onset reconstructed from task timing exports.", "Units": "s"},
            "duration": {"Description": "Event duration reconstructed from task timing exports.", "Units": "s"},
            "trial_type": {"Description": "MVT2 event type.", "Levels": {
                "right_hand": "Right finger tapping.",
                "left_hand": "Left finger tapping.",
                "vgs_1_2hz": "Visually guided saccades.",
                "vgs_ref": "Reference period for visually guided saccades.",
                "ftt_ref": "Reference period for finger tapping.",
                "button_press": "Button press or tap response.",
            }},
            "trial_number": {"Description": "Non-fixation event number from the task timing rows."},
            "trial_condition": {"Description": "Original TDAT trial condition."},
            "response": {"Description": "Original TDAT response code when available."},
            "response_time": {"Description": "Response time converted to seconds when available.", "Units": "s"},
            "source": {"Description": "Events reconstructed from task timing exports because the original per-run TDAT file was absent."},
            "reconstruction_note": {"Description": "MVT2 sub-t0727 events were reconstructed from task timing rows matching the participant and task identifiers."},
        }
    else:
        meta = {
            "onset": {"Description": "Event onset reconstructed from task timing exports.", "Units": "s"},
            "duration": {"Description": "Event duration reconstructed from task timing exports.", "Units": "s"},
            "trial_type": {"Description": "compcal5 event type.", "Levels": {
                "comparison_left": "Numerical comparison trial, left-side condition.",
                "comparison_right": "Numerical comparison trial, right-side condition.",
                "comparison_ref": "Reference task for comparison trials.",
                "addition_correct": "Calculation trial with correct sum.",
                "addition_incorrect": "Calculation trial with incorrect sum.",
                "calculation_ref": "Reference task for calculation trials.",
                "button_press": "Button press response.",
            }},
            "trial_number": {"Description": "Non-fixation trial number from the task timing rows."},
            "trial_condition": {"Description": "Original TDAT trial condition."},
            "event_condition": {"Description": "Original TDAT event condition."},
            "response": {"Description": "Original TDAT response code when available."},
            "response_time": {"Description": "Response time converted to seconds when available.", "Units": "s"},
            "source": {"Description": "Events reconstructed from task timing exports because the original per-run TDAT file was absent."},
            "reconstruction_note": {"Description": "EventEnd rows were unavailable in the timing export, so reference durations were inferred from the next trial start."},
        }
    path.write_text(json.dumps(meta, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def install(task: str, events: list[dict[str, object]], columns: list[str]) -> tuple[Path, Path]:
    func_dir = BIDS_ROOT / SUBJECT / "ses-03" / "func"
    if task == "MVT2":
        base = f"{SUBJECT}_ses-03_task-MVT2_run-02_events"
    else:
        base = f"{SUBJECT}_ses-03_task-compcal5_run-01_events"
    tsv = func_dir / f"{base}.tsv"
    js = func_dir / f"{base}.json"
    write_tsv(tsv, events, columns)
    write_json(js, task)
    return tsv, js


def main() -> None:
    report_rows: list[dict[str, str]] = []

    mvt_bold = BIDS_ROOT / SUBJECT / "ses-03" / "func" / f"{SUBJECT}_ses-03_task-MVT2_run-02_bold.nii.gz"
    comp_bold = BIDS_ROOT / SUBJECT / "ses-03" / "func" / f"{SUBJECT}_ses-03_task-compcal5_run-01_bold.nii.gz"

    for task, run_title, bold, builder, columns in [
        ("MVT2", "MVT2", mvt_bold, build_mvt2, ["onset", "duration", "trial_type", "trial_number", "trial_condition", "response", "response_time"]),
        ("compcal5", "CompCal5", comp_bold, build_compcal5, ["onset", "duration", "trial_type", "trial_number", "trial_condition", "event_condition", "response", "response_time"]),
    ]:
        rows = read_rows(run_title)
        nvol, tr = bold_info(bold)
        events, correction = builder(rows, nvol * tr)
        tsv, js = install(task, events, columns)
        counts = Counter(str(e["trial_type"]) for e in events)
        report_rows.append(
            {
                "task": task,
                "merge_rows": str(len(rows)),
                "events": str(len(events)),
                "event_counts": ";".join(f"{k}:{counts[k]}" for k in sorted(counts)),
                "scan_duration": f"{nvol * tr:.3f}",
                "first_onset": f"{min(float(e['onset']) for e in events):.3f}",
                "last_offset": f"{max(float(e['onset']) + float(e['duration']) for e in events):.3f}",
                "correction": correction,
                "events_tsv": str(tsv),
                "events_json": str(js),
            }
        )

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    with REPORT.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(report_rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(report_rows)

    for row in report_rows:
        print(row)
    print(f"Report: {REPORT}")


if __name__ == "__main__":
    main()
