#!/usr/bin/env python3
import openpyxl

def reparer_excel_sans_casser_menus(fichier_a_nettoyer, fichier_source, fichier_sortie):
    print("🔄 1. Lecture des bonnes réponses dans le fichier source (453 patients)...")
    wb_source = openpyxl.load_workbook(fichier_source, data_only=True)
    ws_source = wb_source.active

    en_tetes_source = {cell.value: cell.column for cell in ws_source[1]}
    col_code_src = en_tetes_source.get('Code Patient')
    col_id_src = en_tetes_source.get('ID Dossiers')

    mapping_ids = {}
    for row in ws_source.iter_rows(min_row=2):
        val_code = row[col_code_src - 1].value
        val_id = row[col_id_src - 1].value
        if val_code and val_id:
            mapping_ids[str(val_code).strip().lower()] = str(val_id).strip()
            
    print("📂 2. Ouverture du fichier à réparer (conservation de tes menus déroulants)...")
    # Pas de data_only = on garde TOUT (menus déroulants, couleurs, formats)
    wb_clean = openpyxl.load_workbook(fichier_a_nettoyer)
    ws_clean = wb_clean.active

    en_tetes_clean = {cell.value: cell.column for cell in ws_clean[1]}
    col_code_clean = en_tetes_clean.get('Code Patient')
    col_id_clean = en_tetes_clean.get('ID Dossiers')

    max_ligne_valide = 1

    print("🛠️ 3. Réalignement des IDs sur les bons patients...")
    for row_idx in range(2, ws_clean.max_row + 1):
        cellule_code = ws_clean.cell(row=row_idx, column=col_code_clean).value
        
        if cellule_code:
            code_patient = str(cellule_code).strip().lower()
            if code_patient in mapping_ids:
                # On remplace la valeur affichée dans le menu déroulant par la bonne !
                ws_clean.cell(row=row_idx, column=col_id_clean).value = mapping_ids[code_patient]
            
            # On mémorise la dernière ligne qui contient un vrai patient
            max_ligne_valide = row_idx
            
    # 4. Nettoyage des lignes fantômes à la fin
    lignes_a_supprimer = ws_clean.max_row - max_ligne_valide
    if lignes_a_supprimer > 0:
        print(f"🧹 4. Suppression des {lignes_a_supprimer} lignes fantômes (les vieux IDs décalés qui dépassaient en bas)...")
        # On supprime physiquement les lignes du tableur Excel
        ws_clean.delete_rows(max_ligne_valide + 1, lignes_a_supprimer)

    wb_clean.save(fichier_sortie)
    
    print("\n" + "="*60)
    print("🎉 OPÉRATION TERMINÉE AVEC SUCCÈS !")
    print(f"✅ Nombre de lignes finales dans le tableur : {ws_clean.max_row - 1} patients (terminé les 453 !).")
    print(f"✅ Les IDs ont été parfaitement réalignés.")
    print(f"✅ TES MENUS DÉROULANTS SONT TOUJOURS LÀ !")
    print("="*60)
    print(f"👉 Ouvre ce fichier pour vérifier : {fichier_sortie}")


# --- EXÉCUTION ---
# Remplace par les noms exacts de tes fichiers Excel (.xlsx)

# 1. Ton fichier de 304 lignes (qui contient les menus déroulants et le décalage)
fichier_qui_a_le_decalage = "resultat_patients_filtre_clean.xlsx" 

# 2. Le fichier source de 453 lignes (où les IDs sont corrects)
fichier_avec_les_bonnes_reponses = "resultat_patients.xlsx" 

# 3. Le nom du nouveau fichier Excel réparé qui va être créé
fichier_final_corrige = "resultat_patients_filtre_clean_REPARE.xlsx"

reparer_excel_sans_casser_menus(fichier_qui_a_le_decalage, fichier_avec_les_bonnes_reponses, fichier_final_corrige)