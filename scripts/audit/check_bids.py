#!/usr/bin/env python3
import os
from pathlib import Path

def analyser_et_exporter_bids(chemin_bids, nom_fichier_sortie="rapport_donnees_manquantes.txt"):
    racine = Path(chemin_bids)
    
    if not racine.exists():
        print(f"Erreur : Le dossier {chemin_bids} n'existe pas.")
        return

    # Récupérer tous les dossiers sujets
    sujets = [d for d in racine.iterdir() if d.is_dir() and d.name.startswith('sub-')]
    sujets.sort() # Ordre alphabétique
    
    tous_les_noms = [d.name for d in sujets]
    
    # Listes temporaires pour ceux qui ONT les données
    sujets_dwi_dossier = []
    sujets_dwi_complet = []
    sujets_task_rest = []
    sujets_t1w_t2w = []
    
    print("Analyse en cours... Recherche des données manquantes...")

    for dossier_sujet in sujets:
        nom = dossier_sujet.name
        
        # 1 & 2. Dossier DWI et fichiers .bvec/.bval
        dossiers_dwi = list(dossier_sujet.rglob('dwi'))
        if dossiers_dwi:
            sujets_dwi_dossier.append(nom)
            
            dwi_complet = False
            for dwi in dossiers_dwi:
                if any(dwi.glob('*.bval')) and any(dwi.glob('*.bvec')):
                    dwi_complet = True
                    break
            if dwi_complet:
                sujets_dwi_complet.append(nom)
                
        # 3. Tâche rest
        if any(dossier_sujet.rglob('*task-rest*')):
            sujets_task_rest.append(nom)
            
        # 4. T1w et T2w
        if any(dossier_sujet.rglob('*T1w*')) and any(dossier_sujet.rglob('*T2w*')):
            sujets_t1w_t2w.append(nom)

    # --- CALCUL DES SUJETS QUI N'ONT *PAS* LES DONNÉES ---
    sujets_sans_dwi = [nom for nom in tous_les_noms if nom not in sujets_dwi_dossier]
    sujets_dwi_incomplet = [nom for nom in sujets_dwi_dossier if nom not in sujets_dwi_complet]
    sujets_sans_task_rest = [nom for nom in tous_les_noms if nom not in sujets_task_rest]
    sujets_sans_t1w_t2w = [nom for nom in tous_les_noms if nom not in sujets_t1w_t2w]

    # --- PRÉPARATION DU TEXTE À EXPORTER ---
    lignes_rapport = [
        "="*70,
        f"📊 RAPPORT DU DATASET BIDS : {racine.name}",
        "="*70,
        f"Nombre total de sujets analysés                 : {len(sujets)}",
        f"Sujets avec au moins un dossier 'dwi'           : {len(sujets_dwi_dossier)}",
        f"Sujets avec dossier 'dwi' complet (bvec & bval) : {len(sujets_dwi_complet)}",
        f"Sujets avec des données task-rest               : {len(sujets_task_rest)}",
        f"Sujets avec des données T1w ET T2w              : {len(sujets_t1w_t2w)}",
        "-"*70,
        f"⚠️ Sujets AVEC dossier DWI mais SANS bvec/bval   : {len(sujets_dwi_incomplet)}",
        f"⚠️ Sujets SANS aucun dossier DWI                 : {len(sujets_sans_dwi)}",
        "\n" + "="*70,
        "="*75,
        f"📊 RAPPORT DES DONNÉES MANQUANTES - DATASET : {racine.name}",
        "="*75,
        f"Nombre total de sujets analysés : {len(sujets)}",
        "-"*75,
        "RÉSUMÉ DES MANQUES :",
        f"❌ Sujets SANS aucun dossier 'dwi'               : {len(sujets_sans_dwi)}",
        f"⚠️ Sujets AVEC dossier 'dwi' mais SANS bvec/bval : {len(sujets_dwi_incomplet)}",
        f"❌ Sujets SANS données 'task-rest'               : {len(sujets_sans_task_rest)}",
        f"❌ Sujets SANS le combo T1w + T2w                : {len(sujets_sans_t1w_t2w)}",
        "\n" + "="*75,
        "📑 LISTES DÉTAILLÉES DES SUJETS INCOMPLETS",
        "="*75,
        
        "\n👉 ❌ SUJETS SANS AUCUN DOSSIER DWI :",
        ", ".join(sujets_sans_dwi) if sujets_sans_dwi else "Aucun (Tous les sujets ont un dossier DWI !)",
        
        "\n👉 ⚠️ SUJETS AVEC DOSSIER DWI MAIS SANS BVEC/BVAL :",
        ", ".join(sujets_dwi_incomplet) if sujets_dwi_incomplet else "Aucun (Tous les dossiers DWI sont complets !)",
        
        "\n👉 ❌ SUJETS SANS TÂCHE 'REST' :",
        ", ".join(sujets_sans_task_rest) if sujets_sans_task_rest else "Aucun (Tous les sujets ont la tâche rest !)",
        
        "\n👉 ❌ SUJETS SANS T1W ET/OU T2W :",
        ", ".join(sujets_sans_t1w_t2w) if sujets_sans_t1w_t2w else "Aucun (Tous les sujets ont bien T1w et T2w !)"
        
        "📑 LISTES DÉTAILLÉES DES SUJETS",
        "="*70,
        
        "\n👉 SUJETS AVEC DWI COMPLET (BVEC & BVAL) :",
        ", ".join(sujets_dwi_complet) if sujets_dwi_complet else "Aucun sujet",
        
        "\n👉 ⚠️ SUJETS AVEC DOSSIER DWI MAIS SANS BVEC/BVAL (À VÉRIFIER) :",
        ", ".join(sujets_dwi_incomplet) if sujets_dwi_incomplet else "Aucun (tout est nickel !)",
        
        "\n👉 ⚠️ SUJETS SANS AUCUN DOSSIER DWI :",
        ", ".join(sujets_sans_dwi) if sujets_sans_dwi else "Aucun",
        
        "\n👉 SUJETS AVEC TÂCHE 'REST' :",
        ", ".join(sujets_task_rest) if sujets_task_rest else "Aucun sujet",
        
        "\n👉 SUJETS AVEC T1W ET T2W :",
        ", ".join(sujets_t1w_t2w) if sujets_t1w_t2w else "Aucun sujet"
    ]


    texte_final = "\n".join(lignes_rapport)

    # --- SAUVEGARDE DANS LE FICHIER .TXT ---
    chemin_fichier = racine.parent / nom_fichier_sortie
    
    with open(chemin_fichier, "w", encoding="utf-8") as f:
        f.write(texte_final)
        
    print(f"\n✅ Analyse terminée !")
    print(f"📄 Le rapport des données manquantes a été sauvegardé ici :\n-> {chemin_fichier.absolute()}")


# --- EXÉCUTION DU SCRIPT ---
# 1. Mets ton vrai chemin ici (sans oublier les guillemets)
chemin_vers_mon_dataset = "Data/BIDS_BILGIN" 

# 2. Lance l'analyse
analyser_et_exporter_bids(chemin_vers_mon_dataset)