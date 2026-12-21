#!/usr/bin/env python3
"""Install detailed TDAT-derived events into the final BIDS tree."""

from __future__ import annotations

import csv
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BIDS_ROOT = ROOT / "Data" / "BIDS_FINAL_UPGRADE_3SESSIONS"
PREVIEW_ROOT = ROOT / "scripts" / "events_preview"
REPORT = PREVIEW_ROOT / "detailed_events_install_report.csv"

TASK_DIRS = {
    "production2": PREVIEW_ROOT / "production2_events",
    "comprehension2": PREVIEW_ROOT / "comprehension2_events",
    "lecture2": PREVIEW_ROOT / "lecture2_events",
    "rimesem2": PREVIEW_ROOT / "rimesem2_events",
    "MVT2": PREVIEW_ROOT / "mvt2_events",
    "ebissecL3": PREVIEW_ROOT / "ebissecL3_events",
    "compcal5": PREVIEW_ROOT / "compcal5_events",
    "romain": PREVIEW_ROOT / "romain_events",
}


def destination_for(source_tsv: Path) -> tuple[Path, Path]:
    subject = source_tsv.parent.name
    stem = source_tsv.name.removesuffix("_events.tsv")
    destination_dir = BIDS_ROOT / subject / stem.split("_", 2)[1] / "func"
    return destination_dir / source_tsv.name, destination_dir / f"{stem}_events.json"


def main() -> None:
    rows: list[dict[str, str]] = []
    for task, source_dir in TASK_DIRS.items():
        for source_tsv in sorted(source_dir.glob("sub-*/*_events.tsv")):
            source_json = source_tsv.with_suffix(".json")
            dest_tsv, dest_json = destination_for(source_tsv)
            bold = dest_tsv.with_name(dest_tsv.name.replace("_events.tsv", "_bold.nii.gz"))
            status = "installed"
            note = ""
            if not bold.exists():
                status = "skipped_missing_bold"
                note = "no matching BOLD in final BIDS"
            elif not source_json.exists():
                status = "skipped_missing_source_json"
                note = "source sidecar missing"
            else:
                dest_tsv.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(source_tsv, dest_tsv)
                shutil.copy2(source_json, dest_json)
            rows.append(
                {
                    "task": task,
                    "source_tsv": str(source_tsv),
                    "destination_tsv": str(dest_tsv),
                    "status": status,
                    "note": note,
                }
            )

    REPORT.parent.mkdir(parents=True, exist_ok=True)
    with REPORT.open("w", newline="") as f:
        fieldnames = ["task", "source_tsv", "destination_tsv", "status", "note"]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Sources considered: {len(rows)}")
    print(f"Installed: {sum(row['status'] == 'installed' for row in rows)}")
    print(f"Skipped missing BOLD: {sum(row['status'] == 'skipped_missing_bold' for row in rows)}")
    print(f"Skipped missing JSON: {sum(row['status'] == 'skipped_missing_source_json' for row in rows)}")
    print(f"Report: {REPORT}")


if __name__ == "__main__":
    main()
