#!/usr/bin/env python3
import os
from pathlib import Path

def comparer_t0_et_bids(chemin_dossier_t0, chemin_bids, fichier_sortie="comparaison_t0_dwi.txt"):
    dossier_t0 = Path(chemin_dossier_t0)
    dossier_bids = Path(chemin_bids)

    # --- 1. VÉRIFICATION DES DOSSIERS ---
    if not dossier_t0.exists():
        print(f"❌ Erreur : Le dossier source {chemin_dossier_t0} est introuvable.")
        return
    if not dossier_bids.exists():
        print(f"❌ Erreur : Le dossier BIDS {chemin_bids} est introuvable.")
        return

    # --- 2. LECTURE DU DOSSIER T0 ---
    elements_t0 = [p.name for p in dossier_t0.iterdir() if 't0' in p.name.lower()]
    ids_t0 = set([nom.split('.')[0] for nom in elements_t0])
    
    print(f"🔍 {len(ids_t0)} identifiants 't0' trouvés dans le dossier source.")

    # --- 3. LECTURE DU DOSSIER BIDS ET VÉRIFICATION DWI ---
    sujets_bids = [d for d in dossier_bids.iterdir() if d.is_dir() and d.name.startswith('sub-')]
    
    bids_avec_dwi = set()
    bids_sans_dwi = set()

    for dossier_sujet in sujets_bids:
        id_bids_nettoye = dossier_sujet.name.replace('sub-', '')
        
        if list(dossier_sujet.rglob('dwi')):
            bids_avec_dwi.add(id_bids_nettoye)
        else:
            bids_sans_dwi.add(id_bids_nettoye)

    # --- 4. CROISEMENT DES DONNÉES ---
    t0_avec_dwi = ids_t0.intersection(bids_avec_dwi)
    t0_sans_dwi = ids_t0.intersection(bids_sans_dwi)
    t0_absents_bids = ids_t0 - (bids_avec_dwi.union(bids_sans_dwi))

    # --- 5. CRÉATION DU RAPPORT ---
    t0_avec_dwi = sorted(list(t0_avec_dwi))
    t0_sans_dwi = sorted(list(t0_sans_dwi))
    t0_absents_bids = sorted(list(t0_absents_bids))

    lignes_rapport = [
        "="*70,
        "📊 RAPPORT DE COMPARAISON : DOSSIER T0 vs BIDS (DWI)",
        "="*70,
        f"Total des 't0' trouvés dans le dossier d'origine : {len(ids_t0)}",
        "-"*70,
        f"✅ 't0' présents dans BIDS AVEC un dossier DWI   : {len(t0_avec_dwi)}",
        f"⚠️ 't0' présents dans BIDS MAIS SANS dossier DWI  : {len(t0_sans_dwi)}",
        f"❌ 't0' totalement INTROUVABLES dans le BIDS      : {len(t0_absents_bids)}",
        "\n" + "="*70,
        "📑 DÉTAIL DES LISTES",
        "="*70,
        
        "\n👉 ✅ ONT UN DWI :",
        ", ".join(t0_avec_dwi) if t0_avec_dwi else "Aucun",
        
        "\n👉 ⚠️ SONT DANS BIDS MAIS N'ONT PAS DE DWI :",
        ", ".join(t0_sans_dwi) if t0_sans_dwi else "Aucun",
        
        "\n👉 ❌ NE SONT MÊME PAS DANS LE DOSSIER BIDS :",
        ", ".join(t0_absents_bids) if t0_absents_bids else "Aucun (Tous tes 't0' ont bien été convertis en 'sub-t0' !)"
    ]

    texte_final = "\n".join(lignes_rapport)

    # --- SAUVEGARDE À CÔTÉ DU SCRIPT ---
    # __file__ correspond au chemin de ce script Python
    dossier_script = Path(__file__).parent.resolve()
    chemin_fichier = dossier_script / fichier_sortie
    
    with open(chemin_fichier, "w", encoding="utf-8") as f:
        f.write(texte_final)
        
    print(texte_final)
    print(f"\n📄 Le rapport a été sauvegardé ici : {chemin_fichier}")

# --- EXÉCUTION ---
# Remplace par tes vrais chemins !
dossier_avec_les_t0 = "/data/datasets/3tvs/derivatives/diffusion/BILGIN_all_raw_data" 
dossier_bids_converti = "Data/BIDS_BILGIN"

comparer_t0_et_bids(dossier_avec_les_t0, dossier_bids_converti)