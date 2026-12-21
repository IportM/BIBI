#!/usr/bin/env python3
"""Generate preview BIDS events files for all romain acquisitions.

The BIDS dataset is not modified. Events are written under:
scripts/events_preview/romain_events/
"""

from __future__ import annotations

import csv
import gzip
import json
import struct
from collections import Counter
from pathlib import Path

from openpyxl import load_workbook


ROOT = Path(__file__).resolve().parents[2]
BIDS_ROOT = ROOT / "Data" / "BIDS_FINAL_UPGRADE_3SESSIONS"
EXCEL_PATH = ROOT / "resultat_patients_filtre_clean_MAJ.xlsx"
OUT_ROOT = ROOT / "scripts" / "events_preview" / "romain_events"
REPORT_CSV = ROOT / "scripts" / "events_preview" / "romain_generation_report.csv"

TASK_BIDS = "romain"
TASK_TDAT = "RoMain"
EXPECTED_DISCARDED_VOLUMES = "6"

PATH_COLS = [
    "path_tdat_r1b1",
    "path_tdat_r2b1",
    "path_tdat_r3b1",
    "path_tdat_r4b1",
    "path_tdat_r1b2",
    "path_tdat_r2b2",
    "path_tdat_r3b2",
    "path_tdat_r4b2",
]

TRIAL_TYPE_MAP = {
    "MG_-120_HD": "mg_neg120_hd",
    "MG_-120_HG": "mg_neg120_hg",
    "MG_-90_HD": "mg_neg90_hd",
    "MG_-90_HG": "mg_neg90_hg",
    "MG_60_HD": "mg_60_hd",
    "MG_60_HG": "mg_60_hg",
    "MG_90_HD": "mg_90_hd",
    "MG_90_HG": "mg_90_hg",
    "MD_-120_HD": "md_neg120_hd",
    "MD_-120_HG": "md_neg120_hg",
    "MD_-90_HD": "md_neg90_hd",
    "MD_-90_HG": "md_neg90_hg",
    "MD_60_HD": "md_60_hd",
    "MD_60_HG": "md_60_hg",
    "MD_90_HD": "md_90_hd",
    "MD_90_HG": "md_90_hg",
    "reponse": "response_period",
    "ref": "ref",
}


def norm_code(value: str | None) -> str:
    value = str(value or "")
    if value.startswith("sub-"):
        value = value[4:]
    if value.startswith("t"):
        return value
    if value.isdigit():
        return "t" + value.zfill(4)
    return value


def read_excel() -> dict[str, dict[str, object]]:
    wb = load_workbook(EXCEL_PATH, read_only=True, data_only=True)
    ws = wb.active
    rows = ws.iter_rows(values_only=True)
    header = list(next(rows))
    idx = {name: i for i, name in enumerate(header)}
    out: dict[str, dict[str, object]] = {}

    for row in rows:
        code = row[idx["Code Patient"]]
        if not code:
            continue
        out[str(code)] = {
            "fun_id": str(row[idx["fun_id"]] or ""),
            "tdat_paths": [str(row[idx[col]] or "") for col in PATH_COLS if row[idx[col]]],
        }
    return out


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


def identity_score(header: dict[str, str], path: Path, subject_code: str, bids_fun: str) -> int:
    score = 0
    if norm_code(header.get("PatientID")) == subject_code:
        score += 4
    if header.get("PatientName") == bids_fun:
        score += 4
    if header.get("PatientName") == subject_code:
        score += 2
    if subject_code in str(path):
        score += 1
    return score


def find_tdat(subject_code: str, bids_fun: str, excel_paths: list[str]) -> tuple[str, Path | None, dict[str, str], list[str]]:
    candidates: list[tuple[str, Path, dict[str, str]]] = []

    for raw_path in excel_paths:
        if "romain" not in raw_path.lower():
            continue
        path = Path(raw_path)
        if not path.exists():
            continue
        header = read_tdat_header(path)
        if header.get("Title", "").lower() == TASK_TDAT.lower():
            candidates.append(("excel_path_contains_romain", path, header))

    if not candidates:
        raw_root = Path("/data/datasets/3tvs/rawdata") / subject_code / "raw"
        if raw_root.exists():
            for path in sorted(raw_root.glob("bold*/run*_funbaths_romain/*.tdat")):
                header = read_tdat_header(path)
                if header.get("Title", "").lower() == TASK_TDAT.lower():
                    candidates.append(("raw_search", path, header))

    if not candidates:
        return "none", None, {}, ["no_verified_romain_tdat"]

    candidates.sort(
        key=lambda item: identity_score(item[2], item[1], subject_code, bids_fun),
        reverse=True,
    )
    source, path, header = candidates[0]
    warnings: list[str] = []

    if identity_score(header, path, subject_code, bids_fun) < 5:
        warnings.append("weak_identity_match")
    if header.get("NrOfDiscardedVolumes") != EXPECTED_DISCARDED_VOLUMES:
        warnings.append("discarded_volumes_not_6")
    if (
        subject_code not in str(path)
        and norm_code(header.get("PatientID")) != subject_code
        and header.get("PatientName") not in {bids_fun, subject_code}
    ):
        warnings.append("header_identity_mismatch")

    return source, path, header, warnings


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


def parse_tdat_events(path: Path) -> tuple[list[dict[str, object]], dict[str, str]]:
    header: dict[str, str] = {}
    blocks: list[dict[str, object]] = []
    current: dict[str, object] | None = None
    trial_number = 0
    trial_condition = "n/a"

    with path.open(encoding="ISO-8859-1", errors="replace") as f:
        for raw in f:
            parts = raw.rstrip("\r\n").split("\t")
            if len(parts) < 3:
                continue
            try:
                time_ms = float(parts[0])
            except ValueError:
                continue

            level, kind = parts[1], parts[2]
            if level == "Header" and len(parts) >= 4:
                header[kind] = parts[3]
                continue
            if level != "Scan":
                continue

            if kind == "TrialBegin":
                trial_condition = parts[3] if len(parts) > 3 else "n/a"
                if trial_condition not in {"Fix", "consigne"}:
                    trial_number += 1
            elif kind == "EventBegin":
                current = {
                    "trial_number": trial_number,
                    "trial_condition": trial_condition,
                    "condition": parts[3] if len(parts) > 3 else "n/a",
                    "start": time_ms,
                    "responses": [],
                }
            elif kind == "Response" and current is not None:
                response_time = None
                if len(parts) > 4 and parts[4]:
                    response_time = float(parts[4])
                current["responses"].append(
                    {
                        "time": time_ms,
                        "response_time": response_time,
                        "response": parts[-1] if len(parts) > 4 else "n/a",
                        "response_condition": parts[3] if len(parts) > 3 else "n/a",
                    }
                )
            elif kind == "EventEnd" and current is not None:
                current["end"] = time_ms
                blocks.append(current)
                current = None

    events: list[dict[str, object]] = []

    for block in blocks:
        condition = str(block["condition"])
        trial_type = TRIAL_TYPE_MAP.get(condition, condition.lower())
        onset = float(block["start"]) / 1000.0
        duration = (float(block["end"]) - float(block["start"])) / 1000.0

        events.append(
            {
                "onset": round(onset, 3),
                "duration": round(duration, 3),
                "trial_type": trial_type,
                "trial_number": int(block["trial_number"]),
                "trial_condition": str(block["trial_condition"]),
                "event_condition": condition,
                "response": "n/a",
                "response_time": "n/a",
            }
        )

        for response in block["responses"]:
            rt = response["response_time"]
            events.append(
                {
                    "onset": round(float(response["time"]) / 1000.0, 3),
                    "duration": 0.0,
                    "trial_type": "button_press",
                    "trial_number": int(block["trial_number"]),
                    "trial_condition": str(block["trial_condition"]),
                    "event_condition": condition,
                    "response": response["response"] or "n/a",
                    "response_time": "n/a" if rt in (None, 0.0) else round(float(rt) / 1000.0, 3),
                }
            )

    events.sort(key=lambda item: (float(item["onset"]), str(item["trial_type"])))
    return events, header


def clip_events_to_scan(events: list[dict[str, object]], scan_duration: float) -> tuple[list[dict[str, object]], str]:
    clipped = 0
    dropped = 0
    out: list[dict[str, object]] = []

    for event in events:
        onset = float(event["onset"])
        duration = float(event["duration"])
        offset = onset + duration

        if onset >= scan_duration + 0.05:
            dropped += 1
            continue
        if offset > scan_duration + 0.05:
            event = dict(event)
            event["duration"] = round(max(0.0, scan_duration - onset), 3)
            clipped += 1
        out.append(event)

    notes: list[str] = []
    if clipped:
        notes.append(f"clipped_events_to_scan:{clipped}")
    if dropped:
        notes.append(f"dropped_events_after_scan:{dropped}")
    return out, ";".join(notes)


def write_events(path: Path, events: list[dict[str, object]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    columns = [
        "onset",
        "duration",
        "trial_type",
        "trial_number",
        "trial_condition",
        "event_condition",
        "response",
        "response_time",
    ]
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(events)


def write_json(path: Path) -> None:
    metadata = {
        "onset": {
            "Description": "Event onset relative to the beginning of the functional acquisition after discarded volumes.",
            "Units": "s",
        },
        "duration": {"Description": "Event duration.", "Units": "s"},
        "trial_type": {
            "Description": "romain event type derived from individual TDAT logs.",
            "Levels": {
                "mg_neg120_hd": "Hand laterality stimulus; TDAT label MG -120 HD.",
                "mg_neg120_hg": "Hand laterality stimulus; TDAT label MG -120 HG.",
                "mg_neg90_hd": "Hand laterality stimulus; TDAT label MG -90 HD.",
                "mg_neg90_hg": "Hand laterality stimulus; TDAT label MG -90 HG.",
                "mg_60_hd": "Hand laterality stimulus; TDAT label MG 60 HD.",
                "mg_60_hg": "Hand laterality stimulus; TDAT label MG 60 HG.",
                "mg_90_hd": "Hand laterality stimulus; TDAT label MG 90 HD.",
                "mg_90_hg": "Hand laterality stimulus; TDAT label MG 90 HG.",
                "md_neg120_hd": "Hand laterality stimulus; TDAT label MD -120 HD.",
                "md_neg120_hg": "Hand laterality stimulus; TDAT label MD -120 HG.",
                "md_neg90_hd": "Hand laterality stimulus; TDAT label MD -90 HD.",
                "md_neg90_hg": "Hand laterality stimulus; TDAT label MD -90 HG.",
                "md_60_hd": "Hand laterality stimulus; TDAT label MD 60 HD.",
                "md_60_hg": "Hand laterality stimulus; TDAT label MD 60 HG.",
                "md_90_hd": "Hand laterality stimulus; TDAT label MD 90 HD.",
                "md_90_hg": "Hand laterality stimulus; TDAT label MD 90 HG.",
                "response_period": "TDAT response period for the hand laterality condition.",
                "ref": "Cross change detection reference task.",
                "button_press": "Button press response recorded in the TDAT.",
            },
        },
        "trial_number": {"Description": "Non-fixation/non-instruction trial number from the TDAT scan log."},
        "trial_condition": {"Description": "Original TDAT trial condition."},
        "event_condition": {"Description": "Original TDAT event condition."},
        "response": {"Description": "Original TDAT response code when available."},
        "response_time": {"Description": "Response time from TDAT converted to seconds when available.", "Units": "s"},
    }
    path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    excel = read_excel()
    report_rows: list[dict[str, str]] = []

    for bids_json in sorted(BIDS_ROOT.glob(f"sub-*/ses-*/func/*_task-{TASK_BIDS}*_bold.json")):
        data = json.loads(bids_json.read_text(errors="replace"))
        subject = bids_json.parts[-4]
        subject_code = subject.replace("sub-", "")
        session = bids_json.parts[-3]
        bids_fun = str(data.get("ImageComments") or "")
        excel_row = excel.get(subject_code, {"fun_id": "", "tdat_paths": []})
        excel_fun = str(excel_row["fun_id"])
        warnings: list[str] = []
        errors: list[str] = []

        if excel_fun != bids_fun:
            errors.append("excel_fun_mismatch")

        source, tdat_path, tdat_header, tdat_warnings = find_tdat(
            subject_code,
            bids_fun,
            list(excel_row["tdat_paths"]),
        )
        warnings.extend(tdat_warnings)
        if tdat_path is None:
            errors.append("no_verified_romain_tdat")

        nii_path = bids_json.with_name(bids_json.name.replace("_bold.json", "_bold.nii.gz"))
        nvol = nifti_nvol(nii_path)
        tr = float(data["RepetitionTime"])
        scan_duration = nvol * tr

        events: list[dict[str, object]] = []
        correction = ""
        if not errors and tdat_path is not None:
            events, parsed_header = parse_tdat_events(tdat_path)
            if parsed_header.get("Title", "").lower() != TASK_TDAT.lower():
                errors.append("parsed_tdat_title_not_romain")

            events, correction = clip_events_to_scan(events, scan_duration)
            negative = sum(float(event["onset"]) < -0.05 or float(event["duration"]) < -0.05 for event in events)
            after_scan = sum(float(event["onset"]) + float(event["duration"]) > scan_duration + 0.05 for event in events)
            if negative:
                errors.append("negative_onset_or_duration")
            if after_scan:
                errors.append("events_after_scan")

            if not errors:
                out_dir = OUT_ROOT / subject
                out_base = bids_json.name.replace("_bold.json", "_events")
                write_events(out_dir / out_base.replace("_events", "_events.tsv"), events)
                write_json(out_dir / out_base.replace("_events", "_events.json"))
        else:
            negative = 0
            after_scan = 0

        counts = Counter(str(event["trial_type"]) for event in events)
        onsets = [float(event["onset"]) for event in events]
        offsets = [float(event["onset"]) + float(event["duration"]) for event in events]
        status = "fail" if errors else ("warning" if warnings or correction else "ok")

        report_rows.append(
            {
                "subject": subject,
                "session": session,
                "bids_imagecomments": bids_fun,
                "excel_fun_id": excel_fun,
                "status": status,
                "errors": ";".join(errors),
                "warnings": ";".join(warnings),
                "correction": correction,
                "tdat_source": source,
                "tdat_path": str(tdat_path or ""),
                "tdat_header_patientid": tdat_header.get("PatientID", ""),
                "tdat_header_patientname": tdat_header.get("PatientName", ""),
                "tdat_header_discarded_volumes": tdat_header.get("NrOfDiscardedVolumes", ""),
                "nvol": str(nvol),
                "tr": f"{tr:.6g}",
                "scan_duration": f"{scan_duration:.3f}",
                "events_n": str(len(events)),
                "event_counts": ";".join(f"{key}:{counts[key]}" for key in sorted(counts)),
                "first_onset": "n/a" if not onsets else f"{min(onsets):.3f}",
                "last_offset": "n/a" if not offsets else f"{max(offsets):.3f}",
                "negative_onset_or_duration": str(negative),
                "after_scan_events": str(after_scan),
                "bids_json": str(bids_json),
            }
        )

    REPORT_CSV.parent.mkdir(parents=True, exist_ok=True)
    columns = list(report_rows[0])
    with REPORT_CSV.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(report_rows)

    print(f"romain acquisitions: {len(report_rows)}")
    print("Status counts:")
    for key, value in Counter(row["status"] for row in report_rows).most_common():
        print(f"  {key}: {value}")
    print("Error counts:")
    error_counts: Counter[str] = Counter()
    for row in report_rows:
        error_counts.update(row["errors"].split(";") if row["errors"] else ["none"])
    for key, value in error_counts.most_common():
        print(f"  {key}: {value}")
    print("Warning counts:")
    warning_counts: Counter[str] = Counter()
    for row in report_rows:
        warning_counts.update(row["warnings"].split(";") if row["warnings"] else ["none"])
    for key, value in warning_counts.most_common():
        print(f"  {key}: {value}")
    print(f"Events preview root: {OUT_ROOT}")
    print(f"Report: {REPORT_CSV}")


if __name__ == "__main__":
    main()
