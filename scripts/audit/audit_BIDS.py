import os
import json

def auditer_dataset_bids(bids_dir):
    if not os.path.exists(bids_dir):
        print(f"❌ Erreur : Le dossier {bids_dir} est introuvable.")
        return

    # Utilisation de sets pour éviter les doublons
    sujets_total = set()
    sujets_dwi = set()
    sujets_fun = set()

    # 1. Identifier tous les sujets à la racine du dossier BIDS
    for sub in os.listdir(bids_dir):
        if sub.startswith('sub-') and os.path.isdir(os.path.join(bids_dir, sub)):
            sujets_total.add(sub)

    print(f"🔍 Analyse en cours de {len(sujets_total)} dossiers sujets...")

    # 2. Parcourir chaque sujet pour vérifier le contenu
    for sujet in sujets_total:
        chemin_sujet = os.path.join(bids_dir, sujet)
        
        # Pour optimiser, on retient si on a déjà trouvé ce qu'on cherche pour ce sujet
        dwi_trouve = False
        fun_trouve = False

        for root, dirs, files in os.walk(chemin_sujet):
            dossier_parent = os.path.basename(root)
            
            for f in files:
                # Vérifier la présence d'imagerie de diffusion (DWI)
                if not dwi_trouve and dossier_parent == 'dwi' and (f.endswith('.nii') or f.endswith('.nii.gz')):
                    sujets_dwi.add(sujet)
                    dwi_trouve = True

                # Vérifier la présence de la tâche 'fun' dans les métadonnées
                if not fun_trouve and f.endswith('.json'):
                    chemin_json = os.path.join(root, f)
                    try:
                        with open(chemin_json, 'r', encoding='utf-8') as json_file:
                            data = json.load(json_file)
                            # Extraction propre et conversion en minuscules
                            comment = str(data.get('ImageComments', '')).lower().strip()
                            if comment.startswith('fun'):
                                sujets_fun.add(sujet)
                                fun_trouve = True
                    except Exception:
                        pass # Ignore les JSON corrompus ou illisibles

    # 3. Calculs des intersections et différences
    sujets_sans_fun = sujets_total - sujets_fun
    sujets_complets = sujets_dwi.intersection(sujets_fun) # L'intersection mathématique !

    # 4. Affichage du rapport
    print(f"\n{'='*60}")
    print("📊 AUDIT FINAL DU DATASET BIDS")
    print(f"{'='*60}\n")
    print(f"👥 Nombre TOTAL de sujets              : {len(sujets_total)}")
    print("-" * 60)
    print(f"🎮 Sujets AVEC tâche 'fun'             : {len(sujets_fun)}")
    print(f"⚠️  Sujets SANS tâche 'fun'             : {len(sujets_sans_fun)}")
    print("-" * 60)
    print(f"🧠 Sujets AVEC diffusion (DWI)         : {len(sujets_dwi)}")
    print(f"⭐ Sujets COMPLETS (DWI + tâche 'fun') : {len(sujets_complets)}")
    print(f"{'='*60}\n")

    # Affichage des anomalies pour t'aider à vérifier
    if sujets_sans_fun:
        print("📝 Aperçu des sujets SANS la tâche 'fun' :")
        echantillon = sorted(list(sujets_sans_fun))
        # N'affiche que les 15 premiers pour ne pas polluer l'écran si y'en a beaucoup
        print("  • " + ", ".join(echantillon[:15]) + ("..." if len(echantillon) > 15 else ""))

if __name__ == "__main__":
    # ⚠️ REMPLACE PAR LE CHEMIN DE TON DOSSIER BIDS
    DOSSIER_BIDS = "Data/BIDS_FINAL_UPGRADE"
    
    auditer_dataset_bids(DOSSIER_BIDS)