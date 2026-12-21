import os

def verifier_presence_dwi(chemin_sujet):
    """
    Parcourt le dossier d'un sujet pour vérifier s'il possède au moins 
    un dossier 'dwi' contenant une image NIfTI.
    """
    if not os.path.exists(chemin_sujet):
        return False
        
    for root, dirs, files in os.walk(chemin_sujet):
        dossier_parent = os.path.basename(root)
        
        if dossier_parent == 'dwi':
            for f in files:
                # S'il y a au moins un fichier NIfTI dans le dossier dwi, c'est validé !
                if f.endswith('.nii') or f.endswith('.nii.gz'):
                    return True 
                    
    return False

def comparer_dwi_bids(bids_1, bids_2):
    print(f"\n{'='*70}")
    print("🔍 VÉRIFICATION CIBLÉE : PRÉSENCE DES DONNÉES 'DWI'")
    print(f"{'='*70}\n")
    
    # On liste tous les sujets du Dossier 1
    sujets_bids_1 = [d for d in os.listdir(bids_1) if d.startswith('sub-') and os.path.isdir(os.path.join(bids_1, d))]
    
    sujets_absents = []
    sujets_sans_dwi = []
    sujets_valides = []

    for sujet in sorted(sujets_bids_1):
        chemin_sujet_bids_2 = os.path.join(bids_2, sujet)
        
        # 1. Le sujet a-t-il un dossier dans BIDS 2 ?
        if not os.path.exists(chemin_sujet_bids_2):
            sujets_absents.append(sujet)
            continue
            
        # 2. Le sujet a-t-il du DWI valide dans BIDS 2 ?
        if verifier_presence_dwi(chemin_sujet_bids_2):
            sujets_valides.append(sujet)
        else:
            sujets_sans_dwi.append(sujet)

    # --- AFFICHAGE DES RÉSULTATS ---
    print(f"📊 Sujets cibles (issus du Dossier 1) : {len(sujets_bids_1)}")
    print("-" * 70)
    print(f"✅ Sujets AVEC dwi dans le Dossier 2  : {len(sujets_valides)}")
    print(f"⚠️ Sujets SANS dwi dans le Dossier 2  : {len(sujets_sans_dwi)}")
    print(f"❌ Sujets totalement absents          : {len(sujets_absents)}")
    print("-" * 70)

    # Détail des anomalies
    if sujets_sans_dwi:
        print("\n🚨 LISTE DES SUJETS PRÉSENTS MAIS SANS DONNÉES 'DWI' :")
        for s in sujets_sans_dwi:
            print(f"  • {s}")
            
    if sujets_absents:
        print("\n🚨 LISTE DES SUJETS TOTALEMENT ABSENTS DU DOSSIER 2 :")
        for s in sujets_absents:
            print(f"  • {s}")
            
    if not sujets_sans_dwi and not sujets_absents:
        print("\n🎉 Parfait ! Tous les sujets du Dossier 1 ont bien été trouvés avec du DWI dans le Dossier 2.")
        
    print(f"\n{'='*70}")

# --- EXÉCUTION ---
if __name__ == "__main__":
    # ⚠️ MODIFIE CES CHEMINS VERS TES DOSSIERS
    DOSSIER_1 = "Data/BIDS_dwi"
    DOSSIER_2 = "Data/BIDS_FINAL_UPGRADE"
    
    if os.path.exists(DOSSIER_1) and os.path.exists(DOSSIER_2):
        comparer_dwi_bids(DOSSIER_1, DOSSIER_2)
    else:
        print("Erreur : L'un des deux dossiers n'existe pas. Vérifie tes chemins.")