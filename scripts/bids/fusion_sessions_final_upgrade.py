#!/usr/bin/env python3
import argparse
import json
import logging
import shutil
from pathlib import Path

import openpyxl


# ================= CONFIGURATION =================

DOSSIER_BIDS = Path("Data/BIDS_FINAL_UPGRADE")
FICHIER_EXCEL = Path("resultat_patients_filtre_clean_MAJ.xlsx")

TARGET_SESSION_ANAT_DWI_REST = "ses-01"
TARGET_SESSION_BOLD1 = "ses-02"
TARGET_SESSION_BOLD2 = "ses-03"

COL_CODE_PATIENT = "Code Patient"
COL_SESSION_BOLD1 = "SESSION_BOLD1"
COL_SESSION_BOLD2 = "SESSION_BOLD2"

LOG_FILE = "fusion_sessions_final_upgrade.log"

# =================================================


def setup_logger():
    logger = logging.getLogger("FusionSessionsFinalUpgrade")
    logger.setLevel(logging.INFO)
    if logger.hasHandlers():
        logger.handlers.clear()

    formatter = logging.Formatter(
        "%(asctime)s - %(levelname)s - %(message)s",
        datefmt="%H:%M:%S",
    )

    file_handler = logging.FileHandler(LOG_FILE, mode="w", encoding="utf-8")
    file_handler.setFormatter(formatter)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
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


def load_excel_mapping(excel_path, logger):
    if not excel_path.exists():
        raise FileNotFoundError(f"Excel introuvable: {excel_path}")

    wb = openpyxl.load_workbook(excel_path, read_only=True, data_only=True)
    ws = wb.active

    headers = {}
    for idx, cell in enumerate(next(ws.iter_rows(min_row=1, max_row=1)), start=0):
        if cell.value:
            headers[str(cell.value).strip()] = idx

    required = [COL_CODE_PATIENT, COL_SESSION_BOLD1, COL_SESSION_BOLD2]
    missing = [col for col in required if col not in headers]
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

    logger.info("Mapping Excel charge: %s sujets", len(mapping))
    return mapping


def read_json(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def is_rest_file(path):
    lower_name = path.name.lower()
    if "task-rest" in lower_name or "task-repos" in lower_name:
        return True

    if path.suffix == ".json":
        data = read_json(path)
        if isinstance(data, dict):
            comment = str(data.get("ImageComments", "")).lower().strip()
            task_name = str(data.get("TaskName", "")).lower().strip()
            return (
                comment.startswith("rest")
                or comment.startswith("repos")
                or task_name in {"rest", "repos"}
            )

    return False


def classify_target_session(file_path, source_session, subject_mapping):
    modality = file_path.parent.name
    lower_name = file_path.name.lower()

    if modality == "anat" and ("t1w" in lower_name or "t2w" in lower_name):
        return TARGET_SESSION_ANAT_DWI_REST, "anat T1w/T2w"

    if modality == "dwi":
        return TARGET_SESSION_ANAT_DWI_REST, "dwi"

    if modality == "func" and is_rest_file(file_path):
        return TARGET_SESSION_ANAT_DWI_REST, "func rest/repos"

    if modality == "func":
        if source_session == subject_mapping.get("bold1"):
            return TARGET_SESSION_BOLD1, "bold1 Excel"
        if source_session == subject_mapping.get("bold2"):
            return TARGET_SESSION_BOLD2, "bold2 Excel"

    return None, "non classe"


def replace_session_in_json_value(value, old_session, new_session):
    if isinstance(value, str):
        return value.replace(old_session, new_session)
    if isinstance(value, list):
        return [replace_session_in_json_value(v, old_session, new_session) for v in value]
    if isinstance(value, dict):
        return {
            key: replace_session_in_json_value(val, old_session, new_session)
            for key, val in value.items()
        }
    return value


def update_json_session_refs(path, old_session, new_session, dry_run, logger):
    if path.suffix != ".json" or old_session == new_session:
        return

    data = read_json(path)
    if data is None:
        return

    updated = replace_session_in_json_value(data, old_session, new_session)
    if updated == data:
        return

    if dry_run:
        logger.info("      [JSON] (Simu) references internes %s -> %s", old_session, new_session)
        return

    path.write_text(
        json.dumps(updated, indent=4, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    logger.info("      [JSON] references internes mises a jour")


def destination_for_file(file_path, subject_dir, source_session, target_session):
    relative_inside_session = file_path.relative_to(subject_dir / source_session)
    new_name = file_path.name.replace(source_session, target_session)
    return subject_dir / target_session / relative_inside_session.parent / new_name


def move_file(file_path, dest_path, source_session, target_session, dry_run, logger):
    if file_path == dest_path:
        return "already_ok"

    if dest_path.exists():
        logger.error("      [CONFLIT] Destination existe deja: %s", dest_path)
        return "conflict"

    logger.info("      %s -> %s", file_path.relative_to(file_path.parents[3]), dest_path.name)

    if dry_run:
        return "planned"

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(file_path), str(dest_path))
    update_json_session_refs(dest_path, source_session, target_session, dry_run, logger)
    return "moved"


def clean_empty_dirs(subject_dir, dry_run, logger):
    removed = 0
    for path in sorted(subject_dir.rglob("*"), key=lambda p: len(p.parts), reverse=True):
        if not path.is_dir():
            continue
        try:
            next(path.iterdir())
        except StopIteration:
            if dry_run:
                logger.info("   [DOSSIER VIDE] (Simu) suppression: %s", path)
            else:
                path.rmdir()
            removed += 1
    return removed


def process_subject(subject_dir, subject_mapping, dry_run, clean_empty, logger):
    subject = subject_dir.name
    sessions = sorted(p for p in subject_dir.glob("ses-*") if p.is_dir())
    if not sessions:
        logger.warning("%s: aucune session trouvee", subject)
        return {"planned": 0, "moved": 0, "conflict": 0, "skipped": 0}

    counts = {"planned": 0, "moved": 0, "conflict": 0, "skipped": 0}
    bold1_session = subject_mapping.get("bold1")
    bold2_session = subject_mapping.get("bold2")
    logger.info("Analyse %s | bold1=%s | bold2=%s", subject, bold1_session, bold2_session)
    if bold1_session and bold2_session and bold1_session == bold2_session:
        logger.warning(
            "   %s: SESSION_BOLD1 et SESSION_BOLD2 identiques (%s). "
            "Les fichiers func non-rest seront classes en ses-02.",
            subject,
            bold1_session,
        )

    for session_dir in sessions:
        source_session = session_dir.name
        files = sorted(p for p in session_dir.rglob("*") if p.is_file())

        for file_path in files:
            target_session, reason = classify_target_session(file_path, source_session, subject_mapping)
            if not target_session:
                counts["skipped"] += 1
                continue

            dest_path = destination_for_file(
                file_path=file_path,
                subject_dir=subject_dir,
                source_session=source_session,
                target_session=target_session,
            )
            logger.info("   [%s] %s -> %s (%s)", reason, source_session, target_session, file_path.name)
            result = move_file(file_path, dest_path, source_session, target_session, dry_run, logger)
            if result in counts:
                counts[result] += 1

    if clean_empty:
        clean_empty_dirs(subject_dir, dry_run, logger)

    return counts


def fusionner_sessions(bids_dir, excel_path, dry_run=True, clean_empty=False):
    logger = setup_logger()

    logger.info("=" * 80)
    logger.info("FUSION DES SESSIONS BIDS_FINAL_UPGRADE")
    logger.info("Dossier BIDS : %s", bids_dir)
    logger.info("Excel        : %s", excel_path)
    logger.info("Mode         : %s", "DRY RUN" if dry_run else "EXECUTION REELLE")
    logger.info("=" * 80)

    if not bids_dir.exists():
        raise FileNotFoundError(f"Dossier BIDS introuvable: {bids_dir}")

    mapping = load_excel_mapping(excel_path, logger)
    totals = {"planned": 0, "moved": 0, "conflict": 0, "skipped": 0}

    for subject_dir in sorted(p for p in bids_dir.glob("sub-*") if p.is_dir()):
        subject_mapping = mapping.get(subject_dir.name)
        if not subject_mapping:
            logger.warning("%s: sujet absent de l'Excel, ignore", subject_dir.name)
            continue

        counts = process_subject(subject_dir, subject_mapping, dry_run, clean_empty, logger)
        for key, value in counts.items():
            totals[key] += value

    logger.info("=" * 80)
    logger.info(
        "Bilan: planned=%s | moved=%s | conflicts=%s | skipped=%s",
        totals["planned"],
        totals["moved"],
        totals["conflict"],
        totals["skipped"],
    )
    if dry_run:
        logger.info("Simulation terminee. Relancer avec --execute pour appliquer.")
    logger.info("Log: %s", Path(LOG_FILE).resolve())


def parse_args():
    parser = argparse.ArgumentParser(
        description="Fusionne les sessions de BIDS_FINAL_UPGRADE en ses-01/ses-02/ses-03."
    )
    parser.add_argument("--bids-dir", type=Path, default=DOSSIER_BIDS)
    parser.add_argument("--excel", type=Path, default=FICHIER_EXCEL)
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Applique les deplacements. Sans cette option, le script simule seulement.",
    )
    parser.add_argument(
        "--clean-empty-dirs",
        action="store_true",
        help="Supprime les dossiers vides apres deplacement.",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = parse_args()
    fusionner_sessions(
        bids_dir=args.bids_dir,
        excel_path=args.excel,
        dry_run=not args.execute,
        clean_empty=args.clean_empty_dirs,
    )
