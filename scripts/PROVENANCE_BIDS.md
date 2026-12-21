# BILGIN : provenance de la base BIDS

Inventaire historique, pas une suite de commandes a executer. La racine finale
est `Data/BIDS_BILGIN`. Plusieurs scripts visent des noms intermediaires
historiques. Ne pas les rediriger vers la base finale : certains deplacent ou
remplacent des fichiers. Les preuves citees ci-dessous restent sur le serveur.

| Etape | Outils et niveau de preuve |
|---|---|
| Conversion initiale | Conversion dcm2bids/dcm2niix documentee ; voir `bids/auto_bids.py` et la configuration de conversion `config.json` a la racine. La revision historique exacte de la configuration n'est pas etablie. |
| Identification et renommage des runs | La table de correspondance et les journaux renommer_tasks (plusieurs versions) attestent des passes. Ne pas enchainer rename_bids.py, rename_with_copie.py et reorganiser_sessions.py : ordre et interventions manuelles non etablis. |
| Assemblage | Fusion des sources anatomie/repos, fonctionnel et DWI documentee. `bids/fusion_sessions_final_upgrade.py` est une variante intermediaire, pas une etape a appliquer apres la construction par copie. |
| Construction trois sessions | `bids/build_bids_3sessions_copy.py` : bilan final de build_bids_3sessions_copy.log, 32 694 fichiers copies, zero conflit. ses-01 : anatomie, diffusion et repos ; ses-02/03 : batteries fonctionnelles selon la table privee. |
| Curation | `bids/move_short_rest_out_of_final_bids.py` et `bids/restore_available_8min_rest_to_final_bids.py` : mise a part des repos courts et restauration des acquisitions longues disponibles. `bids/restore_240vol_rest_from_parrec_tar.py` examine une autre source : un candidat n'est pas necessairement restaure. `bids/move_anat_t2starw_out_of_final_bids.py` : mise en quarantaine des T2starw. Voir les manifestes de quarantaine et le document local README_WORKFLOW_BIBI.md dans Data. |
| Evenements | Generateurs detailles par tache, puis installation des events detailles (rapport detailed_events_install_report.csv). Les events model-level correspondent a une couche d'analyse distincte. Pour les deux runs sans TDAT individuel, le correctif generate_t0727_missing_events_from_alltdat_merge.py utilise la table fusionnee locale et la variable BILGIN_T0727_TDAT_NAME (correspondance privee obligatoire). BILGIN_ALLTDAT permet de choisir le fichier source. |
| Corrections ulterieures | Les archives current_curation documentent les repetitions fonctionnelles du 11 aout et l'enrichissement des metadonnees de lecture du 13 aout 2026. Ne pas inferer une commande exacte de ces seuls rapports. |
| Orientation anatomique | Dans QualityControl/orientation_audit_T1_T2, prepare_orientation_candidates.sh genere les variantes ; apply_R12_with_backup.sh installe R12 avec sauvegarde. Le manifeste local replacement_manifest.tsv contient 87 T1w et 80 T2w ; APPLY_OK atteste la fin le 4 novembre 2026. Les listes de selection, images candidates et sauvegardes ne sont pas distribuees. Ce correctif concerne les anatomies selectionnees, pas tous les BOLD. |

Les audits et la validation BIDS sont des controles, pas des transformations.
Le rapport du validateur de mai ne valide pas a lui seul les changements de
novembre. fMRIPrep, FastPrep, MRIQC et SPM sont en aval du BIDS brut.
Les archives d'acquisition, tables, interventions manuelles et manifestes
prives restent necessaires pour une reconstruction exacte.
