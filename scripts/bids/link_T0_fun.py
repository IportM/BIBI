import pandas as pd
import os

def mapper_groupes_excel(bids_dir, excel_path, col_patient_excel, col_group_excel):
    print(f"\n{'='*70}")
    print(f"? FUSION DES GROUPES DEPUIS EXCEL")
    print(f"{'='*70}\n")

    tsv_path = os.path.join(bids_dir, 'participants.tsv')
    
    if not os.path.exists(tsv_path):
        print(f"? Erreur : Le fichier {tsv_path} est introuvable.")
        return

    # 1. Charger le TSV BIDS (on force tout en string)
    df_bids = pd.read_csv(tsv_path, sep='\t', dtype=str)
    
    # 2. Charger le fichier Excel
    try:
        df_excel = pd.read_excel(excel_path, dtype=str)
    except Exception as e:
        print(f"? Erreur lors de la lecture de l'Excel : {e}")
        return

    # 3. Normalisation pour la jointure
    # On crée une colonne temporaire dans le TSV sans le préfixe 'sub-'
    df_bids['join_id'] = df_bids['participant_id'].str.replace('sub-', '', regex=False)
    
    # On nettoie les espaces éventuels dans l'Excel
    df_excel[col_patient_excel] = df_excel[col_patient_excel].str.strip()
    df_excel[col_group_excel] = df_excel[col_group_excel].str.strip()

    # 4. Fusion (Left Join)
    # On garde tout le BIDS, et on ajoute la colonne de l'Excel là où ça matche
    df_merged = pd.merge(
        df_bids, 
        df_excel[[col_patient_excel, col_group_excel]], 
        left_on='join_id', 
        right_on=col_patient_excel, 
        how='left'
    )

    # 5. Mise à jour de la colonne 'group'
    # Si on a trouvé une valeur dans l'Excel, on l'utilise, sinon on garde l'ancienne ou n/a
    df_merged['group'] = df_merged[col_group_excel].fillna('n/a')

    # 6. Nettoyage final
    # On supprime les colonnes de calcul temporaires
    colonnes_finales = [c for c in df_bids.columns if c != 'join_id']
    df_final = df_merged[colonnes_finales]

    # Sauvegarde
    output_path = os.path.join(bids_dir, 'participants_complet.tsv')
    df_final.to_csv(output_path, sep='\t', index=False)

    print(f"? Fusion terminée !")
    print(f"? Sujets traités : {len(df_final)}")
    print(f"? Fichier sauvegardé : {output_path}")
    print(f"\n??  Pense à vérifier le fichier puis à le renommer en 'participants.tsv'.")

if __name__ == "__main__":
    # --- CONFIGURATION ---
    BIDS_DIR = "Data/BIDS_FINAL_UPGRADE"
    EXCEL_FILE = "resultat_patients_filtre_clean_MAJ.xlsx"
    
    # Remplace par les noms exacts des colonnes dans ton fichier Excel
    NOM_COLONNE_PATIENT_EXCEL = "Code Patient" 
    NOM_COLONNE_GROUPE_EXCEL = "fun_id"
    
    mapper_groupes_excel(BIDS_DIR, EXCEL_FILE, NOM_COLONNE_PATIENT_EXCEL, NOM_COLONNE_GROUPE_EXCEL)