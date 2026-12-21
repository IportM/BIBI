#!/usr/bin/env python3
"""Move anat T2starw files out of the final BIDS tree and write a manifest."""

from __future__ import annotations

import csv
import shutil
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
BIDS_ROOT = ROOT / "Data" / "BIDS_FINAL_UPGRADE_3SESSIONS"
QUARANTINE_ROOT = ROOT / "Data" / "BIDS_FINAL_UPGRADE_3SESSIONS_T2STARW_MOVED_20260526"
MANIFEST = QUARANTINE_ROOT / "moved_anat_t2starw_manifest.tsv"


def main() -> None:
    files = sorted(BIDS_ROOT.glob("sub-*/ses-*/anat/*_T2starw.*"))
    QUARANTINE_ROOT.mkdir(parents=True, exist_ok=True)

    rows: list[dict[str, str]] = []
    for src in files:
        rel = src.relative_to(BIDS_ROOT)
        dst = QUARANTINE_ROOT / rel
        dst.parent.mkdir(parents=True, exist_ok=True)

        status = "MOVED"
        note = ""
        if dst.exists():
            status = "SKIPPED"
            note = "destination_exists"
        else:
            shutil.move(str(src), str(dst))

        rows.append(
            {
                "source_relative_path": str(rel),
                "destination_path": str(dst),
                "status": status,
                "note": note,
            }
        )

    with MANIFEST.open("w", newline="") as f:
        writer = csv.DictWriter(
            f,
            delimiter="\t",
            fieldnames=["source_relative_path", "destination_path", "status", "note"],
        )
        writer.writeheader()
        writer.writerows(rows)

    print(f"Scanned T2starw files: {len(files)}")
    print(f"Moved: {sum(row['status'] == 'MOVED' for row in rows)}")
    print(f"Skipped: {sum(row['status'] == 'SKIPPED' for row in rows)}")
    print(f"Manifest: {MANIFEST}")


if __name__ == "__main__":
    main()
