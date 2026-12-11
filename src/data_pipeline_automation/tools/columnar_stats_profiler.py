"""Columnar statistics profiler computing cardinality, null ratios, and data distribution metrics."""

import argparse
import csv
import json
import math
import os
import sys
from typing import Any, Dict, List, Optional

from data_pipeline_automation.tools._privacy import (
    atomic_write_text,
    open_safe_input_text,
    sanitize_log_text,
    validate_safe_input_path,
    validate_safe_output_path,
)


def execute_columnar_stats_profiler(
    input_path: str,
    output_path: Optional[str] = None,
    max_sample_rows: Optional[int] = None,
) -> Dict[str, Any]:
    """Profile tabular data columns to extract comprehensive descriptive statistics.

    Args:
        input_path: Path to target CSV file.
        output_path: Optional path to save JSON statistics summary.
        max_sample_rows: Maximum rows to sample (None for full scan).

    Returns:
        Structured dictionary containing statistical profiles for each column.
    """
    if max_sample_rows is not None and (isinstance(max_sample_rows, bool) or not isinstance(max_sample_rows, int) or max_sample_rows < 1):
        raise ValueError("max_sample_rows must be a positive integer.")
    validate_safe_input_path(input_path, field_name="input_path")
    if output_path is not None:
        validate_safe_output_path(output_path, field_name="output_path")

    with open_safe_input_text(input_path, field_name="input_path", encoding="utf-8-sig", errors="replace", newline="") as f:
        reader = csv.reader(f)
        header = next(reader, None)
        if not header:
            raise ValueError("Empty CSV file")
        
        columns = [c.strip() for c in header]
        col_values: Dict[str, List[str]] = {c: [] for c in columns}
        
        row_count = 0
        for row in reader:
            row_count += 1
            for idx, col in enumerate(columns):
                val = row[idx].strip() if idx < len(row) else ""
                col_values[col].append(val)
            if max_sample_rows and row_count >= max_sample_rows:
                break

    profile_report: Dict[str, Any] = {}
    for col in columns:
        vals = col_values[col]
        total = len(vals)
        non_nulls = [v for v in vals if v != ""]
        null_count = total - len(non_nulls)
        null_pct = round((null_count / total * 100) if total > 0 else 0.0, 2)
        unique_vals = set(non_nulls)
        cardinality = len(unique_vals)

        # Detect data type
        col_type = "string"
        num_vals: List[float] = []
        is_numeric = False
        if non_nulls:
            try:
                num_vals = [float(v) for v in non_nulls]
                if not all(math.isfinite(x) for x in num_vals):
                    raise ValueError("non-finite")
                col_type = "integer" if all(v.is_integer() for v in num_vals) else "float"
                is_numeric = True
            except ValueError:
                num_vals = []
                if all(v.lower() in ("true", "false", "1", "0") for v in non_nulls):
                    col_type = "boolean"
                else:
                    col_type = "string"

        # Frequency breakdown
        freq_map: Dict[str, int] = {}
        for v in non_nulls:
            freq_map[v] = freq_map.get(v, 0) + 1
        top_values = sorted(freq_map.items(), key=lambda x: x[1], reverse=True)[:5]

        stats: Dict[str, Any] = {
            "type": col_type,
            "total_rows": total,
            "null_count": null_count,
            "null_percentage": null_pct,
            "distinct_count": cardinality,
            "distinct_ratio": round((cardinality / len(non_nulls)) if non_nulls else 0.0, 4),
            "top_frequent": [{"value": k, "count": v} for k, v in top_values],
        }

        if is_numeric and num_vals:
            stats["min"] = min(num_vals)
            stats["max"] = max(num_vals)
            stats["mean"] = round(sum(num_vals) / len(num_vals), 4)
            # Std deviation
            variance = sum((x - stats["mean"]) ** 2 for x in num_vals) / len(num_vals)
            stats["std_dev"] = round(math.sqrt(variance), 4)

        profile_report[col] = stats

    result = {
        "status": "success",
        "input_path": sanitize_log_text(input_path),
        "total_rows_scanned": row_count,
        "column_count": len(columns),
        "columns": profile_report,
    }

    if output_path:
        atomic_write_text(output_path, json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")

    return result


def build_parser() -> argparse.ArgumentParser:
    """Build command line argument parser."""
    parser = argparse.ArgumentParser(
        description="Columnar statistics profiler computing cardinality, null ratios, and data distribution metrics."
    )
    parser.add_argument("--input", "-i", required=True, help="Path to input CSV file")
    parser.add_argument("--output", "-o", help="Path to write JSON statistical profile")
    parser.add_argument("--max-rows", "-m", type=int, help="Optional maximum rows to sample")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """Main CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        res = execute_columnar_stats_profiler(
            input_path=args.input,
            output_path=args.output,
            max_sample_rows=args.max_rows,
        )
        print(f"Profiled {res['column_count']} columns across {res['total_rows_scanned']} rows")
        return 0
    except Exception as exc:
        sys.stderr.write(sanitize_log_text(f"Error: {exc}\n"))
        return 1


if __name__ == "__main__":
    sys.exit(main())
