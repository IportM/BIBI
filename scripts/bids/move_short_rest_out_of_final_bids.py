#!/usr/bin/env python3
"""Move 300 s task-rest scans out of the final BIDS tree."""

from __future__ import annotations

import csv
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BIDS_ROOT = ROOT / "Data" / "BIDS_FINAL_UPGRADE_3SESSIONS"
AUDIT = ROOT / "scripts" / "events_preview" / "final_rest_duration_audit.csv"
QUARANTINE_ROOT = ROOT / "Data" / "BIDS_FINAL_UPGRADE_3SESSIONS_SHORT_REST_MOVED_20260526"
MANIFEST = QUARANTINE_ROOT / "moved_short_rest_manifest.tsv"


def main() -> None:
    with AUDIT.open(newline="") as f:
        rows = list(csv.DictReader(f))

    targets: list[Path] = []
    for row in rows:
        if row["status"] == "review" and "rest_duration_unexpected" in row["issues"]:
            bold = Path(row["bold"])
            targets.extend([bold, Path(row["json"])])

    moved_rows: list[dict[str, str]] = []
    for src in targets:
        rel = src.relative_to(BIDS_ROOT)
        dst = QUARANTINE_ROOT / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        status = "MOVED"
        note = ""
        if not src.exists():
            status = "MISSING"
            note = "source_missing"
        elif dst.exists():
            status = "SKIPPED"
            note = "destination_exists"
        else:
            shutil.move(str(src), str(dst))
        moved_rows.append(
            {
                "source_relative_path": str(rel),
                "destination_path": str(dst),
                "status": status,
                "note": note,
            }
        )

    QUARANTINE_ROOT.mkdir(parents=True, exist_ok=True)
    with MANIFEST.open("w", newline="") as f:
        writer = csv.DictWriter(
            f,
            delimiter="\t",
            fieldnames=["source_relative_path", "destination_path", "status", "note"],
        )
        writer.writeheader()
        writer.writerows(moved_rows)

    print(f"Short rest sidecars/files scanned: {len(targets)}")
    print(f"Moved: {sum(row['status'] == 'MOVED' for row in moved_rows)}")
    print(f"Skipped: {sum(row['status'] == 'SKIPPED' for row in moved_rows)}")
    print(f"Missing: {sum(row['status'] == 'MISSING' for row in moved_rows)}")
    print(f"Manifest: {MANIFEST}")


if __name__ == "__main__":
    main()
