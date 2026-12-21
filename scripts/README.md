# Scripts BIBI

Pour distinguer les etapes de construction des essais et des analyses :
[provenance de la base finale](PROVENANCE_BIDS.md).

Rangement des scripts du projet. Le dossier `Data` n'a pas ete modifie.

Les chemins vers les donnees locales sont relatifs au projet. Depuis un
sous-dossier du depot, revenir a sa racine avant de lancer un script :

```bash
cd "$(git rev-parse --show-toplevel)"
python scripts/<categorie>/<script>.py
```

## Categories

- `audit/`: controles, comparaisons, comptages et rapports BIDS/PAR.
- `bids/`: conversion, renommage, fusion, nettoyage et reorganisation BIDS.
  - `fusion_sessions_final_upgrade.py`: fusionne `BIDS_FINAL_UPGRADE` en
    `ses-01` pour anat/dwi/rest, `ses-02` pour `SESSION_BOLD1`, et `ses-03`
    pour `SESSION_BOLD2`.
- `dwi/`: scripts lies aux fichiers DWI, bvec/bval et corrections diffusion.
- `excel/`: nettoyage, verification et enrichissement des fichiers tableurs/TSV.
- `metadata/`: JSON, ImageComments, participants et extraction de taches.
- `import_export/`: copies et exports specialises.
- `scratch/`: scripts temporaires, tests ponctuels ou exploration.

## Fichiers laisses a la racine

Les fichiers Excel, CSV, TSV, logs, `config.json`, `resources/`, `data.bvec`
et les autres resultats ont ete laisses en place pour ne pas casser les chemins
existants.
