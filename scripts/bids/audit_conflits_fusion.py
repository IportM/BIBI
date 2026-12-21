#!/usr/bin/env python3
import argparse
import csv
import hashlib
import json
import re
from pathlib import Path


BIDS_DIR = Path("Data/BIDS_FINAL_UPGRADE")
LOG_FILE = Path("fusion_sessions_final_upgrade.log")
CONFLICTS_CSV = Path("audit_conflits_fusion.csv")
MOVES_CSV = Path("liste_deplacements_fusion.csv")

JSON_KEYS = [
    "TaskName",
    "SeriesDescription",
    "ProtocolName",
    "ImageComments",
    "AcquisitionTime",
    "SeriesNumber",
    "RepetitionTime",
    "EchoTime",
    "Manufacturer",
    "ScanningSequence",
    "SequenceVariant",
]


ACTION_RE = re.compile(r"\[(.*?)\] (ses-[^ ]+) -> (ses-[^ ]+) \(([^)]+)\)")
DEST_RE = re.compile(r"BIDS_FINAL_UPGRADE/(sub-[^/]+)/(.+)$")
MOVE_RE = re.compile(r"\s+(sub-[^/]+/.+?) -> ([^ ]+)$")


def sha256(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def file_info(path):
    if not path.exists():
        return {
            "exists": False,
            "size": "",
            "sha256": "",
            "nifti_shape": "",
            "nifti_zooms": "",
        }

    info = {
        "exists": True,
        "size": path.stat().st_size,
        "sha256": sha256(path),
        "nifti_shape": "",
        "nifti_zooms": "",
    }

    if path.name.endswith(".nii") or path.name.endswith(".nii.gz"):
        try:
            import nibabel as nib

            img = nib.load(str(path))
            info["nifti_shape"] = "x".join(str(x) for x in img.shape)
            info["nifti_zooms"] = "x".join(str(round(float(x), 6)) for x in img.header.get_zooms())
        except Exception as exc:
            info["nifti_shape"] = f"ERREUR: {exc}"

    return info


def read_json(path):
    if not path.exists() or path.suffix != ".json":
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def json_key_diff(src_path, dst_path):
    src = read_json(src_path)
    dst = read_json(dst_path)
    if src is None or dst is None:
        return ""

    diffs = []
    for key in JSON_KEYS:
        src_value = src.get(key)
        dst_value = dst.get(key)
        if src_value != dst_value:
            diffs.append(f"{key}: source={src_value!r} | dest={dst_value!r}")
    return " ; ".join(diffs)


def modality_from_dest(dest_rel):
    parts = Path(dest_rel).parts
    if len(parts) >= 2:
        return parts[1]
    return ""


def source_path_for(subject, src_ses, dest_rel, src_file):
    modality = modality_from_dest(dest_rel)
    return BIDS_DIR / subject / src_ses / modality / src_file


def parse_log(log_path):
    last_action = None
    actions = []
    conflicts = []

    for line in log_path.read_text(encoding="utf-8").splitlines():
        if " - INFO -    [" in line and " -> " in line and "(" in line:
            match = ACTION_RE.search(line)
            if match:
                kind, src_ses, dst_ses, src_file = match.groups()
                subject = src_file.split("_", 1)[0]
                last_action = {
                    "subject": subject,
                    "kind": kind,
                    "source_session": src_ses,
                    "target_session": dst_ses,
                    "source_file": src_file,
                    "source_path": "",
                    "dest_path": "",
                    "status": "already_ok" if src_ses == dst_ses else "planned",
                }
                actions.append(last_action)

        elif " - INFO -       " in line and " -> " in line and last_action:
            match = MOVE_RE.search(line.split(" - INFO - ", 1)[1])
            if match:
                src_rel, dest_name = match.groups()
                src_path = BIDS_DIR / src_rel
                dest_path = (
                    BIDS_DIR
                    / last_action["subject"]
                    / last_action["target_session"]
                    / src_path.parent.name
                    / dest_name
                )
                last_action["source_path"] = str(src_path)
                last_action["dest_path"] = str(dest_path)

        elif "[CONFLIT]" in line and last_action:
            match = DEST_RE.search(line)
            if not match:
                continue
            subject, dest_rel = match.groups()
            src_path = source_path_for(
                subject=subject,
                src_ses=last_action["source_session"],
                dest_rel=dest_rel,
                src_file=last_action["source_file"],
            )
            dest_path = BIDS_DIR / subject / dest_rel

            last_action["status"] = "conflict"
            last_action["source_path"] = str(src_path)
            last_action["dest_path"] = str(dest_path)
            conflicts.append((last_action.copy(), src_path, dest_path))

    return actions, conflicts


def write_moves_csv(actions, output_path):
    fieldnames = [
        "subject",
        "kind",
        "source_session",
        "target_session",
        "source_file",
        "source_path",
        "dest_path",
        "status",
    ]
    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(actions)


def write_conflicts_csv(conflicts, output_path):
    fieldnames = [
        "subject",
        "kind",
        "source_session",
        "target_session",
        "source_file",
        "source_path",
        "dest_path",
        "source_exists",
        "dest_exists",
        "source_size",
        "dest_size",
        "same_size",
        "source_sha256",
        "dest_sha256",
        "same_sha256",
        "source_nifti_shape",
        "dest_nifti_shape",
        "same_nifti_shape",
        "source_nifti_zooms",
        "dest_nifti_zooms",
        "same_nifti_zooms",
        "json_key_differences",
        "decision_hint",
    ]

    rows = []
    for action, src_path, dest_path in conflicts:
        src = file_info(src_path)
        dst = file_info(dest_path)

        same_sha = bool(src["sha256"] and src["sha256"] == dst["sha256"])
        same_size = bool(src["size"] != "" and src["size"] == dst["size"])
        same_shape = bool(src["nifti_shape"] and src["nifti_shape"] == dst["nifti_shape"])
        same_zooms = bool(src["nifti_zooms"] and src["nifti_zooms"] == dst["nifti_zooms"])
        json_diffs = json_key_diff(src_path, dest_path)

        if same_sha:
            hint = "vrai doublon exact: source et destination identiques"
        elif src_path.suffix == ".json" and not json_diffs:
            hint = "JSON similaires sur les cles principales, mais hash different"
        elif src["nifti_shape"] and same_shape and same_zooms:
            hint = "meme geometrie NIfTI, verifier acquisition/protocole JSON"
        else:
            hint = "probablement pas un doublon exact"

        rows.append(
            {
                "subject": action["subject"],
                "kind": action["kind"],
                "source_session": action["source_session"],
                "target_session": action["target_session"],
                "source_file": action["source_file"],
                "source_path": str(src_path),
                "dest_path": str(dest_path),
                "source_exists": src["exists"],
                "dest_exists": dst["exists"],
                "source_size": src["size"],
                "dest_size": dst["size"],
                "same_size": same_size,
                "source_sha256": src["sha256"],
                "dest_sha256": dst["sha256"],
                "same_sha256": same_sha,
                "source_nifti_shape": src["nifti_shape"],
                "dest_nifti_shape": dst["nifti_shape"],
                "same_nifti_shape": same_shape,
                "source_nifti_zooms": src["nifti_zooms"],
                "dest_nifti_zooms": dst["nifti_zooms"],
                "same_nifti_zooms": same_zooms,
                "json_key_differences": json_diffs,
                "decision_hint": hint,
            }
        )

    with output_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    return rows


def parse_args():
    parser = argparse.ArgumentParser(
        description="Audite les conflits de fusion de sessions a partir du log dry-run."
    )
    parser.add_argument("--log", type=Path, default=LOG_FILE)
    parser.add_argument("--conflicts-csv", type=Path, default=CONFLICTS_CSV)
    parser.add_argument("--moves-csv", type=Path, default=MOVES_CSV)
    return parser.parse_args()


def main():
    args = parse_args()
    actions, conflicts = parse_log(args.log)
    write_moves_csv(actions, args.moves_csv)
    rows = write_conflicts_csv(conflicts, args.conflicts_csv)

    exact = sum(1 for row in rows if row["same_sha256"])
    print(f"Actions parsees: {len(actions)}")
    print(f"Conflits audites: {len(rows)}")
    print(f"Vrais doublons exacts hash-identiques: {exact}")
    print(f"CSV conflits: {args.conflicts_csv}")
    print(f"CSV deplacements: {args.moves_csv}")


if __name__ == "__main__":
    main()
