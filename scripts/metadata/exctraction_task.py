import os
import glob
import re
import logging
import openpyxl

# --- CONFIGURATION ---
FICHIER_EXCEL_ENTREE = "resultat_patients.xlsx"
FICHIER_EXCEL_SORTIE = "resultat_patients_final.xlsx"
NOM_FICHIER_LOG = "enrichissement_strict.log"

DOSSIER_RACINE_DONNEES = "/data/datasets/3tvs/rawdata"

# --- LISTES DE DÉFINITION (IMPORTANT : METTRE EN MINUSCULE ICI) ---
# Le script convertira tout en minuscule pour comparer, donc "Comp2" sera trouvé par "comp2".

# Liste SESSION 1 (Correspond aux colonnes _bold1)
TACHES_SESSION_1 = ["comprehension2", "rimesem2", "lecture2", "production2"]

# Liste SESSION 2 (Correspond aux colonnes _bold2)
TACHES_SESSION_2 = ["ebissecL3", "romain", "compcal5", "MVT2"]

# Définition des colonnes
COL_FUN_ID = ['fun_id']
COLS_BOLD1 = ['run01_bold1', 'run02_bold1', 'run03_bold1', 'run04_bold1']
COLS_BOLD2 = ['run01_bold2', 'run02_bold2', 'run03_bold2', 'run04_bold2']
COLS_PATH1 = ['path_tdat_r1b1', 'path_tdat_r2b1', 'path_tdat_r3b1', 'path_tdat_r4b1']
COLS_PATH2 = ['path_tdat_r1b2', 'path_tdat_r2b2', 'path_tdat_r3b2', 'path_tdat_r4b2']
ALL_NEW_COLS = COL_FUN_ID + COLS_BOLD1 + COLS_BOLD2 + COLS_PATH1 + COLS_PATH2

# --- LOGGING ---
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s | %(levelname)-8s | %(message)s',
    handlers=[logging.FileHandler(NOM_FICHIER_LOG, mode='w', encoding='utf-8'), logging.StreamHandler()]
)

# --- OUTILS ---
def ajuster_largeur_colonnes(ws):
    """Ajuste la largeur des colonnes automatiquement."""
    for col in ws.columns:
        max_length = 0
        column = col[0].column_letter # Récupère la lettre (A, B, C...)
        for cell in col:
            try:
                if cell.value:
                    # On calcule la longueur du texte dans la cellule
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
            except:
                pass
        # On définit la largeur avec une petite marge de sécurité (+2)
        adjusted_width = (max_length + 2)
        ws.column_dimensions[column].width = adjusted_width

def get_bold_number(path):
    match = re.search(r'bold(\d+)', os.path.basename(path))
    return int(match.group(1)) if match else 9999

def extraire_fun_id_depuis_bold(chemin_raw):
    # Cherche dans tous les dossiers bold* contenus dans raw
    pattern_recherche = os.path.join(chemin_raw, "bold*", "debr_fun*_t0*.pdf")
    pdfs = glob.glob(pattern_recherche)
    if pdfs:
        nom_fichier = os.path.basename(pdfs[0])
        match = re.search(r'debr_(fun\d+)_', nom_fichier)
        if match:
            return match.group(1)
    return ""

def ecrire_session(ws, idx_row, entetes, path_bold, liste_cols_noms, liste_cols_paths):
    for i in range(1, 5):
        pattern = os.path.join(path_bold, f"run0{i}_funbath*")
        run_dirs = [d for d in glob.glob(pattern) if os.path.isdir(d)]
        
        valeur_nom = ""
        valeur_path = ""
        
        if run_dirs:
            dossier_run = run_dirs[0]
            nom_run = os.path.basename(dossier_run)
            try:
                # On nettoie pour extraire uniquement le nom de la tâche
                partie_apres = nom_run.split("funbath")[1].lstrip("s").lstrip("_")
                valeur_nom = partie_apres.split("_")[0]
            except IndexError:
                valeur_nom = nom_run 
            
            tdats = glob.glob(os.path.join(dossier_run, "*.tdat"))
            if tdats:
                valeur_path = tdats[0]

        col_nom_idx = entetes.get(liste_cols_noms[i-1])
        col_path_idx = entetes.get(liste_cols_paths[i-1])
        
        if col_nom_idx: ws.cell(row=idx_row, column=col_nom_idx, value=valeur_nom)
        if col_path_idx: ws.cell(row=idx_row, column=col_path_idx, value=valeur_path)

# --- MAIN ---

logging.info("--- DÉMARRAGE DU TRAITEMENT ---")

try:
    wb = openpyxl.load_workbook(FICHIER_EXCEL_ENTREE)
    ws = wb.active
except Exception as e:
    logging.critical(f"Erreur Excel : {e}")
    exit()

entetes = {ws.cell(row=1, column=col).value: col for col in range(1, ws.max_column + 1) if ws.cell(row=1, column=col).value}
prochaine_col = ws.max_column + 1
for new_col in ALL_NEW_COLS:
    if new_col not in entetes:
        ws.cell(row=1, column=prochaine_col, value=new_col)
        entetes[new_col] = prochaine_col
        prochaine_col += 1

count_traites = 0
for row in ws.iter_rows(min_row=2):
    cell_code = row[0]
    if not cell_code.value: continue
    
    code_patient = str(cell_code.value).strip()
    idx_row = cell_code.row
    chemin_raw = os.path.join(DOSSIER_RACINE_DONNEES, code_patient, "raw")

    if not os.path.exists(chemin_raw):
        continue

    # 1. Extraction FUN ID
    fun_id = extraire_fun_id_depuis_bold(chemin_raw)
    col_fun_idx = entetes.get('fun_id')
    if col_fun_idx:
        ws.cell(row=idx_row, column=col_fun_idx, value=fun_id)

    # 2. Filtrage des dossiers BOLD valides (contenant du funbath)
    tous_elements = glob.glob(os.path.join(chemin_raw, "bold*"))
    bolds_utiles = []
    for b in tous_elements:
        if os.path.isdir(b):
            try:
                if any("funbath" in d.lower() for d in os.listdir(b) if os.path.isdir(os.path.join(b, d))):
                    bolds_utiles.append(b)
            except: continue

    bolds_utiles_tries = sorted(bolds_utiles, key=get_bold_number)
    nb_utiles = len(bolds_utiles_tries)

    # 3. Logique d'écriture et Logs détaillés
    if nb_utiles >= 2:
        msg_sup = f" (ATTENTION: {nb_utiles} sessions trouvées, seules les 2 premières sont traitées)" if nb_utiles > 2 else ""
        logging.info(f"Patient {code_patient} : ID={fun_id or '??'} | 2 sessions détectées{msg_sup}")
        ecrire_session(ws, idx_row, entetes, bolds_utiles_tries[0], COLS_BOLD1, COLS_PATH1)
        ecrire_session(ws, idx_row, entetes, bolds_utiles_tries[1], COLS_BOLD2, COLS_PATH2)
        count_traites += 1
    
    elif nb_utiles == 1:
        path_bold = bolds_utiles_tries[0]
        noms_trouves = []
        try:
            for r in os.listdir(path_bold):
                if "funbath" in r.lower():
                    n = r.split("funbath")[1].lstrip("s").lstrip("_").split("_")[0].lower()
                    noms_trouves.append(n)
        except: pass

        if any(n in TACHES_SESSION_1 for n in noms_trouves):
            logging.info(f"Patient {code_patient} : ID={fun_id or '??'} | 1 session détectée -> Classée SESSION 1")
            ecrire_session(ws, idx_row, entetes, path_bold, COLS_BOLD1, COLS_PATH1)
        elif any(n in TACHES_SESSION_2 for n in noms_trouves):
            logging.info(f"Patient {code_patient} : ID={fun_id or '??'} | 1 session détectée -> Classée SESSION 2")
            ecrire_session(ws, idx_row, entetes, path_bold, COLS_BOLD2, COLS_PATH2)
        else:
            logging.warning(f"Patient {code_patient} : ID={fun_id or '??'} | 1 session trouvée mais tâches inconnues {noms_trouves}")
        count_traites += 1
    else:
        # Optionnel : log pour les patients sans aucune donnée funbath
        logging.debug(f"Patient {code_patient} : Aucune donnée funbath trouvée.")

# --- SAUVEGARDE ---
try:
    logging.info("Ajustement de la taille des colonnes...")
    ajuster_largeur_colonnes(ws)
    
    # Optionnel : Figer la première ligne (les en-têtes)
    ws.freeze_panes = "A2" 
    
    wb.save(FICHIER_EXCEL_SORTIE)
    logging.info(f"--- TERMINÉ : {count_traites} patients analysés ---")
    logging.info(f"Fichier de sortie : {FICHIER_EXCEL_SORTIE}")
except Exception as e:
    logging.critical(f"Erreur sauvegarde : {e}")