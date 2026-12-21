import os
import glob
import tarfile
import shutil
import subprocess
import time
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
import argparse
from collections import defaultdict

def get_info_from_tar(tar_path):
    """
    PLAN A : Cherche n'importe quel fichier .xml dans l'archive.
    """
    date_obj = None
    subject_id = None
    
    try:
        with tarfile.open(tar_path, "r:gz") as tar:
            xml_files = [m for m in tar.getmembers() if m.name.lower().endswith('.xml')]
            
            for xml_member in xml_files:
                try:
                    f = tar.extractfile(xml_member)
                    content = f.read()
                    root = ET.fromstring(content)
                    
                    code_node = root.find(".//code_patient")
                    if code_node is not None and code_node.text:
                        temp_id = code_node.text.strip()
                        if temp_id: subject_id = temp_id
                    
                    if subject_id:
                        date_node = root.find(".//date")
                        if date_node is not None and date_node.text:
                            try:
                                date_obj = datetime.strptime(date_node.text.strip(), "%d%m%Y")
                            except ValueError: pass
                        break
                except Exception: continue
    except Exception: return None, None
    return date_obj, subject_id

def get_info_fallback(tar_path):
    """
    PLAN B : Nom de fichier + Date modif.
    """
    filename = os.path.basename(tar_path)
    match = re.search(r"(t0\d+)", filename)
    subject_id = match.group(1) if match else None
    
    try:
        timestamp = os.path.getmtime(tar_path)
        date_obj = datetime.fromtimestamp(timestamp)
    except:
        date_obj = datetime.now()
    
    return date_obj, subject_id

def main():
    parser = argparse.ArgumentParser(description="Automatisation BIDS - Mode Reprise")
    parser.add_argument("--input", required=True, help="Dossier contenant les .tar.gz")
    parser.add_argument("--output", required=True, help="Dossier racine de sortie BIDS")
    parser.add_argument("--config", required=True, help="Chemin vers le fichier de config JSON")
    parser.add_argument("--subject", required=False, help="OPTIONNEL: ID du sujet.")
    parser.add_argument("--force", action="store_true", help="Si activé, refait même les sujets déjà existants.")
    
    args = parser.parse_args()

    start_time = time.time()
    print(f"⏱️  Démarrage... Analyse du dossier : {args.input}")
    
    if not os.path.isdir(args.input):
        raise FileNotFoundError(f"Dossier d'entrée introuvable: {args.input}")
    
    # --- 1. SCAN DES FICHIERS ---
    all_subjects_data = defaultdict(list)
    files = glob.glob(os.path.join(args.input, "*.tar.gz"))
    
    print(f"🔍 Scan des {len(files)} archives en cours...")
    
    for i, tar_file in enumerate(files):
        # Plan A
        date_obj, sub_id = get_info_from_tar(tar_file)
        
        # Plan B
        if not sub_id:
            date_obj_fb, sub_id_fb = get_info_fallback(tar_file)
            if sub_id_fb:
                sub_id = sub_id_fb
                if not date_obj: date_obj = date_obj_fb
        
        if sub_id:
            sub_id = sub_id.strip()
            all_subjects_data[sub_id].append({'path': tar_file, 'date': date_obj})

        if i % 50 == 0:
            print(f"   Traités: {i}/{len(files)}...", end="\r")

    print(f"\n✅ Scan terminé. Total patients trouvés dans les sources : {len(all_subjects_data)}")

    # --- 2. FILTRAGE SUJETS ---
    subjects_to_process = {}
    
    # Vérification des dossiers existants (Mode Reprise)
    existing_subjects = set()
    if os.path.isdir(args.output):
        for item in os.listdir(args.output):
            if item.startswith("sub-") and os.path.isdir(os.path.join(args.output, item)):
                # On retire 'sub-' pour avoir juste l'ID (ex: sub-t0123 -> t0123)
                existing_subjects.add(item.replace("sub-", ""))

    # Sélection des sujets à traiter
    if args.subject:
        # Mode ciblé (un seul sujet)
        target = args.subject
        if target in all_subjects_data:
            if target in existing_subjects and not args.force:
                print(f"⚠️  Le sujet {target} existe déjà. Ajoutez --force pour le refaire.")
                return
            subjects_to_process[target] = all_subjects_data[target]
        else:
            print(f"❌ ERREUR : Sujet '{target}' introuvable dans les sources.")
            return
    else:
        # Mode Global : On filtre ceux déjà faits
        skipped_count = 0
        for sub_id, data in all_subjects_data.items():
            if sub_id in existing_subjects and not args.force:
                skipped_count += 1
                # On ne l'ajoute PAS à subjects_to_process
            else:
                subjects_to_process[sub_id] = data
        
        if skipped_count > 0:
            print(f"⏩  INFO : {skipped_count} sujets ont été ignorés car le dossier 'sub-XXX' existe déjà.")
            print(f"    (Utilisez --force pour tout écraser si nécessaire)")

    print(f"🚀  Début du traitement pour {len(subjects_to_process)} sujets restants.")
    print("-" * 30)

    # --- 3. TRAITEMENT ---
    stats = {'sessions_success': 0, 'sessions_failed': 0, 'failed_subjects': set()}

    for sub_id, archives in subjects_to_process.items():
        print(f"\n👤 Patient {sub_id} ({len(archives)} sessions)")
        
        archives.sort(key=lambda x: x['date'])
        
        for i, archive in enumerate(archives):
            session_id = f"{i+1:02d}"
            
            temp_dir = os.path.join(args.output, f"tmp_{sub_id}_ses-{session_id}")
            if os.path.exists(temp_dir): shutil.rmtree(temp_dir)
            os.makedirs(temp_dir, exist_ok=True)

            try:
                subprocess.run(["tar", "-xf", archive['path'], "-C", temp_dir], check=True, stdout=subprocess.DEVNULL)
                
                cmd = [
                    "dcm2bids",
                    "-d", temp_dir,
                    "-p", sub_id,
                    "-s", session_id,
                    "-c", args.config,
                    "-o", args.output,
                ]
                
                result = subprocess.run(cmd, capture_output=True, text=True)
                
                if result.returncode == 0:
                    print(f"   ✅ Ses-{session_id} convertie.")
                    stats['sessions_success'] += 1
                else:
                    print(f"   ❌ Ses-{session_id} échec.")
                    err_msg = '\n'.join(result.stderr.splitlines()[-2:])
                    print(f"      Erreur: {err_msg}")
                    stats['sessions_failed'] += 1
                    stats['failed_subjects'].add(sub_id)

            except Exception as e:
                print(f"   ❌ Erreur système : {e}")
                stats['sessions_failed'] += 1
            
            finally:
                if os.path.exists(temp_dir):
                    shutil.rmtree(temp_dir, ignore_errors=True)

    print("\n" + "="*60)
    print(f"🏁 FIN DU TRAITEMENT")
    print(f"Succès : {stats['sessions_success']} | Echecs : {stats['sessions_failed']}")
    if stats['failed_subjects']:
        print(f"Sujets avec erreurs : {', '.join(list(stats['failed_subjects']))}")
    print("="*60)

if __name__ == "__main__":
    main()