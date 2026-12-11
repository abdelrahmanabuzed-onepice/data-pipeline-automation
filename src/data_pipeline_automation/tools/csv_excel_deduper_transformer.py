"""High-throughput CSV and tabular data deduplicator, cleaner, and transformer."""

from __future__ import annotations

import argparse
import csv
import io
import os
import sys
from typing import Any, Dict, List, Optional

from data_pipeline_automation.tools._privacy import (
    atomic_write_text,
    csv_safe_cell,
    is_symlink_or_reparse,
    open_safe_input_text,
    sanitize_log_text,
    validate_safe_input_path,
    validate_safe_output_path,
)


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
    if case_transform is not None and case_transform not in {"lower", "upper", "title"}:
        raise ValueError(f"Unsupported case_transform: {case_transform!r}. Expected 'lower', 'upper', or 'title'.")
    if dedupe_columns is not None and (
        isinstance(dedupe_columns, (str, bytes)) or not isinstance(dedupe_columns, (list, tuple, set))
    ):
        raise ValueError("dedupe_columns must be a sequence of column name strings.")
    validate_safe_input_path(input_path, field_name="input_path")
    if output_path is not None:
        validate_safe_output_path(output_path, field_name="output_path")

    with open_safe_input_text(input_path, field_name="input_path", encoding="utf-8-sig", errors="replace") as f:
        sample = f.read(4096)
        f.seek(0)
        delimiter = _detect_delimiter(sample)
        reader = csv.DictReader(f, delimiter=delimiter)
        fieldnames = [name for name in (reader.fieldnames or []) if name is not None]
        rows = list(reader)

    if dedupe_columns and fieldnames:
        missing_cols = [c for c in dedupe_columns if c not in fieldnames]
        if missing_cols:
            raise ValueError(f"Unknown dedupe_columns not found in header: {missing_cols}")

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
        if is_symlink_or_reparse(output_path):
            raise ValueError(sanitize_log_text(f"Refusing symlink/reparse output path: {output_path}"))
        out_encoding = "utf-8-sig" if excel_bom else "utf-8"
        export_rows = (
            [{k: csv_safe_cell(v) for k, v in r.items()} for r in cleaned_rows]
            if sanitize_formulas
            else cleaned_rows
        )
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(export_rows)
        atomic_write_text(output_path, buf.getvalue(), encoding=out_encoding, newline="")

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
        sys.stderr.write(sanitize_log_text(f"Error: {exc}\n"))
        return 1


if __name__ == "__main__":
    sys.exit(main())
