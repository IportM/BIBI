import json
import shutil
import os
import re
import logging
from pathlib import Path
from datetime import datetime

def setup_logger(output_dir):
    """
    Configure le système de logging pour écrire à la fois
    dans la console et dans un fichier dans le dossier de sortie.
    """
    log_file = "bids_copy.log"
    
    # Création du logger
    logger = logging.getLogger("BIDS_Filter")
    logger.setLevel(logging.INFO)
    
    # Nettoyer les handlers existants si on relance le script dans la même console
    if logger.hasHandlers():
        logger.handlers.clear()

    # 1. Handler pour le fichier (garde tout l'historique)
    file_handler = logging.FileHandler(log_file, mode='w', encoding='utf-8')
    file_fmt = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    file_handler.setFormatter(file_fmt)
    
    # 2. Handler pour la console (affichage direct)
    console_handler = logging.StreamHandler()
    console_fmt = logging.Formatter('%(message)s') # Plus simple pour la console
    console_handler.setFormatter(console_fmt)

    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    
    return logger

def filter_bids_sessions(input_bids_dir, output_bids_dir, target_key="ImageComments"):
    input_path = Path(input_bids_dir)
    output_path = Path(output_bids_dir)

    # 1. Créer le dossier de sortie pour pouvoir y mettre le log
    if not output_path.exists():
        output_path.mkdir(parents=True)

    # Initialisation du logging
    logger = setup_logger(output_path)
    
    logger.info("="*50)
    logger.info(f"DEMARRAGE DU SCRIPT : {datetime.now()}")
    logger.info(f"Source : {input_path}")
    logger.info(f"Destination : {output_path}")
    logger.info("="*50)

    # Vérification dossier entrée
    if not input_path.exists():
        logger.error(f"❌ LE DOSSIER D'ENTRÉE N'EXISTE PAS : {input_path}")
        return

    # 2. Copier les fichiers de base
    count_root_files = 0
    for root_file in input_path.glob("*"):
        if root_file.is_file():
            shutil.copy2(root_file, output_path / root_file.name)
            count_root_files += 1
    logger.info(f"ℹ️  {count_root_files} fichiers racines copiés (dataset_description, etc.)")

    # 3. Parcourir les sujets
    subjects = sorted(list(input_path.glob("sub-*")))
    if not subjects:
        logger.warning("⚠️  Aucun dossier 'sub-*' trouvé.")
        return

    logger.info(f"🔍 Analyse de {len(subjects)} sujets...")
    
    sessions_copied_count = 0

    for sub_dir in subjects:
        sessions = sorted(list(sub_dir.glob("ses-*")))
        
        for ses_dir in sessions:
            should_copy_session = False
            match_found_in = ""
            match_value = ""
            
            # Chercher dans tous les JSONs
            json_files = list(ses_dir.rglob("*.json"))
            
            for json_file in json_files:
                try:
                    with open(json_file, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                    
                    comment_value = data.get(target_key)

                    # LOGIQUE REGEX : fun + chiffres
                    if isinstance(comment_value, str):
                        if re.match(r"^fun\d+", comment_value):
                            should_copy_session = True
                            match_value = comment_value
                            match_found_in = json_file.name
                            break # On arrête de chercher dans cette session

                except json.JSONDecodeError:
                    logger.warning(f"⚠️  JSON invalide ignoré : {json_file}")
                except Exception as e:
                    logger.error(f"❌ Erreur lecture {json_file} : {e}")

            # Copie
            if should_copy_session:
                dest_ses_path = output_path / sub_dir.name / ses_dir.name
                
                if dest_ses_path.exists():
                    logger.info(f"⏩ Session déjà existante (ignorée) : {sub_dir.name}/{ses_dir.name}")
                else:
                    logger.info(f"✅ MATCH : '{match_value}' dans {match_found_in}")
                    logger.info(f"   🚀 Copie de {sub_dir.name}/{ses_dir.name}...")
                    try:
                        shutil.copytree(ses_dir, dest_ses_path)
                        sessions_copied_count += 1
                    except Exception as e:
                        logger.error(f"❌ ECHEC COPIE {ses_dir.name} : {e}")

    logger.info("="*50)
    logger.info(f"TERMINÉ. Total sessions copiées : {sessions_copied_count}")
    logger.info("="*50)

# --- CONFIGURATION ---
DOSSIER_ENTREE = "Data/BIDS_BILGIN" 
DOSSIER_SORTIE = "Data/BIDS_BILGIN_FunBatHS"

if __name__ == "__main__":
    filter_bids_sessions(DOSSIER_ENTREE, DOSSIER_SORTIE)