#!/usr/bin/env bash
set -euo pipefail

# Produit des NIfTI candidats dans QualityControl.
# Ce script ne modifie et ne remplace jamais les fichiers de BIDS_BILGIN.

ROOT=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/../.." && pwd)
BIDS_ROOT="$ROOT/Data/BIDS_BILGIN"
AUDIT_ROOT="$ROOT/QualityControl/orientation_audit_T1_T2"
OUTPUT_ROOT="$ROOT/QualityControl/orientation_correction_candidates_all24"

usage() {
  cat <<'EOF'
Usage:
  prepare_orientation_candidates.sh SUBJECT VARIANT [MODALITE]

SUBJECT : t0027, sub-t0027 ou all
VARIANT : A, B, both, R01..R24 ou all24
MODALITE: T1w, T2w ou both (defaut: both)

Rotations testees :
  R01 a R24 = les 24 rotations orthogonales sans reflexion
  A et B restent disponibles pour reproduire les deux premiers essais

Exemples :
  # Test recommande : produit les 24 rotations du T1w de t0027
  prepare_orientation_candidates.sh t0027 all24 T1w

  # Apres validation visuelle, remplacer R07 par la rotation retenue : traite les candidats separement
  prepare_orientation_candidates.sh all R07 T1w

Les sorties sont placees dans :
  QualityControl/orientation_correction_candidates_all24/
EOF
}

if (( $# < 2 || $# > 3 )); then
  usage
  exit 1
fi

subject_arg=$1
variant_arg=$2
modality_arg=${3:-both}

case "$variant_arg" in
  A|B|both|all24|R01|R02|R03|R04|R05|R06|R07|R08|R09|R10|R11|R12|R13|R14|R15|R16|R17|R18|R19|R20|R21|R22|R23|R24) ;;
  *) echo "ERREUR: VARIANT doit etre A, B, both, R01..R24 ou all24." >&2; exit 1 ;;
esac

case "$modality_arg" in
  T1w|T2w|both) ;;
  *) echo "ERREUR: MODALITE doit etre T1w, T2w ou both." >&2; exit 1 ;;
esac

if command -v module >/dev/null 2>&1; then
  module add fsl >/dev/null 2>&1 || true
fi
command -v fslswapdim >/dev/null 2>&1 || {
  echo "ERREUR: fslswapdim est introuvable. Charge d'abord le module FSL." >&2
  exit 1
}

mkdir -p "$OUTPUT_ROOT"

is_candidate() {
  local subject=$1
  local modality=$2
  local list
  list="$AUDIT_ROOT/${modality}_visual_candidates.txt"
  [[ -f "$list" ]] || {
    echo "ERREUR: liste absente: $list" >&2
    return 2
  }
  grep -Fxq "$subject" "$list"
}

make_candidate() {
  local subject=$1
  local modality=$2
  local variant=$3
  local axis1 axis2 axis3 input output_dir output header_report

  if ! is_candidate "$subject" "$modality"; then
    echo "SKIP: $subject $modality n'est pas dans la liste candidate."
    return 0
  fi

  input="$BIDS_ROOT/$subject/ses-01/anat/${subject}_ses-01_${modality}.nii.gz"
  if [[ ! -f "$input" ]]; then
    echo "SKIP: fichier absent: $input" >&2
    return 0
  fi

  case "$variant" in
    A) axis1=y;  axis2=-x; axis3=z ;;
    B) axis1=-y; axis2=x;  axis3=z ;;
    R01) axis1=x;  axis2=y;  axis3=z  ;;
    R02) axis1=x;  axis2=-y; axis3=-z ;;
    R03) axis1=-x; axis2=y;  axis3=-z ;;
    R04) axis1=-x; axis2=-y; axis3=z  ;;
    R05) axis1=x;  axis2=z;  axis3=-y ;;
    R06) axis1=x;  axis2=-z; axis3=y  ;;
    R07) axis1=-x; axis2=z;  axis3=y  ;;
    R08) axis1=-x; axis2=-z; axis3=-y ;;
    R09) axis1=y;  axis2=x;  axis3=-z ;;
    R10) axis1=y;  axis2=-x; axis3=z  ;;
    R11) axis1=-y; axis2=x;  axis3=z  ;;
    R12) axis1=-y; axis2=-x; axis3=-z ;;
    R13) axis1=y;  axis2=z;  axis3=x  ;;
    R14) axis1=y;  axis2=-z; axis3=-x ;;
    R15) axis1=-y; axis2=z;  axis3=-x ;;
    R16) axis1=-y; axis2=-z; axis3=x  ;;
    R17) axis1=z;  axis2=x;  axis3=y  ;;
    R18) axis1=z;  axis2=-x; axis3=-y ;;
    R19) axis1=-z; axis2=x;  axis3=-y ;;
    R20) axis1=-z; axis2=-x; axis3=y  ;;
    R21) axis1=z;  axis2=y;  axis3=-x ;;
    R22) axis1=z;  axis2=-y; axis3=x  ;;
    R23) axis1=-z; axis2=y;  axis3=x  ;;
    R24) axis1=-z; axis2=-y; axis3=-x ;;
  esac

  output_dir="$OUTPUT_ROOT/variant-$variant/$subject/ses-01/anat"
  output="$output_dir/${subject}_ses-01_candidate-contentfix${variant}_${modality}.nii.gz"
  header_report="$output_dir/${subject}_ses-01_candidate-contentfix${variant}_${modality}_fslhd.txt"
  mkdir -p "$output_dir"

  if [[ -e "$output" ]]; then
    echo "SKIP: sortie deja existante: $output"
    return 0
  fi

  echo "CREATE: $subject $modality variante $variant ($axis1 $axis2 $axis3)"
  fslswapdim "$input" "$axis1" "$axis2" "$axis3" "$output"
  # Restaurer la geometrie originale pour que la permutation modifie reellement le contenu affiche.
  fslcpgeom "$input" "$output" -d
  fslhd "$output" > "$header_report"
  sha256sum "$input" > "$output_dir/source_${modality}.sha256"
}

process_subject() {
  local subject=$1
  local modalities=()
  local variants=()

  [[ "$subject" == sub-* ]] || subject="sub-$subject"

  case "$modality_arg" in
    T1w|T2w) modalities=("$modality_arg") ;;
    both) modalities=(T1w T2w) ;;
  esac

  case "$variant_arg" in
    A|B) variants=("$variant_arg") ;;
    R*) variants=("$variant_arg") ;;
    all24) variants=(R01 R02 R03 R04 R05 R06 R07 R08 R09 R10 R11 R12 R13 R14 R15 R16 R17 R18 R19 R20 R21 R22 R23 R24) ;;
    both) variants=(A B) ;;
  esac

  for modality in "${modalities[@]}"; do
    for variant in "${variants[@]}"; do
      make_candidate "$subject" "$modality" "$variant"
    done
  done
}

if [[ "$subject_arg" == all ]]; then
  declare -A selected_subjects=()
  if [[ "$modality_arg" == T1w || "$modality_arg" == both ]]; then
    while IFS= read -r subject; do selected_subjects["$subject"]=1; done \
      < "$AUDIT_ROOT/T1w_visual_candidates.txt"
  fi
  if [[ "$modality_arg" == T2w || "$modality_arg" == both ]]; then
    while IFS= read -r subject; do selected_subjects["$subject"]=1; done \
      < "$AUDIT_ROOT/T2w_visual_candidates.txt"
  fi
  while IFS= read -r subject; do
    process_subject "$subject"
  done < <(printf '%s\n' "${!selected_subjects[@]}" | sort)
else
  process_subject "$subject_arg"
fi

echo
echo "Termine. Aucun fichier de $BIDS_ROOT n'a ete modifie."
echo "Sorties: $OUTPUT_ROOT"
