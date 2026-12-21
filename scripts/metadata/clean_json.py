#!/usr/bin/env python3
import argparse
import csv
import json
from pathlib import Path


def load_participants(participants_tsv: Path):
    """
    Load participant_id -> group mapping from participants.tsv.

    Accepts either 'group' or 'geoup' as column name.
    """
    mapping = {}

    with participants_tsv.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f, delimiter="\t")

        if reader.fieldnames is None:
            raise ValueError("participants.tsv appears to be empty.")

        columns = reader.fieldnames

        if "participant_id" not in columns:
            raise ValueError("Missing required column: participant_id")

        if "group" in columns:
            group_col = "group"
        elif "geoup" in columns:
            group_col = "geoup"
            print("Warning: using column 'geoup'. Did you mean 'group'?")
        else:
            raise ValueError("Missing required column: group")

        for row in reader:
            participant_id = row["participant_id"].strip()
            group_value = row[group_col].strip()

            if participant_id:
                mapping[participant_id] = group_value

    return mapping


def update_json_file(json_path: Path, group_value: str):
    """
    Update ImageComments/imagecomment field in a JSON file.

    If group_value is n/a, removes ImageComments-like fields.
    Otherwise sets ImageComments to the group value.
    """
    with json_path.open("r", encoding="utf-8") as f:
        data = json.load(f)

    modified = False

    # Remove possible existing variants to avoid duplicates/inconsistency.
    possible_keys = [
        "ImageComments",
        "imagecomment",
        "ImageComment",
        "imagecomments"
    ]

    if group_value.lower() in {"n/a", "na", "nan", ""}:
        for key in possible_keys:
            if key in data:
                del data[key]
                modified = True
    else:
        for key in possible_keys:
            if key in data and key != "ImageComments":
                del data[key]
                modified = True

        if data.get("ImageComments") != group_value:
            data["ImageComments"] = group_value
            modified = True

    if modified:
        with json_path.open("w", encoding="utf-8") as f:
            json.dump(data, f, indent=4, ensure_ascii=False)
            f.write("\n")

    return modified


def main():
    parser = argparse.ArgumentParser(
        description="Update ImageComments in BIDS JSON files from participants.tsv."
    )
    parser.add_argument(
        "bids_root",
        type=Path,
        help="Path to the root of the BIDS dataset."
    )
    parser.add_argument(
        "--participants",
        type=Path,
        default=None,
        help="Path to participants.tsv. Default: <bids_root>/participants.tsv"
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be modified without writing files."
    )

    args = parser.parse_args()

    bids_root = args.bids_root.resolve()
    participants_tsv = args.participants or bids_root / "participants.tsv"

    if not bids_root.exists():
        raise FileNotFoundError(f"BIDS root does not exist: {bids_root}")

    if not participants_tsv.exists():
        raise FileNotFoundError(f"participants.tsv not found: {participants_tsv}")

    participant_groups = load_participants(participants_tsv)

    total_seen = 0
    total_modified = 0
    missing_participant = 0

    for json_path in bids_root.glob("sub-*/**/*.json"):
        total_seen += 1

        subject_id = json_path.parts[[p.startswith("sub-") for p in json_path.parts].index(True)]

        if subject_id not in participant_groups:
            print(f"[SKIP] No participant entry for {subject_id}: {json_path}")
            missing_participant += 1
            continue

        group_value = participant_groups[subject_id]

        if args.dry_run:
            action = "remove ImageComments" if group_value.lower() in {"n/a", "na", "nan", ""} else f"set ImageComments={group_value}"
            print(f"[DRY-RUN] {json_path} -> {action}")
            continue

        modified = update_json_file(json_path, group_value)

        if modified:
            print(f"[UPDATED] {json_path}")
            total_modified += 1

    print("\nDone.")
    print(f"JSON files scanned: {total_seen}")
    print(f"JSON files modified: {total_modified}")
    print(f"Files skipped because participant was missing from TSV: {missing_participant}")


if __name__ == "__main__":
    main()