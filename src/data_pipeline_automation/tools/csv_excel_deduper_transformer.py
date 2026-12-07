"""High-throughput CSV and tabular data deduplicator, cleaner, and transformer."""

from __future__ import annotations

import argparse
import csv
import os
import sys
from typing import Any, Dict, List, Optional

from data_pipeline_automation.tools._privacy import csv_safe_cell, sanitize_log_text


def _detect_delimiter(sample: str) -> str:
    """Detect common CSV delimiter among tab, semicolon, and comma."""
    counts = {sep: sample.count(sep) for sep in ("\t", ";", ",")}
    best = max(counts, key=lambda sep: counts[sep])
    return best if counts[best] > 0 else ","


def execute_csv_excel_deduper_transformer(
    input_path: str,
    output_path: Optional[str] = None,
    dedupe_columns: Optional[List[str]] = None,
    trim_whitespace: bool = True,
    case_transform: Optional[str] = None,
    case_insensitive: bool = True,
    sanitize_formulas: bool = True,
    excel_bom: bool = False,
) -> Dict[str, Any]:
    """Execute deduplication, whitespace trimming, and Excel-safe CSV transformations."""
    if not os.path.isfile(input_path):
        raise FileNotFoundError(sanitize_log_text(f"Input file not found: {input_path}"))

    with open(input_path, mode="r", encoding="utf-8-sig", errors="replace") as f:
        sample = f.read(4096)
        f.seek(0)
        delimiter = _detect_delimiter(sample)
        reader = csv.DictReader(f, delimiter=delimiter)
        fieldnames = [name for name in (reader.fieldnames or []) if name is not None]
        rows = list(reader)

    initial_count = len(rows)
    seen_keys = set()
    cleaned_rows: List[Dict[str, str]] = []

    for row in rows:
        processed_row: Dict[str, str] = {}
        for col in fieldnames:
            val = row.get(col)
            if val is None:
                val = ""
            if trim_whitespace:
                val = val.strip()
            if case_transform == "lower":
                val = val.lower()
            elif case_transform == "upper":
                val = val.upper()
            elif case_transform == "title":
                val = val.title()
            processed_row[col] = val

        key_cols = dedupe_columns or fieldnames
        key = tuple(
            (processed_row.get(c, "").lower() if case_insensitive else processed_row.get(c, ""))
            for c in key_cols
        )

        if key not in seen_keys:
            seen_keys.add(key)
            cleaned_rows.append(processed_row)

    duplicates_removed = initial_count - len(cleaned_rows)

    if output_path:
        os.makedirs(os.path.dirname(os.path.abspath(output_path)) or ".", exist_ok=True)
        out_encoding = "utf-8-sig" if excel_bom else "utf-8"
        export_rows = (
            [{k: csv_safe_cell(v) for k, v in r.items()} for r in cleaned_rows]
            if sanitize_formulas
            else cleaned_rows
        )
        with open(output_path, mode="w", encoding=out_encoding, newline="") as out_f:
            writer = csv.DictWriter(out_f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(export_rows)

    return {
        "status": "success",
        "input_path": sanitize_log_text(input_path),
        "output_path": sanitize_log_text(output_path) if output_path else None,
        "delimiter_detected": delimiter,
        "initial_rows": initial_count,
        "final_rows": len(cleaned_rows),
        "duplicates_removed": duplicates_removed,
        "columns": fieldnames,
    }


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="High-throughput CSV and tabular data deduplicator and transformer."
    )
    parser.add_argument("--input", "-i", required=True, help="Path to input CSV file")
    parser.add_argument("--output", "-o", help="Path to output cleaned CSV file")
    parser.add_argument(
        "--dedupe-columns",
        "-d",
        nargs="+",
        help="Specific column names to evaluate for duplicate detection",
    )
    parser.add_argument(
        "--no-trim",
        dest="trim_whitespace",
        action="store_false",
        help="Disable automatic whitespace trimming",
    )
    parser.add_argument(
        "--case",
        choices=["lower", "upper", "title"],
        help="Apply uniform case transformation to all text values",
    )
    parser.add_argument(
        "--case-sensitive",
        dest="case_insensitive",
        action="store_false",
        help="Use case-sensitive key matching when deduplicating rows",
    )
    parser.add_argument(
        "--excel-bom",
        action="store_true",
        help="Include UTF-8 BOM on output CSV for Excel Arabic compatibility",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        result = execute_csv_excel_deduper_transformer(
            input_path=args.input,
            output_path=args.output,
            dedupe_columns=args.dedupe_columns,
            trim_whitespace=args.trim_whitespace,
            case_transform=args.case,
            case_insensitive=args.case_insensitive,
            excel_bom=args.excel_bom,
        )
        print(
            f"Processed: {result['initial_rows']} -> {result['final_rows']} rows "
            f"({result['duplicates_removed']} duplicates removed)"
        )
        return 0
    except Exception as exc:
        sys.stderr.write(f"Error: {exc}\n")
        return 1


if __name__ == "__main__":
    sys.exit(main())
