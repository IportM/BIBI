#!/usr/bin/env python3
import argparse
import csv
import hashlib
import json
import logging
import re
import shutil
from pathlib import Path

import openpyxl


ROOT = Path(__file__).resolve().parents[2]
SOURCE_BIDS = ROOT / "Data/BIDS_FINAL_UPGRADE"
OUTPUT_BIDS = ROOT / "Data/BIDS_FINAL_UPGRADE_3SESSIONS"
EXCEL_FILE = ROOT / "resultat_patients_filtre_clean_MAJ.xlsx"

TARGET_BASE = "ses-01"
TARGET_BOLD1 = "ses-02"
TARGET_BOLD2 = "ses-03"

COL_CODE_PATIENT = "Code Patient"
COL_SESSION_BOLD1 = "SESSION_BOLD1"
COL_SESSION_BOLD2 = "SESSION_BOLD2"

EXTRA_BOLD1_SESSIONS = {
    "sub-t0550": {"ses-07"},
}

LOG_FILE = "build_bids_3sessions_copy.log"
REPORT_CSV = ROOT / "rapport_build_bids_3sessions.csv"


def setup_logger():
    logger = logging.getLogger("BuildBids3Sessions")
    logger.setLevel(logging.INFO)
    if logger.hasHandlers():
        logger.handlers.clear()

    formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s", datefmt="%H:%M:%S")
    fh = logging.FileHandler(LOG_FILE, mode="w", encoding="utf-8")
    fh.setFormatter(formatter)
    ch = logging.StreamHandler()
    ch.setFormatter(formatter)
    logger.addHandler(fh)
    logger.addHandler(ch)
    return logger


def normalize_subject(value):
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    return text if text.startswith("sub-") else f"sub-{text}"


def normalize_session(value):
    if value is None:
        return None
    text = str(value).strip()
    if not text or text.lower() in {"n/a", "nan", "none"}:
        return None
    return text if text.startswith("ses-") else f"ses-{text}"


def load_mapping(excel_path):
    wb = openpyxl.load_workbook(excel_path, read_only=True, data_only=True)
    ws = wb.active
    headers = {
        str(cell.value).strip(): idx
        for idx, cell in enumerate(next(ws.iter_rows(min_row=1, max_row=1)))
        if cell.value
    }
    missing = [c for c in [COL_CODE_PATIENT, COL_SESSION_BOLD1, COL_SESSION_BOLD2] if c not in headers]
    if missing:
        raise ValueError(f"Colonnes manquantes dans l'Excel: {', '.join(missing)}")

    mapping = {}
    for row in ws.iter_rows(min_row=2, values_only=True):
        subject = normalize_subject(row[headers[COL_CODE_PATIENT]])
        if not subject:
            continue
        mapping[subject] = {
            "bold1": normalize_session(row[headers[COL_SESSION_BOLD1]]),
            "bold2": normalize_session(row[headers[COL_SESSION_BOLD2]]),
        }
    return mapping


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def is_rest_file(path):
    lower = path.name.lower()
    if "task-rest" in lower or "task-repos" in lower:
        return True
    if path.suffix == ".json":
        data = read_json(path)
        if isinstance(data, dict):
            comment = str(data.get("ImageComments", "")).lower().strip()
            task_name = str(data.get("TaskName", "")).lower().strip()
            return comment.startswith(("rest", "repos")) or task_name in {"rest", "repos"}
    return False


def classify(file_path, source_session, subject_mapping):
    modality = file_path.parent.name
    bold1 = subject_mapping.get("bold1")
    bold2 = subject_mapping.get("bold2")
    extra_bold1 = subject_mapping.get("extra_bold1", set())

    if modality == "dwi":
        return TARGET_BASE, "dwi base"

    if modality == "func" and is_rest_file(file_path):
        return TARGET_BASE, "func rest base"

    if source_session == bold1 or source_session in extra_bold1:
        return TARGET_BOLD1, f"{modality} suit SESSION_BOLD1"

    if source_session == bold2:
        return TARGET_BOLD2, f"{modality} suit SESSION_BOLD2"

    if modality == "anat":
        return TARGET_BASE, "anat base"

    return TARGET_BASE, "fallback base"


def replace_session_refs(value, old_session, new_session):
    if isinstance(value, str):
        return value.replace(old_session, new_session)
    if isinstance(value, list):
        return [replace_session_refs(v, old_session, new_session) for v in value]
    if isinstance(value, dict):
        return {k: replace_session_refs(v, old_session, new_session) for k, v in value.items()}
    return value


SESSION_ENTITY_RE = re.compile(r"ses-[A-Za-z0-9]+")


def rename_session_entities(name, new_session):
    return SESSION_ENTITY_RE.sub(new_session, name)


def add_source_session_acq(name, source_session):
    label = source_session.replace("ses-", "srcses")
    if "_acq-" in name:
        return re.sub(r"_acq-([A-Za-z0-9]+)", rf"_acq-\1{label}", name, count=1)
    return re.sub(r"(_ses-[A-Za-z0-9]+)", rf"\1_acq-{label}", name, count=1)


def unique_dest_path(src_path, dest_path, planned_dest_paths, source_session, logger):
    key = str(dest_path)
    if key not in planned_dest_paths and not dest_path.exists():
        planned_dest_paths.add(key)
        return dest_path

    candidate = dest_path.with_name(add_source_session_acq(dest_path.name, source_session))
    stem = candidate.name
    index = 2
    while str(candidate) in planned_dest_paths or candidate.exists():
        candidate = dest_path.with_name(add_source_session_acq(dest_path.name, f"{source_session}dup{index}"))
        index += 1

    planned_dest_paths.add(str(candidate))
    logger.info("Destination deja planifiee/existante, conservation avec renommage: %s -> %s", src_path, candidate)
    return candidate


def transformed_json_bytes(src_path, old_session, new_session, dest_name):
    data = read_json(src_path)
    if data is None:
        return src_path.read_bytes()
    data = replace_session_refs(data, old_session, new_session)
    data = replace_session_refs(data, src_path.name, dest_name)
    return (json.dumps(data, indent=4, ensure_ascii=False) + "\n").encode("utf-8")


def file_hash(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def bytes_hash(data):
    return hashlib.sha256(data).hexdigest()


def copy_or_plan(src_path, dest_path, source_session, target_session, dry_run, logger):
    if src_path.suffix == ".json" and source_session != target_session:
        data = transformed_json_bytes(src_path, source_session, target_session, dest_path.name)
        new_hash = bytes_hash(data)
        if dest_path.exists() and file_hash(dest_path) == new_hash:
            return "duplicate_identical"
        if dest_path.exists():
            logger.error("CONFLIT destination existe deja: %s", dest_path)
            return "conflict"
        if not dry_run:
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            dest_path.write_bytes(data)
        return "planned" if dry_run else "copied"

    if dest_path.exists() and file_hash(src_path) == file_hash(dest_path):
        return "duplicate_identical"
    if dest_path.exists():
        logger.error("CONFLIT destination existe deja: %s", dest_path)
        return "conflict"

    if not dry_run:
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src_path, dest_path)
    return "planned" if dry_run else "copied"


def copy_root_files(source_dir, output_dir, dry_run, logger):
    for item in source_dir.iterdir():
        if item.name.startswith("sub-"):
            continue
        dest = output_dir / item.name
        if item.is_file():
            logger.info("[ROOT] %s -> %s", item.name, dest)
            if not dry_run:
                output_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, dest)


def build_dataset(source_dir, output_dir, excel_path, dry_run=True, include_unmapped=True, subjects=None):
    logger = setup_logger()
    mapping = load_mapping(excel_path)
    rows = []
    counters = {
        "planned": 0,
        "copied": 0,
        "conflict": 0,
        "duplicate_identical": 0,
        "skipped_unmapped": 0,
        "planned_empty_subject_dir": 0,
        "created_empty_subject_dir": 0,
    }

    logger.info("=" * 80)
    logger.info("BUILD BIDS 3 SESSIONS PAR COPIE")
    logger.info("Source : %s", source_dir)
    logger.info("Sortie : %s", output_dir)
    logger.info("Mode   : %s", "DRY RUN" if dry_run else "EXECUTION")
    logger.info("=" * 80)

    if output_dir.exists() and not dry_run:
        raise FileExistsError(f"Le dossier de sortie existe deja: {output_dir}")

    copy_root_files(source_dir, output_dir, dry_run, logger)

    subject_filter = set(subjects or [])
    planned_dest_paths = set()

    for subject_dir in sorted(p for p in source_dir.glob("sub-*") if p.is_dir()):
        subject = subject_dir.name
        if subject_filter and subject not in subject_filter:
            continue
        subject_mapping = mapping.get(subject)
        if not subject_mapping and not include_unmapped:
            counters["skipped_unmapped"] += 1
            logger.warning("%s ignore: absent de l'Excel", subject)
            continue
        subject_mapping = subject_mapping or {"bold1": None, "bold2": None}
        subject_mapping["extra_bold1"] = EXTRA_BOLD1_SESSIONS.get(subject, set())

        src_files = sorted(p for p in subject_dir.rglob("*") if p.is_file())
        if not src_files:
            status = "planned_empty_subject_dir" if dry_run else "created_empty_subject_dir"
            counters[status] += 1
            dest_subject_dir = output_dir / subject
            if not dry_run:
                dest_subject_dir.mkdir(parents=True, exist_ok=True)
            rows.append(
                {
                    "subject": subject,
                    "source_session": "",
                    "target_session": "",
                    "source_path": str(subject_dir),
                    "dest_path": str(dest_subject_dir),
                    "reason": "sujet vide",
                    "status": status,
                }
            )
            logger.info("[%s] %s -> %s (sujet vide)", status, subject_dir, dest_subject_dir)
            continue

        for src_file in src_files:
            parts = src_file.relative_to(subject_dir).parts
            if not parts or not parts[0].startswith("ses-"):
                target_rel = src_file.relative_to(source_dir)
                dest_file = output_dir / target_rel
                reason = "hors session"
                target_session = ""
                source_session = ""
            else:
                source_session = parts[0]
                target_session, reason = classify(src_file, source_session, subject_mapping)
                rel_inside_session = src_file.relative_to(subject_dir / source_session)
                new_name = rename_session_entities(src_file.name, target_session)
                dest_file = output_dir / subject / target_session / rel_inside_session.parent / new_name

            dest_file = unique_dest_path(src_file, dest_file, planned_dest_paths, source_session or "nosession", logger)
            status = copy_or_plan(src_file, dest_file, source_session, target_session, dry_run, logger)
            counters[status] = counters.get(status, 0) + 1
            rows.append(
                {
                    "subject": subject,
                    "source_session": source_session,
                    "target_session": target_session,
                    "source_path": str(src_file),
                    "dest_path": str(dest_file),
                    "reason": reason,
                    "status": status,
                }
            )
            logger.info("[%s] %s -> %s (%s)", status, src_file, dest_file, reason)

    write_report(rows)
    validate_plan(rows, mapping, include_unmapped, logger)

    logger.info("=" * 80)
    logger.info("Bilan: %s", counters)
    logger.info("Rapport CSV: %s", REPORT_CSV)
    logger.info("Log: %s", Path(LOG_FILE).resolve())


def write_report(rows):
    REPORT_CSV.parent.mkdir(parents=True, exist_ok=True)
    with REPORT_CSV.open("w", encoding="utf-8", newline="") as f:
        fieldnames = ["subject", "source_session", "target_session", "source_path", "dest_path", "reason", "status"]
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def validate_plan(rows, mapping, include_unmapped, logger):
    sessions_by_subject = {}
    for row in rows:
        subject = row["subject"]
        dest = Path(row["dest_path"])
        sessions = [part for part in dest.parts if part.startswith("ses-")]
        if sessions:
            sessions_by_subject.setdefault(subject, set()).add(sessions[-1])

    bad = []
    extra = []
    for subject, sessions in sorted(sessions_by_subject.items()):
        subject_mapping = mapping.get(subject)
        if subject_mapping:
            expected = {TARGET_BASE}
            if subject_mapping.get("bold1") or subject in EXTRA_BOLD1_SESSIONS:
                expected.add(TARGET_BOLD1)
            if subject_mapping.get("bold2"):
                expected.add(TARGET_BOLD2)
        else:
            expected = {TARGET_BASE}

        if sessions != expected:
            bad.append((subject, sorted(sessions)))
        unexpected = sessions - {TARGET_BASE, TARGET_BOLD1, TARGET_BOLD2}
        if unexpected:
            extra.append((subject, sorted(unexpected)))

    if bad:
        logger.error("VALIDATION ECHEC: %s sujets n'ont pas les sessions attendues", len(bad))
        for subject, sessions in bad[:50]:
            logger.error("  %s -> %s", subject, sessions)
    else:
        logger.info("VALIDATION OK: tous les sujets ont les sessions attendues selon Excel/presence BOLD")

    if extra:
        logger.error("VALIDATION ECHEC: %s sujets ont des sessions hors ses-01/ses-02/ses-03", len(extra))
        for subject, sessions in extra[:50]:
            logger.error("  %s -> %s", subject, sessions)

    unmapped = sorted(subject for subject in sessions_by_subject if subject not in mapping)
    if include_unmapped:
        logger.info("VALIDATION INFO: %s sujets absents de l'Excel inclus avec ses-01 attendu", len(unmapped))


def parse_args():
    parser = argparse.ArgumentParser(description="Construit un BIDS copie en regroupant les sessions.")
    parser.add_argument("--source", type=Path, default=SOURCE_BIDS)
    parser.add_argument("--output", type=Path, default=OUTPUT_BIDS)
    parser.add_argument("--excel", type=Path, default=EXCEL_FILE)
    parser.add_argument("--execute", action="store_true", help="Copie réellement vers --output.")
    parser.add_argument("--mapped-only", action="store_true", help="Traite uniquement les sujets presents dans l'Excel.")
    parser.add_argument("--subjects", nargs="*", help="Liste optionnelle de sujets a traiter, ex: sub-t0337 sub-t0398.")
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    build_dataset(
        source_dir=args.source,
        output_dir=args.output,
        excel_path=args.excel,
        dry_run=not args.execute,
        include_unmapped=not args.mapped_only,
        subjects=args.subjects,
    )
