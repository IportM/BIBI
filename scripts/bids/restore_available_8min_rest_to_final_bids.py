#!/usr/bin/env python3
"""Restore available 8-minute rest scans for subjects whose 5-minute rest was moved out."""

from __future__ import annotations

import csv
import json
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BIDS_ROOT = ROOT / "Data" / "BIDS_FINAL_UPGRADE_3SESSIONS"
MANIFEST = ROOT / "Data" / "BIDS_FINAL_UPGRADE_3SESSIONS_REST_RESTORED_20260526" / "restored_8min_rest_manifest.tsv"

REST_DESCRIPTION = "Resting-state fMRI acquisition monitoring spontaneous brain activity during an 8-minute rest condition."
REST_INSTRUCTIONS = "Keep eyes closed, relax, do not fall asleep, and wait for the end of the acquisition."
SLICE_TIMING = [
    0.0,
    1.0322667,
    0.0645167,
    1.0967833,
    0.1290333,
    1.1613,
    0.19355,
    1.2258167,
    0.2580667,
    1.2903333,
    0.3225833,
    1.35485,
    0.3871,
    1.4193667,
    0.4516167,
    1.4838833,
    0.5161333,
    1.5484,
    0.58065,
    1.6129167,
    0.6451667,
    1.6774333,
    0.7096833,
    1.74195,
    0.7742,
    1.8064667,
    0.8387167,
    1.8709833,
    0.9032333,
    1.9355,
    0.96775,
]

SOURCES = [
    (
        ROOT
        / "Data/BIDS_FINAL_UPGRADE_3SESSIONS_NOT_INCLUDED_MOVED_20260522/sub-t0009/ses-01/func/sub-t0009_ses-01_acq-srcses07_task-rest_bold",
        BIDS_ROOT / "sub-t0009/ses-01/func/sub-t0009_ses-01_acq-srcses07_task-rest_bold",
        "restored_from_not_included_moved",
    ),
    (
        ROOT
        / "Data/BIDS_FINAL_UPGRADE_3SESSIONS_NOT_INCLUDED_MOVED_20260522/sub-t0175/ses-01/func/sub-t0175_ses-01_acq-srcses08_task-rest_bold",
        BIDS_ROOT / "sub-t0175/ses-01/func/sub-t0175_ses-01_acq-srcses08_task-rest_bold",
        "restored_from_not_included_moved",
    ),
    (
        ROOT / "Data/BIDS_FINAL/sub-t0271/ses-06/func/sub-t0271_ses-06_task-rest_bold",
        BIDS_ROOT / "sub-t0271/ses-01/func/sub-t0271_ses-01_acq-srcses06_task-rest_bold",
        "restored_from_bids_final_with_acq_srcses06",
    ),
    (
        ROOT / "Data/BIDS_FINAL/sub-t0353/ses-08/func/sub-t0353_ses-08_task-rest_bold",
        BIDS_ROOT / "sub-t0353/ses-01/func/sub-t0353_ses-01_acq-srcses08_task-rest_bold",
        "restored_from_bids_final_with_acq_srcses08",
    ),
]


def enrich_rest_json(path: Path) -> None:
    data = json.load(path.open())
    data["TaskName"] = "rest"
    data["TaskDescription"] = REST_DESCRIPTION
    data["Instructions"] = REST_INSTRUCTIONS
    data["RepetitionTime"] = 2.0
    data["PhaseEncodingDirection"] = "j-"
    data["SliceTiming"] = SLICE_TIMING
    data["FlipAngle"] = 80.0
    with path.open("w") as f:
        json.dump(data, f, indent=4)
        f.write("\n")


def main() -> None:
    rows: list[dict[str, str]] = []
    for src_stem, dst_stem, note in SOURCES:
        for suffix in [".nii.gz", ".json"]:
            src = Path(f"{src_stem}{suffix}")
            dst = Path(f"{dst_stem}{suffix}")
            dst.parent.mkdir(parents=True, exist_ok=True)
            status = "COPIED"
            detail = note
            if not src.exists():
                status = "MISSING"
                detail = "source_missing"
            elif dst.exists():
                status = "SKIPPED"
                detail = "destination_exists"
            else:
                shutil.copy2(src, dst)
                if suffix == ".json":
                    enrich_rest_json(dst)
            rows.append(
                {
                    "source_path": str(src),
                    "destination_path": str(dst),
                    "status": status,
                    "note": detail,
                }
            )

    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    with MANIFEST.open("w", newline="") as f:
        writer = csv.DictWriter(f, delimiter="\t", fieldnames=["source_path", "destination_path", "status", "note"])
        writer.writeheader()
        writer.writerows(rows)

    print(f"Files considered: {len(rows)}")
    print(f"Copied: {sum(row['status'] == 'COPIED' for row in rows)}")
    print(f"Skipped: {sum(row['status'] == 'SKIPPED' for row in rows)}")
    print(f"Missing: {sum(row['status'] == 'MISSING' for row in rows)}")
    print(f"Manifest: {MANIFEST}")


if __name__ == "__main__":
    main()
