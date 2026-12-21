#!/usr/bin/env python3
import argparse
import csv
from pathlib import Path


def clean_tsv(input_path: Path, output_path: Path):
    with input_path.open("r", encoding="utf-8", newline="") as infile:
        reader = csv.reader(infile, delimiter="\t")
        rows = []

        for row in reader:
            cleaned_row = [
                "n/a" if cell.strip() == "" else cell.strip()
                for cell in row
            ]
            rows.append(cleaned_row)

    with output_path.open("w", encoding="utf-8", newline="") as outfile:
        writer = csv.writer(outfile, delimiter="\t", lineterminator="\n")
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(
        description="Replace empty cells in a TSV file with n/a."
    )
    parser.add_argument(
        "input_tsv",
        type=Path,
        help="Path to the input TSV file."
    )
    parser.add_argument(
        "-o",
        "--output",
        type=Path,
        default=None,
        help="Path to the output TSV file. If omitted, the input file is overwritten."
    )

    args = parser.parse_args()

    input_path = args.input_tsv
    output_path = args.output or input_path

    if not input_path.exists():
        raise FileNotFoundError(f"File not found: {input_path}")

    clean_tsv(input_path, output_path)

    print(f"Done: empty cells replaced with n/a in {output_path}")


if __name__ == "__main__":
    main()