import shutil
import logging
from pathlib import Path

# --- CONFIGURATION ---
BIDS_ORIGINAL = Path("Data/BIDS_BILGIN")
BIDS_DOSSIER_2 = Path("Data/BIDS_BILGIN_RENAMED")
BIDS_DOSSIER_3 = Path("Data/BIDS_dwi")
BIDS_FINAL = Path("Data/BIDS_FINAL")

logging.basicConfig(level=logging.INFO, format='%(levelname)s: %(message)s')

def main():
    # Étape 1 : Création du filet de sécurité
    if not BIDS_FINAL.exists():
        logging.info(f"Étape 1: Copie de sécurité de {BIDS_ORIGINAL} vers {BIDS_FINAL}...")
        shutil.copytree(BIDS_ORIGINAL, BIDS_FINAL)
    else:
        logging.warning(f"Attention: Le dossier {BIDS_FINAL} existe déjà, il va être modifié.")

    # Étape 2 : Remplacement complet par les sessions du Dossier 2
    logging.info("Étape 2: Remplacement des sessions depuis le Dossier 2...")
    for sub_dir in BIDS_DOSSIER_2.glob('sub-*'):
        for ses_dir in sub_dir.glob('ses-*'):
            target_ses_dir = BIDS_FINAL / sub_dir.name / ses_dir.name
            
            if target_ses_dir.exists():
                shutil.rmtree(target_ses_dir)
                logging.info(f"  -> Remplacement: {sub_dir.name}/{ses_dir.name}")
            else:
                logging.info(f"  -> Ajout: {sub_dir.name}/{ses_dir.name}")
                
            shutil.copytree(ses_dir, target_ses_dir)

    # Étape 3 : Recherche intelligente et Fusion du Dossier 3
    logging.info("Étape 3: Recherche de la bonne session et ajout du contenu depuis le Dossier 3...")
    for sub_dir_3 in BIDS_DOSSIER_3.glob('sub-*'):
        for ses_dir_3 in sub_dir_3.glob('ses-*'): # Ici, ses_dir_3 a un mauvais nom
            
            target_sub_dir = BIDS_FINAL / sub_dir_3.name
            
            # Si le sujet n'existe pas du tout dans le dossier final, on passe au suivant
            if not target_sub_dir.exists():
                logging.warning(f"  -> Sujet {sub_dir_3.name} introuvable dans le dossier final. Ignoré.")
                continue
                
            # Recherche de la cible : on inspecte toutes les sessions de ce sujet dans le dossier final
            target_ses_dir = None
            for possible_ses_dir in target_sub_dir.glob('ses-*'):
                # On vérifie si un dossier 'dwi' existe dans cette session
                if (possible_ses_dir / 'dwi').exists():
                    target_ses_dir = possible_ses_dir
                    break # On s'arrête dès qu'on a trouvé la bonne session
            
            # Si on a trouvé la session cible
            if target_ses_dir:
                logging.info(f"  -> Cible trouvée pour {sub_dir_3.name} : Le contenu de '{ses_dir_3.name}' va dans '{target_ses_dir.name}'")
                # On fusionne le contenu de la session du Dossier 3 dans la session trouvée
                shutil.copytree(ses_dir_3, target_ses_dir, dirs_exist_ok=True)
            else:
                logging.warning(f"  -> Échec : Aucune session avec un dossier 'dwi' trouvée pour {sub_dir_3.name}.")

    logging.info("Assemblage des dossiers terminé !")

if __name__ == "__main__":
    main()