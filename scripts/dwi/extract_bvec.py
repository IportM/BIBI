import nibabel as nib
import numpy as np
import sys
import os

def extract_diffusion_info(par_filepath):
    print(f"Analyse du fichier : {par_filepath}")
    
    try:
        # Charger l'image PAR/REC
        img = nib.load(par_filepath)
        header = img.header
        
        # Tenter d'extraire les bvals et bvecs via la méthode intégrée de nibabel
        bvals, bvecs = header.get_bvals_bvecs()
        
        if bvals is not None and len(bvals) > 0 and bvecs is not None:
            print("✅ Succès : Informations de diffusion (bvals/bvecs) trouvées !")
            
            # Préparer les noms de sortie (remplace .PAR par .bval / .bvec)
            base_name = os.path.splitext(par_filepath)[0]
            bval_file = f"{base_name}.bval"
            bvec_file = f"{base_name}.bvec"
            
            # Sauvegarder les bvals (sur une seule ligne, séparés par des espaces)
            np.savetxt(bval_file, bvals, fmt='%d', newline=' ')
            
            # Sauvegarder les bvecs (souvent transposés en 3 lignes de N valeurs)
            np.savetxt(bvec_file, bvecs.T, fmt='%0.6f')
            
            print(f"Fichiers créés :\n- {bval_file}\n- {bvec_file}")
        else:
            print("❌ Échec : Aucune donnée de diffusion trouvée dans ce fichier PAR.")
            print("Cela signifie que cette image n'est probablement pas une séquence de diffusion brute, ou que l'en-tête est incomplet.")
            
    except Exception as e:
        print(f"Une erreur s'est produite lors de la lecture : {e}")

# Utilisation du script (remplace par le chemin de ton fichier qui pose problème)
if __name__ == "__main__":
    # Tu peux mettre le nom de ton fichier défectueux ici :
    mon_fichier_par = "Data/Data_raw_BILGIN/Ses-1/DBIEX_6_1.PAR"
    extract_diffusion_info(mon_fichier_par)