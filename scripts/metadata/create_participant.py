import os
import csv
import json

def generer_fichiers_participants(bids_dir):
    print(f"Création des fichiers participants à la racine de : {bids_dir}")
    
    # 1. Trouver tous les sujets
    sujets = [d for d in os.listdir(bids_dir) if d.startswith('sub-') and os.path.isdir(os.path.join(bids_dir, d))]
    sujets.sort()
    
    if not sujets:
        print("Erreur : Aucun dossier 'sub-' trouvé.")
        return

    # 2. Création du participants.tsv
    tsv_path = os.path.join(bids_dir, 'participants.tsv')
    with open(tsv_path, 'w', newline='', encoding='utf-8') as tsvfile:
        writer = csv.writer(tsvfile, delimiter='\t')
        # En-têtes obligatoires et recommandés
        writer.writerow(['participant_id', 'age', 'sex', 'group'])
        
        for sujet in sujets:
            # On remplit avec 'n/a' par défaut. Tu pourras les modifier dans Excel plus tard !
            writer.writerow([sujet, 'n/a', 'n/a', 'n/a'])
            
    print(f"✅ Fichier créé : participants.tsv (Contient {len(sujets)} sujets)")

    # 3. Création du participants.json (Le dictionnaire de données)
    json_path = os.path.join(bids_dir, 'participants.json')
    dico_json = {
        "age": {
            "Description": "Age of the participant",
            "Units": "years"
        },
        "sex": {
            "Description": "Sex of the participant",
            "Levels": {
                "M": "Male",
                "F": "Female",
                "O": "Other"
            }
        },
        "group": {
            "Description": "Experimental group the participant belongs to"
        }
    }
    
    with open(json_path, 'w', encoding='utf-8') as jsonfile:
        json.dump(dico_json, jsonfile, indent=4)
        
    print(f"✅ Fichier créé : participants.json")

if __name__ == "__main__":
    # ⚠️ METS ICI LE CHEMIN DE TON DOSSIER BIDS FINAL (celui avec tous les sub-)
    DOSSIER_BIDS_RACINE = "Data/BIDS_FINAL_UPGRADE"
    
    generer_fichiers_participants(DOSSIER_BIDS_RACINE)