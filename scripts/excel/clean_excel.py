import openpyxl
import os

# ================= CONFIGURATION =================
# Fichier source
FICHIER_ENTREE = "resultat_patients_final_mapped_final.xlsx"

# Fichier de destination
FICHIER_SORTIE = "resultat_patients_filtre_clean.xlsx"

# Nom de la colonne à vérifier
NOM_COLONNE = "fun_id"
# =================================================

def filtrer_excel_preserve_style(input_path, output_path, col_name):
    if not os.path.exists(input_path):
        print(f"❌ Fichier introuvable : {input_path}")
        return

    print(f"📂 Chargement du fichier (avec styles)... cela peut prendre quelques secondes.")
    # On charge le workbook
    wb = openpyxl.load_workbook(input_path)
    ws = wb.active # On prend la feuille active
    
    # 1. Trouver l'index de la colonne "fun_id"
    col_idx = None
    header_row = ws[1] # Première ligne
    
    for cell in header_row:
        if cell.value and str(cell.value).strip() == col_name:
            col_idx = cell.column # Retourne le numéro (1, 2, 3...)
            break
            
    if col_idx is None:
        print(f"❌ Colonne '{col_name}' introuvable dans la première ligne.")
        return

    print(f"✅ Colonne '{col_name}' trouvée à l'index {col_idx}.")

    # 2. Parcourir les lignes À L'ENVERS (du bas vers le haut)
    # C'est OBLIGATOIRE quand on supprime des lignes pour ne pas décaler les index.
    max_row = ws.max_row
    deleted_count = 0
    
    print(f"📊 Analyse de {max_row} lignes...")

    # range(start, stop, step) -> On part de max_row, on va jusqu'à 2 (exclus 1), en reculant de -1
    for row in range(max_row, 1, -1):
        cell_val = ws.cell(row=row, column=col_idx).value
        
        is_empty = False
        
        # Vérification si vide
        if cell_val is None:
            is_empty = True
        elif isinstance(cell_val, str):
            if cell_val.strip() == "" or cell_val.strip().lower() == "nan":
                is_empty = True
        
        # Si vide, on supprime la ligne
        if is_empty:
            ws.delete_rows(row)
            deleted_count += 1
            # Petit log tous les 100 suppressions pour montrer que ça avance
            if deleted_count % 100 == 0:
                print(f"   ... {deleted_count} lignes vides supprimées")

    print(f"🧹 Nettoyage terminé.")
    print(f"🗑️  Total lignes supprimées : {deleted_count}")
    print(f"✅ Lignes restantes : {ws.max_row - 1}") # -1 pour l'en-tête

    # 3. Sauvegarde
    print(f"💾 Sauvegarde vers : {output_path}")
    wb.save(output_path)
    print("✨ Terminé !")

if __name__ == "__main__":
    filtrer_excel_preserve_style(FICHIER_ENTREE, FICHIER_SORTIE, NOM_COLONNE)