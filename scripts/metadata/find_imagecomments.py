import os
import json
import re
import csv

def extraire_image_comments(bids_dir):
    resultats_uniques = set()

    for root, dirs, files in os.walk(bids_dir):
        dossier_parent = os.path.basename(root)
        
        for file in files:
            if file.endswith('.json'):
                filepath = os.path.join(root, file)
                
                match_sub = re.search(r'(sub-[a-zA-Z0-9]+)', file)
                match_ses = re.search(r'(ses-[a-zA-Z0-9]+)', file)
                
                if not match_sub:
                    continue
                    
                sujet = match_sub.group(1)
                session = match_ses.group(1) if match_ses else "N/A"
                
                try:
                    with open(filepath, 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        
                        if 'ImageComments' in data:
                            commentaire = str(data['ImageComments']).strip()
                            resultats_uniques.add((sujet, session, dossier_parent, commentaire))
                except json.JSONDecodeError:
                    print(f"Attention : Fichier JSON corrompu ou vide -> {filepath}")
                except Exception as e:
                    print(f"Erreur inattendue sur {filepath} : {e}")

    return resultats_uniques

def afficher_et_sauvegarder(resultats, fichier_sortie="resume_image_comments.csv"):
    resultats_tries = sorted(list(resultats))
    racines_uniques = set() # Nouveau set pour stocker les noms de base sans les chiffres
    
    # 1. AFFICHAGE DANS LE TERMINAL
    print(f"\n{'SUJET':<12} | {'SESSION':<10} | {'DOSSIER':<10} | {'IMAGE COMMENTS'}")
    print("-" * 65)
    for sujet, session, dossier, commentaire in resultats_tries:
        print(f"{sujet:<12} | {session:<10} | {dossier:<10} | {commentaire}")
        
        # Nettoyage du commentaire pour enlever les chiffres à la fin
        # r'\d+$' signifie "un ou plusieurs chiffres à la fin de la chaîne"
        racine = re.sub(r'\d+$', '', commentaire).strip()
        # On supprime aussi les éventuels tirets du bas ou espaces restants à la fin (ex: "fun_" -> "fun")
        racine = racine.rstrip('_- ')
        
        if racine: # Si la chaîne n'est pas vide après nettoyage, on l'ajoute
            racines_uniques.add(racine)
        
    # 2. AFFICHAGE DES RACINES UNIQUES
    print("\n" + "=" * 65)
    print("💡 LISTE DES 'IMAGE COMMENTS' DE BASE (sans numéros finaux) :")
    print("=" * 65)
    for racine in sorted(list(racines_uniques)):
        print(f"  • {racine}")
    print("=" * 65)

    # 3. SAUVEGARDE DANS UN FICHIER CSV
    try:
        with open(fichier_sortie, mode='w', newline='', encoding='utf-8') as csv_file:
            writer = csv.writer(csv_file, delimiter=',')
            writer.writerow(['sujet', 'session', 'dossier', 'image_comments'])
            writer.writerows(resultats_tries)
            
        print(f"\n✅ Succès : Le tableau complet a été sauvegardé dans '{fichier_sortie}'.")
    except Exception as e:
        print(f"\n❌ Erreur lors de la sauvegarde du fichier CSV : {e}")

# --- EXÉCUTION ---
if __name__ == "__main__":
    # À MODIFIER : Le chemin vers ton dossier BIDS
    DOSSIER_BIDS = "Data/BIDS_FINAL" 
    
    FICHIER_CSV = "./extraction_bids_comments.csv"
    
    if os.path.exists(DOSSIER_BIDS):
        print(f"Analyse du dossier : {DOSSIER_BIDS}...\n")
        donnees = extraire_image_comments(DOSSIER_BIDS)
        
        if donnees:
            afficher_et_sauvegarder(donnees, FICHIER_CSV)
        else:
            print("Aucun 'ImageComments' trouvé dans les fichiers JSON du dataset.")
    else:
        print(f"Erreur : Le dossier {DOSSIER_BIDS} n'existe pas.")