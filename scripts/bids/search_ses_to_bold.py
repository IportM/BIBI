import os
import nibabel as nib
from pathlib import Path
import logging
import openpyxl
from openpyxl.utils import get_column_letter

# ================= CONFIGURATION =================
DOSSIER_BIDS = "Data/BIDS_BILGIN_FunBatHS"
FICHIER_EXCEL = "resultat_patients_final.xlsx"

# Noms exacts des colonnes repères dans ton Excel
COL_REF_BOLD1 = "run04_bold1"  # On insérera SESSION_BOLD1 après celle-ci
COL_REF_BOLD2 = "run04_bold2"  # On insérera SESSION_BOLD2 après celle-ci
COL_CODE_PATIENT = "Code Patient" # Pour trouver le sujet

# Paramètres BIDS
TOLERANCE = 3
KEYWORDS_LANGAGE = ["comprehension2", "lecture2", "production2", "rimesem2"]
KEYWORDS_MATHS = ["romain", "compcal5", "MVT2", "ebissecL3"]
VOLUMES_TYPE_MATHS = [144, 148, 192] 
RANGE_LANGAGE = (175, 190)

# =================================================

logging.basicConfig(level=logging.INFO, format='%(message)s')
logger = logging.getLogger()

def get_volume_count(nifti_path):
    try:
        img = nib.load(nifti_path)
        if len(img.shape) < 4: return 1
        return img.shape[3]
    except: return 0

def detect_physical_session_type(session_path):
    """
    Scanne le dossier BIDS.
    REGLE STRICTE : Si plus de 4 fichiers NIfTI -> On rejette le dossier (Retourne 'IGNORÉ').
    """
    func_dir = session_path / "func"
    if not func_dir.exists(): return "VIDE"
    
    # On liste TOUS les fichiers images (nii et nii.gz)
    niftis = list(func_dir.glob("*.nii.gz")) + list(func_dir.glob("*.nii"))
    
    nombre_fichiers = len(niftis)

    # --- 1. FILTRE STRICT : Pas plus de 4 fichiers ---
    if nombre_fichiers > 4:
        # On retourne un code spécial pour dire que ce dossier est "sale"
        return "TROP_FICHIERS"

    if nombre_fichiers == 0:
        return "VIDE"

    # --- 2. Analyse des volumes (seulement si <= 4 fichiers) ---
    volumes = []
    for f in niftis:
        v = get_volume_count(f)
        if v > 10: 
            volumes.append(v)

    if not volumes: return "INCONNU"

    # Test MATHS (Prioritaire)
    for v in volumes:
        for target in VOLUMES_TYPE_MATHS:
            if abs(v - target) <= TOLERANCE: 
                return "MATHS"
    
    # Test LANGAGE (Moyenne)
    # Puisqu'on a filtré les dossiers sales, la moyenne redevient fiable
    moyenne = sum(volumes) / len(volumes)
    if RANGE_LANGAGE[0] <= moyenne <= RANGE_LANGAGE[1]:
        return "LANGAGE"
    
    return "AUTRE"

def analyze_excel_intent(row_values, header_map, suffix):
    """Regarde le contenu texte des colonnes bold1 ou bold2"""
    txt = ""
    for i in range(1, 5):
        col_name = f"run0{i}_{suffix}"
        idx = header_map.get(col_name)
        if idx is not None and row_values[idx] is not None:
            txt += str(row_values[idx]).lower() + " "
    
    if any(k in txt for k in KEYWORDS_LANGAGE): return "LANGAGE"
    if any(k in txt for k in KEYWORDS_MATHS): return "MATHS"
    return "VIDE"

def main():
    if not os.path.exists(FICHIER_EXCEL):
        print("❌ Fichier Excel introuvable.")
        return

    logger.info(f"📂 Ouverture de l'Excel (Mode préservation menus déroulants)...")
    wb = openpyxl.load_workbook(FICHIER_EXCEL)
    ws = wb.active # Feuille active

    # 1. Cartographie des colonnes (Nom -> Index)
    # openpyxl commence à l'index 1 (pas 0)
    header_map = {}
    for col_idx, cell in enumerate(ws[1], start=1):
        if cell.value:
            header_map[str(cell.value).strip()] = col_idx - 1 # On garde en base 0 pour faciliter les listes

    # Vérification des colonnes requises
    if COL_CODE_PATIENT not in header_map:
        logger.error(f"❌ Colonne '{COL_CODE_PATIENT}' introuvable.")
        return

    # 2. Insertion des nouvelles colonnes si elles n'existent pas déjà
    # On gère les indices (base 1 pour openpyxl)
    
    # A. SESSION_BOLD1
    idx_ref1 = header_map.get(COL_REF_BOLD1)
    col_session_bold1_idx = None
    
    if "SESSION_BOLD1" in header_map:
        col_session_bold1_idx = header_map["SESSION_BOLD1"] + 1 # Base 1
        logger.info("ℹ️  Colonne SESSION_BOLD1 existe déjà.")
    elif idx_ref1 is not None:
        insert_pos = idx_ref1 + 2 # +1 pour base 1, +1 pour insérer APRES
        ws.insert_cols(insert_pos)
        ws.cell(row=1, column=insert_pos, value="SESSION_BOLD1")
        col_session_bold1_idx = insert_pos
        logger.info(f"✨ Colonne SESSION_BOLD1 insérée après {COL_REF_BOLD1}")
        # On doit décaler les index dans notre map locale car on a inséré une colonne !
        for k, v in header_map.items():
            if v >= insert_pos - 1: header_map[k] += 1
    else:
        logger.error(f"❌ Impossible de trouver où insérer SESSION_BOLD1 ({COL_REF_BOLD1} introuvable)")

    # B. SESSION_BOLD2
    idx_ref2 = header_map.get(COL_REF_BOLD2)
    col_session_bold2_idx = None

    if "SESSION_BOLD2" in header_map:
        col_session_bold2_idx = header_map["SESSION_BOLD2"] + 1
    elif idx_ref2 is not None:
        insert_pos = idx_ref2 + 2
        ws.insert_cols(insert_pos)
        ws.cell(row=1, column=insert_pos, value="SESSION_BOLD2")
        col_session_bold2_idx = insert_pos
        logger.info(f"✨ Colonne SESSION_BOLD2 insérée après {COL_REF_BOLD2}")

    # 3. Traitement ligne par ligne
    root = Path(DOSSIER_BIDS)
    
    # On itère à partir de la ligne 2 (min_row=2)
    for row_idx, row_cells in enumerate(ws.iter_rows(min_row=2, values_only=False), start=2):
        # Récupération des valeurs brutes pour l'analyse
        row_values = [c.value for c in row_cells]
        
        # Code Patient
        code_pat_idx = header_map[COL_CODE_PATIENT]
        if code_pat_idx >= len(row_values): continue
        
        code_pat = row_values[code_pat_idx]
        if not code_pat: continue

        sub_name = f"sub-{str(code_pat).strip()}"
        sub_path = root / sub_name

        if not sub_path.exists(): continue

        # --- Analyse (Même logique que le script précédent) ---
        intent_bold1 = analyze_excel_intent(row_values, header_map, "bold1")
        intent_bold2 = analyze_excel_intent(row_values, header_map, "bold2")

        if intent_bold1 == "VIDE" and intent_bold2 == "VIDE": continue

        phys_sessions = {}
        for ses_dir in sub_path.glob("ses-*"):
            phys_sessions[ses_dir.name] = detect_physical_session_type(ses_dir)

        res_ses1 = ""
        res_ses2 = ""

        for s_name, s_type in phys_sessions.items():
            if s_type == intent_bold1 and intent_bold1 != "VIDE": res_ses1 = s_name
            if s_type == intent_bold2 and intent_bold2 != "VIDE": res_ses2 = s_name

        # Fallback par élimination
        remaining = [s for s in phys_sessions if s != res_ses1 and s != res_ses2]
        if res_ses1 == "" and intent_bold1 != "VIDE" and len(remaining) == 1: res_ses1 = remaining[0]
        elif res_ses2 == "" and intent_bold2 != "VIDE" and len(remaining) == 1: res_ses2 = remaining[0]

        # --- Écriture dans les cellules ---
        if col_session_bold1_idx:
            ws.cell(row=row_idx, column=col_session_bold1_idx, value=res_ses1)
        
        if col_session_bold2_idx:
            ws.cell(row=row_idx, column=col_session_bold2_idx, value=res_ses2)

        logger.info(f"✅ {sub_name} : B1->{res_ses1} | B2->{res_ses2}")

    # 4. Sauvegarde
    new_filename = FICHIER_EXCEL.replace(".xlsx", "_mapped_final.xlsx")
    wb.save(new_filename)
    logger.info(f"🎉 Terminé ! Fichier sauvegardé : {new_filename}")

if __name__ == "__main__":
    main()