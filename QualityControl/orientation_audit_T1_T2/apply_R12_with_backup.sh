#!/usr/bin/env bash
set -euo pipefail

# Remplace uniquement les T1w/T2w signales par l'audit d'orientation.
# Mode par defaut : simulation. Utiliser --apply pour modifier BIDS_BILGIN.
# Utiliser --rollback pour restaurer les originaux sauvegardes.

ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
BIDS_ROOT="$ROOT/Data/BIDS_BILGIN"
AUDIT_ROOT="$ROOT/QualityControl/orientation_audit_T1_T2"
CANDIDATE_ROOT="$ROOT/QualityControl/orientation_correction_candidates_all24/variant-R12"
BACKUP_ROOT="$ROOT/Data/BIBI_ARCHIVE_CURATION_20260811/orientation_backup_pre_R12_20261104"

EXPECTED_T1=87
EXPECTED_T2=80
MODE=${1:---dry-run}

case "$MODE" in
  --dry-run|--apply|--rollback) ;;
  *)
    echo "Usage: $0 [--dry-run|--apply|--rollback]" >&2
    exit 1
    ;;
esac

[[ -d "$BIDS_ROOT" ]] || { echo "Base BIDS absente: $BIDS_ROOT" >&2; exit 1; }
[[ -d "$CANDIDATE_ROOT" ]] || { echo "Candidats R12 absents: $CANDIDATE_ROOT" >&2; exit 1; }

restore_backup() {
  local manifest="$BACKUP_ROOT/replacement_manifest.tsv"
  [[ -f "$BACKUP_ROOT/APPLY_OK" ]] || {
    echo "Sauvegarde valide/APPLY_OK introuvable: $BACKUP_ROOT" >&2
    exit 1
  }
  [[ -f "$manifest" ]] || { echo "Manifeste absent: $manifest" >&2; exit 1; }
  [[ ! -e "$BACKUP_ROOT/ROLLBACK_OK" ]] || {
    echo "Un rollback a deja ete termine: $BACKUP_ROOT/ROLLBACK_OK" >&2
    exit 1
  }

  echo "Restauration depuis: $BACKUP_ROOT"
  tail -n +2 "$manifest" | while IFS=$'\t' read -r subject modality source backup candidate; do
    tmp="${source}.rollback-r12-tmp"
    [[ -f "$backup" ]] || { echo "Backup absent: $backup" >&2; exit 1; }
    [[ ! -e "$tmp" ]] || { echo "Fichier temporaire deja present: $tmp" >&2; exit 1; }
    cp -p -- "$backup" "$tmp"
    cmp -s -- "$backup" "$tmp" || { echo "Copie de restauration invalide: $source" >&2; exit 1; }
    mv -- "$tmp" "$source"
    cmp -s -- "$backup" "$source" || { echo "Restauration invalide: $source" >&2; exit 1; }
    echo "RESTORED: $subject $modality"
  done
  printf 'Rollback termine le %s\n' "$(date --iso-8601=seconds)" > "$BACKUP_ROOT/ROLLBACK_OK"
  echo "Rollback termine. La sauvegarde n'a pas ete supprimee."
}

if [[ "$MODE" == --rollback ]]; then
  restore_backup
  exit 0
fi

plan=$(mktemp /tmp/bibi_r12_plan.XXXXXX)
trap 'rm -f -- "$plan"' EXIT
printf 'subject\tmodality\tsource\tbackup\tcandidate\n' > "$plan"

add_to_plan() {
  local subject=$1
  local modality=$2
  local source candidate relative backup

  [[ "$subject" =~ ^sub-t[0-9]{4}$ ]] || {
    echo "Identifiant inattendu dans la liste: $subject" >&2
    exit 1
  }

  source="$BIDS_ROOT/$subject/ses-01/anat/${subject}_ses-01_${modality}.nii.gz"
  candidate="$CANDIDATE_ROOT/$subject/ses-01/anat/${subject}_ses-01_candidate-contentfixR12_${modality}.nii.gz"
  relative=${source#"$BIDS_ROOT"/}
  backup="$BACKUP_ROOT/$relative"

  [[ -f "$source" ]] || { echo "Original absent: $source" >&2; exit 1; }
  [[ -f "$candidate" ]] || { echo "Candidat R12 absent: $candidate" >&2; exit 1; }
  printf '%s\t%s\t%s\t%s\t%s\n' "$subject" "$modality" "$source" "$backup" "$candidate" >> "$plan"
}

t1_count=0
while IFS= read -r subject; do
  [[ -n "$subject" ]] || continue
  add_to_plan "$subject" T1w
  t1_count=$((t1_count + 1))
done < "$AUDIT_ROOT/T1w_visual_candidates.txt"

t2_count=0
while IFS= read -r subject; do
  [[ -n "$subject" ]] || continue
  add_to_plan "$subject" T2w
  t2_count=$((t2_count + 1))
done < "$AUDIT_ROOT/T2w_visual_candidates.txt"

[[ "$t1_count" -eq "$EXPECTED_T1" ]] || {
  echo "Nombre T1w inattendu: $t1_count au lieu de $EXPECTED_T1" >&2
  exit 1
}
[[ "$t2_count" -eq "$EXPECTED_T2" ]] || {
  echo "Nombre T2w inattendu: $t2_count au lieu de $EXPECTED_T2" >&2
  exit 1
}

echo "Plan valide: $t1_count T1w + $t2_count T2w = $((t1_count + t2_count)) fichiers."
echo "Base:       $BIDS_ROOT"
echo "Candidats:  $CANDIDATE_ROOT"
echo "Sauvegarde: $BACKUP_ROOT"

if [[ "$MODE" == --dry-run ]]; then
  echo
  echo "SIMULATION UNIQUEMENT : aucun fichier n'a ete copie ou remplace."
  echo "Pour appliquer: $0 --apply"
  exit 0
fi

[[ ! -e "$BACKUP_ROOT" ]] || {
  echo "Le dossier de sauvegarde existe deja; abandon pour eviter un ecrasement:" >&2
  echo "$BACKUP_ROOT" >&2
  exit 1
}

mkdir -p "$BACKUP_ROOT"
cp -- "$plan" "$BACKUP_ROOT/replacement_manifest.tsv"
: > "$BACKUP_ROOT/checksums_before.sha256"
: > "$BACKUP_ROOT/checksums_candidates.sha256"

echo "Phase 1/2 : sauvegarde et verification de tous les originaux..."
tail -n +2 "$plan" | while IFS=$'\t' read -r subject modality source backup candidate; do
  mkdir -p "$(dirname "$backup")"
  cp -p -- "$source" "$backup"
  cmp -s -- "$source" "$backup" || { echo "Backup invalide: $source" >&2; exit 1; }
  sha256sum "$backup" >> "$BACKUP_ROOT/checksums_before.sha256"
  sha256sum "$candidate" >> "$BACKUP_ROOT/checksums_candidates.sha256"

  json_source=${source%.nii.gz}.json
  json_backup=${backup%.nii.gz}.json
  if [[ -f "$json_source" && ! -e "$json_backup" ]]; then
    cp -p -- "$json_source" "$json_backup"
    cmp -s -- "$json_source" "$json_backup" || { echo "Backup JSON invalide: $json_source" >&2; exit 1; }
  fi
done

echo "Phase 2/2 : remplacement atomique par les candidats R12..."
tail -n +2 "$plan" | while IFS=$'\t' read -r subject modality source backup candidate; do
  tmp="${source}.new-r12-tmp"
  [[ ! -e "$tmp" ]] || { echo "Fichier temporaire deja present: $tmp" >&2; exit 1; }
  cp -p -- "$candidate" "$tmp"
  cmp -s -- "$candidate" "$tmp" || { echo "Copie candidate invalide: $source" >&2; exit 1; }
  mv -- "$tmp" "$source"
  cmp -s -- "$candidate" "$source" || { echo "Remplacement invalide: $source" >&2; exit 1; }
  echo "REPLACED: $subject $modality"
done

printf 'Application R12 terminee le %s\n' "$(date --iso-8601=seconds)" > "$BACKUP_ROOT/APPLY_OK"
echo
echo "Termine: 167 fichiers remplaces; sauvegarde conservee dans $BACKUP_ROOT"
echo "Rollback possible avec: $0 --rollback"
