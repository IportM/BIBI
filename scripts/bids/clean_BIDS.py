import os
import shutil
import json
from datetime import datetime

def obtenir_sessions_de_reference(bids_ref_dir):
    """Parcourt le dossier BIDS de référence pour lister les sessions valides."""
    sessions_valides = {}
    if not os.path.exists(bids_ref_dir):
        print(f"⚠️  Dossier de référence introuvable : {bids_ref_dir}")
        return sessions_valides

    for sub_item in os.listdir(bids_ref_dir):
        if sub_item.startswith('sub-'):
            sub_path = os.path.join(bids_ref_dir, sub_item)
            if os.path.isdir(sub_path):
                sessions = [s for s in os.listdir(sub_path) if s.startswith('ses-') and os.path.isdir(os.path.join(sub_path, s))]
                sessions_valides[sub_item] = sessions
    return sessions_valides

def evaluer_session(session_path, sujet, session_id, ref_sessions):
    """Analyse une session : elle reste si elle est dans la REF ou si elle contient anat/dwi/rest."""
    raisons_de_garder = set() 
    
    if session_id in ref_sessions.get(sujet, []):
        raisons_de_garder.add('Dossier de Réf')

    for root, dirs, files in os.walk(session_path):
        dossier_parent = os.path.basename(root)
        
        for file in files:
            file_lower = file.lower()
            
            if 't1w' in file_lower or 't2w' in file_lower:
                raisons_de_garder.add('Anat')
            
            if dossier_parent == 'dwi' and (file.endswith('.nii') or file.endswith('.nii.gz')):
                raisons_de_garder.add('DWI')
            
            if 'task-rest' in file_lower or 'task-repos' in file_lower:
                raisons_de_garder.add('Rest')

            if file.endswith('.json'):
                try:
                    with open(os.path.join(root, file), 'r', encoding='utf-8') as f:
                        data = json.load(f)
                        comment = str(data.get('ImageComments', '')).lower().strip()
                        if comment.startswith('repos') or comment.startswith('rest'):
                            raisons_de_garder.add('Rest')
                except:
                    pass

    doit_etre_gardee = len(raisons_de_garder) > 0
    return doit_etre_gardee, list(raisons_de_garder)

def filtrer_bids(bids_source, bids_ref, dry_run=True):
    # Initialisation du système de log
    lignes_log = []
    
    def log_print(texte=""):
        """Affiche dans le terminal ET sauvegarde pour le fichier log"""
        print(texte)
        lignes_log.append(texte)

    log_print(f"\n{'='*70}")
    log_print(f"🛡️  MODE : {'🔍 DRY RUN (Simulation)' if dry_run else '⚠️ NETTOYAGE RÉEL (Suppressions)'}")
    log_print(f"📅 Date : {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    log_print(f"{'='*70}\n")

    log_print("1️⃣ Lecture du dossier de référence...")
    ref_sessions = obtenir_sessions_de_reference(bids_ref)
    
    log_print("2️⃣ Analyse des sessions du dossier BIDS cible...\n")
    
    sessions_a_supprimer = []
    stats = {'gardees': 0, 'supprimees': 0}
    details_sujets = {}

    for sujet_dossier in sorted(os.listdir(bids_source)):
        if not sujet_dossier.startswith('sub-'):
            continue
            
        sujet_path = os.path.join(bids_source, sujet_dossier)
        if not os.path.isdir(sujet_path):
            continue
            
        details_sujets[sujet_dossier] = []
            
        for session_dossier in sorted(os.listdir(sujet_path)):
            if not session_dossier.startswith('ses-'):
                continue
                
            session_path = os.path.join(sujet_path, session_dossier)
            
            garder, raisons = evaluer_session(session_path, sujet_dossier, session_dossier, ref_sessions)
            
            if garder:
                log_print(f"✅ CONSERVÉ  : {sujet_dossier}/{session_dossier}")
                stats['gardees'] += 1
                details_sujets[sujet_dossier].append({
                    'session': session_dossier,
                    'raisons': raisons
                })
            else:
                log_print(f"❌ À SUPPRIMER : {sujet_dossier}/{session_dossier}")
                sessions_a_supprimer.append(session_path)
                stats['supprimees'] += 1

    # --- AFFICHAGE : RÉSUMÉ DÉTAILLÉ PAR SUJET ---
    log_print(f"\n{'='*70}")
    log_print("👥 DÉTAIL DES SESSIONS CONSERVÉES PAR SUJET :")
    for sujet, sessions_gardees in details_sujets.items():
        if len(sessions_gardees) == 0:
            log_print(f"  🚨 {sujet} : 0 session (Toutes les données seront supprimées !)")
        else:
            log_print(f"  • {sujet} : {len(sessions_gardees)} session(s)")
            for s in sorted(sessions_gardees, key=lambda x: x['session']):
                raisons_str = " + ".join(s['raisons'])
                log_print(f"      ↳ {s['session']}  [{raisons_str}]")

    # --- AFFICHAGE GLOBAL ET EXÉCUTION ---
    log_print(f"\n{'='*70}")
    log_print(f"📊 BILAN GLOBAL : {stats['gardees']} sessions conservées | {stats['supprimees']} sessions à supprimer.")
    
    if dry_run:
        log_print("🛑 FIN DU DRY RUN. Aucune donnée n'a été effacée.")
        log_print("➡️  Vérifie les résultats. Si c'est OK, passe DRY_RUN = False.")
    else:
        if sessions_a_supprimer:
            log_print(f"⚠️ DÉBUT DE LA PURGE...")
            for chemin in sessions_a_supprimer:
                if os.path.exists(chemin):
                    shutil.rmtree(chemin)
            log_print("✅ PURGE TERMINÉE !")
        else:
            log_print("✨ Le dossier était déjà propre, rien à supprimer.")
    log_print(f"{'='*70}")

    # --- CRÉATION DU FICHIER LOG ---
    nom_fichier_log = "log_nettoyage_dry_run.txt" if dry_run else "log_nettoyage_execution.txt"
    try:
        with open(nom_fichier_log, "w", encoding="utf-8") as f:
            f.write("\n".join(lignes_log))
        print(f"\n📄 Un rapport complet a été sauvegardé dans : {nom_fichier_log}")
    except Exception as e:
        print(f"\n❌ Erreur lors de la création du fichier log : {e}")

# --- EXÉCUTION ---
if __name__ == "__main__":
    # ⚠️ DOSSIER À NETTOYER
    DOSSIER_SOURCE = "Data/BIDS_FINAL_UPGRADE"
    
    # ⚠️ DOSSIER DE RÉFÉRENCE (Celui qui contient les sessions valides à garder)
    DOSSIER_REFERENCE = "Data/BIDS_BILGIN_RENAMED"
    
    # ⚠️ PASSER A False POUR ACTIVER LA SUPPRESSION DÉFINITIVE
    DRY_RUN = False 
    
    if os.path.exists(DOSSIER_SOURCE):
        filtrer_bids(DOSSIER_SOURCE, DOSSIER_REFERENCE, dry_run=DRY_RUN)
    else:
        print(f"Erreur : Le dossier source {DOSSIER_SOURCE} est introuvable.")