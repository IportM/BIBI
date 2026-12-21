import os
import shutil
import json
import re

def obtenir_sessions_de_reference(bids_ref_dir):
    """Parcourt le dossier BIDS de référence et retourne un dictionnaire {sujet: [sessions]}"""
    sessions_valides = {}
    
    if not os.path.exists(bids_ref_dir):
        print(f"⚠️ Attention : Le dossier de référence {bids_ref_dir} est introuvable.")
        return sessions_valides

    for sub_item in os.listdir(bids_ref_dir):
        if sub_item.startswith('sub-'):
            sub_path = os.path.join(bids_ref_dir, sub_item)
            if os.path.isdir(sub_path):
                sessions = [s for s in os.listdir(sub_path) if s.startswith('ses-') and os.path.isdir(os.path.join(sub_path, s))]
                sessions_valides[sub_item] = sessions
                
    return sessions_valides

def scanner_sessions_fun(bids_source_dir):
    """Cherche toutes les sessions ayant un ImageComments commençant par 'fun' dans le dossier source."""
    sessions_fun_par_sujet = {}
    
    for root, dirs, files in os.walk(bids_source_dir):
        # On cherche uniquement les fichiers JSON dans le sous-dossier 'func' ou 'anat'
        json_files = [f for f in files if f.endswith('.json')]
        
        for json_file in json_files:
            match_sub = re.search(r'(sub-[a-zA-Z0-9]+)', json_file)
            match_ses = re.search(r'(ses-[a-zA-Z0-9]+)', json_file)
            
            if not match_sub or not match_ses:
                continue
                
            sujet = match_sub.group(1)
            session = match_ses.group(1)
            
            filepath = os.path.join(root, json_file)
            try:
                with open(filepath, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    comment = str(data.get('ImageComments', '')).lower()
                    
                    if comment.startswith('fun'):
                        if sujet not in sessions_fun_par_sujet:
                            sessions_fun_par_sujet[sujet] = set()
                        sessions_fun_par_sujet[sujet].add(session)
            except Exception:
                continue
                
    return sessions_fun_par_sujet

def nettoyer_sessions(bids_source, bids_ref, dry_run=True):
    print(f"\n{'='*60}")
    print(f"🧹 MODE : {'🔍 DRY RUN (Simulation)' if dry_run else '⚠️ SUPPRESSION RÉELLE'}")
    print(f"{'='*60}\n")

    # 1. Obtenir les sessions "officielles" depuis le dossier de référence
    print("1️⃣ Lecture du dossier BIDS de référence...")
    ref_sessions = obtenir_sessions_de_reference(bids_ref)
    
    # 2. Obtenir les sessions "fun" du dossier source
    print("2️⃣ Analyse du dossier BIDS source (recherche des 'funXXX')...")
    source_fun_sessions = scanner_sessions_fun(bids_source)
    
    sessions_a_supprimer = []
    
    print("\n3️⃣ Identification des anomalies :")
    for sujet, sessions in source_fun_sessions.items():
        if len(sessions) >= 3:
            sessions_list = sorted(list(sessions))
            bonnes_sessions = ref_sessions.get(sujet, [])
            
            # Trouver les sessions en trop (présentes dans la source, mais pas dans la ref)
            sessions_en_trop = [s for s in sessions_list if s not in bonnes_sessions]
            
            print(f"  • {sujet} a {len(sessions_list)} sessions 'fun' : {sessions_list}")
            
            if not bonnes_sessions:
                print(f"    ❌ Attention : {sujet} n'existe pas dans le dossier de référence !")
            elif not sessions_en_trop:
                print(f"    ✅ Bizarre : Les {len(sessions_list)} sessions sont TOUTES dans le dossier de référence.")
            else:
                print(f"    🗑️  À SUPPRIMER : {sessions_en_trop}")
                for ses in sessions_en_trop:
                    chemin_a_supprimer = os.path.join(bids_source, sujet, ses)
                    sessions_a_supprimer.append(chemin_a_supprimer)

    # 4. Suppression
    print(f"\n{'='*60}")
    if dry_run:
        print(f"🛑 FIN DU DRY RUN. {len(sessions_a_supprimer)} dossiers de sessions seraient supprimés.")
        print("Vérifie la liste ci-dessus. Si c'est correct, passe DRY_RUN = False.")
    else:
        print(f"⚠️ DÉBUT DE LA SUPPRESSION...")
        dossiers_supprimes = 0
        for chemin in sessions_a_supprimer:
            if os.path.exists(chemin):
                shutil.rmtree(chemin) # Supprime le dossier complet de la session
                print(f"  [-] Supprimé : {chemin}")
                dossiers_supprimes += 1
        print(f"\n✅ TERMINÉ ! {dossiers_supprimes} sessions ont été effacées définitivement.")
    print(f"{'='*60}")

# --- EXÉCUTION ---
if __name__ == "__main__":
    # ⚠️ DOSSIER À NETTOYER
    DOSSIER_SOURCE = "Data/BIDS_FINAL"
    
    # ⚠️ DOSSIER CONTENANT SEULEMENT LES BONNES SESSIONS FUN
    DOSSIER_REFERENCE = "Data/BIDS_BILGIN_RENAMED"
    
    # ⚠️ PASSER A False POUR ACTIVER LA SUPPRESSION DÉFINITIVE
    DRY_RUN = False 
    
    nettoyer_sessions(DOSSIER_SOURCE, DOSSIER_REFERENCE, dry_run=DRY_RUN)