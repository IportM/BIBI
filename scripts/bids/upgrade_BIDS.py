import os
import shutil
import json
import re
from datetime import datetime

def nettoyer_commentaire(commentaire):
    # 1. Enlever les chiffres et espaces/tirets à la fin
    c = re.sub(r'\d+$', '', str(commentaire)).strip()
    c = c.rstrip('_- ')
    
    # 2. Tout mettre en minuscule
    c = c.lower()
    
    # 3. Corrections basées sur ta liste stricte
    if c == 'aant':
        c = 'anat'
    elif c == 'bisection':
        c = 'bisec'
    elif c == 'testrunsh':
        c = 'test'
    
    # Règle magique pour regrouper tous les tmsa, tmsb, tmshz, tmsb02-tprotosky...
    # (Attention à bien le faire avant de retirer les caractères spéciaux)
    if c.startswith('tms'):
        c = 'tms'
        
    # 4. Ne garder que l'alphanumérique (ex: mcao+24h -> mcao24h)
    label_bids = re.sub(r'[^a-zA-Z0-9]', '', c)
    
    return label_bids

def simuler_et_traiter_bids(src_dir, dst_dir, dry_run=True):
    print(f"\n{'='*50}")
    print(f"🚀 MODE : {'🔍 DRY RUN (Simulation)' if dry_run else '⚠️ EXÉCUTION RÉELLE'}")
    print(f"{'='*50}\n")

    renommages_prevus = []

    # --- ÉTAPE 1 : ANALYSE DU DOSSIER SOURCE ---
    print("Analyse des fichiers en cours...")
    for root, dirs, files in os.walk(src_dir):
        dossier_parent = os.path.basename(root)

        # On ne renomme RIEN dans le dossier dwi
        if dossier_parent == 'dwi':
            continue

        json_files = [f for f in files if f.endswith('.json')]
        
        for json_file in json_files:
            json_path = os.path.join(root, json_file)
            
            try:
                with open(json_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    comment = data.get('ImageComments', '')
            except Exception:
                continue
                
            if not comment:
                continue
                
            bids_label = nettoyer_commentaire(comment)
            
            # Règle d'ignorance : on ne renomme pas si c'est anat, test, none ou vide
            if bids_label == 'anat' or bids_label in ['test', 'none'] or not bids_label:
                continue

            old_base = json_file.replace('.json', '')
            new_base = old_base
            
            if dossier_parent == 'func':
                # Renommer uniquement si ça s'appelle task-run
                if 'task-run' in old_base:
                    new_base = old_base.replace('task-run', f'task-{bids_label}')
            
            elif dossier_parent == 'anat':
                # Ajouter acq- si pas déjà présent, au BON endroit (BIDS entity order)
                if 'acq-' not in old_base:
                    parts = old_base.split('_')
                    suffixe = parts.pop() # On met le suffixe (ex: T1w, T2starw) de côté
                    
                    # On cherche l'endroit idéal pour insérer le 'acq-'
                    index_insertion = len(parts)
                    for i, part in enumerate(parts):
                        # acq- doit TOUJOURS être placé avant ce type d'entités :
                        if part.startswith(('ce-', 'rec-', 'dir-', 'run-', 'echo-', 'part-')):
                            index_insertion = i
                            break
                            
                    parts.insert(index_insertion, f'acq-{bids_label}')
                    parts.append(suffixe) # On remet le suffixe à la fin
                    new_base = '_'.join(parts)
            
            # Si un renommage est nécessaire, on le planifie pour TOUS les fichiers associés
            if new_base != old_base:
                extensions = ['.json', '.nii', '.nii.gz', '.tsv']
                for ext in extensions:
                    if (old_base + ext) in files:
                        rel_dir = os.path.relpath(root, src_dir)
                        renommages_prevus.append({
                            'rel_dir': rel_dir,
                            'old_file': old_base + ext,
                            'new_file': new_base + ext
                        })

    # --- ÉTAPE 2 : ÉCRITURE DU FICHIER LOG (EXHAUSTIF) ---
    nom_fichier_log = "log_renommage_dry_run.txt" if dry_run else "log_renommage_execution.txt"
    
    with open(nom_fichier_log, "w", encoding="utf-8") as log:
        log.write(f"=== RAPPORT DE RENOMMAGE BIDS ===\n")
        log.write(f"Date : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        log.write(f"Mode : {'DRY RUN (Aucune modification)' if dry_run else 'EXÉCUTION RÉELLE'}\n")
        log.write(f"Dossier source : {src_dir}\n")
        log.write(f"Dossier cible : {dst_dir}\n")
        log.write(f"Total des fichiers concernés : {len(renommages_prevus)}\n")
        log.write("="*40 + "\n\n")
        
        for r in renommages_prevus:
            log.write(f"Dossier : {r['rel_dir']}\n")
            log.write(f"  [-] Ancien : {r['old_file']}\n")
            log.write(f"  [+] Nouveau: {r['new_file']}\n\n")

    print(f"📋 {len(renommages_prevus)} fichiers vont être renommés (le reste sera copié à l'identique).")
    print(f"📄 La liste INTÉGRALE a été écrite dans le fichier : {nom_fichier_log}")

    # --- ÉTAPE 3 : ARRÊT OU EXÉCUTION ---
    if dry_run:
        print(f"\n{'='*50}")
        print("🛑 FIN DU DRY RUN.")
        print("Aucun fichier n'a été copié, aucun fichier n'a été renommé.")
        print("➡️  Ouvre le fichier log pour vérifier. Si c'est ok, passe DRY_RUN = False.")
        print(f"{'='*50}")
        return

    print(f"\n{'='*50}")
    print("📦 COPIE EN COURS (Cette étape peut prendre du temps)...")
    if not os.path.exists(dst_dir):
        shutil.copytree(src_dir, dst_dir)
        print("✅ Copie terminée !")
    else:
        print(f"⚠️ Le dossier {dst_dir} existe déjà. On applique les renommages directement dedans.")

    print("\n✏️ RENOMMAGE EN COURS...")
    fichiers_renommes_reels = 0
    for r in renommages_prevus:
        old_path = os.path.join(dst_dir, r['rel_dir'], r['old_file'])
        new_path = os.path.join(dst_dir, r['rel_dir'], r['new_file'])

        if os.path.exists(old_path):
            os.rename(old_path, new_path)
            fichiers_renommes_reels += 1

    print(f"\n🎉 EXÉCUTION TERMINÉE ! {fichiers_renommes_reels} fichiers modifiés dans {dst_dir}.")


# --- EXÉCUTION ---
if __name__ == "__main__":
    # ⚠️ MODIFIE CES CHEMINS 
    DOSSIER_SOURCE = "Data/BIDS_FINAL"
    DOSSIER_CIBLE = "Data/BIDS_FINAL_UPGRADE"
    
    # ⚠️ METTRE A 'False' QUAND TU VEUX VRAIMENT COPIER ET RENOMMER
    DRY_RUN = False 
    
    if os.path.exists(DOSSIER_SOURCE):
        simuler_et_traiter_bids(DOSSIER_SOURCE, DOSSIER_CIBLE, dry_run=DRY_RUN)
    else:
        print(f"Erreur : Le dossier source {DOSSIER_SOURCE} n'existe pas.")