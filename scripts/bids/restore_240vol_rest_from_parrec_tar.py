#!/usr/bin/env python3
"""Restore true 240-volume rest scans from BILGIN PAR/REC tar archives."""

from __future__ import annotations

import csv
import json
import shutil
import tarfile
import tempfile
from pathlib import Path

import nibabel as nib


ROOT = Path(__file__).resolve().parents[2]
BIDS_ROOT = ROOT / "Data" / "BIDS_FINAL_UPGRADE_3SESSIONS"
TAR_ROOT = ROOT / "Data" / "Data_raw_BILGIN_tar"
OUT_ROOT = ROOT / "Data" / "BIDS_FINAL_UPGRADE_3SESSIONS_REST_FROM_PARREC_20260526"
MANIFEST = OUT_ROOT / "restored_240vol_rest_from_parrec_manifest.tsv"

SUBJECTS = [
    "t0126",
    "t0349",
    "t0374",
    "t0415",
    "t0465",
    "t0467",
    "t0479",
    "t0480",
    "t0481",
    "t0500",
    "t0604",
    "t0605",
    "t0642",
    "t0723",
]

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


def parse_general_info(par_text: str) -> dict[str, str]:
    wanted = {
        "Patient name": "patient_name",
        "Examination name": "exam_name",
        "Protocol name": "protocol_name",
        "Examination date/time": "exam_datetime",
        "Series Type": "series_type",
        "Acquisition nr": "acquisition_number",
        "Reconstruction nr": "reconstruction_number",
        "Scan Duration [sec]": "scan_duration",
        "Max. number of slices/locations": "max_slices",
        "Max. number of dynamics": "max_dynamics",
        "Patient position": "patient_position",
        "Technique": "technique",
        "Repetition time [ms]": "tr_ms",
    }
    info: dict[str, str] = {}
    for line in par_text.splitlines():
        if ":" not in line:
            continue
        for label, key in wanted.items():
            if label in line:
                info[key] = line.split(":", 1)[1].strip()
    return info


def clean_protocol(value: str) -> str:
    return value.replace(" ", "")


def as_int(value: str | None) -> int | None:
    if not value:
        return None
    try:
        return int(float(value.split()[0]))
    except ValueError:
        return None


def as_float(value: str | None) -> float | None:
    if not value:
        return None
    try:
        return float(value.split()[0])
    except ValueError:
        return None


def candidate_rows() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for subject in SUBJECTS:
        for tar_path in sorted(TAR_ROOT.glob(f"{subject}_*.tar.gz")):
            with tarfile.open(tar_path, "r:gz") as archive:
                names = archive.getnames()
                rec_basenames = {Path(name).name.lower()[:-4] for name in names if name.lower().endswith(".rec")}
                for par_name in names:
                    if not par_name.lower().endswith(".par"):
                        continue
                    par_file = archive.extractfile(par_name)
                    if par_file is None:
                        continue
                    par_text = par_file.read(20000).decode("latin-1", "replace")
                    info = parse_general_info(par_text)
                    par_base = Path(par_name).name[:-4]
                    has_rec = par_base.lower() in rec_basenames
                    protocol = info.get("protocol_name", "")
                    dynamics = as_int(info.get("max_dynamics"))
                    tr_ms = as_float(info.get("tr_ms"))
                    is_true_rest = "repos" in protocol.lower() and dynamics == 240 and tr_ms == 2000.0
                    if is_true_rest or "repos" in protocol.lower() or dynamics == 240:
                        rows.append(
                            {
                                "subject": subject,
                                "tar_path": str(tar_path),
                                "par_member": par_name,
                                "par_base": par_base,
                                "has_rec": str(has_rec),
                                "protocol_name": protocol,
                                "max_dynamics": "" if dynamics is None else str(dynamics),
                                "tr_ms": "" if tr_ms is None else str(tr_ms),
                                "scan_duration": info.get("scan_duration", ""),
                                "exam_datetime": info.get("exam_datetime", ""),
                                "status": "candidate",
                                "destination_stem": "",
                                "note": "",
                            }
                        )
    return rows


def extract_pair(tar_path: Path, par_member: str, workdir: Path) -> Path:
    with tarfile.open(tar_path, "r:gz") as archive:
        names_by_base = {Path(name).name.lower(): name for name in archive.getnames()}
        par_base = Path(par_member).name[:-4]
        rec_member = names_by_base[f"{par_base.lower()}.rec"]
        par_out = workdir / f"{par_base}.PAR"
        rec_out = workdir / f"{par_base}.REC"
        for member, out_path in [(par_member, par_out), (rec_member, rec_out)]:
            src = archive.extractfile(member)
            if src is None:
                raise FileNotFoundError(member)
            with out_path.open("wb") as dst:
                shutil.copyfileobj(src, dst)
    return par_out


def metadata_from_image(img: nib.spatialimages.SpatialImage, row: dict[str, str]) -> dict[str, object]:
    general = getattr(img.header, "general_info", {})
    zooms = img.header.get_zooms()
    echo_time = None
    flip_angle = None
    try:
        image_defs = img.header.image_defs
        if len(image_defs):
            echo_time = float(image_defs["echo_time"][0]) / 1000.0
            flip_angle = float(image_defs["image_flip_angle"][0])
    except Exception:
        pass

    metadata: dict[str, object] = {
        "Manufacturer": "Philips",
        "PatientPosition": "HFS",
        "SeriesDescription": str(general.get("series_type", "ImageMRSERIES")).replace(" ", ""),
        "ProtocolName": clean_protocol(row["protocol_name"]),
        "AcquisitionNumber": as_int(row.get("par_base", "").rsplit("_", 2)[-2]) or as_int(str(general.get("acq_nr", ""))),
        "ReconstructionNumber": as_int(str(general.get("recon_nr", ""))),
        "ConversionSoftware": "nibabel",
        "ConversionSoftwareVersion": nib.__version__,
        "SourcePARRECArchive": row["tar_path"],
        "SourcePARRECBase": row["par_base"],
        "TaskName": "rest",
        "TaskDescription": REST_DESCRIPTION,
        "Instructions": REST_INSTRUCTIONS,
        "RepetitionTime": 2.0,
        "PhaseEncodingDirection": "j-",
        "SliceTiming": SLICE_TIMING,
        "NumberOfVolumesDiscardedByScanner": 0,
        "NumberOfVolumesDiscardedByUser": 0,
    }
    if echo_time is not None:
        metadata["EchoTime"] = round(echo_time, 6)
    if flip_angle is not None:
        metadata["FlipAngle"] = flip_angle
    if len(zooms) >= 4:
        metadata["RepetitionTime"] = round(float(zooms[3]), 6)
    return {key: value for key, value in metadata.items() if value is not None}


def restore(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    restored: list[dict[str, str]] = []
    selected_subjects: set[str] = set()
    for row in rows:
        is_selected = (
            row["has_rec"] == "True"
            and "repos" in row["protocol_name"].lower()
            and row["max_dynamics"] == "240"
            and row["tr_ms"] == "2000.0"
        )
        if not is_selected:
            row["status"] = "not_rest_240_complete"
            row["note"] = "not selected for restore"
            restored.append(row)
            continue
        subject = row["subject"]
        if subject in selected_subjects:
            row["status"] = "skipped_extra_candidate"
            row["note"] = "another 240-volume rest was already selected for this subject"
            restored.append(row)
            continue
        selected_subjects.add(subject)

        bids_subject = f"sub-{subject}"
        dst_stem = BIDS_ROOT / bids_subject / "ses-01" / "func" / f"{bids_subject}_ses-01_task-rest_bold"
        row["destination_stem"] = str(dst_stem)
        nii_path = Path(f"{dst_stem}.nii.gz")
        json_path = Path(f"{dst_stem}.json")
        if nii_path.exists() or json_path.exists():
            row["status"] = "skipped_destination_exists"
            row["note"] = "destination already exists"
            restored.append(row)
            continue

        with tempfile.TemporaryDirectory(prefix=f"bibi_{subject}_rest_", dir="/tmp") as tmp:
            par_path = extract_pair(Path(row["tar_path"]), row["par_member"], Path(tmp))
            try:
                img = nib.load(str(par_path))
            except Exception as exc:
                row["status"] = "skipped_parrec_read_error"
                row["note"] = str(exc).replace("\n", " ")
                restored.append(row)
                continue
            if len(img.shape) < 4 or img.shape[3] != 240:
                row["status"] = "skipped_shape_not_240"
                row["note"] = f"converted shape is {img.shape}"
                restored.append(row)
                continue
            nii_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                nib.save(img, str(nii_path))
            except Exception as exc:
                row["status"] = "skipped_nifti_write_error"
                row["note"] = str(exc).replace("\n", " ")
                if nii_path.exists():
                    nii_path.unlink()
                restored.append(row)
                continue
            metadata = metadata_from_image(img, row)
            with json_path.open("w") as f:
                json.dump(metadata, f, indent=4)
                f.write("\n")
            row["status"] = "restored"
            row["note"] = f"shape={img.shape}"
            restored.append(row)
    return restored


def main() -> None:
    OUT_ROOT.mkdir(parents=True, exist_ok=True)
    rows = restore(candidate_rows())
    fieldnames = [
        "subject",
        "tar_path",
        "par_member",
        "par_base",
        "has_rec",
        "protocol_name",
        "max_dynamics",
        "tr_ms",
        "scan_duration",
        "exam_datetime",
        "status",
        "destination_stem",
        "note",
    ]
    with MANIFEST.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, delimiter="\t")
        writer.writeheader()
        writer.writerows(rows)

    print(f"Candidate rows: {len(rows)}")
    print(f"Restored: {sum(row['status'] == 'restored' for row in rows)}")
    print(f"Skipped existing: {sum(row['status'] == 'skipped_destination_exists' for row in rows)}")
    print(f"Manifest: {MANIFEST}")


if __name__ == "__main__":
    main()
