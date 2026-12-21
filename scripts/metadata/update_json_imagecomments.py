import os
import json
import pandas as pd
from datetime import datetime

def mettre_a_jour_image_comments(bids_dir, dry_run=True):
    date_lancement = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    print(f"\n{'='*80}")
    print(f"🏷️  MISE À JOUR DES IMAGECOMMENTS : {'🔍 DRY RUN' if dry_run else '⚠️ EXÉCUTION RÉELLE'}")
    print(f"📅 Timestamp : {date_lancement}")
    print(f"{'='*80}\n")

    tsv_path = os.path.join(bids_dir, 'participants.tsv')
    if not os.path.exists(tsv_path):
        print(f"❌ Erreur : Le fichier {tsv_path} est introuvable.")
        return

    # 1. Charger la correspondance Sujet -> Groupe
    df_participants = pd.read_csv(tsv_path, sep='\t', dtype=str)
    mapping_groupes = dict(zip(df_participants['participant_id'], df_participants['group']))

    # Variables de comptage
    sujets_total = set()
    sujets_modifies_ajout = set()
    sujets_modifies_suppr = set()
    fichiers_ajoutes = 0
    fichiers_supprimes = 0
    
    # 📝 INITIALISATION DU LOG (Journal de bord)
    lignes_log = []
    en_tete_log = "Date_Heure\tSujet\tFichier\tAction\tAncienne_Valeur\tNouvelle_Valeur\tChemin_Complet"

    # 2. Parcourir tous les fichiers JSON
    for root, dirs, files in os.walk(bids_dir):
        parts = root.split(os.sep)
        sujet_id = next((p for p in parts if p.startswith('sub-')), None)

        if not sujet_id:
            continue
            
        sujets_total.add(sujet_id)

        groupe_brut = str(mapping_groupes.get(sujet_id, 'n/a')).strip().lower()
        est_sans_groupe = groupe_brut in ['n/a', 'nan', 'none', '']
        groupe_cible = str(mapping_groupes.get(sujet_id, 'n/a')).strip()

        for f in files:
            if f.endswith('.json'):
                chemin_json = os.path.join(root, f)
                
                try:
                    with open(chemin_json, 'r', encoding='utf-8') as jf:
                        data = json.load(jf)
                    
                    modifie = False
                    
                    # On sauvegarde l'ancienne valeur pour le log
                    ancienne_valeur = data.get('ImageComments', '<BALISE_ABSENTE>')
                    
                    if not est_sans_groupe:
                        # AJOUT OU MODIFICATION
                        if data.get('ImageComments') != groupe_cible:
                            action = "MODIFICATION" if 'ImageComments' in data else "AJOUT"
                            
                            # Enregistrement dans le log
                            lignes_log.append(f"{date_lancement}\t{sujet_id}\t{f}\t{action}\t{ancienne_valeur}\t{groupe_cible}\t{chemin_json}")
                            
                            data['ImageComments'] = groupe_cible
                            modifie = True
                            sujets_modifies_ajout.add(sujet_id)
                            fichiers_ajoutes += 1
                    else:
                        # SUPPRESSION
                        if 'ImageComments' in data:
                            # Enregistrement dans le log
                            lignes_log.append(f"{date_lancement}\t{sujet_id}\t{f}\tSUPPRESSION\t{ancienne_valeur}\t<BALISE_SUPPRIMEE>\t{chemin_json}")
                            
                            del data['ImageComments']
                            modifie = True
                            sujets_modifies_suppr.add(sujet_id)
                            fichiers_supprimes += 1

                    # 3. Sauvegarde physique du fichier (Uniquement si pas en Dry Run)
                    if modifie and not dry_run:
                        with open(chemin_json, 'w', encoding='utf-8') as jf:
                            json.dump(data, jf, indent=4, sort_keys=True)
                            
                except Exception as e:
                    print(f"  ❌ Erreur de lecture sur {f} : {e}")

    # --- ÉCRITURE DU FICHIER LOG ---
    nom_fichier_log = "log_modifications_ImageComments_DRYRUN.tsv" if dry_run else "log_modifications_ImageComments_REEL.tsv"
    chemin_log_complet = os.path.join(bids_dir, nom_fichier_log)
    
    with open(chemin_log_complet, 'w', encoding='utf-8') as f_log:
        f_log.write(en_tete_log + "\n")
        for ligne in lignes_log:
            f_log.write(ligne + "\n")

    # --- CALCULS FINAUX ---
    sujets_modifies_total = sujets_modifies_ajout.union(sujets_modifies_suppr)
    sujets_intacts = sujets_total - sujets_modifies_total

    # --- AFFICHAGE ---
    print(f"🛑 FIN DU DRY RUN.\n" if dry_run else f"🎉 EXÉCUTION TERMINÉE !\n")
    
    print("📊 BILAN DES SUJETS (Patients uniques) :")
    print(f"  👥 Total de sujets scannés : {len(sujets_total)}")
    print(f"  ✅ {len(sujets_intacts)} sujets NON MODIFIÉS (Ils étaient déjà parfaits !)")
    print(f"  ➕ {len(sujets_modifies_ajout)} sujets modifiés (ajout/mise à jour du label).")
    print(f"  ➖ {len(sujets_modifies_suppr)} sujets nettoyés (label supprimé).")
    
    print("\n📁 BILAN DES FICHIERS (.json) :")
    print(f"  ➕ {fichiers_ajoutes} fichiers modifiés pour ajout/mise à jour.")
    print(f"  ➖ {fichiers_supprimes} fichiers nettoyés par suppression.")

    print(f"\n📝 UN JOURNAL DÉTAILLÉ A ÉTÉ CRÉÉ :")
    print(f"  ↳ {chemin_log_complet}")
    print(f"  (Tu peux l'ouvrir avec Excel pour voir la liste exacte de chaque fichier modifié)")

    if dry_run:
        print(f"\n➡️  Passe DRY_RUN = False pour appliquer définitivement les changements.")
    print(f"{'='*80}")

if __name__ == "__main__":
    # ⚠️ CHEMIN DE TON DOSSIER BIDS
    DOSSIER_BIDS = "Data/BIDS_FINAL_UPGRADE"
    
    # ⚠️ LAISSE SUR TRUE POUR VOIR LE FICHIER LOG DE SIMULATION D'ABORD
    DRY_RUN = False
    
    mettre_a_jour_image_comments(DOSSIER_BIDS, dry_run=DRY_RUN)